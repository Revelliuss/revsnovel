# -*- coding: utf-8 -*-
"""
WordPress / Madara / NovelBin / NovelFull / FreeWebNovel / LightNovel Template Adapter.

Covers:
- Madara WP (ul.main.version-chap, .wp-manga-chapter a, /ajax/chapters/, admin-ajax.php)
- NovelFull / NovelBin / ReadNovelFull (#list-chapter, ul.list-chapter, /ajax/chapter-archive)
- FreeWebNovel (ul#idData li a, .m-newest2 ul.ul-list5 li a, div.txt)
- MangaStream / LightNovel WP & Turkish novel sites (#chapterlist, .eplister, .epcontent)
- Paginated ToC (?page=2, /page/2/) with safe page cap
"""
from __future__ import annotations

import json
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
    is_junk_link,
    make_soup,
    normalize_host,
)
from ..http_client import ScraperError

_KNOWN_DOMAINS = (
    "novelbin.com",
    "novelbin.me",
    "novelfull.net",
    "novelfull.com",
    "freewebnovel.com",
    "readnovelfull.com",
    "boxnovel.com",
    "lightnovelpub.com",
    "lightnovelworld.com",
    "novelfire.net",
    "epiknovel.com",
    "noveloku.com",
    "trnovel.com",
    "turkcelightnovels.com",
)

_TOC_SELECTORS = (
    "ul.main.version-chap li a",
    ".wp-manga-chapter a",
    "#list-chapter ul.list-chapter li a",
    "ul.list-chapter li a",
    "ul#idData li a",
    ".m-newest2 ul.ul-list5 li a",
    "#chapterlist li a",
    ".eplister li a",
    ".chapter-list a",
    "ul.chapter-list li a",
)

_CONTENT_SELECTORS = (
    ".reading-content .text-left",
    ".reading-content",
    "#chr-content",
    "#chapter-content",
    "#chapter-c",
    ".chapter-c",
    "div.txt",
    ".epcontent",
    ".entry-content",
)

_CONTENT_STRIP_SELECTORS = (
    ".code-block",
    ".unlock-buttons",
    ".chapter-nav",
    ".ads-holder",
    ".ads",
    ".ad-container",
    ".google-auto-placed",
    ".notice-box",
    ".novel-alert",
    ".c-ads",
    ".cha-words",
    ".social-share",
    ".sharedaddy",
    ".comments-area",
    "#comments",
)

_HTML_FINGERPRINTS = (
    "wp-manga",
    "manga-chapters-holder",
    "version-chap",
    "wp-manga-chapter",
    'id="list-chapter"',
    "id='list-chapter'",
    'class="list-chapter"',
    'id="iddata"',
    "ul-list5",
    'class="reading-content"',
    'id="chr-content"',
    'id="chapter-content"',
    "eplister",
    'id="chapterlist"',
    "single-chapter-select",
    "data-novel-id",
)


