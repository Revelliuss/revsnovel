# -*- coding: utf-8 -*-
"""
Revs Novel Studio — Resilient HTTP Client Layer.

Features:
- Realistic browser headers & persistent per-domain cookie/session jars
- Thread-safe per-domain rate limiting (polite crawling, AO3 protection)
- Automatic HTTP 429 Retry-After handling & HTTP 5xx exponential backoff
- Multi-stage Cloudflare / JS shell fallback:
    1) requests.Session
    2) curl_cffi (Chrome TLS impersonation)
    3) cloudscraper
    4) Optional desktop WebView2 callback or headless Playwright fallback
- Clear, structured Turkish user-facing error codes & messages
"""
from __future__ import annotations

import email.utils
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

DOMAIN_MIN_DELAYS: Dict[str, float] = {
    "archiveofourown.org": 1.8,
    "ao3.org": 1.8,
    "royalroad.com": 0.6,
    "scribblehub.com": 0.8,
    "forums.spacebattles.com": 0.8,
    "forums.sufficientvelocity.com": 0.8,
    "forum.questionablequesting.com": 0.8,
}


@dataclass
class FetchResult:
    html: str = ""
    final_url: str = ""
    status_code: int = 0
    headers: Dict[str, str] = field(default_factory=dict)
    backend: str = ""
    error_code: str = ""
    error_message: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.html) and not self.error_code and (200 <= int(self.status_code or 0) < 400)


class ScraperError(RuntimeError):
    """Structured scraper exception with user-friendly Turkish message."""

    def __init__(self, message: str, code: str = "network", status_code: int = 0):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _normalize_domain(url: str) -> str:
    try:
        host = (urllib.parse.urlparse(url).netloc or "").lower().split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def _lowercase_headers(headers) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not headers:
        return out
    try:
        for k, v in dict(headers).items():
            out[str(k).lower()] = str(v)
    except Exception:
        pass
    return out


def is_cloudflare_challenge(html_text: str, status_code: int = 200, headers: Optional[Dict[str, str]] = None) -> bool:
    """Detect Cloudflare/bot challenge pages (403/503 or Turnstile/IUAM HTML)."""
    hdrs = _lowercase_headers(headers)
    cf_mitigated = hdrs.get("cf-mitigated", "").lower()
    if "challenge" in cf_mitigated:
        return True

    raw = html_text or ""
    low = raw[:8000].lower()

    if status_code in (403, 503):
        if len(raw.strip()) < 600:
            return True
        if any(marker in low for marker in (
            "just a moment",
            "cf-browser-verification",
            "challenge-platform",
            "attention required! | cloudflare",
            "turnstile",
            "enable javascript and cookies to continue",
            "checking your browser",
            "ddos protection by cloudflare",
            "ray id",
        )):
            return True
        if "cloudflare" in hdrs.get("server", "").lower():
            return True

    if len(raw) < 35000 and any(marker in low for marker in (
        "<title>just a moment...</title>",
        "cf-browser-verification",
        "/cdn-cgi/challenge-platform/",
        "attention required! | cloudflare",
        "checking if the site connection is secure",
    )):
        return True

    return False


