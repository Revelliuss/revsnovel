# -*- coding: utf-8 -*-
"""
Archive of Our Own (AO3) Specialized Adapter.

Guarantees:
- Extracts work_id from /works/<id>, /works/<id>/chapters/<cid>, /works/<id>/navigate, etc.
- Always sends view_adult=true query param and cookie to bypass adult warning wall.
- Metadata comes strictly from work DOM (h2.title.heading, a[rel="author"],
  div.summary blockquote.userstuff, dd.chapters, dd.fandom.tags) — never OTW site meta.
- Chapter list comes strictly from /works/<id>/navigate -> ol.chapter.index.group li a.
- Prose comes strictly from #chapters div.userstuff[role="article"] (or #workskin div.userstuff),
  removing h3.landmark screen-reader headings and separating div.notes author notes.
- Single-request ?view_adult=true&view_full_work=true batch download & TTL cache
  to prevent HTTP 429 rate-limits on multi-chapter works.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse
from typing import Dict, List, Optional

from bs4 import Tag

from ..base import (
    SiteAdapter,
    build_chapter_payload,
    build_probe_payload,
    clean_text,
    extract_paragraphs_from_node,
    make_soup,
    normalize_host,
)
from ..http_client import ScraperError, detect_auth_wall

_BANNED_SITE_META = (
    "organization for transformative works",
    "archive of our own",
    "otw",
)


class AO3Adapter(SiteAdapter):
    name = "ao3"
    domains = ("archiveofourown.org", "ao3.org")

    _CACHE_LOCK = threading.Lock()
    _FULL_WORK_CACHE: Dict[str, Dict] = {}
    _CACHE_TTL_SEC = 600.0
    _CACHE_MAX_WORKS = 5

    @staticmethod
    def extract_work_id(url: str) -> str:
        m = re.search(r"/works/(\d+)", str(url or ""))
        return m.group(1) if m else ""

    @staticmethod
    def extract_chapter_id(url: str) -> str:
        m = re.search(r"/chapters/(\d+)", str(url or ""))
        return m.group(1) if m else ""

    @staticmethod
    def with_ao3_params(url: str, full_work: bool = False) -> str:
        parsed = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        q["view_adult"] = ["true"]
        if full_work:
            q["view_full_work"] = ["true"]
        new_query = urllib.parse.urlencode(q, doseq=True)
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc or "archiveofourown.org"
        return urllib.parse.urlunparse((scheme, netloc, parsed.path, parsed.params, new_query, ""))

    def _ao3_fetch(self, url: str, on_status=None):
        target = self.with_ao3_params(url)
        return self._fetch(target, cookies={"view_adult": "true"}, on_status=on_status)

    @classmethod
    def _clean_site_meta_text(cls, value: str) -> str:
        s = clean_text(value)
        if not s:
            return ""
        if s.lower() in _BANNED_SITE_META:
            return ""
        return s

    @classmethod
    def parse_work_metadata(cls, soup, work_id: str) -> Dict:
        title = ""
        for sel in ("h2.title.heading", "div.preface.group h2.title", "h2.title"):
            el = soup.select_one(sel)
            if el:
                cand = cls._clean_site_meta_text(el.get_text(" ", strip=True))
                if cand:
                    title = cand
                    break
        if not title:
            title = f"AO3 Work {work_id}" if work_id else "İsimsiz Eser"

        authors: List[str] = []
        for a_el in soup.select('h3.byline.heading a[rel="author"], a[rel="author"]'):
            name = cls._clean_site_meta_text(a_el.get_text(" ", strip=True))
            if name and name not in authors:
                authors.append(name)
        if not authors:
            byline = soup.select_one("h3.byline.heading")
            if byline:
                bt = cls._clean_site_meta_text(byline.get_text(" ", strip=True))
                if bt:
                    authors.append(bt)
        author = ", ".join(authors) if authors else "Anonymous"

        summary_parts: List[str] = []
        sum_node = soup.select_one("div.summary.module blockquote.userstuff, div.summary blockquote.userstuff")
        if sum_node:
            ps = [clean_text(p.get_text(" ", strip=True)) for p in sum_node.find_all("p")]
            ps = [p for p in ps if p]
            if ps:
                summary_parts = ps
            else:
                st = clean_text(sum_node.get_text(" ", strip=True))
                if st:
                    summary_parts = [st]
        synopsis = "\n\n".join(summary_parts) if summary_parts else "Bu eser için özet bilgisi bulunmuyor."

        genres: List[str] = []
        for el in soup.select("dd.fandom.tags a.tag")[:4]:
            t = clean_text(el.get_text(" ", strip=True))
            if t and t not in genres:
                genres.append(t)
        for el in soup.select("dd.category.tags a.tag")[:2]:
            t = clean_text(el.get_text(" ", strip=True))
            if t and t not in genres:
                genres.append(t)
        if not genres:
            genres = ["Fanfiction"]

        status = "Devam Ediyor"
        cur_ch = 0
        total_ch: Optional[int] = None
        dd_ch = soup.select_one("dd.chapters")
        if dd_ch:
            ch_txt = clean_text(dd_ch.get_text(" ", strip=True))
            m = re.match(r"(\d+)\s*/\s*(\d+|\?)", ch_txt)
            if m:
                cur_ch = int(m.group(1))
                if m.group(2).isdigit():
                    total_ch = int(m.group(2))
                    if cur_ch >= total_ch and total_ch > 0:
                        status = "Tamamlandı"

        return {
            "title": title,
            "author": author,
            "synopsis": synopsis,
            "genres": genres,
            "status": status,
            "current_chapters": cur_ch,
            "total_chapters": total_ch,
        }

    @classmethod
    def parse_navigate_chapters(cls, nav_html: str, work_id: str, origin: str = "https://archiveofourown.org") -> List[Dict]:
        soup = make_soup(nav_html)
        chapters: List[Dict] = []
        seen_urls = set()
        for idx, a_el in enumerate(soup.select("ol.chapter.index.group li a"), 1):
            raw_href = (a_el.get("href") or "").strip()
            if not raw_href or "/works/" not in raw_href:
                continue
            full_u = cls.with_ao3_params(urllib.parse.urljoin(origin, raw_href))
            norm_u = full_u.split("#")[0]
            if norm_u in seen_urls:
                continue
            seen_urls.add(norm_u)
            raw_t = clean_text(a_el.get_text(" ", strip=True))
            # Avoid duplicated leading "1. Chapter 1" while preserving custom chapter subtitles
            cleaned_t = re.sub(rf"^{idx}\.\s+", "", raw_t).strip()
            if not cleaned_t:
                cleaned_t = f"Chapter {idx}"
            chapters.append({
                "num": idx,
                "title": cleaned_t,
                "url": full_u,
                "chapter_id": cls.extract_chapter_id(full_u),
            })
        return chapters

    def probe(self, url: str, html: Optional[str] = None, final_url: Optional[str] = None, on_status=None) -> Dict:
        work_id = self.extract_work_id(url)
        if not work_id:
            return {
                "success": False,
                "error": "Geçerli bir AO3 eser numarası (/works/<id>) bulunamadı.",
                "error_code": "not_found",
            }

        origin = "https://archiveofourown.org"
        work_url = self.with_ao3_params(f"{origin}/works/{work_id}")

        if html is None:
            res = self._ao3_fetch(url, on_status=on_status)
            if not res.ok:
                return {
                    "success": False,
                    "error": res.error_message or "AO3 eser sayfasına ulaşılamadı.",
                    "error_code": res.error_code or "network",
                }
            html = res.html
            final_url = res.final_url or url

        if detect_auth_wall(html, final_url or url):
            return {
                "success": False,
                "error": "Üyelik/giriş gerektiren eser (AO3 kayıtlı kullanıcı kilidi).",
                "error_code": "auth_required",
            }

        soup = make_soup(html)
        meta = self.parse_work_metadata(soup, work_id)

        # Fetch chapter list strictly from /works/<id>/navigate
        chapters: List[Dict] = []
        nav_url = self.with_ao3_params(f"{origin}/works/{work_id}/navigate")
        nav_res = self._ao3_fetch(nav_url, on_status=on_status)
        if nav_res.ok and nav_res.html:
            chapters = self.parse_navigate_chapters(nav_res.html, work_id, origin=origin)

        is_single = False
        if not chapters:
            # Check if single-chapter one-shot work
            is_single = True
            chapters = [{
                "num": 1,
                "title": meta["title"],
                "url": work_url,
                "chapter_id": self.extract_chapter_id(final_url or url),
            }]
        elif len(chapters) == 1 and meta.get("total_chapters") == 1:
            is_single = True

        return build_probe_payload(
            title=meta["title"],
            author=meta["author"],
            status=meta["status"],
            genres=meta["genres"],
            synopsis=meta["synopsis"],
            cover_url="",
            source_url=work_url,
            source_domain=normalize_host(urllib.parse.urlparse(origin).netloc),
            chapters=chapters,
            is_single_chapter=is_single,
            adapter_name=self.name,
            extra={"ao3_work_id": work_id},
        )

    def parse_probe_html(self, html: str, base_url: str, on_status=None) -> Dict:
        work_id = self.extract_work_id(base_url)
        soup = make_soup(html)
        if detect_auth_wall(html, base_url):
            return {
                "success": False,
                "error": "Üyelik/giriş gerektiren eser (AO3 kayıtlı kullanıcı kilidi).",
                "error_code": "auth_required",
            }
        meta = self.parse_work_metadata(soup, work_id)
        chapters = self.parse_navigate_chapters(html, work_id)
        is_single = False
        if not chapters:
            is_single = True
            chapters = [{
                "num": 1,
                "title": meta["title"],
                "url": self.with_ao3_params(base_url),
                "chapter_id": self.extract_chapter_id(base_url),
            }]
        return build_probe_payload(
            title=meta["title"],
            author=meta["author"],
            status=meta["status"],
            genres=meta["genres"],
            synopsis=meta["synopsis"],
            cover_url="",
            source_url=self.with_ao3_params(f"https://archiveofourown.org/works/{work_id}" if work_id else base_url),
            source_domain="archiveofourown.org",
            chapters=chapters,
            is_single_chapter=is_single,
            adapter_name=self.name,
            extra={"ao3_work_id": work_id},
        )

    @classmethod
    def _extract_ao3_chapter_block(cls, container: Tag, fallback_title: str, chapter_num: int, source_url: str, prev_url: str = "", next_url: str = "") -> Dict:
        # Extract chapter title cleanly
        title = ""
        h3 = container.select_one("h3.title")
        if h3:
            title = clean_text(h3.get_text(" ", strip=True))
        if not title:
            title = fallback_title or f"Chapter {chapter_num}"

        # Separate author notes cleanly without mixing them into story prose
        notes: List[str] = []
        for note_bq in container.select("div.notes blockquote.userstuff, div.end.notes blockquote.userstuff"):
            n_paras = extract_paragraphs_from_node(note_bq)
            if n_paras:
                notes.extend(n_paras)

        # Locate exact prose body (never notes/summary/preface)
        body_node = container.select_one('div.userstuff[role="article"]')
        if body_node is None:
            for cand in container.select("div.userstuff"):
                parent_classes = set()
                for anc in cand.parents:
                    if isinstance(anc, Tag) and anc.name != "[document]":
                        parent_classes.update(anc.get("class") or [])
                    if anc is container:
                        break
                if parent_classes & {"notes", "summary", "end"}:
                    continue
                body_node = cand
                break

        paragraphs = extract_paragraphs_from_node(
            body_node,
            strip_selectors=("h3.landmark", "h4.landmark", "div.notes", "div.summary", "div.preface"),
        )
        return build_chapter_payload(
            num=chapter_num,
            title=title,
            paragraphs=paragraphs,
            source_url=source_url,
            prev_url=prev_url,
            next_url=next_url,
            author_notes=notes or None,
        )

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        if detect_auth_wall(html, source_url):
            raise ScraperError("Üyelik/giriş gerektiren eser (AO3 kayıtlı kullanıcı kilidi).", code="auth_required")

        soup = make_soup(html)
        prev_url = ""
        next_url = ""
        p_el = soup.select_one("li.chapter.previous a")
        if p_el and p_el.get("href"):
            prev_url = self.with_ao3_params(urllib.parse.urljoin(source_url or "https://archiveofourown.org", p_el["href"]))
        n_el = soup.select_one("li.chapter.next a")
        if n_el and n_el.get("href"):
            next_url = self.with_ao3_params(urllib.parse.urljoin(source_url or "https://archiveofourown.org", n_el["href"]))

        container = soup.select_one("#chapters") or soup.select_one("#workskin") or soup
        title_fb = fallback_title
        if not title_fb:
            h2 = soup.select_one("h2.title.heading")
            if h2:
                title_fb = self._clean_site_meta_text(h2.get_text(" ", strip=True))
        return self._extract_ao3_chapter_block(container, title_fb, chapter_num, source_url, prev_url=prev_url, next_url=next_url)

    @classmethod
    def parse_full_work_html(cls, raw_html: str, work_id: str) -> Dict:
        """
        Parse ?view_adult=true&view_full_work=true HTML into cached chapter lookup maps.
        IMPORTANT: Select ONLY direct children `#chapters > div.chapter[id^="chapter-"]`
        because AO3 nests `<div class="chapter preface group">` inside each chapter div.
        """
        soup = make_soup(raw_html)
        by_chapter_id: Dict[str, Dict] = {}
        by_num: Dict[int, Dict] = {}

        ch_divs = soup.select('#chapters > div.chapter[id^="chapter-"]')
        if ch_divs:
            for idx, ch_div in enumerate(ch_divs, 1):
                h3_a = ch_div.select_one("h3.title a")
                href = h3_a.get("href", "") if h3_a else ""
                ch_id = cls.extract_chapter_id(href)
                src_u = cls.with_ao3_params(
                    urllib.parse.urljoin("https://archiveofourown.org", href) if href else f"https://archiveofourown.org/works/{work_id}"
                )
                ch_data = cls._extract_ao3_chapter_block(
                    ch_div,
                    fallback_title=f"Chapter {idx}",
                    chapter_num=idx,
                    source_url=src_u,
                )
                by_num[idx] = ch_data
                if ch_id:
                    by_chapter_id[ch_id] = ch_data
        else:
            # Single-chapter work
            container = soup.select_one("#chapters") or soup.select_one("#workskin") or soup
            h2 = soup.select_one("h2.title.heading")
            fb = cls._clean_site_meta_text(h2.get_text(" ", strip=True)) if h2 else "Chapter 1"
            ch_data = cls._extract_ao3_chapter_block(
                container,
                fallback_title=fb,
                chapter_num=1,
                source_url=cls.with_ao3_params(f"https://archiveofourown.org/works/{work_id}"),
            )
            by_num[1] = ch_data

        return {"ts": time.time(), "by_chapter_id": by_chapter_id, "by_num": by_num}

    def _get_cached_full_work(self, work_id: str) -> Optional[Dict]:
        with self._CACHE_LOCK:
            entry = self._FULL_WORK_CACHE.get(work_id)
            if entry and (time.time() - entry.get("ts", 0.0)) < self._CACHE_TTL_SEC:
                return entry
            if entry:
                self._FULL_WORK_CACHE.pop(work_id, None)
        return None

    def _store_cached_full_work(self, work_id: str, entry: Dict) -> None:
        with self._CACHE_LOCK:
            if len(self._FULL_WORK_CACHE) >= self._CACHE_MAX_WORKS:
                oldest_k = min(self._FULL_WORK_CACHE, key=lambda k: self._FULL_WORK_CACHE[k].get("ts", 0.0))
                self._FULL_WORK_CACHE.pop(oldest_k, None)
            self._FULL_WORK_CACHE[work_id] = entry

    def _ensure_full_work(self, work_id: str, on_status=None) -> Optional[Dict]:
        cached = self._get_cached_full_work(work_id)
        if cached:
            return cached
        full_url = self.with_ao3_params(f"https://archiveofourown.org/works/{work_id}", full_work=True)
        res = self._fetch(full_url, cookies={"view_adult": "true"}, timeout=35, on_status=on_status)
        if not res.ok or not res.html or detect_auth_wall(res.html, res.final_url):
            return None
        parsed = self.parse_full_work_html(res.html, work_id)
        if parsed.get("by_num"):
            self._store_cached_full_work(work_id, parsed)
            return parsed
        return None

    def fetch_chapter(self, url: str, fallback_title: str = "", chapter_num: int = 1, html: Optional[str] = None, on_status=None) -> Dict:
        if html is not None:
            return self.parse_chapter_html(html, source_url=url, fallback_title=fallback_title, chapter_num=chapter_num)

        work_id = self.extract_work_id(url)
        ch_id = self.extract_chapter_id(url)
        if work_id:
            cached = self._get_cached_full_work(work_id)
            if cached:
                hit = cached["by_chapter_id"].get(ch_id) if ch_id else None
                if hit is None:
                    try:
                        hit = cached["by_num"].get(int(float(chapter_num)))
                    except Exception:
                        hit = None
                if hit is not None:
                    out = dict(hit)
                    out["num"] = chapter_num
                    if fallback_title and (not out.get("title") or out["title"].startswith("Chapter ") and len(fallback_title) > len(out["title"])):
                        out["title"] = fallback_title
                    return out

        res = self._ao3_fetch(url, on_status=on_status)
        if not res.ok:
            raise ScraperError(
                res.error_message or f"AO3 bölüm indirilemedi: {url}",
                code=res.error_code or "network",
                status_code=res.status_code,
            )
        return self.parse_chapter_html(res.html, source_url=res.final_url or url, fallback_title=fallback_title, chapter_num=chapter_num)

    def fetch_chapters_batch(self, chapters: List[Dict], novel_meta: Optional[Dict] = None, on_status=None) -> Optional[Dict]:
        """Fetch all requested AO3 chapters in a single view_full_work=true request."""
        if not chapters:
            return None
        work_id = ""
        if novel_meta:
            work_id = str(novel_meta.get("ao3_work_id") or self.extract_work_id(novel_meta.get("source_url", "")))
        if not work_id:
            work_id = self.extract_work_id(chapters[0].get("url", ""))
        if not work_id:
            return None

        parsed = self._ensure_full_work(work_id, on_status=on_status)
        if not parsed:
            return None

        result_map: Dict[str, Dict] = {}
        for idx, ch in enumerate(chapters, 1):
            c_url = ch.get("url", "")
            c_num = ch.get("num", idx)
            c_id = ch.get("chapter_id") or self.extract_chapter_id(c_url)
            hit = parsed["by_chapter_id"].get(c_id) if c_id else None
            if hit is None:
                try:
                    hit = parsed["by_num"].get(int(float(c_num)))
                except Exception:
                    hit = None
            if hit is not None:
                out = dict(hit)
                out["num"] = c_num
                if ch.get("title"):
                    out["title"] = out.get("title") or ch["title"]
                result_map[str(c_num)] = out
                if c_url:
                    result_map[c_url] = out
        return result_map or None
