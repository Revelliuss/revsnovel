# -*- coding: utf-8 -*-
"""
Revs Novel Studio — Base SiteAdapter & Shared HTML/Link Utilities.

Note: lxml is not bundled in this runtime; BeautifulSoup always uses "html.parser".
"""
from __future__ import annotations

import copy
import html as html_lib
import re
import unicodedata
import urllib.parse
from typing import Dict, Iterable, List, Optional

from bs4 import BeautifulSoup, NavigableString, Tag

from .http_client import FetchResult, ResilientHttpClient, ScraperError, default_http_client

# Negative URL path substrings that indicate navigation, social, user, or export junk.
JUNK_URL_SUBSTRINGS = (
    "/users/",
    "/user/",
    "/profile",
    "/tags/",
    "/tag/",
    "/kudos",
    "/comments",
    "/comment",
    "/share",
    "/login",
    "/signin",
    "/register",
    "/signup",
    "/bookmarks",
    "/bookmark",
    "/collections",
    "/subscriptions",
    "/downloads/",
    "/download",
    "/search",
    "/arama",
    "/genre/",
    "/category/",
    "/kategori/",
    "/author/",
    "/wp-admin",
    "/wp-login",
    "/privacy",
    "/dmca",
    "/contact",
    "/discord",
    "/patreon",
    "/about",
    "/hakkimizda",
    "/feed",
    "/help/",
    "/faq",
    "/support",
    "/tos",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".svg",
    ".css",
    ".js",
    ".pdf",
    ".epub",
    ".mobi",
    ".azw3",
)

# Exact or substring UI/navigation labels (case-insensitive) that are never chapters.
JUNK_LINK_TEXT_PHRASES = (
    "entire work",
    "next chapter",
    "previous chapter",
    "prev chapter",
    "chapter index",
    "full-page index",
    "table of contents",
    "hide creator's style",
    "show creator's style",
    "log in",
    "sign in",
    "sign up",
    "register",
    "more users",
    "back to top",
    "skip header",
    "add to library",
    "read first",
    "start reading",
    "sonraki bölüm",
    "önceki bölüm",
    "bölüm listesi",
    "içindekiler",
)

JUNK_LINK_TEXT_EXACT = {
    "share",
    "subscribe",
    "unsubscribe",
    "bookmark",
    "bookmarks",
    "edit bookmark",
    "comments",
    "comment",
    "kudos",
    "download",
    "html",
    "epub",
    "pdf",
    "mobi",
    "azw3",
    "rtf",
    "txt",
    "top",
    "print",
    "report",
    "follow",
    "favorite",
    "favourite",
    "home",
    "index",
    "next",
    "prev",
    "previous",
    "geri",
    "ileri",
    "önceki",
    "sonraki",
    "ana sayfa",
    "anasayfa",
    "anonymous",
    "orphan_account",
}

JUNK_LINK_REGEXES = (
    re.compile(r"(?i)^\s*\d+\s+more\s+users?\s*$"),
    re.compile(r"(?i)^\s*(?:prev(?:ious)?|next|önceki|sonraki)\s*(?:ch(?:apter|\.)?|bölüm|→|←|»|«|›|‹)?\s*$"),
    re.compile(r"(?i)^\s*(?:←|→|«|»|‹|›)\s*(?:prev(?:ious)?|next|önceki|sonraki)\b"),
    re.compile(r"(?i)^\s*(?:html|epub|pdf|mobi|azw3|rtf|txt)\s*$"),
)

# Default elements stripped when extracting prose from a chapter container.
BASE_STRIP_SELECTORS = (
    "script",
    "style",
    "noscript",
    "iframe",
    "form",
    "button",
    "svg",
    "input",
    "select",
    "textarea",
    ".landmark",
    ".sr-only",
    ".screen-reader-text",
)

