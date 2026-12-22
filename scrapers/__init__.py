# -*- coding: utf-8 -*-
"""
Revs Novel Studio — Modular 3-Layer Scraper Package.

Layer 1: Specialized site adapters (AO3, Royal Road, Scribble Hub, XenForo, WordPress/Madara/NovelFull/NovelBin).
Layer 2: Smart Generic Scraper v2 (ToC discovery, URL/container clustering, readability extraction).
Layer 3: Resilient HTTP client (rate-limiting, 429 Retry-After, 5xx backoff, Cloudflare/JS fallbacks).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Type

from .adapters import (
    AO3Adapter,
    RoyalRoadAdapter,
    ScribbleHubAdapter,
    WordPressTemplateAdapter,
    XenForoAdapter,
)
from .base import (
    SiteAdapter,
    extract_chapter_number,
    is_junk_link,
    is_same_site,
    normalize_host,
)
from .generic import GenericAdapter
from .http_client import FetchResult, ResilientHttpClient, ScraperError, default_http_client

ADAPTER_CLASSES: List[Type[SiteAdapter]] = [
    AO3Adapter,
    RoyalRoadAdapter,
    ScribbleHubAdapter,
    XenForoAdapter,
    WordPressTemplateAdapter,
    GenericAdapter,
]


def resolve_adapter(url: str = "", html: str = "", http_client: Optional[ResilientHttpClient] = None) -> SiteAdapter:
    """Resolve the highest-priority adapter matching a URL (and optionally HTML fingerprint)."""
    client = http_client or default_http_client
    for cls in ADAPTER_CLASSES:
        if cls is GenericAdapter:
            continue
        if url and cls.matches_url(url):
            return cls(http_client=client)
    if html:
        for cls in ADAPTER_CLASSES:
            if cls is GenericAdapter:
                continue
            if cls.matches_html(url, html):
                return cls(http_client=client)
    return GenericAdapter(http_client=client)


def probe_novel(url: str, http_client: Optional[ResilientHttpClient] = None, on_status=None) -> Dict:
    """Probe a novel/fanfic URL using the best matching adapter without redundant fetches."""
    client = http_client or default_http_client
    adapter = resolve_adapter(url, http_client=client)
    if not isinstance(adapter, GenericAdapter):
        return adapter.probe(url, on_status=on_status)

    # Fetch once, then upgrade adapter via HTML fingerprinting (catches custom-domain WP/Madara/NovelFull)
    res = client.get(url, on_status=on_status)
    if not res.ok:
        return {
            "success": False,
            "error": res.error_message or "Siteye ulaşılamadı veya bağlantı zaman aşımına uğradı.",
            "error_code": res.error_code or "network",
        }
    final_url = res.final_url or url
    upgraded = resolve_adapter(final_url, html=res.html, http_client=client)
    return upgraded.probe(final_url, html=res.html, final_url=final_url, on_status=on_status)


def fetch_chapter(
    url: str,
    fallback_title: str = "",
    chapter_num: int = 1,
    http_client: Optional[ResilientHttpClient] = None,
    on_status=None,
) -> Dict:
    """Fetch and cleanly parse a single chapter using the best matching adapter."""
    client = http_client or default_http_client
    adapter = resolve_adapter(url, http_client=client)
    if not isinstance(adapter, GenericAdapter):
        return adapter.fetch_chapter(url, fallback_title=fallback_title, chapter_num=chapter_num, on_status=on_status)

    res = client.get(url, on_status=on_status)
    if not res.ok:
        raise ScraperError(
            res.error_message or f"Bölüm sayfası indirilemedi: {url}",
            code=res.error_code or "network",
            status_code=res.status_code,
        )
    final_url = res.final_url or url
    upgraded = resolve_adapter(final_url, html=res.html, http_client=client)
    return upgraded.parse_chapter_html(res.html, source_url=final_url, fallback_title=fallback_title, chapter_num=chapter_num)


def clean_chapter_html(raw_html: str, source_url: str = "", fallback_title: str = "", chapter_num: int = 1) -> Dict:
    """Parse already-fetched chapter HTML using the best matching adapter."""
    adapter = resolve_adapter(source_url, html=raw_html)
    try:
        return adapter.parse_chapter_html(raw_html, source_url=source_url, fallback_title=fallback_title, chapter_num=chapter_num)
    except ScraperError:
        if not isinstance(adapter, GenericAdapter):
            return GenericAdapter().parse_chapter_html(raw_html, source_url=source_url, fallback_title=fallback_title, chapter_num=chapter_num)
        raise


__all__ = [
    "ADAPTER_CLASSES",
    "AO3Adapter",
    "RoyalRoadAdapter",
    "ScribbleHubAdapter",
    "WordPressTemplateAdapter",
    "XenForoAdapter",
    "GenericAdapter",
    "SiteAdapter",
    "FetchResult",
    "ResilientHttpClient",
    "ScraperError",
    "default_http_client",
    "resolve_adapter",
    "probe_novel",
    "fetch_chapter",
    "clean_chapter_html",
    "extract_chapter_number",
    "is_junk_link",
    "is_same_site",
    "normalize_host",
]
