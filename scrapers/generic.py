# -*- coding: utf-8 -*-
"""
Smart Generic Scraper v2 (Fallback for sites without a dedicated adapter).

Features:
- Chapter-page -> Table of Contents discovery (follows 'Chapter Index', 'Table of Contents',
  'İçindekiler', 'Bölüm Listesi' links or <select> dropdowns automatically).
- Container + URL-prefix clustering with strict negative junk filtering
  (rejects /users/, /kudos, /share, Entire Work, HTML/EPUB/PDF, 'more users', usernames).
- Safe chapter numbering (never confuses username digits or kudos counts for chapters).
- Readability/paragraph-density content extraction with link-density penalty.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from bs4 import Tag

from .base import (
    SiteAdapter,
    build_chapter_payload,
    build_probe_payload,
    clean_text,
    extract_chapter_number,
    extract_paragraphs_from_node,
    is_junk_link,
    is_same_site,
    make_soup,
    normalize_host,
    sanitize_slug,
)

_EXCLUDED_ANCESTOR_TAGS = {"header", "nav", "footer", "aside"}
_EXCLUDED_ANCESTOR_TOKENS = (
    "comment", "kudos", "share", "social", "sidebar", "menu", "navigation",
    "navbar", "footer", "header", "breadcrumb", "widget", "related", "tag",
)
_TOC_CONTAINER_TOKENS = (
    "chapter", "toc", "index", "bolum", "bölüm", "episode", "contents", "list-chapter", "eplister",
)
_TOC_LINK_TEXT_RE = re.compile(
    r"(?i)^\s*(?:table\s*of\s*contents|chapter\s*index|full[- ]page\s*index|chapter\s*list|all\s*chapters|contents|içindekiler|icindekiler|bölüm\s*listesi|tüm\s*bölümler)\s*$"
)
_CHAPTER_SIGNAL_RE = re.compile(
    r"(?i)(?:chapter|ch\.?\s*\d|bolum|bölüm|ep(?:isode)?\.?\s*\d|part\s*\d|kısım|kisim|prolog(?:ue)?|epilog(?:ue)?|^\s*#?\d+[\.\-:\s])"
)
_READABILITY_STRIP = (
    "nav", "header", "footer", "aside", "form", "iframe", "svg",
    ".comments", "#comments", "#disqus_thread", ".comment-section",
    ".share", ".social", ".advertisement", ".ads", ".related", ".sidebar",
    ".navigation", ".breadcrumb", ".kudos", "#kudos",
)
_SEMANTIC_BONUS_TOKENS = (
    "chapter", "reading", "content", "prose", "story", "entry", "article", "userstuff", "body", "text",
)


class GenericAdapter(SiteAdapter):
    name = "generic_v2"
    domains = ()

    @staticmethod
    def _is_inside_excluded_chrome(el: Tag) -> bool:
        for anc in el.parents:
            if not isinstance(anc, Tag) or anc.name == "[document]":
                break
            if anc.name.lower() in _EXCLUDED_ANCESTOR_TAGS:
                return True
            cls_id = " ".join(anc.get("class") or []) + " " + (anc.get("id") or "")
            low = cls_id.lower()
            if any(tok in low for tok in _EXCLUDED_ANCESTOR_TOKENS):
                return True
        return False

    @staticmethod
    def _nearest_cluster_container(el: Tag) -> Tuple[int, bool]:
        for anc in el.parents:
            if not isinstance(anc, Tag) or anc.name == "[document]":
                break
            if anc.name.lower() in ("ul", "ol", "table", "tbody", "section", "div"):
                cls_id = (" ".join(anc.get("class") or []) + " " + (anc.get("id") or "")).lower()
                is_toc = any(tok in cls_id for tok in _TOC_CONTAINER_TOKENS)
                return id(anc), is_toc
        return 0, False

    @staticmethod
    def _url_prefix(full_url: str) -> str:
        parsed = urllib.parse.urlparse(full_url)
        path = parsed.path or "/"
        parts = [p for p in path.split("/") if p]
        if not parts:
            return "/"
        last = parts[-1]
        # Strip trailing numeric/chapter slug to group sibling chapters together
        norm_last = re.sub(r"\d+(?:\.\d+)?", "{n}", last)
        if norm_last != last:
            return "/" + "/".join(parts[:-1] + [norm_last])
        if len(parts) >= 2:
            return "/" + "/".join(parts[:-1]) + "/"
        return "/"

    @classmethod
    def _extract_metadata(cls, soup, raw_html: str, base_url: str) -> Dict:
        domain = normalize_host(urllib.parse.urlparse(base_url).netloc)

        h1_el = soup.find("h1")
        h1_title = clean_text(h1_el.get_text(" ", strip=True)) if h1_el else ""
        if len(h1_title) > 140:
            h1_title = ""

        og_t = soup.select_one('meta[property="og:title"]')
        tw_t = soup.select_one('meta[name="twitter:title"]')
        doc_t = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
        meta_t = clean_text((og_t.get("content") if og_t else "") or (tw_t.get("content") if tw_t else "") or doc_t)
        if meta_t:
            meta_t = re.sub(r"\s*[\|\-–—]\s*(?:Webnovel|Light\s*Novel|Read\s*Online|Novel\s*Oku).*$", "", meta_t, flags=re.I).strip()

        title = meta_t or h1_title or "İsimsiz Novel"
        norm_t = sanitize_slug(title).replace("-", "")
        norm_d = sanitize_slug(domain).replace("-", "")
        if not norm_t or norm_t in (norm_d, "home", "index", "novels", "isimsiznovel"):
            if h1_title:
                title = h1_title

        cov_url = ""
        for sel in ('meta[property="og:image"]', 'meta[name="twitter:image"]'):
            m = soup.select_one(sel)
            if m and m.get("content"):
                cov_url = urllib.parse.urljoin(base_url, m["content"].strip())
                break

        synopsis = ""
        for sel in ('meta[property="og:description"]', 'meta[name="description"]'):
            m = soup.select_one(sel)
            if m and m.get("content"):
                cand = clean_text(m["content"])
                if len(cand) > len(synopsis):
                    synopsis = cand

        author = ""
        m_a = soup.select_one('meta[name="author"], meta[property="book:author"], a[rel="author"]')
        if m_a:
            author = clean_text(m_a.get("content") if m_a.name == "meta" else m_a.get_text(" ", strip=True))
        if not author:
            m_re = re.search(r"(?i)(?:Yazar|Author)\s*[:]\s*([^<\n\r]{2,60})", raw_html)
            if m_re:
                author = clean_text(m_re.group(1))
        if not author:
            author = domain

        status = "Tamamlandı" if re.search(r"(?i)\b(tamamlandı|completed|finished)\b", raw_html[:50000]) else "Devam Ediyor"
        return {
            "title": title,
            "author": author,
            "cover_url": cov_url,
            "synopsis": synopsis,
            "status": status,
            "domain": domain,
        }

    @classmethod
    def _extract_select_chapters(cls, soup, base_url: str) -> List[Dict]:
        best: List[Dict] = []
        for sel in soup.find_all("select"):
            items: List[Dict] = []
            seen = set()
            for opt in sel.find_all("option"):
                val = (opt.get("value") or opt.get("data-redirect") or "").strip()
                txt = clean_text(opt.get_text(" ", strip=True))
                if not val or ("/" not in val and not _CHAPTER_SIGNAL_RE.search(val)):
                    continue
                if is_junk_link(val, txt, base_url):
                    continue
                full_u = urllib.parse.urljoin(base_url, val)
                norm_u = full_u.split("#")[0].rstrip("/")
                if norm_u in seen:
                    continue
                seen.add(norm_u)
                items.append({"title": txt or norm_u.split("/")[-1], "url": full_u})
            if len(items) > len(best):
                best = items
        return best if len(best) >= 3 else []

    @classmethod
    def _cluster_chapters(cls, soup, base_url: str) -> List[Dict]:
        base_norm = base_url.split("#")[0].rstrip("/")
        clusters: Dict[Tuple[int, str], Dict] = {}

        for a_el in soup.find_all("a", href=True):
            if cls._is_inside_excluded_chrome(a_el):
                continue
            href = (a_el.get("href") or "").strip()
            txt = clean_text(a_el.get_text(" ", strip=True) or a_el.get("title") or "")
            if not txt:
                continue
            if is_junk_link(href, txt, base_url):
                continue
            full_u = urllib.parse.urljoin(base_url, href)
            norm_u = full_u.split("#")[0].rstrip("/")
            if norm_u == base_norm:
                continue

            cid, is_toc_c = cls._nearest_cluster_container(a_el)
            prefix = cls._url_prefix(full_u)
            key = (cid, prefix)
            bucket = clusters.setdefault(key, {"items": [], "seen": set(), "is_toc": is_toc_c})
            if norm_u not in bucket["seen"]:
                bucket["seen"].add(norm_u)
                bucket["items"].append({"title": txt, "url": full_u})

        best_score = -1.0
        best_items: List[Dict] = []

        for (_, prefix), data in clusters.items():
            items = data["items"]
            if len(items) < 2:
                continue
            sig_hits = sum(
                1 for it in items
                if _CHAPTER_SIGNAL_RE.search(it["title"]) or _CHAPTER_SIGNAL_RE.search(urllib.parse.unquote(it["url"]))
            )
            sig_ratio = sig_hits / len(items)
            if sig_ratio < 0.4 and not data["is_toc"]:
                continue
            if len(items) < 3 and sig_ratio < 0.8 and not data["is_toc"]:
                continue
            score = len(items) * (1.0 + 2.0 * sig_ratio) + (25.0 if data["is_toc"] else 0.0)
            if score > best_score:
                best_score = score
                best_items = items

        return best_items

    @staticmethod
    def _find_toc_discovery_url(soup, base_url: str) -> str:
        base_netloc = urllib.parse.urlparse(base_url).netloc
        base_norm = base_url.split("#")[0].rstrip("/")
        for a_el in soup.find_all("a", href=True):
            txt = clean_text(a_el.get_text(" ", strip=True))
            if not _TOC_LINK_TEXT_RE.match(txt):
                continue
            href = (a_el.get("href") or "").strip()
            if not href or href.startswith(("#", "javascript:")):
                continue
            full_u = urllib.parse.urljoin(base_url, href)
            if not is_same_site(urllib.parse.urlparse(full_u).netloc, base_netloc):
                continue
            if full_u.split("#")[0].rstrip("/") == base_norm:
                continue
            return full_u
        return ""

    @staticmethod
    def _normalize_chapter_list(raw_items: List[Dict]) -> List[Dict]:
        if len(raw_items) >= 2:
            n0 = extract_chapter_number(raw_items[0]["title"], raw_items[0]["url"], -1)
            n1 = extract_chapter_number(raw_items[-1]["title"], raw_items[-1]["url"], -1)
            if n0 > 0 and n1 > 0 and n0 > n1:
                raw_items = list(reversed(raw_items))

        out: List[Dict] = []
        used = set()
        for idx, item in enumerate(raw_items, 1):
            num = extract_chapter_number(item["title"], item["url"], idx)
            if num in used:
                num = idx
            used.add(num)
            out.append({"num": num, "title": item["title"], "url": item["url"]})
        out.sort(key=lambda x: float(x["num"]))
        return out

    def parse_probe_html(self, html: str, base_url: str, on_status=None, _followed_toc: bool = False) -> Dict:
        soup = make_soup(html)
        meta = self._extract_metadata(soup, html, base_url)

        # 1) <select> dropdown chapters
        raw_chapters = self._extract_select_chapters(soup, base_url)

        # 2) Container + URL prefix clustering
        if not raw_chapters:
            raw_chapters = self._cluster_chapters(soup, base_url)

        # 3) If on a chapter page with a ToC link, follow it once
        if not raw_chapters and not _followed_toc:
            toc_url = self._find_toc_discovery_url(soup, base_url)
            if toc_url:
                toc_res = self._fetch(toc_url, allow_browser_fallback=False, max_retries=2, on_status=on_status)
                if toc_res.ok and toc_res.html:
                    toc_parsed = self.parse_probe_html(toc_res.html, toc_res.final_url or toc_url, on_status=on_status, _followed_toc=True)
                    if toc_parsed.get("success") and len(toc_parsed.get("chapters", [])) >= 2:
                        # Keep novel metadata from ToC if richer
                        return toc_parsed

        # 4) Next.js __NEXT_DATA__ JSON fallback
        if not raw_chapters:
            m_next = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>([\s\S]*?)</script>', html)
            if m_next:
                try:
                    nd_str = json.dumps(json.loads(m_next.group(1)))
                    seen_u = set()
                    for m_ch in re.finditer(r'"(?:slug|url|href)"\s*:\s*"([^"]*(?:chapter|bolum|ch-)[^"]*)"', nd_str, re.I):
                        u_cand = m_ch.group(1)
                        if is_junk_link(u_cand, u_cand, base_url):
                            continue
                        full_u = urllib.parse.urljoin(base_url, u_cand)
                        if full_u not in seen_u:
                            seen_u.add(full_u)
                            raw_chapters.append({"title": u_cand.split("/")[-1].replace("-", " ").title(), "url": full_u})
                except Exception:
                    pass

        is_single = False
        if raw_chapters:
            chapters = self._normalize_chapter_list(raw_chapters)
        else:
            is_single = True
            ch_num = extract_chapter_number(meta["title"], base_url, 1)
            chapters = [{
                "num": ch_num,
                "title": meta["title"],
                "url": base_url,
            }]

        return build_probe_payload(
            title=meta["title"],
            author=meta["author"],
            status=meta["status"],
            genres=["Web Novel"],
            synopsis=meta["synopsis"],
            cover_url=meta["cover_url"],
            source_url=base_url,
            source_domain=meta["domain"],
            chapters=chapters,
            is_single_chapter=is_single,
            adapter_name=self.name,
        )

    @classmethod
    def _pick_best_prose_node(cls, soup) -> Optional[Tag]:
        # Work on a clean copy without obvious chrome
        work_soup = make_soup(str(soup))
        for sel in _READABILITY_STRIP:
            try:
                for bad in work_soup.select(sel):
                    bad.decompose()
            except Exception:
                pass
        for tag_name in ("script", "style", "noscript"):
            for bad in work_soup.find_all(tag_name):
                bad.decompose()

        best_node = None
        best_score = -1.0

        for cand in work_soup.find_all(("article", "main", "div", "section")):
            ps = cand.find_all("p")
            p_text = " ".join(clean_text(p.get_text(" ", strip=True)) for p in ps)
            full_text = clean_text(cand.get_text(" ", strip=True))
            if len(full_text) < 40:
                continue

            link_len = sum(len(clean_text(a.get_text(" ", strip=True))) for a in cand.find_all("a"))
            link_density = link_len / max(1, len(full_text))

            score = float(len(p_text)) + (len(ps) * 35.0)
            if score == 0:
                score = float(len(full_text)) * 0.6

            if link_density > 0.35:
                score *= 0.1
            elif link_density > 0.2:
                score *= 0.5

            cls_id = (" ".join(cand.get("class") or []) + " " + (cand.get("id") or "")).lower()
            if any(tok in cls_id for tok in _SEMANTIC_BONUS_TOKENS):
                score *= 1.45
            if cand.name.lower() in ("article", "main"):
                score *= 1.25

            # Prefer tighter container when scores are nearly tied
            depth = sum(1 for _ in cand.parents)
            score += min(depth, 10) * 0.5

            if score > best_score:
                best_score = score
                best_node = cand

        return best_node or work_soup.find("body") or work_soup

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        soup = make_soup(html)
        title = fallback_title
        if not title:
            og_t = soup.select_one('meta[property="og:title"]')
            if og_t and og_t.get("content"):
                title = clean_text(og_t["content"])
            elif soup.title:
                title = clean_text(soup.title.get_text(" ", strip=True))
            if title:
                title = re.sub(r"\s*[\|\-–—]\s*.*$", "", title).strip()
        if not title:
            title = f"Bölüm {chapter_num}"

        prev_url = ""
        next_url = ""
        if source_url:
            for a_el in soup.find_all("a", href=True):
                lt = clean_text(a_el.get_text(" ", strip=True)).lower()
                href = (a_el.get("href") or "").strip()
                if not href or href.startswith(("#", "javascript:")):
                    continue
                if not prev_url and any(k in lt for k in ("prev", "previous", "önceki", "onceki")):
                    prev_url = urllib.parse.urljoin(source_url, href)
                if not next_url and any(k in lt for k in ("next", "sonraki", "ileri")):
                    next_url = urllib.parse.urljoin(source_url, href)

        best_node = self._pick_best_prose_node(soup)
        paragraphs = extract_paragraphs_from_node(best_node, strip_selectors=_READABILITY_STRIP)

        # Avoid repeating the chapter heading as the first body paragraph
        if paragraphs and paragraphs[0].lower() == title.lower():
            paragraphs.pop(0)

        return build_chapter_payload(
            num=chapter_num,
            title=title,
            paragraphs=paragraphs,
            source_url=source_url,
            prev_url=prev_url,
            next_url=next_url,
        )