_BLOCK_TAGS = {"p", "blockquote", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
_CONTAINER_TAGS = {"div", "section", "article", "main", "td"}


def make_soup(raw_html: str) -> BeautifulSoup:
    """Parse HTML safely using stdlib html.parser (lxml is not installed)."""
    return BeautifulSoup(raw_html or "", "html.parser")


def normalize_host(netloc: str) -> str:
    h = (netloc or "").strip().lower().split(":")[0]
    if h.startswith("www."):
        h = h[4:]
    return h


def is_same_site(host_a: str, host_b: str) -> bool:
    a = normalize_host(host_a)
    b = normalize_host(host_b)
    if not a or not b:
        return False
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def clean_text(text: str) -> str:
    if not text:
        return ""
    s = html_lib.unescape(str(text))
    s = s.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", s).strip()


def sanitize_slug(text: str, max_len: int = 80) -> str:
    s = (text or "").strip()
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    s = s.translate(tr_map)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    if max_len and len(s) > max_len:
        s = s[:max_len].strip("-")
    return s or "novel"


def is_junk_link(href: str, text: str, base_url: str = "") -> bool:
    """Return True if a link is UI chrome, social/user link, export link, or cross-site."""
    h = (href or "").strip()
    if not h or h.startswith(("#", "javascript:", "mailto:", "tel:", "data:")):
        return True

    t = clean_text(text)
    t_low = t.lower()

    if base_url:
        full_u = urllib.parse.urljoin(base_url, h)
        p_full = urllib.parse.urlparse(full_u)
        p_base = urllib.parse.urlparse(base_url)
        if p_full.scheme and p_full.scheme not in ("http", "https"):
            return True
        if p_base.netloc and p_full.netloc and not is_same_site(p_full.netloc, p_base.netloc):
            return True
        low_path = urllib.parse.unquote(p_full.path).lower()
        low_query = urllib.parse.unquote(p_full.query).lower()
    else:
        parsed = urllib.parse.urlparse(h)
        low_path = urllib.parse.unquote(parsed.path).lower()
        low_query = urllib.parse.unquote(parsed.query).lower()

    if any(sub in low_path for sub in JUNK_URL_SUBSTRINGS):
        return True
    if any(q in low_query for q in ("view_full_work=true", "format=epub", "format=pdf", "format=mobi", "format=html")):
        return True

    if t_low in JUNK_LINK_TEXT_EXACT:
        return True
    if any(phrase in t_low for phrase in JUNK_LINK_TEXT_PHRASES):
        return True
    if any(rx.search(t) for rx in JUNK_LINK_REGEXES):
        return True

    return False


def extract_chapter_number(title: str, url: str = "", fallback_idx: int = 1):
    """
    Safely extract a chapter number without mistaking usernames (e.g. LittleWitch1090),
    kudos counts ('2191 more users'), or work/series IDs (/works/65577499) for chapters.
    """
    t = clean_text(title)
    if t and not re.search(r"(?i)\bmore\s+users?\b", t):
        title_patterns = (
            r"(?i)\b(?:bölüm|bolum|chapter|ch\.?|ep\.?|episode|kısım|kisim|part)\s*[\.\-:#]?\s*(\d+(?:\.\d+)?)",
            r"(?i)\b(\d+(?:\.\d+)?)\s*\.\s*(?:bölüm|bolum|kısım|chapter)",
            r"^\s*#?(\d+(?:\.\d+)?)\s*(?:[\.\-:\)]|\s+[-–—]\s+)",
            r"^\s*(\d+(?:\.\d+)?)\s*$",
        )
        for pat in title_patterns:
            m = re.search(pat, t)
            if m:
                try:
                    val = float(m.group(1))
                    if 0 <= val <= 50000:
                        return int(val) if val.is_integer() else val
                except Exception:
                    pass

    u_str = urllib.parse.unquote(str(url or ""))
    # Strip known non-chapter numeric segments (work/fiction/series IDs)
    u_clean = re.sub(r"(?i)/(?:works|fiction|series|read|threads|posts|collections)/\d+", "/", u_str)
    u_clean = re.sub(r"(?i)/chapters/\d+", "/", u_clean)
    u_path = urllib.parse.urlparse(u_clean).path
    url_patterns = (
        r"(?i)(?:bolum|bölüm|chapter|ch|ep)[\-_\/](\d+(?:\.\d+)?)",
    )
    for pat in url_patterns:
        m = re.search(pat, u_path)
        if m:
            try:
                val = float(m.group(1))
                if 0 <= val <= 50000:
                    return int(val) if val.is_integer() else val
            except Exception:
                pass

    return fallback_idx


def _split_br_blocks(el: Tag) -> List[str]:
    """Split an element's text into separate paragraphs on <br><br> (or single <br> if prose lines)."""
    parts: List[str] = []
    buf: List[str] = []
    br_streak = 0

    for child in el.children:
        if isinstance(child, NavigableString):
            txt = str(child)
            if txt.strip():
                br_streak = 0
                buf.append(txt)
            elif buf and txt:
                buf.append(" ")
        elif isinstance(child, Tag):
            name = child.name.lower()
            if name == "br":
                br_streak += 1
                if br_streak >= 2:
                    joined = clean_text("".join(buf))
                    if joined:
                        parts.append(joined)
                    buf = []
                else:
                    buf.append("\n")
            else:
                br_streak = 0
                buf.append(child.get_text(" ", strip=False))

    tail = "".join(buf)
    if tail:
        # If there are single newlines from <br> separating long lines, split cleanly
        chunks = [clean_text(c) for c in re.split(r"\n{1,}", tail)]
        if len(chunks) > 1 and all(len(c) > 0 for c in chunks if c):
            # Keep single short breaks merged only if not ending sentence
            for c in chunks:
                if c:
                    parts.append(c)
        else:
            joined = clean_text(tail)
            if joined:
                parts.append(joined)
    return parts


def extract_paragraphs_from_node(
    node: Optional[Tag],
    strip_selectors: Optional[Iterable[str]] = None,
) -> List[str]:
    """
    Extract clean readable paragraphs from a BeautifulSoup Tag without mutating caller's tree.
    Handles <p>, <blockquote>, <li>, headings, <br><br> splits, and leaf <div> blocks cleanly.
    """
    if node is None:
        return []

    clone = copy.copy(node)
    # Deep copy via re-parse when Tag to avoid mutating shared tree references
    clone = BeautifulSoup(str(node), "html.parser")
    root = clone.find() or clone

    selectors = list(BASE_STRIP_SELECTORS)
    if strip_selectors:
        selectors.extend(strip_selectors)
    for sel in selectors:
        try:
            for bad in root.select(sel):
                bad.decompose()
        except Exception:
            pass

    paragraphs: List[str] = []

    def _walk(el: Tag):
        for child in el.children:
            if isinstance(child, NavigableString):
                txt = clean_text(str(child))
                if txt and len(txt) >= 2:
                    paragraphs.append(txt)
                continue
            if not isinstance(child, Tag):
                continue
            name = child.name.lower()
            if name in ("br", "hr"):
                continue
            if name in _BLOCK_TAGS:
                if child.find("br"):
                    paragraphs.extend(_split_br_blocks(child))
                else:
                    txt = clean_text(child.get_text(" ", strip=False))
                    if txt:
                        paragraphs.append(txt)
                continue
            if name in _CONTAINER_TAGS:
                has_block_child = any(
                    isinstance(gc, Tag) and gc.name.lower() in (_BLOCK_TAGS | _CONTAINER_TAGS)
                    for gc in child.children
                )
                if has_block_child:
                    _walk(child)
                else:
                    if child.find("br"):
                        paragraphs.extend(_split_br_blocks(child))
                    else:
                        txt = clean_text(child.get_text(" ", strip=False))
                        if txt:
                            paragraphs.append(txt)
                continue
            # Inline wrapper (span, em, strong, a, etc.)
            txt = clean_text(child.get_text(" ", strip=False))
            if txt:
                paragraphs.append(txt)

    _walk(root)

    # Deduplicate consecutive identical paragraphs and strip empty items
    cleaned: List[str] = []
    for p in paragraphs:
        s = clean_text(p)
        if not s:
            continue
        if cleaned and cleaned[-1] == s:
            continue
        cleaned.append(s)
    return cleaned


def build_chapter_payload(
    num,
    title: str,
    paragraphs: List[str],
    source_url: str = "",
    prev_url: str = "",
    next_url: str = "",
    author_notes: Optional[List[str]] = None,
) -> Dict:
    paras = [clean_text(p) for p in (paragraphs or []) if clean_text(p)]
    if not paras:
        paras = ["Bu bölümün metin içeriği ayrıştırılamadı veya bölüm boş."]
    content_html = "\n".join(f"<p>{html_lib.escape(p)}</p>" for p in paras)
    word_count = sum(len(p.split()) for p in paras)
    reading_time_min = max(1, round(word_count / 180))
    payload = {
        "num": num,
        "title": clean_text(title) or f"Bölüm {num}",
        "paragraphs": paras,
        "content_html": content_html,
        "word_count": word_count,
        "reading_time_min": reading_time_min,
        "source_url": source_url,
        "prev_url": prev_url,
        "next_url": next_url,
    }
    if author_notes:
        payload["author_notes"] = [clean_text(n) for n in author_notes if clean_text(n)]
    return payload


def build_probe_payload(
    title: str,
    author: str,
    status: str,
    genres: List[str],
    synopsis: str,
    cover_url: str,
    source_url: str,
    source_domain: str,
    chapters: List[Dict],
    is_single_chapter: bool = False,
    adapter_name: str = "",
    extra: Optional[Dict] = None,
) -> Dict:
    payload = {
        "success": True,
        "id": sanitize_slug(title),
        "title": clean_text(title) or "İsimsiz Novel",
        "author": clean_text(author) or source_domain or "Bilinmeyen Yazar",
        "status": status or "Devam Ediyor",
        "genres": list(genres) if genres else ["Web Novel"],
        "synopsis": clean_text(synopsis) or "Bu novel için özet bilgisi bulunmuyor.",
        "cover_url": cover_url or "",
        "source_url": source_url,
        "source_domain": source_domain,
        "is_single_chapter": bool(is_single_chapter),
        "chapters": list(chapters or []),
    }
    if adapter_name:
        payload["adapter"] = adapter_name
    if extra:
        payload.update(extra)
    return payload


class SiteAdapter:
    """Base contract for all specialized and generic web novel/fanfic adapters."""

    name: str = "base"
    domains: tuple = ()

    def __init__(self, http_client: Optional[ResilientHttpClient] = None):
        self.http = http_client or default_http_client

    @classmethod
    def matches_url(cls, url: str) -> bool:
        if not url or not cls.domains:
            return False
        host = normalize_host(urllib.parse.urlparse(url).netloc)
        return any(host == d or host.endswith("." + d) for d in cls.domains)

    @classmethod
    def matches_html(cls, url: str, html: str) -> bool:
        return False

    def _fetch(self, url: str, **kwargs) -> FetchResult:
        return self.http.get(url, **kwargs)

    def probe(self, url: str, html: Optional[str] = None, final_url: Optional[str] = None, on_status=None) -> Dict:
        if html is None:
            res = self._fetch(url, on_status=on_status)
            if not res.ok:
                return {
                    "success": False,
                    "error": res.error_message or "Sayfaya ulaşılamadı.",
                    "error_code": res.error_code or "network",
                }
            html = res.html
            final_url = res.final_url or url
        return self.parse_probe_html(html, final_url or url, on_status=on_status)

    def parse_probe_html(self, html: str, base_url: str, on_status=None) -> Dict:
        raise NotImplementedError

    def fetch_chapter(self, url: str, fallback_title: str = "", chapter_num: int = 1, html: Optional[str] = None, on_status=None) -> Dict:
        if html is None:
            res = self._fetch(url, on_status=on_status)
            if not res.ok:
                raise ScraperError(
                    res.error_message or f"Bölüm sayfası indirilemedi: {url}",
                    code=res.error_code or "network",
                    status_code=res.status_code,
                )
            html = res.html
            url = res.final_url or url
        return self.parse_chapter_html(html, source_url=url, fallback_title=fallback_title, chapter_num=chapter_num)

    def parse_chapter_html(self, html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
        raise NotImplementedError

    def fetch_chapters_batch(self, chapters: List[Dict], novel_meta: Optional[Dict] = None, on_status=None) -> Optional[Dict]:
        """Optional single-request batch fetch (used by AO3 view_full_work=true)."""
        return None
