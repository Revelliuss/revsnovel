# -*- coding: utf-8 -*-
"""
XenForo Threadmarks Specialized Adapter
(forums.spacebattles.com, forums.sufficientvelocity.com, forum.questionablequesting.com).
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
    extract_paragraphs_from_node,
    make_soup,
    normalize_host,
)
from ..http_client import ScraperError


class XenForoAdapter(SiteAdapter):
    name = "xenforo"
    domains = (
        "forums.spacebattles.com",
        "forums.sufficientvelocity.com",
        "forum.questionablequesting.com",
    )

    @staticmethod
    def _extract_thread_base(url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        m = re.match(r"(/threads/[^/]+)", parsed.path or "")
        if not m:
            return ""
        base_path = m.group(1).rstrip("/") + "/"
        return urllib.parse.urlunparse((parsed.scheme or "https", parsed.netloc, base_path, "", "", ""))

    @staticmethod
    def _extract_post_id(url: str) -> str:
        for pat in (r"/posts/(\d+)", r"post-(\d+)"):
            m = re.search(pat, str(url or ""))
            if m:
                return m.group(1)
        return ""

    @staticmethod
    def _parse_threadmarks_page(html: str, base_url: str) -> List[Dict]:
        soup = make_soup(html)
        out: List[Dict] = []
        seen = set()
        for a_el in soup.select(".structItem--threadmark .structItem-title a[href], .threadmarkListItem a[href]"):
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
        thread_base = self._extract_thread_base(url)
        if not thread_base:
            return super().probe(url, html=html, final_url=final_url, on_status=on_status)

        tm_url = thread_base + "threadmarks"
        if html is None or "/threadmarks" not in (url or ""):
            res = self._fetch(tm_url, on_status=on_status)
            if not res.ok:
                return {
                    "success": False,
                    "error": res.error_message or "XenForo threadmarks sayfasına ulaşılamadı.",
                    "error_code": res.error_code or "network",
                }
            html = res.html
            final_url = res.final_url or tm_url

        return self.parse_probe_html(html, final_url or tm_url, on_status=on_status)

    def parse_probe_html(self, html: str, base_url: str, on_status=None) -> Dict:
        soup = make_soup(html)
        domain = normalize_host(urllib.parse.urlparse(base_url).netloc)

        title_el = soup.select_one("h1.p-title-value")
        title = clean_text(title_el.get_text(" ", strip=True)) if title_el else "XenForo Story"
        title = re.sub(r"(?i)\s*-\s*threadmarks\s*$", "", title).strip()

        auth_el = soup.select_one("a.username")
        author = clean_text(auth_el.get_text(" ", strip=True)) if auth_el else domain

        raw_chs = self._parse_threadmarks_page(html, base_url)
        seen_u = {c["url"] for c in raw_chs}

        # Follow up to 10 threadmarks pagination pages if present
        next_pages = []
        for a_pg in soup.select(".pageNav-main a[href]"):
            full_pg = urllib.parse.urljoin(base_url, a_pg["href"])
            if full_pg != base_url and full_pg not in next_pages:
                next_pages.append(full_pg)
        for pg_u in next_pages[:9]:
            r_pg = self._fetch(pg_u, allow_browser_fallback=False, max_retries=1)
            if not r_pg.ok or not r_pg.html:
                continue
            for item in self._parse_threadmarks_page(r_pg.html, base_url):
                if item["url"] not in seen_u:
                    seen_u.add(item["url"])
                    raw_chs.append(item)

        if not raw_chs:
            return {
                "success": False,
                "error": "Bu başlıkta threadmark bölümü bulunamadı.",
                "error_code": "not_found",
            }

        chapters = [
            {"num": idx, "title": c["title"], "url": c["url"]}
            for idx, c in enumerate(raw_chs, 1)
        ]

        return build_probe_payload(
            title=title,
            author=author,
            status="Devam Ediyor",
            genres=["Web Fiction", "Forum"],
            synopsis=f"{domain} üzerindeki threadmark bölümleri.",
            cover_url="",
            source_url=self._extract_thread_base(base_url) or base_url,
            source_domain=domain,
            chapters=chapters,
            is_single_chapter=False,
            adapter_name=self.name,
        )

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        soup = make_soup(html)
        post_id = self._extract_post_id(source_url)

        article = None
        if post_id:
            article = soup.select_one(f'article[data-content="post-{post_id}"], #js-post-{post_id}')
        if article is None:
            article = soup.select_one("article.message--post")

        body = None
        if article is not None:
            body = article.select_one("article.message-body .bbWrapper") or article.select_one("article.message-body")
        if body is None:
            body = soup.select_one("article.message-body .bbWrapper") or soup.select_one("article.message-body")
        if body is None:
            raise ScraperError("XenForo gönderi içeriği ayrıştırılamadı.", code="network")

        title = fallback_title
        if not title:
            tm_t = article.select_one(".threadmarkLabel") if article else None
            if tm_t:
                title = clean_text(tm_t.get_text(" ", strip=True))
            else:
                h1 = soup.select_one("h1.p-title-value")
                title = clean_text(h1.get_text(" ", strip=True)) if h1 else f"Chapter {chapter_num}"

        paragraphs = extract_paragraphs_from_node(
            body,
            strip_selectors=(".message-signature", ".bbCodeBlock-expandLink", ".reactionsBar", ".js-expandWatch"),
        )
        return build_chapter_payload(
            num=chapter_num,
            title=title,
            paragraphs=paragraphs,
            source_url=source_url,
        )
