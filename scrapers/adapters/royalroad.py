# -*- coding: utf-8 -*-
"""
Royal Road Specialized Adapter (royalroad.com).

- Parses fiction metadata (.fic-title h1, .fic-title h4 a, .description .hidden-content,
  .fiction-info .label, .tags a.fiction-tag, .cover-art-container img).
- Extracts chapter list from table#chapters tbody tr AND window.chapters JS array when richer.
- Strips anti-scraper hidden trap elements declared in <style> blocks
  (display: none, visibility: hidden, font-size: 0, opacity: 0) and inline style traps.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Dict, List, Optional, Set

from bs4 import Tag

from ..base import (
    SiteAdapter,
    build_chapter_payload,
    build_probe_payload,
    clean_text,
    extract_paragraphs_from_node,
    make_soup,
)
from ..http_client import ScraperError

_HIDDEN_CSS_PROP_RE = re.compile(
    r"(?i)(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|em|rem|%)?(?:\s|;|!|$)|opacity\s*:\s*0(?:\.0+)?(?:\s|;|!|$)|height\s*:\s*0(?:px)?\s*;[^}]*overflow\s*:\s*hidden)"
)
_INLINE_HIDDEN_RE = re.compile(
    r"(?i)(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|em|rem|%)?(?:\s|;|!|$)|opacity\s*:\s*0(?:\.0+)?(?:\s|;|!|$))"
)


class RoyalRoadAdapter(SiteAdapter):
    name = "royalroad"
    domains = ("royalroad.com",)

    @staticmethod
    def _extract_fiction_base_url(url: str) -> str:
        m = re.search(r"(https?://(?:www\.)?royalroad\.com/fiction/\d+)", str(url or ""), re.I)
        if m:
            return m.group(1)
        m2 = re.search(r"/fiction/(\d+)", str(url or ""))
        if m2:
            return f"https://www.royalroad.com/fiction/{m2.group(1)}"
        return ""

    @staticmethod
    def _find_hidden_selectors(soup) -> Set[str]:
        hidden_selectors: Set[str] = set()
        for style_tag in soup.find_all("style"):
            css_text = style_tag.string or style_tag.get_text() or ""
            for m in re.finditer(r"([^{}]+)\{([^{}]+)\}", css_text):
                sel_group = m.group(1).strip()
                body = m.group(2)
                if not _HIDDEN_CSS_PROP_RE.search(body):
                    continue
                for sel in sel_group.split(","):
                    s = sel.strip()
                    if not s or "@" in s or "html" in s.lower() or "body" in s.lower():
                        continue
                    # Extract safe class/id selectors (avoid overly broad tags like 'p' or 'div')
                    for tok in re.findall(r"(?:\.[A-Za-z0-9_\-]+|#[A-Za-z0-9_\-]+)", s):
                        hidden_selectors.add(tok)
        return hidden_selectors

    def probe(self, url: str, html: Optional[str] = None, final_url: Optional[str] = None, on_status=None) -> Dict:
        if html is None and "/chapter/" in (url or "").lower():
            fic_base = self._extract_fiction_base_url(url)
            if fic_base:
                url = fic_base
        return super().probe(url, html=html, final_url=final_url, on_status=on_status)

    def parse_probe_html(self, html: str, base_url: str, on_status=None) -> Dict:
        soup = make_soup(html)
        title_el = soup.select_one(".fic-title h1, h1.font-white")
        title = clean_text(title_el.get_text(" ", strip=True)) if title_el else ""
        if not title:
            og_t = soup.select_one('meta[property="og:title"]')
            title = clean_text(og_t["content"]) if og_t and og_t.get("content") else "İsimsiz Royal Road Eseri"
            title = re.sub(r"\s*\|\s*Royal Road\s*$", "", title, flags=re.I).strip()

        auth_el = soup.select_one(".fic-title h4 a")
        author = clean_text(auth_el.get_text(" ", strip=True)) if auth_el else "Royal Road"

        cover_url = ""
        cov_img = soup.select_one(".cover-art-container img")
        if cov_img and cov_img.get("src"):
            cover_url = urllib.parse.urljoin(base_url, cov_img["src"])
        else:
            og_i = soup.select_one('meta[property="og:image"]')
            if og_i and og_i.get("content"):
                cover_url = urllib.parse.urljoin(base_url, og_i["content"])

        syn_el = soup.select_one(".description .hidden-content, .description")
        synopsis = ""
        if syn_el:
            ps = [clean_text(p.get_text(" ", strip=True)) for p in syn_el.find_all("p")]
            ps = [p for p in ps if p]
            synopsis = "\n\n".join(ps) if ps else clean_text(syn_el.get_text(" ", strip=True))
        if not synopsis:
            m_desc = soup.select_one('meta[name="description"]')
            synopsis = clean_text(m_desc["content"]) if m_desc and m_desc.get("content") else ""

        status = "Devam Ediyor"
        for lbl in soup.select(".fiction-info .label, span.label"):
            lt = clean_text(lbl.get_text(" ", strip=True)).upper()
            if lt == "COMPLETED":
                status = "Tamamlandı"
                break
            if lt == "HIATUS":
                status = "Ara Verildi"

        genres: List[str] = []
        for tag_el in soup.select(".tags a.fiction-tag")[:6]:
            gt = clean_text(tag_el.get_text(" ", strip=True))
            if gt and gt not in genres:
                genres.append(gt)

        # Chapter list from HTML table#chapters tbody tr
        table_chapters: List[Dict] = []
        seen_urls = set()
        for tr in soup.select("table#chapters tbody tr"):
            a_el = tr.select_one('td a[href*="/chapter/"]') or tr.select_one("td a[href]")
            if not a_el:
                continue
            full_u = urllib.parse.urljoin(base_url, a_el["href"].strip())
            if full_u in seen_urls:
                continue
            seen_urls.add(full_u)
            t = clean_text(a_el.get_text(" ", strip=True))
            if not t:
                continue
            table_chapters.append({"num": len(table_chapters) + 1, "title": t, "url": full_u})

        # Also check window.chapters JSON (Royal Road paginates large ToCs client-side)
        js_chapters: List[Dict] = []
        m_js = re.search(r"window\.chapters\s*=\s*(\[[\s\S]*?\]);", html)
        if m_js:
            try:
                raw_list = json.loads(m_js.group(1))
                seen_js = set()
                for item in raw_list:
                    if not isinstance(item, dict):
                        continue
                    rel_u = (item.get("url") or "").strip()
                    if not rel_u:
                        continue
                    full_u = urllib.parse.urljoin(base_url, rel_u)
                    if full_u in seen_js:
                        continue
                    seen_js.add(full_u)
                    t = clean_text(item.get("title") or f"Chapter {len(js_chapters) + 1}")
                    js_chapters.append({"num": len(js_chapters) + 1, "title": t, "url": full_u})
            except Exception:
                js_chapters = []

        chapters = js_chapters if len(js_chapters) > len(table_chapters) else table_chapters
        if not chapters:
            return {
                "success": False,
                "error": "Royal Road bölüm listesi bulunamadı.",
                "error_code": "not_found",
            }

        return build_probe_payload(
            title=title,
            author=author,
            status=status,
            genres=genres or ["Web Novel"],
            synopsis=synopsis,
            cover_url=cover_url,
            source_url=self._extract_fiction_base_url(base_url) or base_url,
            source_domain="royalroad.com",
            chapters=chapters,
            is_single_chapter=False,
            adapter_name=self.name,
        )

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        soup = make_soup(html)
        hidden_selectors = self._find_hidden_selectors(soup)

        title = ""
        for sel in (".fic-header h1", "h1.font-white", "h2.font-white"):
            t_el = soup.select_one(sel)
            if t_el:
                cand = clean_text(t_el.get_text(" ", strip=True))
                if cand:
                    title = cand
                    break
        if not title:
            title = fallback_title or f"Chapter {chapter_num}"

        prev_url = ""
        next_url = ""
        for a_el in soup.select(".nav-buttons a[href]"):
            lt = clean_text(a_el.get_text(" ", strip=True)).lower()
            href = a_el.get("href", "").strip()
            if not href:
                continue
            if "previous" in lt and not prev_url:
                prev_url = urllib.parse.urljoin(source_url, href)
            elif "next" in lt and not next_url:
                next_url = urllib.parse.urljoin(source_url, href)

        body = soup.select_one(".chapter-inner.chapter-content") or soup.select_one(".chapter-content")
        if body is None:
            raise ScraperError("Royal Road bölüm içeriği ayrıştırılamadı.", code="network")

        # Strip inline style hidden traps inside body
        for el in list(body.find_all(style=True)):
            if isinstance(el, Tag) and _INLINE_HIDDEN_RE.search(el.get("style") or ""):
                el.decompose()

        # Strip <style>-declared hidden anti-scraper classes/IDs inside body
        for sel in hidden_selectors:
            try:
                for bad in body.select(sel):
                    bad.decompose()
            except Exception:
                pass

        # Separate author notes cleanly if present outside/inside
        notes: List[str] = []
        for note_el in soup.select(".author-note-portlet .author-note"):
            n_ps = extract_paragraphs_from_node(note_el)
            if n_ps:
                notes.extend(n_ps)

        paragraphs = extract_paragraphs_from_node(body)
        return build_chapter_payload(
            num=chapter_num,
            title=title,
            paragraphs=paragraphs,
            source_url=source_url,
            prev_url=prev_url,
            next_url=next_url,
            author_notes=notes or None,
        )
