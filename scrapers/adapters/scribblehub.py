# -*- coding: utf-8 -*-
"""
Scribble Hub Specialized Adapter (scribblehub.com).

- Supports series URLs (/series/<id>/<slug>/) and chapter URLs (/read/<id>-<slug>/chapter/<cid>/).
- Paginated ToC via wp-admin/admin-ajax.php (action=wi_getreleases_pagination, pagenum=-1)
  with fallback to ?toc=1..N HTML pagination.
- Clean chapter extraction from #chp_raw.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Dict, List, Optional

from ..base import (
    SiteAdapter,
    build_chapter_payload,
    build_probe_payload,
    clean_text,
    extract_chapter_number,
    extract_paragraphs_from_node,
    make_soup,
)
from ..http_client import ScraperError


class ScribbleHubAdapter(SiteAdapter):
    name = "scribblehub"
    domains = ("scribblehub.com",)

    @staticmethod
    def extract_series_id(url: str, html: str = "") -> str:
        m = re.search(r"/series/(\d+)", str(url or ""))
        if m:
            return m.group(1)
        m2 = re.search(r"/read/(\d+)-", str(url or ""))
        if m2:
            return m2.group(1)
        if html:
            m3 = re.search(r'id=["\']mypostid["\'][^>]*value=["\'](\d+)["\']', html, re.I)
            if m3:
                return m3.group(1)
        return ""

    @staticmethod
    def _parse_toc_links(html: str, base_url: str) -> List[Dict]:
        soup = make_soup(html)
        out: List[Dict] = []
        seen = set()
        for a_el in soup.select("ol.toc_ol li.toc_w a.toc_a, li.toc_w a.toc_a, a.toc_a"):
            href = (a_el.get("href") or "").strip()
            if not href:
                continue
            full_u = urllib.parse.urljoin(base_url, href)
            if full_u in seen:
                continue
            seen.add(full_u)
            t = clean_text(a_el.get_text(" ", strip=True))
            if t:
                out.append({"title": t, "url": full_u})
        return out

    def probe(self, url: str, html: Optional[str] = None, final_url: Optional[str] = None, on_status=None) -> Dict:
        series_id = self.extract_series_id(url, html or "")
        if html is None and "/read/" in (url or "").lower() and series_id:
            url = f"https://www.scribblehub.com/series/{series_id}/"
        return super().probe(url, html=html, final_url=final_url, on_status=on_status)

    def parse_probe_html(self, html: str, base_url: str, on_status=None) -> Dict:
        soup = make_soup(html)
        series_id = self.extract_series_id(base_url, html)

        title_el = soup.select_one(".fic_title")
        title = clean_text(title_el.get_text(" ", strip=True)) if title_el else ""
        if not title:
            og = soup.select_one('meta[property="og:title"]')
            title = clean_text(og["content"]) if og and og.get("content") else "İsimsiz Scribble Hub Eseri"

        auth_el = soup.select_one(".auth_name_fic")
        author = clean_text(auth_el.get_text(" ", strip=True)) if auth_el else "Scribble Hub"

        cover_url = ""
        cov_el = soup.select_one(".fic_image img")
        if cov_el and cov_el.get("src"):
            cover_url = urllib.parse.urljoin(base_url, cov_el["src"])

        syn_el = soup.select_one(".wi_fic_desc")
        synopsis = ""
        if syn_el:
            ps = [clean_text(p.get_text(" ", strip=True)) for p in syn_el.find_all("p")]
            synopsis = "\n\n".join([p for p in ps if p]) or clean_text(syn_el.get_text(" ", strip=True))

        genres = [clean_text(a.get_text(" ", strip=True)) for a in soup.select(".wi_fic_genre a")[:6]]
        genres = [g for g in genres if g] or ["Web Novel"]

        status = "Devam Ediyor"
        stats_txt = clean_text(" ".join(el.get_text(" ", strip=True) for el in soup.select(".widget_fic_similar, .rnd_stats, .fic_stats")))
        if "completed" in stats_txt.lower():
            status = "Tamamlandı"

        chapters_raw: List[Dict] = []

        # Primary: AJAX full ToC fetch
        if series_id:
            ajax_res = self.http.post(
                "https://www.scribblehub.com/wp-admin/admin-ajax.php",
                data={
                    "action": "wi_getreleases_pagination",
                    "pagenum": "-1",
                    "mypostid": series_id,
                },
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                allow_browser_fallback=False,
                max_retries=2,
            )
            if ajax_res.ok and ajax_res.html:
                chapters_raw = self._parse_toc_links(ajax_res.html, base_url)

        # Fallback: HTML page 1 + ?toc=2..N pagination
        if not chapters_raw:
            chapters_raw = self._parse_toc_links(html, base_url)
            seen_u = {c["url"] for c in chapters_raw}
            max_page = 1
            for a_pg in soup.select("ul#pagination-mesh-toc a, .pagination a, a[href*='?toc=']"):
                href = a_pg.get("href") or ""
                m_pg = re.search(r"[?&]toc=(\d+)", href)
                if m_pg:
                    max_page = max(max_page, int(m_pg.group(1)))
            base_clean = base_url.split("?")[0].rstrip("/") + "/"
            for pg in range(2, min(max_page, 25) + 1):
                pg_res = self._fetch(f"{base_clean}?toc={pg}", allow_browser_fallback=False, max_retries=2)
                if not pg_res.ok or not pg_res.html:
                    break
                more = self._parse_toc_links(pg_res.html, base_url)
                if not more:
                    break
                for item in more:
                    if item["url"] not in seen_u:
                        seen_u.add(item["url"])
                        chapters_raw.append(item)

        if not chapters_raw:
            return {
                "success": False,
                "error": "Scribble Hub bölüm listesi bulunamadı.",
                "error_code": "not_found",
            }

        # Reverse if descending (newest chapter first)
        if len(chapters_raw) >= 2:
            n0 = extract_chapter_number(chapters_raw[0]["title"], chapters_raw[0]["url"], -1)
            n1 = extract_chapter_number(chapters_raw[-1]["title"], chapters_raw[-1]["url"], -1)
            if n0 > 0 and n1 > 0 and n0 > n1:
                chapters_raw.reverse()
            elif n0 == -1 and n1 == -1:
                chapters_raw.reverse()

        chapters = [
            {"num": idx, "title": item["title"], "url": item["url"]}
            for idx, item in enumerate(chapters_raw, 1)
        ]

        return build_probe_payload(
            title=title,
            author=author,
            status=status,
            genres=genres,
            synopsis=synopsis,
            cover_url=cover_url,
            source_url=f"https://www.scribblehub.com/series/{series_id}/" if series_id else base_url,
            source_domain="scribblehub.com",
            chapters=chapters,
            is_single_chapter=False,
            adapter_name=self.name,
        )

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        soup = make_soup(html)
        title_el = soup.select_one(".chapter-title")
        title = clean_text(title_el.get_text(" ", strip=True)) if title_el else (fallback_title or f"Chapter {chapter_num}")

        prev_url = ""
        next_url = ""
        p_el = soup.select_one("a.btn-prev[href]")
        if p_el:
            prev_url = urllib.parse.urljoin(source_url, p_el["href"])
        n_el = soup.select_one("a.btn-next[href]")
        if n_el:
            next_url = urllib.parse.urljoin(source_url, n_el["href"])

        body = soup.select_one("#chp_raw")
        if body is None:
            raise ScraperError("Scribble Hub bölüm metni (#chp_raw) bulunamadı.", code="network")

        notes: List[str] = []
        for n_el in body.select(".wi_authornotes .wi_news_content, .wi_authornotes"):
            np = extract_paragraphs_from_node(n_el)
            if np:
                notes.extend(np)

        paragraphs = extract_paragraphs_from_node(
            body,
            strip_selectors=(".wi_authornotes", ".chp_stats_feature", ".nav_chp_fi", ".p-avatar", ".sp_ad"),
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