class WordPressTemplateAdapter(SiteAdapter):
    name = "wordpress_template"
    domains = _KNOWN_DOMAINS

    @classmethod
    def matches_html(cls, url: str, html: str) -> bool:
        if not html:
            return False
        low = html[:120000].lower()
        hits = sum(1 for fp in _HTML_FINGERPRINTS if fp in low)
        return hits >= 1

    @staticmethod
    def _extract_post_ids(html: str, soup) -> Dict[str, str]:
        post_id = ""
        novel_id = ""
        for attr in ("data-id", "data-post-id", "data-manga-id", "data-novel-id"):
            el = soup.select_one(f"[{attr}]")
            if el and str(el.get(attr, "")).isdigit():
                val = str(el.get(attr))
                if not post_id:
                    post_id = val
                if attr == "data-novel-id":
                    novel_id = val
        r_inp = soup.select_one("input.rating-post-id, input#rating-post-id")
        if r_inp and str(r_inp.get("value", "")).isdigit():
            val = str(r_inp.get("value"))
            novel_id = novel_id or val
            post_id = post_id or val
        if not post_id:
            m_p = re.search(r'<link[^>]+rel=["\']shortlink["\'][^>]+href=["\'][^"\']*\?p=(\d+)', html, re.I)
            if m_p:
                post_id = m_p.group(1)
        if not novel_id:
            m_n = re.search(r'(?:novelId|data-novel-id)\s*[:=]\s*["\']?(\d+)', html, re.I)
            if m_n:
                novel_id = m_n.group(1)
        return {"post_id": post_id, "novel_id": novel_id}

    @staticmethod
    def _extract_chapters_from_soup(soup, base_url: str) -> List[Dict]:
        found: List[Dict] = []
        seen = set()

        def _push(href: str, text: str):
            if not href or is_junk_link(href, text, base_url):
                return
            full_u = urllib.parse.urljoin(base_url, href.strip())
            norm_u = full_u.split("#")[0].rstrip("/")
            if norm_u == base_url.split("#")[0].rstrip("/") or norm_u in seen:
                return
            seen.add(norm_u)
            t = clean_text(text) or norm_u.split("/")[-1].replace("-", " ").title()
            found.append({"title": t, "url": full_u})

        # Try known template selectors in priority order
        for sel in _TOC_SELECTORS:
            els = soup.select(sel)
            if els:
                for a_el in els:
                    _push(a_el.get("href", ""), a_el.get_text(" ", strip=True) or a_el.get("title", ""))
                if found:
                    break

        # Fallback: select.single-chapter-select
        if not found:
            for opt in soup.select("select.single-chapter-select option, select#chapter option"):
                val = (opt.get("value") or opt.get("data-redirect") or "").strip()
                if val:
                    _push(val, opt.get_text(" ", strip=True))

        return found

    @staticmethod
    def _find_pagination_urls(soup, base_url: str, max_pages: int = 12) -> List[str]:
        base_norm = base_url.split("#")[0].rstrip("/")
        candidates: List[str] = []
        seen = {base_norm}
        for a_el in soup.select("ul.pagination a[href], .pagination a[href], .page-nav a[href], #list-chapter a[href*='page='], a[href*='/page/']"):
            href = (a_el.get("href") or "").strip()
            if not href or href.startswith("#") or "javascript:" in href.lower():
                continue
            full_u = urllib.parse.urljoin(base_url, href)
            if not re.search(r"(?:[?&]page=\d+|/page/\d+/?)", full_u, re.I):
                continue
            norm_u = full_u.split("#")[0].rstrip("/")
            if norm_u in seen:
                continue
            seen.add(norm_u)
            candidates.append(full_u)
            if len(candidates) >= max_pages:
                break
        return candidates

    @staticmethod
    def _extract_links_from_fragment(frag_html: str, base_url: str) -> List[Dict]:
        """Parse raw <li><a href="...">...</a></li> fragments returned by FreeWebNovel ?ajax=chapters."""
        frag_soup = make_soup(frag_html or "")
        out: List[Dict] = []
        seen = set()
        for a_el in frag_soup.select("li a[href], a[href]"):
            href = (a_el.get("href") or "").strip()
            txt = clean_text(a_el.get_text(" ", strip=True) or a_el.get("title", ""))
            if not href or is_junk_link(href, txt, base_url):
                continue
            full_u = urllib.parse.urljoin(base_url, href)
            norm_u = full_u.split("#")[0].rstrip("/")
            if norm_u == base_url.split("#")[0].rstrip("/") or norm_u in seen:
                continue
            seen.add(norm_u)
            t = txt or norm_u.split("/")[-1].replace("-", " ").title()
            out.append({"title": t, "url": full_u})
        return out

    def _fetch_freewebnovel_all_chapters(
        self,
        soup,
        base_url: str,
        existing_chapters: List[Dict],
        on_status=None,
        max_pages: int = 50,
    ) -> List[Dict]:
        """
        FreeWebNovel full ToC fetcher:
        - Detects #indexListPage or (ul#idData + #barcon / select#indexselect).
        - Fast primary path: GET ?ajax=chapters&page=1..N&pageSize=200 (JSON; 8 requests for 1432 chapters!).
        - Fallback path: GET ?page=2..N HTML pagination (ul#idData li a).
        """
        idx_root = soup.select_one("#indexListPage")
        has_fwn_pager = idx_root is not None or (
            soup.select_one("ul#idData") is not None
            and soup.select_one("#barcon, select#indexselect") is not None
        )
        if not has_fwn_pager:
            return existing_chapters

        declared_pages = 1
        if idx_root is not None:
            raw_tp = str(idx_root.get("data-total-page") or "").strip()
            if raw_tp.isdigit():
                declared_pages = int(raw_tp)
        if declared_pages <= 1:
            opts = soup.select("select#indexselect option")
            if len(opts) > 1:
                declared_pages = len(opts)
        if declared_pages <= 1:
            return existing_chapters

        clean_base = base_url.split("?")[0].split("#")[0]

        # 1) Fast JSON AJAX endpoint (?ajax=chapters&page=1..totalPage&pageSize=200)
        ajax_headers = {"X-Requested-With": "XMLHttpRequest", "Referer": base_url}
        r1 = self.http.get(
            f"{clean_base}?ajax=chapters&page=1&pageSize=200",
            headers=ajax_headers,
            allow_browser_fallback=False,
            max_retries=2,
            on_status=on_status,
        )
        if r1.ok and r1.html:
            try:
                data1 = json.loads(r1.html)
            except Exception:
                data1 = None
            if isinstance(data1, dict) and data1.get("code") == 200 and data1.get("html"):
                collected: List[Dict] = []
                seen_u = set()
                for item in self._extract_links_from_fragment(data1["html"], base_url):
                    norm_u = item["url"].split("#")[0].rstrip("/")
                    if norm_u not in seen_u:
                        seen_u.add(norm_u)
                        collected.append(item)

                try:
                    ajax_total = min(int(data1.get("totalPage") or 1), max_pages)
                except Exception:
                    ajax_total = 1

                consecutive_err = 0
                for pg in range(2, ajax_total + 1):
                    r_pg = self.http.get(
                        f"{clean_base}?ajax=chapters&page={pg}&pageSize=200",
                        headers=ajax_headers,
                        allow_browser_fallback=False,
                        max_retries=2,
                        on_status=on_status,
                    )
                    if not r_pg.ok or not r_pg.html:
                        consecutive_err += 1
                        if consecutive_err >= 2:
                            break
                        continue
                    try:
                        data_pg = json.loads(r_pg.html)
                    except Exception:
                        consecutive_err += 1
                        if consecutive_err >= 2:
                            break
                        continue
                    if not isinstance(data_pg, dict) or data_pg.get("code") != 200 or not data_pg.get("html"):
                        consecutive_err += 1
                        if consecutive_err >= 2:
                            break
                        continue
                    consecutive_err = 0
                    for item in self._extract_links_from_fragment(data_pg["html"], base_url):
                        norm_u = item["url"].split("#")[0].rstrip("/")
                        if norm_u not in seen_u:
                            seen_u.add(norm_u)
                            collected.append(item)

                if len(collected) > len(existing_chapters):
                    return collected

        # 2) Fallback: full HTML pagination (?page=2..N)
        fallback_list = list(existing_chapters)
        seen_fb = {c["url"].split("#")[0].rstrip("/") for c in fallback_list}
        for pg in range(2, min(declared_pages, max_pages) + 1):
            r_pg = self._fetch(
                f"{clean_base}?page={pg}",
                allow_browser_fallback=False,
                max_retries=2,
                on_status=on_status,
            )
            if not r_pg.ok or not r_pg.html:
                break
            more = self._extract_chapters_from_soup(make_soup(r_pg.html), base_url)
            added = 0
            for item in more:
                norm_u = item["url"].split("#")[0].rstrip("/")
                if norm_u not in seen_fb:
                    seen_fb.add(norm_u)
                    fallback_list.append(item)
                    added += 1
            if added == 0:
                break

        return fallback_list

    def parse_probe_html(self, html: str, base_url: str, on_status=None, max_toc_pages: int = 12) -> Dict:
        soup = make_soup(html)
        parsed_u = urllib.parse.urlparse(base_url)
        domain = normalize_host(parsed_u.netloc)
        origin = f"{parsed_u.scheme}://{parsed_u.netloc}" if parsed_u.scheme and parsed_u.netloc else ""

        # Metadata
        title = ""
        for sel in (".post-title h1", "h3.title", "h1.tit", "h1.entry-title", ".info-desc h3.title", "h1"):
            el = soup.select_one(sel)
            if el:
                cand = clean_text(el.get_text(" ", strip=True))
                if cand and len(cand) < 150:
                    title = cand
                    break
        if not title:
            og_t = soup.select_one('meta[property="og:title"]')
            title = clean_text(og_t["content"]) if og_t and og_t.get("content") else "İsimsiz Novel"
            title = re.sub(r"\s*[\|\-–—]\s*(?:NovelFull|NovelBin|Free\s*Web\s*Novel|Read\s*Novel|BoxNovel|EpikNovel).*$", "", title, flags=re.I).strip()

        author = ""
        for sel in (".author-content a", '.info a[href*="/author"]', '.txt a[href*="/author"]', 'meta[name="author"]'):
            el = soup.select_one(sel)
            if el:
                val = el.get("content") if el.name == "meta" else el.get_text(" ", strip=True)
                val = clean_text(val or "")
                if val:
                    author = val
                    break
        if not author:
            author = domain

        cover_url = ""
        for sel in (".summary_image img", ".book img", ".m-imgtxt img", ".thumb img", 'meta[property="og:image"]'):
            el = soup.select_one(sel)
            if not el:
                continue
            src = (
                el.get("content") if el.name == "meta"
                else (el.get("data-src") or el.get("data-lazy-src") or el.get("src"))
            )
            if src:
                cover_url = urllib.parse.urljoin(base_url, src.strip())
                break

        synopsis = ""
        for sel in (".summary__content", ".description-summary", ".desc-text", ".m-desc .txt .inner", ".entry-content_wrap", 'meta[property="og:description"]', 'meta[name="description"]'):
            el = soup.select_one(sel)
            if not el:
                continue
            if el.name == "meta":
                cand = clean_text(el.get("content") or "")
            else:
                ps = [clean_text(p.get_text(" ", strip=True)) for p in el.find_all("p")]
                cand = "\n\n".join([p for p in ps if p]) or clean_text(el.get_text(" ", strip=True))
            if len(cand) > len(synopsis):
                synopsis = cand

        genres: List[str] = []
        for a_el in soup.select(".genres-content a, .info a[href*='/genre'], .txt a[href*='/genre'], .mgen a")[:6]:
            gt = clean_text(a_el.get_text(" ", strip=True))
            if gt and gt not in genres:
                genres.append(gt)

        status = "Devam Ediyor"
        status_blob = clean_text(" ".join(el.get_text(" ", strip=True) for el in soup.select(".post-status, .info, .m-imgtxt, .txt")))
        if re.search(r"(?i)\b(completed|tamamlandı|bitti|finished)\b", status_blob):
            status = "Tamamlandı"

        chapters = self._extract_chapters_from_soup(soup, base_url)
        used_fwn_pagination = False
        fwn_chapters = self._fetch_freewebnovel_all_chapters(soup, base_url, chapters, on_status=on_status)
        if len(fwn_chapters) > len(chapters):
            chapters = fwn_chapters
            used_fwn_pagination = True

        ids = self._extract_post_ids(html, soup)
        low_html = html.lower()

        # 1) Madara AJAX endpoint (/ajax/chapters/ then wp-admin/admin-ajax.php)
        if origin and any(k in low_html for k in ("wp-manga", "manga-chapters-holder", "madara")):
            ajax_url_1 = base_url.split("?")[0].rstrip("/") + "/ajax/chapters/"
            r1 = self.http.post(
                ajax_url_1,
                data={},
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                allow_browser_fallback=False,
                max_retries=1,
            )
            ajax_html = r1.html if r1.ok else ""
            if (not ajax_html or "<a" not in ajax_html) and ids.get("post_id"):
                r2 = self.http.post(
                    f"{origin}/wp-admin/admin-ajax.php",
                    data={"action": "manga_get_chapters", "manga": ids["post_id"]},
                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                    allow_browser_fallback=False,
                    max_retries=1,
                )
                if r2.ok and r2.html:
                    ajax_html = r2.html
            if ajax_html and "<a" in ajax_html:
                ajax_chs = self._extract_chapters_from_soup(make_soup(ajax_html), base_url)
                if len(ajax_chs) >= len(chapters):
                    chapters = ajax_chs

        # 2) NovelFull / NovelBin AJAX full chapter list
        if origin and ids.get("novel_id"):
            for ajax_path in (
                f"/ajax/chapter-archive?novelId={ids['novel_id']}",
                f"/ajax-chapter-option?novelId={ids['novel_id']}",
                f"/ajax/chapter-option?novelId={ids['novel_id']}",
            ):
                r_nf = self.http.get(
                    origin + ajax_path,
                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                    allow_browser_fallback=False,
                    max_retries=1,
                )
                if r_nf.ok and r_nf.html and ("<a" in r_nf.html or "<option" in r_nf.html):
                    nf_chs = self._extract_chapters_from_soup(make_soup(r_nf.html), base_url)
                    if len(nf_chs) > len(chapters):
                        chapters = nf_chs
                        break

        # 3) Paginated ToC (?page=2, /page/2/) when AJAX did not already provide a big list
        if not used_fwn_pagination and max_toc_pages > 0 and origin and 0 < len(chapters) < 300:
            page_urls = self._find_pagination_urls(soup, base_url, max_pages=max_toc_pages)
            seen_u = {c["url"].split("#")[0].rstrip("/") for c in chapters}
            for pg_u in page_urls:
                r_pg = self._fetch(pg_u, allow_browser_fallback=False, max_retries=1)
                if not r_pg.ok or not r_pg.html:
                    continue
                more = self._extract_chapters_from_soup(make_soup(r_pg.html), base_url)
                for item in more:
                    norm_u = item["url"].split("#")[0].rstrip("/")
                    if norm_u not in seen_u:
                        seen_u.add(norm_u)
                        chapters.append(item)

        if not chapters:
            return {
                "success": False,
                "error": "Bölüm listesi bulunamadı. Sayfa yapısını kontrol edin veya doğrudan bir bölüm linki deneyin.",
                "error_code": "not_found",
            }

        # Reverse if descending (Madara lists newest chapter first)
        if len(chapters) >= 2:
            n0 = extract_chapter_number(chapters[0]["title"], chapters[0]["url"], -1)
            n1 = extract_chapter_number(chapters[-1]["title"], chapters[-1]["url"], -1)
            if n0 > 0 and n1 > 0 and n0 > n1:
                chapters.reverse()

        final_chapters = []
        used_nums = set()
        next_free = 1
        for idx, ch in enumerate(chapters, 1):
            num = extract_chapter_number(ch["title"], ch["url"], idx)
            if num in used_nums:
                while next_free in used_nums:
                    next_free += 1
                num = next_free
            used_nums.add(num)
            final_chapters.append({"num": num, "title": ch["title"], "url": ch["url"]})
        final_chapters.sort(key=lambda x: float(x["num"]))

        return build_probe_payload(
            title=title,
            author=author,
            status=status,
            genres=genres or ["Web Novel"],
            synopsis=synopsis,
            cover_url=cover_url,
            source_url=base_url,
            source_domain=domain,
            chapters=final_chapters,
            is_single_chapter=False,
            adapter_name=self.name,
        )

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        soup = make_soup(html)
        title = ""
        for sel in (".chr-title", ".chapter-title", ".m-read h4", "span.chapter", ".entry-title", "h1.tit", "h1", "h2"):
            el = soup.select_one(sel)
            if el:
                cand = clean_text(el.get_text(" ", strip=True))
                if cand and len(cand) < 160:
                    title = cand
                    break
        if not title:
            title = fallback_title or f"Bölüm {chapter_num}"

        prev_url = ""
        next_url = ""
        for a_el in soup.select("a#prev_chap[href], a.prev_page[href], a.btn-prev[href], a.prev[href]"):
            prev_url = urllib.parse.urljoin(source_url, a_el["href"])
            break
        for a_el in soup.select("a#next_chap[href], a.next_page[href], a.btn-next[href], a.next[href]"):
            next_url = urllib.parse.urljoin(source_url, a_el["href"])
            break
        if not prev_url or not next_url:
            for a_el in soup.select("a[href]"):
                lt = clean_text(a_el.get_text(" ", strip=True)).lower()
                if not prev_url and lt in ("prev", "previous", "prev chapter", "previous chapter", "önceki", "önceki bölüm"):
                    prev_url = urllib.parse.urljoin(source_url, a_el["href"])
                elif not next_url and lt in ("next", "next chapter", "sonraki", "sonraki bölüm"):
                    next_url = urllib.parse.urljoin(source_url, a_el["href"])

        body = None
        for sel in _CONTENT_SELECTORS:
            cand = soup.select_one(sel)
            if cand and len(clean_text(cand.get_text(" ", strip=True))) >= 100:
                body = cand
                break
        if body is None:
            raise ScraperError("Bölüm içeriği ayrıştırılamadı.", code="network")

        paragraphs = extract_paragraphs_from_node(body, strip_selectors=_CONTENT_STRIP_SELECTORS)
        return build_chapter_payload(
            num=chapter_num,
            title=title,
            paragraphs=paragraphs,
            source_url=source_url,
            prev_url=prev_url,
            next_url=next_url,
        )