def is_empty_js_shell(html_text: str) -> bool:
    """Detect minimal SPA/JS-only HTML skeletons without real readable text."""
    if not html_text:
        return True
    if len(html_text) > 25000:
        return False
    low = html_text.lower()
    if "<script" not in low:
        return False
    has_shell_marker = any(m in low for m in (
        'id="app"', "id='app'",
        'id="__next"', "id='__next'",
        'id="root"', "id='root'",
        "enable javascript",
        "please enable js",
        "<noscript>",
    ))
    if not has_shell_marker:
        return False
    # Strip scripts, styles and tags to check visible text length
    stripped = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text)
    stripped = re.sub(r"(?s)<[^>]+>", " ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    return len(stripped) < 200


def detect_auth_wall(html_text: str, final_url: str = "") -> bool:
    """Detect login-required / archive-locked works."""
    if not html_text:
        return False
    low_url = (final_url or "").lower()
    low_html = html_text[:15000].lower()

    # AO3 locked work / registered users only
    if "only available to registered users of the archive" in low_html:
        return True
    if "this work is part of an ongoing challenge and will be revealed soon" in low_html:
        return True
    if "/users/login" in low_url or "/login?" in low_url:
        if any(k in low_html for k in ("password", "sign in", "log in", "giriş yap")):
            return True
    if "error-403" in low_html and "registered users" in low_html:
        return True
    if "you must be logged in to view" in low_html or "sign in to read this chapter" in low_html:
        return True
    return False


def parse_retry_after(headers: Optional[Dict[str, str]], default_sec: float = 4.0) -> float:
    """Parse HTTP Retry-After header (seconds or HTTP-date), clamped to [1.0, 30.0]."""
    hdrs = _lowercase_headers(headers)
    val = (hdrs.get("retry-after") or "").strip()
    if not val:
        return max(1.0, min(30.0, float(default_sec)))
    try:
        secs = float(val)
        return max(1.0, min(30.0, secs))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(val)
        if dt is not None:
            diff = dt.timestamp() - time.time()
            return max(1.0, min(30.0, diff))
    except Exception:
        pass
    return max(1.0, min(30.0, float(default_sec)))


class ResilientHttpClient:
    """
    Thread-safe resilient HTTP client with per-domain rate limits,
    persistent sessions/cookies, 429/5xx retries, and anti-Cloudflare fallbacks.
    """

    def __init__(self, domain_delays: Optional[Dict[str, float]] = None, default_delay: float = 0.25):
        self.domain_delays = dict(DOMAIN_MIN_DELAYS if domain_delays is None else domain_delays)
        self.default_delay = float(default_delay)
        self._lock = threading.Lock()
        self._last_request_ts: Dict[str, float] = {}
        self._requests_sessions: Dict[str, object] = {}
        self._cffi_sessions: Dict[str, object] = {}
        self._cf_sessions: Dict[str, object] = {}
        self._domain_cookies: Dict[str, Dict[str, str]] = {}
        self._webview_fetcher: Optional[Callable] = None

    def register_webview_fetcher(self, fn: Callable) -> None:
        """Register desktop WebView2 DOM fetcher callback: fn(url) -> (html, final_url)."""
        self._webview_fetcher = fn

    def set_domain_cookies(self, domain: str, cookies: Dict[str, str]) -> None:
        dom = _normalize_domain("https://" + domain if "://" not in domain else domain)
        if not dom or not cookies:
            return
        with self._lock:
            jar = self._domain_cookies.setdefault(dom, {})
            for k, v in cookies.items():
                jar[str(k)] = str(v)

    def _build_headers(self, url: str, extra_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        parsed = urllib.parse.urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else url
        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,tr-TR;q=0.8,tr;q=0.7",
            "Referer": origin + "/",
            "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Upgrade-Insecure-Requests": "1",
        }
        if extra_headers:
            for k, v in extra_headers.items():
                if v is not None:
                    headers[k] = str(v)
        return headers

    def _wait_for_rate_limit(self, domain: str) -> None:
        if not domain:
            return
        min_delay = self.domain_delays.get(domain, self.default_delay)
        if min_delay <= 0:
            return
        sleep_needed = 0.0
        with self._lock:
            last = self._last_request_ts.get(domain, 0.0)
            now = time.monotonic()
            elapsed = now - last
            if elapsed < min_delay:
                sleep_needed = min_delay - elapsed
                self._last_request_ts[domain] = now + sleep_needed
            else:
                self._last_request_ts[domain] = now
        if sleep_needed > 0:
            time.sleep(sleep_needed)

    def _get_merged_cookies(self, domain: str, extra_cookies: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        with self._lock:
            merged = dict(self._domain_cookies.get(domain, {}))
        if extra_cookies:
            for k, v in extra_cookies.items():
                merged[str(k)] = str(v)
        return merged

    def _save_response_cookies(self, domain: str, resp_cookies) -> None:
        if not domain or not resp_cookies:
            return
        try:
            items = dict(resp_cookies)
        except Exception:
            try:
                items = {c.name: c.value for c in resp_cookies}
            except Exception:
                return
        if not items:
            return
        with self._lock:
            jar = self._domain_cookies.setdefault(domain, {})
            for k, v in items.items():
                jar[str(k)] = str(v)

    def _get_requests_session(self, domain: str):
        import requests
        try:
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        except Exception:
            pass
        with self._lock:
            sess = self._requests_sessions.get(domain)
            if sess is None:
                sess = requests.Session()
                sess.verify = False
                self._requests_sessions[domain] = sess
            return sess

    def _get_cffi_session(self, domain: str):
        from curl_cffi import requests as cffi_requests
        with self._lock:
            sess = self._cffi_sessions.get(domain)
            if sess is None:
                sess = cffi_requests.Session(impersonate="chrome120")
                self._cffi_sessions[domain] = sess
            return sess

    def _get_cloudscraper_session(self, domain: str):
        import cloudscraper
        with self._lock:
            sess = self._cf_sessions.get(domain)
            if sess is None:
                sess = cloudscraper.create_scraper(
                    browser={"browser": "chrome", "platform": "windows", "mobile": False}
                )
                self._cf_sessions[domain] = sess
            return sess

    def _notify(self, on_status: Optional[Callable[[str], None]], message: str) -> None:
        if on_status:
            try:
                on_status(message)
            except Exception:
                pass

    def _do_requests(self, url, method, data, headers, cookies, timeout, domain):
        sess = self._get_requests_session(domain)
        if cookies:
            for k, v in cookies.items():
                sess.cookies.set(k, v)
        if method.upper() == "POST":
            r = sess.post(url, data=data, headers=headers, timeout=timeout, allow_redirects=True, verify=False)
        else:
            r = sess.get(url, headers=headers, timeout=timeout, allow_redirects=True, verify=False)
        self._save_response_cookies(domain, r.cookies)
        hdrs = _lowercase_headers(r.headers)
        txt = r.text
        if not txt and r.content:
            txt = r.content.decode("utf-8", errors="replace")
        return FetchResult(
            html=txt or "",
            final_url=str(r.url or url),
            status_code=int(r.status_code or 0),
            headers=hdrs,
            backend="requests",
        )

    def _do_curl_cffi(self, url, method, data, headers, cookies, timeout, domain):
        sess = self._get_cffi_session(domain)
        if method.upper() == "POST":
            r = sess.post(url, data=data, headers=headers, cookies=cookies or None, timeout=timeout, verify=False, allow_redirects=True)
        else:
            r = sess.get(url, headers=headers, cookies=cookies or None, timeout=timeout, verify=False, allow_redirects=True)
        self._save_response_cookies(domain, getattr(r, "cookies", None))
        hdrs = _lowercase_headers(getattr(r, "headers", None))
        txt = getattr(r, "text", "") or ""
        return FetchResult(
            html=txt,
            final_url=str(getattr(r, "url", None) or url),
            status_code=int(getattr(r, "status_code", 0) or 0),
            headers=hdrs,
            backend="curl_cffi",
        )

    def _do_cloudscraper(self, url, method, data, headers, cookies, timeout, domain):
        sess = self._get_cloudscraper_session(domain)
        if cookies:
            for k, v in cookies.items():
                sess.cookies.set(k, v)
        if method.upper() == "POST":
            r = sess.post(url, data=data, headers=headers, timeout=timeout, allow_redirects=True)
        else:
            r = sess.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        self._save_response_cookies(domain, getattr(r, "cookies", None))
        hdrs = _lowercase_headers(getattr(r, "headers", None))
        txt = getattr(r, "text", "") or ""
        return FetchResult(
            html=txt,
            final_url=str(getattr(r, "url", None) or url),
            status_code=int(getattr(r, "status_code", 0) or 0),
            headers=hdrs,
            backend="cloudscraper",
        )

    def _do_playwright(self, url: str, timeout: int, domain: str, cookies: Optional[Dict[str, str]] = None) -> FetchResult:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return FetchResult(final_url=url, error_code="cloudflare", error_message="Playwright yüklü değil.")

        parsed = urllib.parse.urlparse(url)
        pw_cookies = []
        if cookies and parsed.netloc:
            for k, v in cookies.items():
                pw_cookies.append({
                    "name": str(k),
                    "value": str(v),
                    "domain": parsed.netloc,
                    "path": "/",
                })

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    context = browser.new_context(
                        user_agent=DEFAULT_USER_AGENT,
                        viewport={"width": 1280, "height": 800},
                    )
                    if pw_cookies:
                        try:
                            context.add_cookies(pw_cookies)
                        except Exception:
                            pass
                    page = context.new_page()
                    page.goto(url, wait_until="domcontentloaded", timeout=max(15000, int(timeout * 1000)))
                    content = ""
                    final_url = url
                    deadline = time.monotonic() + 10.0
                    while time.monotonic() < deadline:
                        content = page.content() or ""
                        final_url = page.url or url
                        if len(content) > 600 and not is_cloudflare_challenge(content, 200) and not is_empty_js_shell(content):
                            break
                        time.sleep(0.8)
                    # Save cookies back into domain jar for subsequent fast requests
                    try:
                        jar = {c["name"]: c["value"] for c in context.cookies() if c.get("name")}
                        self.set_domain_cookies(domain, jar)
                    except Exception:
                        pass
                    return FetchResult(
                        html=content,
                        final_url=final_url,
                        status_code=200 if content else 0,
                        backend="playwright",
                    )
                finally:
                    browser.close()
        except Exception as e:
            return FetchResult(final_url=url, error_code="network", error_message=f"Tarayıcı fallback hatası: {str(e)[:120]}")

    def _classify_failure(self, res: FetchResult, last_exc: Optional[Exception] = None) -> FetchResult:
        if res.status_code == 404:
            res.error_code = "not_found"
            res.error_message = "Sayfa bulunamadı (404). Bağlantıyı kontrol edin."
        elif res.status_code == 429:
            res.error_code = "rate_limit"
            res.error_message = "Hız sınırı (429): Site çok fazla istek aldı, lütfen biraz bekleyip tekrar deneyin."
        elif detect_auth_wall(res.html, res.final_url):
            res.error_code = "auth_required"
            res.error_message = "Üyelik/giriş gerektiren eser. Bu içerik yalnızca giriş yapmış kullanıcılara açık."
        elif is_cloudflare_challenge(res.html, res.status_code, res.headers):
            res.error_code = "cloudflare"
            res.error_message = "Site Cloudflare korumalı — güvenlik doğrulaması aşılamadı."
        elif res.status_code in (401, 403):
            res.error_code = "auth_required"
            res.error_message = f"Erişim reddedildi ({res.status_code}). Site üyelik veya bot koruması uyguluyor olabilir."
        elif res.status_code >= 500:
            res.error_code = "network"
            res.error_message = f"Sunucu geçici hatası ({res.status_code}). Daha sonra tekrar deneyin."
        elif last_exc is not None:
            msg = str(last_exc).lower()
            if "timeout" in msg or "timed out" in msg:
                res.error_code = "timeout"
                res.error_message = "Bağlantı zaman aşımına uğradı."
            else:
                res.error_code = "network"
                res.error_message = f"Ağ hatası: {str(last_exc)[:140]}"
        elif not res.html:
            res.error_code = "network"
            res.error_message = "Site boş yanıt döndürdü veya bağlantı kurulamadı."
        return res

    def request(
        self,
        url: str,
        method: str = "GET",
        data=None,
        headers: Optional[Dict[str, str]] = None,
        cookies: Optional[Dict[str, str]] = None,
        timeout: int = 25,
        allow_browser_fallback: bool = True,
        max_retries: int = 3,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> FetchResult:
        domain = _normalize_domain(url)
        req_headers = self._build_headers(url, headers)
        merged_cookies = self._get_merged_cookies(domain, cookies)

        best_result = FetchResult(final_url=url)
        last_exc: Optional[Exception] = None
        need_anti_bot = False

        # Stage 1: requests.Session with 429 Retry-After & 5xx exponential backoff
        for attempt in range(max(1, max_retries)):
            self._wait_for_rate_limit(domain)
            try:
                res = self._do_requests(url, method, data, req_headers, merged_cookies, timeout, domain)
                best_result = res
                if res.status_code == 429:
                    wait_s = parse_retry_after(res.headers, default_sec=3.0 * (attempt + 1))
                    self._notify(on_status, f"Hız sınırı (429), {wait_s:.0f} sn bekleniyor...")
                    if attempt < max_retries - 1:
                        time.sleep(wait_s)
                        continue
                    return self._classify_failure(res)
                if res.status_code == 404:
                    return self._classify_failure(res)
                if is_cloudflare_challenge(res.html, res.status_code, res.headers) or is_empty_js_shell(res.html):
                    need_anti_bot = True
                    break
                if res.status_code >= 500:
                    if attempt < max_retries - 1:
                        time.sleep(min(10.0, 1.5 * (2 ** attempt)))
                        continue
                    need_anti_bot = True
                    break
                if 200 <= res.status_code < 400 and res.html:
                    if detect_auth_wall(res.html, res.final_url):
                        return self._classify_failure(res)
                    return res
                need_anti_bot = True
                break
            except Exception as e:
                last_exc = e
                need_anti_bot = True
                if attempt < max_retries - 1 and "timeout" in str(e).lower():
                    time.sleep(1.5 * (2 ** attempt))
                    continue
                break

        if not need_anti_bot:
            return self._classify_failure(best_result, last_exc)

        # Stage 2: curl_cffi (Chrome TLS impersonation)
        for attempt in range(2):
            self._wait_for_rate_limit(domain)
            try:
                res = self._do_curl_cffi(url, method, data, req_headers, merged_cookies, timeout, domain)
                best_result = res
                if res.status_code == 429:
                    wait_s = parse_retry_after(res.headers, default_sec=4.0 * (attempt + 1))
                    self._notify(on_status, f"Hız sınırı (429), {wait_s:.0f} sn bekleniyor...")
                    if attempt == 0:
                        time.sleep(wait_s)
                        continue
                    return self._classify_failure(res)
                if res.status_code == 404:
                    return self._classify_failure(res)
                if 200 <= res.status_code < 400 and res.html and not is_cloudflare_challenge(res.html, res.status_code, res.headers) and not is_empty_js_shell(res.html):
                    if detect_auth_wall(res.html, res.final_url):
                        return self._classify_failure(res)
                    return res
                break
            except Exception as e:
                last_exc = e
                break

        # Stage 3: cloudscraper
        try:
            self._wait_for_rate_limit(domain)
            res = self._do_cloudscraper(url, method, data, req_headers, merged_cookies, timeout, domain)
            best_result = res
            if res.status_code == 404:
                return self._classify_failure(res)
            if 200 <= res.status_code < 400 and res.html and not is_cloudflare_challenge(res.html, res.status_code, res.headers) and not is_empty_js_shell(res.html):
                if detect_auth_wall(res.html, res.final_url):
                    return self._classify_failure(res)
                return res
        except Exception as e:
            last_exc = e

        # Stage 4: Browser fallback (WebView2 callback, then Playwright headless)
        if allow_browser_fallback and method.upper() == "GET":
            if self._webview_fetcher is not None:
                try:
                    wv_html, wv_url = self._webview_fetcher(url)
                    if wv_html and len(wv_html) > 500 and not is_cloudflare_challenge(wv_html, 200):
                        res = FetchResult(
                            html=str(wv_html),
                            final_url=str(wv_url or url),
                            status_code=200,
                            backend="webview2",
                        )
                        if detect_auth_wall(res.html, res.final_url):
                            return self._classify_failure(res)
                        return res
                except Exception as e:
                    last_exc = e

            pw_res = self._do_playwright(url, timeout, domain, merged_cookies)
            if pw_res.html and not is_cloudflare_challenge(pw_res.html, pw_res.status_code):
                if detect_auth_wall(pw_res.html, pw_res.final_url):
                    return self._classify_failure(pw_res)
                return pw_res

        return self._classify_failure(best_result, last_exc)

    def get(self, url: str, **kwargs) -> FetchResult:
        return self.request(url, method="GET", **kwargs)

    def post(self, url: str, data=None, **kwargs) -> FetchResult:
        return self.request(url, method="POST", data=data, **kwargs)


default_http_client = ResilientHttpClient()
