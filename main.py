# -*- coding: utf-8 -*-
# REVS NOVEL STUDIO v0.2 — MASTER EDITION
# Engine: PyWebView + Edge Chromium WebView2 (120 FPS) + Dual HTTP/IPC Bridge
# Multi-Engine Anti-Cloudflare & Tag-Balanced Novel Scraper + Revs Studio Theme System

import os
import sys
import json
import time
import datetime
import collections
import uuid
import re
import gc
import html
import gzip
import zlib
import shutil
import struct
import socket
import zipfile
import mimetypes
import threading
import subprocess
import multiprocessing
import http.server
import socketserver
import urllib.parse
import urllib.request
import http.cookiejar
import ssl
import tempfile
import hashlib
import base64
from html.parser import HTMLParser
from bs4 import BeautifulSoup

# Başka bilgisayarlarda, Türkçe kullanıcı adlı Windows PC'lerde ve EXE modunda oluşabilen SSL hatasını kökten engeller
try:
    import certifi
    _ca_src = certifi.where()
    if _ca_src and os.path.isfile(_ca_src):
        if _ca_src.isascii():
            os.environ["SSL_CERT_FILE"] = _ca_src
            os.environ["REQUESTS_CA_BUNDLE"] = _ca_src
        else:
            _ascii_ca_dir = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "Revs", "NovelStudio")
            os.makedirs(_ascii_ca_dir, exist_ok=True)
            _ascii_ca_dst = os.path.join(_ascii_ca_dir, "cacert.pem")
            if not os.path.isfile(_ascii_ca_dst):
                shutil.copy2(_ca_src, _ascii_ca_dst)
            os.environ["SSL_CERT_FILE"] = _ascii_ca_dst
            os.environ["REQUESTS_CA_BUNDLE"] = _ascii_ca_dst
except Exception:
    os.environ.pop("SSL_CERT_FILE", None)
    os.environ.pop("REQUESTS_CA_BUNDLE", None)

try:
    _create_unverified_https_context = ssl._create_unverified_context
except AttributeError:
    pass
else:
    ssl._create_default_https_context = _create_unverified_https_context

WIN_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_ACTIVE_SUBPROCESSES = set()

def silent_run(cmd_args, **kwargs):
    if sys.platform == "win32":
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | WIN_NO_WINDOW
    timeout = kwargs.pop("timeout", None)
    capture_output = kwargs.pop("capture_output", False)
    check = kwargs.pop("check", False)
    input_data = kwargs.pop("input", None)
    if capture_output:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    proc = subprocess.Popen(cmd_args, **kwargs)
    _ACTIVE_SUBPROCESSES.add(proc)
    try:
        stdout_data, stderr_data = proc.communicate(input=input_data, timeout=timeout)
    except subprocess.TimeoutExpired:
        try: proc.kill()
        except Exception: pass
        stdout_data, stderr_data = proc.communicate()
        raise
    except Exception:
        try: proc.kill()
        except Exception: pass
        raise
    finally:
        _ACTIVE_SUBPROCESSES.discard(proc)
    ret = subprocess.CompletedProcess(cmd_args, proc.returncode, stdout_data, stderr_data)
    if check and ret.returncode != 0:
        raise subprocess.CalledProcessError(ret.returncode, cmd_args, output=stdout_data, stderr=stderr_data)
    return ret

def silent_popen(*args, **kwargs):
    if sys.platform == "win32":
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | WIN_NO_WINDOW
    proc = subprocess.Popen(*args, **kwargs)
    _ACTIVE_SUBPROCESSES.add(proc)
    return proc

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_COOKIE_JAR = http.cookiejar.CookieJar()
_FILE_IO_LOCK = threading.RLock()
_WEBVIEW_CF_COOKIES = {}

def atomic_write_json(file_path, data_obj, indent=2):
    with _FILE_IO_LOCK:
        parent_dir = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(parent_dir, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=parent_dir, prefix='.tmp_revs_', suffix='.json')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data_obj, f, indent=indent, ensure_ascii=False)
            os.replace(tmp_path, file_path)
        except Exception:
            if os.path.exists(tmp_path):
                try: os.remove(tmp_path)
                except Exception: pass
            raise

def _decode_http_bytes(raw_bytes, content_encoding="", content_type=""):
    if not raw_bytes:
        return ""
    if isinstance(raw_bytes, str):
        return raw_bytes
    enc = (content_encoding or "").lower()
    try:
        if "gzip" in enc or raw_bytes[:2] == b"\x1f\x8b":
            raw_bytes = gzip.decompress(raw_bytes)
        elif "deflate" in enc:
            try:
                raw_bytes = zlib.decompress(raw_bytes)
            except Exception:
                raw_bytes = zlib.decompress(raw_bytes, -zlib.MAX_WBITS)
    except Exception:
        pass

    candidates = []
    m_cs = re.search(r"charset=([\w\-]+)", content_type or "", re.I)
    if m_cs:
        candidates.append(m_cs.group(1).strip())
    m_meta = re.search(br'<meta[^>]+charset=["\']?([\w\-]+)', raw_bytes[:4096], re.I)
    if m_meta:
        try:
            candidates.append(m_meta.group(1).decode("ascii", errors="ignore"))
        except Exception:
            pass
    candidates.extend(["utf-8-sig", "utf-8", "cp1254", "iso-8859-9", "windows-1252", "latin-1"])
    for c in candidates:
        try:
            return raw_bytes.decode(c)
        except Exception:
            continue
    return raw_bytes.decode("utf-8", errors="replace")

def _is_cloudflare_blocked(html_text):
    if not html_text:
        return True
    low = html_text[:4000].lower()
    if len(html_text.strip()) < 250 and ("403 forbidden" in low or "access denied" in low):
        return True
    if ("<title>just a moment...</title>" in low or "cf-browser-verification" in low or "challenge-platform" in low) and len(html_text) < 25000:
        return True
    return False

def _fetch_via_webview_dom(url, wait_seconds=3.5):
    """
    Eğer bir novel sitesi Cloudflare veya ağır JS koruması kullanıyorsa,
    doğrudan gerçek Edge Chromium WebView2 motoru üzerinden sayfayı yükleyip
    render edilmiş DOM HTML'ini çeker!
    """
    if webview is None or _MAIN_WIN is None:
        return "", url
    result_holder = {"html": "", "final_url": url, "done": False}
    temp_win = None
    try:
        temp_win = webview.create_window(
            title="Revs Novel Fetcher",
            url=url,
            width=900,
            height=700,
            hidden=True,
            frameless=True
        )
        start_t = time.time()
        while time.time() - start_t < wait_seconds + 5.0:
            time.sleep(0.6)
            try:
                cur_u = temp_win.get_current_url() or url
                # Varsa 'Tüm Bölümleri Göster' butonlarını tetikle
                temp_win.evaluate_js("""
                    (function(){
                        var btns = document.querySelectorAll('.chapter-readmore, .btn-reverse-order, #show-more-chapters, .show-more');
                        for(var i=0; i<btns.length; i++){
                            if(btns[i].id === 'show-more-chapters' || btns[i].classList.contains('chapter-readmore')){
                                try { btns[i].click(); } catch(e){}
                            }
                        }
                    })();
                """)
                dom_html = temp_win.evaluate_js("document.documentElement ? document.documentElement.outerHTML : ''")
                if dom_html and len(str(dom_html)) > 600 and not _is_cloudflare_blocked(str(dom_html)):
                    result_holder["html"] = str(dom_html)
                    result_holder["final_url"] = str(cur_u)
                    break
            except Exception:
                pass
    except Exception:
        pass
    finally:
        if temp_win is not None:
            try:
                temp_win.destroy()
            except Exception:
                pass
    return result_holder["html"], result_holder["final_url"]

def safe_http_request(url, timeout=22, extra_headers=None, post_data=None, use_webview_fallback=True):
    """
    5 Aşamalı Anti-Cloudflare ve Yönlendirme Takipli HTTP Motoru:
    1) curl_cffi (Chrome TLS Impersonation)
    2) cloudscraper (Cloudflare IUAM Solver)
    3) requests.Session
    4) urllib.request (SSL-Bypass + CookieJar + Redirect URL takibi)
    5) curl.exe -L -k + WebView2 Gerçek Tarayıcı DOM Fallback
    Döndürür: (html_text, final_url)
    """
    parsed_init = urllib.parse.urlparse(url)
    origin = f"{parsed_init.scheme}://{parsed_init.netloc}" if parsed_init.scheme and parsed_init.netloc else url
    headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": origin + "/",
        "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Upgrade-Insecure-Requests": "1"
    }
    if extra_headers:
        headers.update(extra_headers)

    # 1. AŞAMA: curl_cffi (Eğer yüklüyse Cloudflare TLS engelini %100 aşar)
    try:
        from curl_cffi import requests as cffi_requests
        if post_data is not None:
            r = cffi_requests.post(url, data=post_data, headers=headers, impersonate="chrome120", timeout=timeout, verify=False, allow_redirects=True)
        else:
            r = cffi_requests.get(url, headers=headers, impersonate="chrome120", timeout=timeout, verify=False, allow_redirects=True)
        txt = r.text or _decode_http_bytes(r.content, "", r.headers.get("content-type", ""))
        if txt and not _is_cloudflare_blocked(txt):
            return txt, str(r.url or url)
    except Exception:
        pass

    # 2. AŞAMA: cloudscraper
    try:
        import cloudscraper
        scraper = cloudscraper.create_scraper(browser={"browser": "chrome", "platform": "windows", "mobile": False})
        if post_data is not None:
            r = scraper.post(url, data=post_data, headers=headers, timeout=timeout, allow_redirects=True)
        else:
            r = scraper.get(url, headers=headers, timeout=timeout, allow_redirects=True)
        txt = r.text or _decode_http_bytes(r.content, "", r.headers.get("content-type", ""))
        if txt and not _is_cloudflare_blocked(txt):
            return txt, str(r.url or url)
    except Exception:
        pass

    # 3. AŞAMA: requests
    try:
        import requests
        with requests.Session() as sess:
            sess.verify = False
            if post_data is not None:
                r = sess.post(url, data=post_data, headers=headers, timeout=timeout, allow_redirects=True)
            else:
                r = sess.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            txt = _decode_http_bytes(r.content, "", r.headers.get("content-type", ""))
            if txt and not _is_cloudflare_blocked(txt):
                return txt, str(r.url or url)
    except Exception:
        pass

    # 4. AŞAMA: urllib.request (SSL CERT_NONE + CookieJar + Redirect Takibi)
    best_txt = ""
    final_u = url
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx),
            urllib.request.HTTPCookieProcessor(_COOKIE_JAR)
        )
        req_headers = dict(headers)
        req_headers["Accept-Encoding"] = "gzip, deflate"
        data_bytes = None
        if post_data is not None:
            if isinstance(post_data, dict):
                data_bytes = urllib.parse.urlencode(post_data).encode("utf-8")
            elif isinstance(post_data, str):
                data_bytes = post_data.encode("utf-8")
            else:
                data_bytes = post_data
        req = urllib.request.Request(url, data=data_bytes, headers=req_headers)
        with opener.open(req, timeout=timeout) as resp:
            final_u = resp.geturl() or url
            raw = resp.read()
            c_enc = resp.headers.get("Content-Encoding", "")
            c_type = resp.headers.get("Content-Type", "")
            txt = _decode_http_bytes(raw, c_enc, c_type)
            if txt:
                best_txt = txt
                if not _is_cloudflare_blocked(txt):
                    return txt, final_u
    except Exception:
        pass

    # 5. AŞAMA: Windows yerleşik curl.exe (-L yönlendirme ve --write-out effective_url ile)
    try:
        curl_bin = shutil.which("curl.exe") or shutil.which("curl") or (
            r"C:\Windows\System32\curl.exe" if sys.platform == "win32" else None
        )
        if curl_bin and (os.path.exists(curl_bin) or shutil.which(curl_bin)):
            cmd = [
                curl_bin, "-L", "-k", "--silent", "--compressed",
                "--connect-timeout", "12", "--max-time", str(timeout),
                "-A", headers["User-Agent"],
                "-e", origin + "/"
            ]
            if post_data is not None:
                cmd.extend(["-X", "POST"])
                if isinstance(post_data, dict):
                    cmd.extend(["-d", urllib.parse.urlencode(post_data)])
            cmd.append(url)
            res = silent_run(cmd, capture_output=True, timeout=timeout + 8)
            if res.returncode == 0 and res.stdout:
                txt = _decode_http_bytes(res.stdout)
                if txt:
                    best_txt = txt
                    if not _is_cloudflare_blocked(txt):
                        return txt, final_u
    except Exception:
        pass

    # 6. AŞAMA: WebView2 Canlı Tarayıcı DOM Fallback (Cloudflare veya JS SPA siteler için)
    if use_webview_fallback and post_data is None:
        wv_html, wv_url = _fetch_via_webview_dom(url)
        if wv_html and len(wv_html) > len(best_txt):
            return wv_html, wv_url

    return best_txt, final_u

def safe_http_get_text(url, timeout=22, extra_headers=None, post_data=None):
    txt, _ = safe_http_request(url, timeout=timeout, extra_headers=extra_headers, post_data=post_data)
    return txt

def _is_image_data(b):
    if not b or len(b) < 64:
        return False
    return (
        b.startswith(b"\xff\xd8")  # JPEG
        or b.startswith(b"\x89PNG")  # PNG
        or b.startswith(b"GIF8")     # GIF
        or (b.startswith(b"RIFF") and b"WEBP" in b[:16])  # WEBP
        or b.startswith(b"<svg") or b"<svg" in b[:128]  # SVG
    )

def safe_download_file(url, dst_path, timeout=45):
    if not url or not url.startswith(("http://", "https://")):
        return False
    try:
        p_u = urllib.parse.urlparse(url)
        dom_ref = f"{p_u.scheme}://{p_u.netloc}/"
    except Exception:
        dom_ref = url
    headers = {"User-Agent": DEFAULT_USER_AGENT, "Referer": dom_ref}
    
    # 0. Hızlı ve doğrudan requests.get ile dene (en hızlı, CDN/Cloudflare engellerini aşar)
    try:
        import requests
        r = requests.get(url, headers=headers, timeout=min(timeout, 8), verify=False)
        if r.status_code == 200 and _is_image_data(r.content):
            with open(dst_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception:
        pass

    # 1. Cloudscraper ile dene
    try:
        import cloudscraper
        scraper = cloudscraper.create_scraper()
        r = scraper.get(url, headers=headers, timeout=min(timeout, 20))
        if r.status_code == 200 and _is_image_data(r.content):
            with open(dst_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception:
        pass

    # 2. curl_cffi ile dene
    try:
        from curl_cffi import requests as cffi_requests
        r = cffi_requests.get(url, headers=headers, impersonate="chrome120", timeout=timeout, verify=False)
        if r.status_code == 200 and _is_image_data(r.content):
            with open(dst_path, "wb") as f:
                f.write(r.content)
            return True
    except Exception:
        pass

    # 3. urllib ile dene
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = resp.read()
            if _is_image_data(data):
                with open(dst_path, "wb") as out_f:
                    out_f.write(data)
                return True
    except Exception:
        pass

    # 4. curl.exe ile dene
    try:
        curl_bin = shutil.which("curl.exe") or shutil.which("curl") or (
            r"C:\Windows\System32\curl.exe" if sys.platform == "win32" else None
        )
        if curl_bin and (os.path.exists(curl_bin) or shutil.which(curl_bin)):
            res = silent_run(
                [curl_bin, "-L", "-k", "--silent", "--connect-timeout", "12", "--max-time", str(timeout), "-A", DEFAULT_USER_AGENT, "-o", dst_path, url],
                capture_output=True, timeout=timeout + 8
            )
            if res.returncode == 0 and os.path.isfile(dst_path):
                with open(dst_path, "rb") as f:
                    head = f.read(64)
                if _is_image_data(head):
                    return True
                else:
                    try:
                        os.remove(dst_path)
                    except Exception:
                        pass
    except Exception:
        pass

    if os.path.isfile(dst_path):
        try:
            with open(dst_path, "rb") as f:
                head = f.read(64)
            if not _is_image_data(head):
                os.remove(dst_path)
        except Exception:
            pass
    return False

if __name__ == "__main__":
    multiprocessing.freeze_support()

try:
    import webview
except ImportError:
    webview = None

# ==================== KLASÖR VE KONFİGÜRASYON YAPISI ====================
APP_ID = "revs_novel_studio"
APP_NAME = "Revs Novel Studio"
APP_VERSION = "0.9.2"
APP_TITLE = "Revs Novel Studio v0.9.2 — Master Edition"

# Modüler 3 katmanlı kazıyıcı motorunu kaydet (AO3, Royal Road, ScribbleHub, WP/Madara, XenForo, Generic v2)
try:
    import scrapers as _scrapers_pkg
    _scrapers_pkg.default_http_client.register_webview_fetcher(_fetch_via_webview_dom)
except Exception:
    _scrapers_pkg = None

USER_PROFILE = os.environ.get("USERPROFILE", os.path.expanduser("~"))
PROGRAM_FILES_ROOT = os.environ.get("ProgramFiles", r"C:\Program Files")
PROGRAM_DATA_ROOT = os.environ.get("ProgramData", r"C:\ProgramData")
REVS_PROGRAMDATA_ROOT = os.path.join(PROGRAM_DATA_ROOT, "Revs")
REVS_ECOSYSTEM_PREFS_FILE = os.path.join(REVS_PROGRAMDATA_ROOT, "ecosystem_prefs.json")
INSTALLED_DATA_DIR = os.path.join(REVS_PROGRAMDATA_ROOT, "NovelStudio")
INSTALLED_MANIFEST_FILE = os.path.join(REVS_PROGRAMDATA_ROOT, "installed", "revs_novel_studio.json")
INSTALLED_APP_DIR = os.path.join(PROGRAM_FILES_ROOT, "Revs", "Revs_Novel_Studio")
DEFAULT_INSTALLED_LIBRARY_DIR = r"C:\Revs_Library\Novels"

DEFAULT_SETTINGS = {
    "language": "auto",
    "translation_target_lang": "Türkçe",
    "theme": "purple",
    "bg_style": "aurora",
    "gemini_model": "gemini-flash-lite-latest",
    "cli_model": "auto",
    "cli_effort": "",
}


def resolve_effective_language(lang_pref="auto"):
    """
    Revs Ekosistemi ortak arayüz dili çözümleyici:
    - 'tr' veya 'en' doğrudan döner.
    - 'auto' modunda önce REVS_ECOSYSTEM_PREFS_FILE (C:\\ProgramData\\Revs\\ecosystem_prefs.json)
      içindeki effective_language alanına bakar; yoksa Windows UI dilini
      (GetUserDefaultUILanguage(), lcid & 0x3FF == 0x1F -> 'tr', aksi hâlde 'en') algılar.
    """
    pref = str(lang_pref or "auto").strip().lower()
    if pref in ("tr", "en"):
        return pref

    prefs_path = REVS_ECOSYSTEM_PREFS_FILE
    if prefs_path and os.path.isfile(prefs_path):
        try:
            with open(prefs_path, "r", encoding="utf-8") as pf:
                pdata = json.load(pf)
            if isinstance(pdata, dict):
                eff = str(pdata.get("effective_language") or "").strip().lower()
                if eff in ("tr", "en"):
                    return eff
        except Exception:
            pass

    if sys.platform == "win32":
        try:
            import ctypes
            lcid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            return "tr" if (lcid & 0x3FF) == 0x1F else "en"
        except Exception:
            pass

    try:
        import locale
        loc = (locale.getlocale()[0] or "").lower()
        if loc.startswith("tr"):
            return "tr"
    except Exception:
        pass
    return "en"


def is_turkish_target(target_lang):
    """Hedef çeviri dili Türkçe ise True döner (Katman 1 altın standart koruması)."""
    val = str(target_lang or "").strip().lower()
    return val in ("türkçe", "turkce", "turkish", "tr", "tr-tr")


def is_original_target(target_lang):
    """Hedef dil 'original' (çeviri kapalı / orijinal geçiş) ise True döner."""
    val = str(target_lang or "").strip().lower()
    return val in ("original", "orig", "orijinal", "off", "none", "disabled")


_KNOWN_TARGET_LANG_META = {
    "tr": ("tr", "Türkçe", "tr", ""),
    "türkçe": ("tr", "Türkçe", "tr", ""),
    "turkce": ("tr", "Türkçe", "tr", ""),
    "turkish": ("tr", "Türkçe", "tr", ""),
    "en": ("en", "English", "en", "english"),
    "english": ("en", "English", "en", "english"),
    "ingilizce": ("en", "English", "en", "english"),
    "de": ("deutsch", "Deutsch", "de", "deutsch"),
    "deutsch": ("deutsch", "Deutsch", "de", "deutsch"),
    "german": ("deutsch", "Deutsch", "de", "deutsch"),
    "almanca": ("deutsch", "Deutsch", "de", "deutsch"),
    "es": ("espanol", "Español", "es", "espanol"),
    "español": ("espanol", "Español", "es", "espanol"),
    "espanol": ("espanol", "Español", "es", "espanol"),
    "spanish": ("espanol", "Español", "es", "espanol"),
    "ispanyolca": ("espanol", "Español", "es", "espanol"),
    "fr": ("francais", "Français", "fr", "francais"),
    "français": ("francais", "Français", "fr", "francais"),
    "francais": ("francais", "Français", "fr", "francais"),
    "french": ("francais", "Français", "fr", "francais"),
    "fransızca": ("francais", "Français", "fr", "francais"),
    "fransizca": ("francais", "Français", "fr", "francais"),
    "ru": ("russian", "Русский", "ru", "russian"),
    "русский": ("russian", "Русский", "ru", "russian"),
    "russian": ("russian", "Русский", "ru", "russian"),
    "rusça": ("russian", "Русский", "ru", "russian"),
    "rusca": ("russian", "Русский", "ru", "russian"),
    "it": ("italiano", "Italiano", "it", "italiano"),
    "italiano": ("italiano", "Italiano", "it", "italiano"),
    "italian": ("italiano", "Italiano", "it", "italiano"),
    "pt": ("portugues", "Português", "pt", "portugues"),
    "português": ("portugues", "Português", "pt", "portugues"),
    "portugues": ("portugues", "Português", "pt", "portugues"),
    "portuguese": ("portugues", "Português", "pt", "portugues"),
    "pl": ("polski", "Polski", "pl", "polski"),
    "polski": ("polski", "Polski", "pl", "polski"),
    "polish": ("polski", "Polski", "pl", "polski"),
    "ja": ("japanese", "日本語", "ja", "japanese"),
    "日本語": ("japanese", "日本語", "ja", "japanese"),
    "japanese": ("japanese", "日本語", "ja", "japanese"),
    "ko": ("korean", "한국어", "ko", "korean"),
    "한국어": ("korean", "한국어", "ko", "korean"),
    "korean": ("korean", "한국어", "ko", "korean"),
    "zh": ("chinese", "中文", "zh", "chinese"),
    "中文": ("chinese", "中文", "zh", "chinese"),
    "chinese": ("chinese", "中文", "zh", "chinese"),
}


def resolve_target_lang_info(target_lang):
    """
    Herhangi bir hazır veya serbest hedef dili (örn. 'Türkçe', 'English', 'Deutsch', 'Italiano', '日本語', 'original')
    tutarlı biçimde çözümler:
    Döndürür: {key, label, iso_code, glossary_file, is_turkish, is_original}
    """
    raw = str(target_lang or "Türkçe").strip()
    if not raw:
        raw = "Türkçe"
    low = raw.lower()
    if is_original_target(low):
        return {
            "key": "orig",
            "label": "original",
            "iso_code": "orig",
            "glossary_file": "glossary.json",
            "is_turkish": False,
            "is_original": True,
        }
    if low in _KNOWN_TARGET_LANG_META:
        key, label, iso_code, gloss_slug = _KNOWN_TARGET_LANG_META[low]
        is_tr = (key == "tr")
        g_file = "glossary.json" if is_tr else f"glossary_{gloss_slug}.json"
        return {
            "key": key,
            "label": label,
            "iso_code": iso_code,
            "glossary_file": g_file,
            "is_turkish": is_tr,
            "is_original": False,
        }
    # Serbest özel dil adı (ör. "Nederlands", "Svenska", "العربية")
    ascii_slug = sanitize_slug(raw, default_fallback="")
    if not ascii_slug or ascii_slug == "novel":
        ascii_slug = "lang_" + hashlib.md5(low.encode("utf-8")).hexdigest()[:8]
    return {
        "key": ascii_slug,
        "label": raw,
        "iso_code": ascii_slug[:2] if len(ascii_slug) == 2 else ascii_slug,
        "glossary_file": f"glossary_{ascii_slug}.json",
        "is_turkish": False,
        "is_original": False,
    }

def _detect_installed_mode():
    """Kurulu mod tespiti: C:\\Program Files\\Revs\\Revs_Novel_Studio, installed_mode.flag veya kurulu manifest."""
    try:
        runtime_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
        if os.path.isfile(os.path.join(runtime_dir, "installed_mode.flag")):
            return True
        if os.path.normcase(runtime_dir).startswith(os.path.normcase(INSTALLED_APP_DIR)):
            return True
        if getattr(sys, "frozen", False) and os.path.isfile(INSTALLED_MANIFEST_FILE):
            return True
    except Exception:
        pass
    return False

def _read_installed_manifest():
    try:
        if os.path.isfile(INSTALLED_MANIFEST_FILE):
            with open(INSTALLED_MANIFEST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {}

def _is_temp_isolated_profile():
    try:
        tmp_base = os.path.normcase(os.path.abspath(os.environ.get("TEMP", "") or os.environ.get("TMP", "") or ""))
        up_abs = os.path.normcase(os.path.abspath(USER_PROFILE))
        return bool(tmp_base and up_abs.startswith(tmp_base))
    except Exception:
        return False

IS_INSTALLED_MODE = _detect_installed_mode()
_MANIFEST_DATA = _read_installed_manifest() if IS_INSTALLED_MODE else {}

def _resolve_default_library_dir():
    if IS_INSTALLED_MODE:
        m_lib = str(_MANIFEST_DATA.get("library_dir") or "").strip()
        if m_lib:
            return m_lib
        return DEFAULT_INSTALLED_LIBRARY_DIR
    return os.path.join(USER_PROFILE, "Revs_Novel_Library")

DEFAULT_LIBRARY_DIR = _resolve_default_library_dir()

def find_desktop_drive_folder():
    desktop_candidates = [
        os.path.join(USER_PROFILE, "Desktop"),
        os.path.join(USER_PROFILE, "OneDrive", "Desktop"),
        os.path.join(USER_PROFILE, "Masaüstü"),
        os.path.join(USER_PROFILE, "OneDrive", "Masaüstü"),
    ]
    folder_names = ["bağlı drive", "Bagli Drive", "Bağlı Drive", "bagli drive", "Drive", "Google Drive"]
    for d_root in desktop_candidates:
        if os.path.isdir(d_root):
            for fname in folder_names:
                cand = os.path.join(d_root, fname)
                if os.path.isdir(cand):
                    return cand
            try:
                for entry in os.listdir(d_root):
                    full_p = os.path.join(d_root, entry)
                    if os.path.isdir(full_p) and "drive" in entry.lower():
                        return full_p
            except Exception:
                pass
    for d_root in desktop_candidates:
        if os.path.isdir(d_root):
            return os.path.join(d_root, "bağlı drive")
    return os.path.join(USER_PROFILE, "Desktop", "bağlı drive")

def sanitize_slug(name, default_fallback="novel"):
    if not name:
        return default_fallback
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU-")
    cleaned = str(name).translate(tr_map)
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', cleaned)
    cleaned = re.sub(r'[^a-zA-Z0-9_\-\.]', '-', cleaned)
    cleaned = re.sub(r'-+', '-', cleaned).strip('-. ')
    if not cleaned:
        return default_fallback
    return cleaned[:90].lower()

def normalize_host(netloc):
    h = (netloc or "").lower().strip()
    if h.startswith("www."):
        h = h[4:]
    return h

def is_same_site(netloc_a, netloc_b):
    ha = normalize_host(netloc_a)
    hb = normalize_host(netloc_b)
    if not ha or not hb:
        return True
    return ha == hb or ha.endswith("." + hb) or hb.endswith("." + ha)

def ensure_library_directories(base_dir=None):
    target = (base_dir or DEFAULT_LIBRARY_DIR).strip()
    if not target:
        target = DEFAULT_LIBRARY_DIR
    try:
        os.makedirs(target, exist_ok=True)
        for sub in ("Novels", "Covers", "Exports", "Backups"):
            os.makedirs(os.path.join(target, sub), exist_ok=True)
        return target
    except Exception:
        os.makedirs(DEFAULT_LIBRARY_DIR, exist_ok=True)
        for sub in ("Novels", "Covers", "Exports", "Backups"):
            os.makedirs(os.path.join(DEFAULT_LIBRARY_DIR, sub), exist_ok=True)
        return DEFAULT_LIBRARY_DIR

if "--health-check" not in sys.argv:
    ensure_library_directories(DEFAULT_LIBRARY_DIR)

LEGACY_APPDATA_CONFIG_DIR = os.path.join(os.environ.get("APPDATA", USER_PROFILE), "RevsNovelStudio")
_RUNTIME_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
LEGACY_LOCAL_DATA_DIR = os.path.join(_RUNTIME_DIR, "data")

if IS_INSTALLED_MODE:
    CONFIG_DIR = INSTALLED_DATA_DIR
else:
    CONFIG_DIR = LEGACY_APPDATA_CONFIG_DIR

try:
    os.makedirs(CONFIG_DIR, exist_ok=True)
except Exception:
    CONFIG_DIR = LEGACY_APPDATA_CONFIG_DIR
    os.makedirs(CONFIG_DIR, exist_ok=True)

def _migrate_legacy_settings_to_programdata():
    """Kurulu modda C:\\ProgramData\\Revs\\NovelStudio\\settings.json yoksa eski %APPDATA% ve data/ dosyalarını silmeden kopyalar."""
    if not IS_INSTALLED_MODE or "--health-check" in sys.argv:
        return
    try:
        dst_settings = os.path.join(CONFIG_DIR, "settings.json")
        if os.path.isfile(dst_settings):
            return
        candidate_dirs = [LEGACY_APPDATA_CONFIG_DIR, LEGACY_LOCAL_DATA_DIR]
        migrate_files = (
            "settings.json",
            "bookmarks.json",
            "reading_history.json",
            "daily_quota_usage.json",
            "quota_cooldowns.json",
            "translation_telemetry.jsonl",
        )
        for src_dir in candidate_dirs:
            if not src_dir or not os.path.isdir(src_dir):
                continue
            if os.path.normcase(os.path.abspath(src_dir)) == os.path.normcase(os.path.abspath(CONFIG_DIR)):
                continue
            for fname in migrate_files:
                src_f = os.path.join(src_dir, fname)
                dst_f = os.path.join(CONFIG_DIR, fname)
                if os.path.isfile(src_f) and not os.path.isfile(dst_f):
                    try:
                        shutil.copy2(src_f, dst_f)
                    except Exception:
                        pass
    except Exception:
        pass

_migrate_legacy_settings_to_programdata()

WEBVIEW_DATA_DIR = os.path.join(CONFIG_DIR, "WebView2_Data")
if "--health-check" not in sys.argv:
    try:
        os.makedirs(WEBVIEW_DATA_DIR, exist_ok=True)
    except Exception:
        pass
if sys.platform == "win32":
    os.environ["WEBVIEW2_USER_DATA_FOLDER"] = WEBVIEW_DATA_DIR

if IS_INSTALLED_MODE or getattr(sys, "frozen", False):
    APP_DATA_STORAGE_DIR = CONFIG_DIR
else:
    APP_DATA_STORAGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

INSTANCE_LOCK_FILE = os.path.join(CONFIG_DIR, "instance.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
BOOKMARKS_FILE = os.path.join(CONFIG_DIR, "bookmarks.json")
READING_HISTORY_FILE = os.path.join(CONFIG_DIR, "reading_history.json")
QUOTA_COOLDOWNS_FILE = os.path.join(APP_DATA_STORAGE_DIR, "quota_cooldowns.json")
TRANSLATION_DETAILED_LOG_FILE = os.path.join(APP_DATA_STORAGE_DIR, "translation_detailed.log")
TRANSLATION_TELEMETRY_JSONL_FILE = os.path.join(APP_DATA_STORAGE_DIR, "translation_telemetry.jsonl")
DAILY_QUOTA_USAGE_FILE = os.path.join(APP_DATA_STORAGE_DIR, "daily_quota_usage.json")

SERVER_PORT = 0
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(BASE_DIR, "web")
MOBILE_DIR = os.path.join(BASE_DIR, "mobile")
_APP_API_REF = None
_MAIN_WIN = None
_LOCAL_HTTP_SERVER = None
_LIB_CACHE = {"ts": 0.0, "dir": "", "data": None}
_DETAILS_CACHE = {}

THEME_BG_COLORS = {
    "oled": "#000000",
    "amoled": "#000000",
    "light": "#F8F9FA",
    "sepia": "#FBF0D9",
    "cyan": "#081018",
    "emerald": "#06120E",
    "purple": "#0C0A14",
}

def get_theme_bg_color(theme_name):
    t = str(theme_name or "purple").strip().lower()
    return THEME_BG_COLORS.get(t, "#0C0A14")

def _read_saved_settings_fast():
    """İlk kare tema, dil ve açılış önyüklemesi için settings.json dosyasını <2ms hızla okur."""
    base = {
        "language": DEFAULT_SETTINGS.get("language", "auto"),
        "translation_target_lang": DEFAULT_SETTINGS.get("translation_target_lang", "Türkçe"),
        "theme": "purple",
        "bg_style": "aurora",
        "bg_opacity": 22,
        "bg_blur": 4,
        "reader_theme": "app-theme",
        "gemini_model": "gemini-flash-lite-latest",
        "cli_model": "auto",
        "cli_effort": "",
    }
    if _APP_API_REF is not None and isinstance(getattr(_APP_API_REF, "_settings", None), dict):
        try:
            base.update(_APP_API_REF.get_settings())
        except Exception:
            base.update(_APP_API_REF._settings)
    try:
        if os.path.isfile(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                base.update(raw)
    except Exception:
        pass
    base["language"] = str(base.get("language") or "auto").strip().lower()
    if base["language"] not in ("auto", "tr", "en"):
        base["language"] = "auto"
    base["effective_language"] = resolve_effective_language(base["language"])
    if not str(base.get("translation_target_lang") or "").strip():
        base["translation_target_lang"] = "Türkçe"
    return base

_EXPLORE_COVER_CACHE = {}
try:
    from explore_covers_data import EXPLORE_COVERS_BASE64
    if isinstance(EXPLORE_COVERS_BASE64, dict):
        _EXPLORE_COVER_CACHE.update(EXPLORE_COVERS_BASE64)
except Exception:
    pass

def get_explore_cover_data_uri(filename_or_id):
    """
    web/explore_covers/ altındaki kapak görselini base64 data URI (data:image/jpeg;base64,...)
    olarak önbellekten veya diskten üretir. Ağ gecikmesi, HTTP 404 veya PyInstaller yol hatalarından
    bağımsız olarak %100 yüklenir.
    """
    if not filename_or_id:
        return ""
    clean = str(filename_or_id).strip().replace("\\", "/")
    if clean.startswith("data:image/"):
        return clean
    fname = os.path.basename(clean).lower()
    stem = os.path.splitext(fname)[0]
    if fname in _EXPLORE_COVER_CACHE and _EXPLORE_COVER_CACHE[fname]:
        return _EXPLORE_COVER_CACHE[fname]
    if stem in _EXPLORE_COVER_CACHE and _EXPLORE_COVER_CACHE[stem]:
        return _EXPLORE_COVER_CACHE[stem]
    if not fname.endswith((".jpg", ".jpeg", ".png", ".webp")):
        fname += ".jpg"
    if fname in _EXPLORE_COVER_CACHE and _EXPLORE_COVER_CACHE[fname]:
        return _EXPLORE_COVER_CACHE[fname]

    meipass = getattr(sys, "_MEIPASS", "")
    cand_dirs = [
        os.path.join(WEB_DIR, "explore_covers"),
        os.path.join(BASE_DIR, "web", "explore_covers"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "explore_covers"),
        os.path.join(os.getcwd(), "web", "explore_covers"),
        os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "web", "explore_covers"),
        os.path.join(meipass, "web", "explore_covers") if meipass else "",
        os.path.join(meipass, "explore_covers") if meipass else "",
    ]
    for cdir in cand_dirs:
        if not cdir or not os.path.isdir(cdir):
            continue
        fp = os.path.join(cdir, fname)
        if os.path.isfile(fp) and os.path.getsize(fp) > 0:
            try:
                ext = os.path.splitext(fp)[1].lower()
                mime = "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
                with open(fp, "rb") as f:
                    raw_b = f.read()
                b64 = base64.b64encode(raw_b).decode("ascii")
                uri = f"data:{mime};base64,{b64}"
                _EXPLORE_COVER_CACHE[fname] = uri
                stem = os.path.splitext(fname)[0]
                _EXPLORE_COVER_CACHE[stem] = uri
                return uri
            except Exception:
                pass
    return ""

def invalidate_library_cache():
    _LIB_CACHE["ts"] = 0.0
    _LIB_CACHE["data"] = None
    _DETAILS_CACHE.clear()


# ==================== DERİN AĞAÇ TABANLI (TAG-BALANCED) HTML & BÖLÜM AYRIŞTIRICI ====================
class _DeepNovelDOMParser(HTMLParser):
    """
    Hem sayfa linklerini, <select><option> bölüm listelerini, meta etiketlerini
    hem de iç içe <div> derinliğini bozmadan bölüm paragraflarını çıkaran
    sıfır-bağımlılıklı derin DOM ayrıştırıcı.
    """
    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
    SKIP_CONTENT_TAGS = {"head", "title", "script", "style", "noscript", "svg", "iframe", "form", "nav", "header", "footer", "aside", "button", "select"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self._in_title = False
        self.meta = {}
        self.links = []
        self.options = []
        self.images = []
        self.post_id = ""
        self.novel_id_attr = ""

        self._cur_a = None
        self._cur_opt = None
        self._container_stack = []

        # Bölüm metni çıkarma için blok/paragraf takibi
        self._skip_depth = 0
        self._junk_div_depth = 0
        self.blocks = []
        self._cur_block_chars = []
        self._cur_block_in_container_score = 0
        self._target_container_depth = 0

    def _is_junk_attrs(self, tag, attr_dict):
        if tag in self.SKIP_CONTENT_TAGS:
            return True
        cls_id = f"{attr_dict.get('class', '')} {attr_dict.get('id', '')}".lower()
        junk_words = (
            "sharedaddy", "jp-relatedposts", "wp-post-navigation", "comments-area",
            "comment-respond", "disqus", "social-share", "code-block", "ai-viewports",
            "google-auto-placed", "adsense", "ads", "advert", "popup", "c-breadcrumb",
            "nav-links", "post-Bottom", "chapter-nav", "chr-nav"
        )
        return any(w in cls_id for w in junk_words)

    def _is_target_prose_container(self, tag, attr_dict):
        cls_id = f"{attr_dict.get('class', '')} {attr_dict.get('id', '')}".lower()
        target_words = (
            "chapter-content", "reading-content", "text-left", "chr-c", "chr-content",
            "epcontent", "entry-content", "novel-content", "chapter-body", "chapter-inner",
            "read-content", "box-chap", "chapter_body", "content-inner", "chapter-text"
        )
        if any(w in cls_id for w in target_words):
            return True
        if tag in ("article", "main"):
            return True
        return False

    def _is_chapter_list_container(self, tag, attr_dict):
        cls_id = f"{attr_dict.get('class', '')} {attr_dict.get('id', '')}".lower()
        list_words = (
            "chapterlist", "eplister", "wp-manga-chapter", "list-chapter", "chapter-list",
            "main-version-chap", "volume-chapters", "chapters", "lchx", "eph-num",
            "page-content-listing", "ul-list5", "list_chapter"
        )
        return any(w in cls_id for w in list_words)

    def _flush_block(self):
        txt = "".join(self._cur_block_chars)
        txt = re.sub(r"\s+", " ", txt).strip()
        self._cur_block_chars = []
        if txt:
            self.blocks.append({
                "text": txt,
                "in_target": self._target_container_depth > 0
            })

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attr_dict = {k.lower(): (v or "") for k, v in attrs}

        # Post ID / Novel ID yakala (Madara & NovelFull AJAX için)
        for k in ("data-id", "data-post-id", "data-manga-id", "data-novel-id"):
            if attr_dict.get(k, "").isdigit() and not self.post_id:
                self.post_id = attr_dict[k]
                self.novel_id_attr = attr_dict[k]
        if t == "input" and attr_dict.get("class", "").find("rating-post-id") != -1:
            if attr_dict.get("value", "").isdigit():
                self.post_id = attr_dict["value"]
        if t == "link" and attr_dict.get("rel", "") == "shortlink":
            m_p = re.search(r"\?p=(\d+)", attr_dict.get("href", ""))
            if m_p:
                self.post_id = m_p.group(1)

        if t == "title":
            self._in_title = True
        elif t == "meta":
            prop = attr_dict.get("property", "").lower() or attr_dict.get("name", "").lower()
            content = attr_dict.get("content", "")
            if prop and content:
                self.meta[prop] = content
        elif t == "img":
            src = (
                attr_dict.get("data-src")
                or attr_dict.get("data-lazy-src")
                or attr_dict.get("data-cfsrc")
                or attr_dict.get("src")
                or ""
            ).strip()
            if src and not src.startswith("data:image/svg"):
                self.images.append((src, attr_dict.get("alt", ""), attr_dict.get("class", "")))

        in_ch_box = any(c.get("is_ch_box") for c in self._container_stack)
        is_ch_box_here = self._is_chapter_list_container(t, attr_dict)

        if t not in self.VOID_TAGS:
            is_junk = self._is_junk_attrs(t, attr_dict)
            is_target = self._is_target_prose_container(t, attr_dict)
            self._container_stack.append({
                "tag": t,
                "is_junk": is_junk,
                "is_target": is_target,
                "is_ch_box": in_ch_box or is_ch_box_here,
                "attrs": attr_dict
            })
            if is_junk:
                self._junk_div_depth += 1
            if is_target:
                self._target_container_depth += 1

        if t == "a":
            href = attr_dict.get("href", "").strip()
            if href:
                self._cur_a = {
                    "href": href,
                    "title": attr_dict.get("title", ""),
                    "class": attr_dict.get("class", ""),
                    "id": attr_dict.get("id", ""),
                    "in_ch_box": in_ch_box or is_ch_box_here,
                    "text_parts": []
                }
        elif t == "option":
            val = attr_dict.get("value", "").strip() or attr_dict.get("data-redirect", "").strip()
            if val:
                self._cur_opt = {"value": val, "text_parts": []}

        if t in ("p", "div", "h1", "h2", "h3", "h4", "li", "blockquote", "section", "article", "tr"):
            self._flush_block()
        elif t == "br":
            # Tek bir <br> cümle ortasında olabileceğinden hemen paragraf bölmeyip satır içi boşluk/ayraç ekle.
            # Ardışık iki <br> varsa veya blok zaten sonlandıysa yeni paragraf başlat.
            if self._cur_block_chars and self._cur_block_chars[-1] == "\n":
                self._flush_block()
            else:
                self._cur_block_chars.append("\n")

    def handle_endtag(self, tag):
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "a" and self._cur_a is not None:
            txt = " ".join("".join(self._cur_a["text_parts"]).split()).strip()
            self._cur_a["text"] = txt
            del self._cur_a["text_parts"]
            self.links.append(self._cur_a)
            self._cur_a = None
        elif t == "option" and self._cur_opt is not None:
            txt = " ".join("".join(self._cur_opt["text_parts"]).split()).strip()
            self._cur_opt["text"] = txt
            del self._cur_opt["text_parts"]
            self.options.append(self._cur_opt)
            self._cur_opt = None

        if t in ("p", "div", "h1", "h2", "h3", "h4", "li", "blockquote", "section", "article", "tr"):
            self._flush_block()

        if t not in self.VOID_TAGS and self._container_stack:
            # En üstten eşleşen etiketi bul ve çıkar
            for idx in range(len(self._container_stack) - 1, -1, -1):
                if self._container_stack[idx]["tag"] == t:
                    popped = self._container_stack.pop(idx)
                    if popped["is_junk"]:
                        self._junk_div_depth = max(0, self._junk_div_depth - 1)
                    if popped["is_target"]:
                        self._target_container_depth = max(0, self._target_container_depth - 1)
                    break

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._cur_a is not None:
            self._cur_a["text_parts"].append(data)
        if self._cur_opt is not None:
            self._cur_opt["text_parts"].append(data)
        if self._junk_div_depth == 0:
            self._cur_block_chars.append(data)


class NovelScraperEngine:
    """
    Novel sitelerinden (Türkçe & Global: Madara WP, MangaStream/LightNovel WP, NovelFull,
    FreeWebNovel, NovelBin, RoyalRoad, WebNovel, NovelOku, EpikNovel, TRNovel, TurkceLightNovels,
    BoxNovel, ReadLightNovel vb.) reklamsız bölüm listesi ve saf okuma metni çıkaran motor.
    """

    JUNK_LINE_PATTERNS = [
        r"(?i)^\s*(?:reklam|advertisement|sponsored|google ads|patreon|discord sunucumuza|çevirmen notu:\s*reklam)\s*$",
        r"(?i)bu bölüm .*? adresinden çalınmıştır",
        r"(?i)^\s*(?:prev\s*chapter|next\s*chapter|önceki\s*bölüm|sonraki\s*bölüm|içindekiler|all\s*chapters|bölüm\s*listesi)\s*$",
        r"(?i)^\s*(?:prev(?:ious)?|önceki|sonraki|next)\s*(?:ch(?:apter|\.)?|bölüm)?\s*\d*\s*(?:prev(?:ious)?|önceki|sonraki|next)?\s*$",
        r"(?i)(?:prev(?:ious)?|önceki)\s*(?:ch(?:apter|\.)?|bölüm)?\s*\d+\s*(?:next|sonraki)",
        r"(?i)^\s*(?:prev(?:ious)?|next)\s+ch(?:\.|\s*apter)?\s*\d+\s*(?:next|prev(?:ious)?)?\s*$",
        r"(?i)^\s*(?:prev(?:ious)?|önceki|geri)\s*[\|/\-•«»]+\s*(?:(?:ch(?:apter|\.)?|bölüm)\s*\d+\s*[\|/\-•«»]+\s*)?(?:next|sonraki|ileri)\s*$",
        r"(?i)^\s*(?:ana\s*sayfa|home|index|anasayfa)\s*(?:[\|/\-•«»]+\s*)?(?:(?:ch(?:apter|\.)?|bölüm)\s*\d+)?\s*(?:[\|/\-•«»]+\s*)?(?:next|sonraki|ileri|prev|önceki)?\s*$",
        r"(?i)^\s*(?:ana\s*sayfa|home|anasayfa|index)\b.*?\b(?:bölüm|chapter)\b.*?\b(?:sonraki|next|önceki|prev)\b\s*$",
        r"(?i)^\s*(?:önceki|prev(?:ious)?)\b.*?\b(?:ana\s*sayfa|home|index)\b.*?\b(?:sonraki|next)\b\s*$",
        r"(?i)^\s*ana\s*sayfa\s+bölüm\s+\d+\s+sonraki\s*$",
        r"(?i)^\s*bölüm\s+sonu\s*$",
        r"(?i)^\s*(?:önceki|sonraki)\s+bölüm\s*\d+(?:\s*[\|/\-•«»].*)?$",
        r"(?i)^\s*(?:yollar\s+rehberi|görsel\s+galerisi|dünya\s+haritası)\s*$",
        r"(?i)^\s*(?:chapter|bölüm)\s*\d+\s*[-:]?\s*$",
        r"(?i)^\s*(?:index|all\s*chapters|table\s*of\s*contents)\s*$",
    ]

    @classmethod
    def is_junk_line(cls, text: str) -> bool:
        if not text:
            return False
        s = str(text).strip()
        return any(re.search(pat, s) for pat in cls.JUNK_LINE_PATTERNS)

    @classmethod
    def reflow_broken_sentences(cls, paragraphs):
        """
        PDF, e-kitap veya web kaynaklı satır sonu kaydırmaları (line-wrap) nedeniyle
        bölünmüş tek bir cümleye ait paragrafları birleştirir.
        Örn: 'The rest of her words stuck...' + 'into hot water.' -> tek cümle.
        Bölüm başlıklarını asla paragraflarla birleştirmez.
        """
        if not paragraphs:
            return []
        END_PUNCT = ('.', '!', '?', ':', ';', '"', '”', '’', "'", '…', ']', ')', '»')
        CH_HEAD_RE = re.compile(r"^(?:bölüm|chapter|kısım|part|ep(?:isode)?)\s+\d+", re.IGNORECASE)

        out = []
        for p in paragraphs:
            s = str(p).strip()
            if not s:
                continue

            # Navigasyon / çöp satır kontrolü
            if any(re.search(pat, s) for pat in cls.JUNK_LINE_PATTERNS):
                continue

            if not out:
                out.append(s)
                continue

            prev = out[-1]

            # Başlık satırları asla sonraki satırla birleştirilmez
            if CH_HEAD_RE.match(prev) or CH_HEAD_RE.match(s):
                out.append(s)
                continue

            prev_has_terminal = any(prev.endswith(ch) for ch in END_PUNCT)
            first_char = s[0]
            starts_lower = first_char.islower()
            words = s.split()
            is_short_tail = len(words) <= 3 and not s.startswith(('-', '—', '"', '“', '«', '[', '<'))

            should_merge = False
            if not prev_has_terminal:
                # Önceki satır bitmedi; yeni satır ayrı diyalog veya özel blok değilse birleştir
                if not s.startswith(('-', '—', '"', '“', '«', '[', '<')) or starts_lower or is_short_tail:
                    should_merge = True
            else:
                # Önceki satır noktalama ile bitmiş olsa bile sonraki satır küçük harfle başlayan kopuk kuyruk ise birleştir
                if starts_lower:
                    should_merge = True

            if should_merge:
                if prev.endswith('.') and starts_lower:
                    out[-1] = prev[:-1].rstrip() + " " + s
                elif prev.endswith(('-', '—')):
                    out[-1] = prev.rstrip('-—') + s
                else:
                    out[-1] = prev + " " + s
            else:
                out.append(s)

        # Son paragraf navigasyon artığı ise temizle
        while out and any(re.search(pat, out[-1]) for pat in cls.JUNK_LINE_PATTERNS):
            out.pop()

        return out

    STARTER_NOVELS = [
        {
            "id": "kulleriyle-dogan-hukumdar",
            "title": "Külleriyle Doğan Hükümdar",
            "author": "Revs Studio Originals",
            "status": "Devam Ediyor",
            "genres": ["Fantastik", "Reenkarnasyon", "Aksiyon"],
            "category": "Okunuyor",
            "is_favorite": True,
            "synopsis": (
                "Yedi Göksel Kıta'nın en genç İmparatoru Kaelen, güvendiği konsey tarafından ihanete uğrayıp "
                "Ebedi Uçurum'a atıldığında her şeyin bittiğini sanmıştı. Ancak gözlerini açtığında kendini "
                "üç yüz yıl öncesinde, henüz hiçbir gücünün olmadığı akademi yıllarında buldu."
            ),
            "source_url": "revs://sample/kulleriyle-dogan-hukumdar",
            "source_domain": "revs-originals.local",
        },
        {
            "id": "golge-monarkin-gunlugu",
            "title": "Gölge Monarkın Günlüğü",
            "author": "Karanlık Kalem",
            "status": "Devam Ediyor",
            "genres": ["Zindan", "Seviye Atlama", "Fantastik"],
            "category": "Okunuyor",
            "is_favorite": True,
            "synopsis": (
                "Dünyanın dört bir yanında açılan S-Seviye Kapılar insanlığı yok oluşun eşiğine getirdiğinde, "
                "E-Seviye avcı Demir kendisini Çifte Zindan'ın gizli sunağında bulur. Sistemin seçtiği tek "
                "Oyuncu olarak gölgelerin ordusunu kurma vakti gelmiştir."
            ),
            "source_url": "revs://sample/golge-monarkin-gunlugu",
            "source_domain": "revs-originals.local",
        },
        {
            "id": "shadow-of-the-eternal-throne",
            "title": "Shadow of the Eternal Throne",
            "author": "Aetherius",
            "status": "Devam Ediyor",
            "genres": ["Dark Fantasy", "System", "Regression"],
            "category": "Okunuyor",
            "is_favorite": True,
            "lang": "en",
            "synopsis": (
                "When the Celestial Tower collapsed, Sovereign Caelum used the Forbidden Hourglass to return "
                "to the day the tutorial began. Armed with the Shadow Monarch's Authority and his memories "
                "of the future, he vows to claim the Eternal Throne before the Outer Gods descend."
            ),
            "source_url": "revs://sample/shadow-of-the-eternal-throne",
            "source_domain": "royalroad-sample.local",
        },
        {
            "id": "kuzey-kilici-efsanesi",
            "title": "Kuzey Kılıcı Efsanesi",
            "author": "Murim Chronicles",
            "status": "Tamamlandı",
            "genres": ["Murim", "Dövüş Sanatları", "İntikam"],
            "category": "Planlanan",
            "is_favorite": False,
            "synopsis": (
                "Kuzey Gökleri Tarikatı yıkıldıktan sonra tek başına hayatta kalan genç varis Jin, "
                "yıkık tapınağın duvarlarına kazınmış kadim kılıç tekniğini on yıl boyunca sessizlik içinde "
                "çalışır. Kuzeyin buzlu rüzgarları şimdi merkez ovalara doğru esmeye başlıyor."
            ),
            "source_url": "revs://sample/kuzey-kilici-efsanesi",
            "source_domain": "revs-originals.local",
        }
    ]

    @staticmethod
    def extract_chapter_number(title, url="", fallback_idx=1):
        combined_title = str(title or "").strip()
        patterns = [
            r"(?i)(?:bölüm|bolum|chapter|ch|ep|episode|kısım|kisim)\s*[\.\-:#]?\s*(\d+(?:\.\d+)?)",
            r"(?i)(\d+(?:\.\d+)?)\s*\.\s*(?:bölüm|bolum|kısım|chapter)",
            r"^\s*#?(\d+(?:\.\d+)?)\s*[\-:\.\s]",
            r"^\s*(\d+(?:\.\d+)?)\s*$",
        ]
        for pat in patterns:
            m = re.search(pat, combined_title)
            if m:
                try:
                    val = float(m.group(1))
                    if 0 <= val <= 50000:
                        return int(val) if val.is_integer() else val
                except Exception:
                    pass

        u_str = urllib.parse.unquote(str(url or ""))
        url_patterns = [
            r"(?i)(?:bolum|bölüm|chapter|ch|ep)[\-_\/](\d+(?:\.\d+)?)",
            r"(?i)[\-_\/](\d+)(?:[\-_\/]?(?:bolum|bölüm|chapter|final))?(?:\/|\.[a-z]+)?$",
        ]
        for pat in url_patterns:
            m = re.search(pat, u_str)
            if m:
                try:
                    val = float(m.group(1))
                    if 0 <= val <= 50000:
                        return int(val) if val.is_integer() else val
                except Exception:
                    pass
        return fallback_idx

    @classmethod
    def get_sample_novel_payload(cls, slug="kulleriyle-dogan-hukumdar"):
        selected = next((x for x in cls.STARTER_NOVELS if x["id"] == slug), cls.STARTER_NOVELS[0])
        sid = selected["id"]
        chapters = [
            {"num": 1, "title": "Bölüm 1: Uçurumun Dibindeki Gözler", "url": f"revs://sample/{sid}/1"},
            {"num": 2, "title": "Bölüm 2: Üç Yüz Yıl Önceki Sabah", "url": f"revs://sample/{sid}/2"},
            {"num": 3, "title": "Bölüm 3: Kırık Mühür ve Kül Çekirdeği", "url": f"revs://sample/{sid}/3"},
            {"num": 4, "title": "Bölüm 4: Gölge Kütüphanesinin Sırrı", "url": f"revs://sample/{sid}/4"},
            {"num": 5, "title": "Bölüm 5: İlk Düello ve Sessiz Fırtına", "url": f"revs://sample/{sid}/5"},
            {"num": 6, "title": "Bölüm 6: Kuzey Kulesi'nin Muhafızı", "url": f"revs://sample/{sid}/6"},
            {"num": 7, "title": "Bölüm 7: Kızıl Ay Ritüeli", "url": f"revs://sample/{sid}/7"},
        ]
        return {
            "success": True,
            "id": sid,
            "title": selected["title"],
            "author": selected["author"],
            "status": selected["status"],
            "genres": selected["genres"],
            "synopsis": selected["synopsis"],
            "cover_url": "",
            "source_url": selected["source_url"],
            "source_domain": selected["source_domain"],
            "is_single_chapter": False,
            "chapters": chapters
        }

    @classmethod
    def get_sample_chapter_content(cls, chapter_num, novel_slug="kulleriyle-dogan-hukumdar"):
        num = int(float(chapter_num or 1))
        if novel_slug == "shadow-of-the-eternal-throne":
            en_chapters = {
                1: (
                    "Chapter 1: The Hourglass of the Sovereign",
                    [
                        "The obsidian sky above the Celestial Tower shattered like brittle glass. Caelum knelt upon the ruined altar, feeling the cold blade of the Astral Spear piercing his Mana Core.",
                        "\"Why did you betray the Covenant?\" Caelum whispered, his silver eyes fixed upon High Arbiter Vaelen.",
                        "\"Because the Eternal Throne only has room for one immortal, Caelum,\" Vaelen replied coldly. \"Your Shadow Monarch Authority belongs to the Grand Council now.\"",
                        "With a defiant smile, Caelum crushed the Forbidden Hourglass hidden within his gauntlet. Golden runes erupted across the sanctum as time itself began to unwind.",
                        "[System Notification: Regression Protocol Activated. Returning to Floor 1 — The Blood Tutorial.]"
                    ]
                ),
                2: (
                    "Chapter 2: Awakening in the Blood Tutorial",
                    [
                        "Caelum opened his eyes inside the dimly lit stone chamber of the First Floor. His Mana Core was intact, humming with the dormant power of the Shadow Abyss.",
                        "Around him, hundreds of newly summoned Challengers were panicking as the crimson system window materialized in the air.",
                        "[Welcome to the Celestial Tower. Survive the Wave of Shadow Hounds for 10 minutes.]",
                        "\"In my previous life, seventy percent of the Challengers died in this very room,\" Caelum murmured, drawing his rusted iron dagger. \"This time, I will hunt the Alpha Hound myself and claim the Hidden Heritage.\""
                    ]
                ),
                3: (
                    "Chapter 3: The Hidden Heritage of the Abyss",
                    [
                        "As the iron gates rose, a pack of red-eyed Shadow Hounds lunged into the hall. While others retreated toward the pillars, Caelum stepped forward using the Phantom Step technique.",
                        "His dagger struck the exact vital node beneath the Alpha Hound's jaw. Black mist surged from the fallen beast and flowed directly into Caelum's palm.",
                        "[You have slain the Alpha Shadow Hound solo!]",
                        "[Unique Title Acquired: 'Pioneer of the Eternal Throne' — All stats increased by 15%.]"
                    ]
                )
            }
            t_en, p_en = en_chapters.get(num, (
                f"Chapter {num}: Echoes of the Celestial Tower",
                [
                    f"On Floor {num} of the Celestial Tower, Caelum expanded the reach of his Shadow Monarch Authority.",
                    "The Grand Council had no idea that the Sovereign they betrayed was already rewriting every prophecy of the Outer Gods."
                ]
            ))
            html_body = "\n".join(f"<p>{html.escape(p)}</p>" for p in p_en)
            words = sum(len(p.split()) for p in p_en)
            return {
                "num": num,
                "title": t_en,
                "paragraphs": p_en,
                "content_html": html_body,
                "word_count": words,
                "reading_time_min": max(1, round(words / 180)),
                "detected_lang": "en",
                "source_url": f"revs://sample/{novel_slug}/{num}",
                "prev_url": f"revs://sample/{novel_slug}/{num - 1}" if num > 1 else "",
                "next_url": f"revs://sample/{novel_slug}/{num + 1}" if num < 7 else ""
            }
        sample_chapters = {
            1: (
                "Bölüm 1: Uçurumun Dibindeki Gözler",
                [
                    "Gökyüzü kızıl bir cam gibi çatlamıştı. Kaelen, göğsüne saplanan Işık Mızrağı'nın soğukluğunu iliklerine kadar hissederken dizlerinin üzerine çöktü. Etrafını saran altı silüet, bir zamanlar sırtını yasladığı en yakın dostlarıydı.",
                    "\"Neden?\" diye fısıldadı Kaelen. Sesi, rüzgarın uğultusu arasında zar zor duyuluyordu ama gözlerindeki mor alev hala sönmemişti.",
                    "Baş Büyücü Vane bir adım öne çıktı. Yüzünde ne pişmanlık ne de öfke vardı; yalnızca buz gibi bir hesaplaşma okunuyordu. \"Çünkü Kül Çekirdeği tek bir ölümlünün taşıyabileceği kadar küçük bir güç değil, Kaelen. Yeni çağın kurulması için senin küllerine ihtiyacımız var.\"",
                    "Kaelen acı bir gülümsemeyle kanlı elini kaldırdı. Parmak uçlarında beliren kadim rünler, konsey üyelerinin bir anda geri çekilmesine neden oldu. \"Eğer küllerimi istiyorsanız, önce ateşimde yanmayı göze alacaksınız!\"",
                    "Son mührü kırdığında Ebedi Uçurum'un karanlığı onu yuttu. Ancak bilinci tamamen kapanmadan hemen önce, ruhunun derinliklerinde asırlardır sessiz duran siyah taş ilk kez kalp gibi attı."
                ]
            ),
            2: (
                "Bölüm 2: Üç Yüz Yıl Önceki Sabah",
                [
                    "Pencereden süzülen sabah güneşi ve dışarıdan gelen kılıç talimi sesleri... Kaelen nefes nefese yatağından doğruldu. Göğsünü yokladı; ne mızrak yarası vardı ne de parçalanmış mana damarları.",
                    "Odanın köşesindeki çatlak gümüş aynaya yürüdü. Aynadaki yansıma, henüz on yedi yaşındaki genç akademi öğrencisi Kaelen'e aitti. Masanın üzerindeki takvim yaprağı ise tek bir gerçeği haykırıyordu: Felaket Yılı'na tam üç yüz yıl vardı.",
                    "\"Zaman Nehri tersine mi aktı?\" Gözlerini kapatıp iç dünyasına odaklandığında, mana denizinin tam merkezinde yavaşça dönen gri-mor bir yıldız gördü. Kül Çekirdeği onunla birlikte geçmişe gelmişti.",
                    "Önceki hayatında bu yıllarda akademinin en zayıf halkası olarak görülüyor, temel mana kontrolünde bile zorlanıyordu. Çünkü damarlarındaki doğuştan gelen tıkanıklığı ancak yirmi beş yaşında tesadüfen açabilmişti.",
                    "\"Bu kez yirmi beş yaşıma kadar beklemeyeceğim,\" dedi Kaelen sessizce. Yatağın kenarına bağdaş kurup oturdu ve sadece imparatorların bildiği Dokuz Evreli Kor Nefesi tekniğini başlattı."
                ]
            ),
            3: (
                "Bölüm 3: Kırık Mühür ve Kül Çekirdeği",
                [
                    "İki saatlik derin meditasyonun ardından Kaelen'in etrafındaki hava ısınmaya başladı. İlk tıkanıklık noktası olan Köprücük Mührü, Kül Çekirdeği'nden süzülen ince bir enerji dalgasıyla sessizce kırıldı.",
                    "Odaya dolan saf mana yoğunluğu o kadar yüksekti ki, masanın üzerindeki eski parşömenler kendiliğinden havalandı. Kaelen gözlerini açtığında, görüşünün eskisinden on kat daha keskin olduğunu fark etti.",
                    "Koridordaki ayak seslerini daha kapıya ulaşmadan duyabiliyordu. Kapı sertçe vuruldu ve dışarıdan kibirli bir ses yükseldi: \"Kaelen! Sabah yoklamasına yine geç kaldın. Eğitmen Doran seni eğitim sahasında bekliyor!\"",
                    "Kaelen cübbesini omuzlarına aldı. Bu ses, akademi yıllarında ona hayatı dar eden Baron'un oğlu Marcus'a aitti. Kapıyı açtığında Marcus'un alaycı gülümsemesi, Kaelen'in buz gibi bakışlarıyla karşılaşınca bir anda dondu.",
                    "\"Gidelim,\" dedi Kaelen sakin bir tonla ve Marcus'un yanından rüzgar gibi geçip gitti."
                ]
            ),
            4: (
                "Bölüm 4: Gölge Kütüphanesinin Sırrı",
                [
                    "Sabah antrenmanından sonra herkes yemekhaneye koşarken Kaelen rotasını akademinin en unutulmuş köşesine, Eski Gölge Kütüphanesi'ne çevirdi.",
                    "Önceki hayatında bu kütüphanenin bodrum katında saklı olan 'Kayıp Çağ Yazıtları' ancak akademi yıkıldıktan sonra ortaya çıkmıştı. Şimdi ise o hazine, tozlu rafların arkasında yalnızca kendisini bekliyordu.",
                    "Üçüncü koridorun sonundaki meşale tutacağını sola doğru üç kez çevirdiğinde, taş duvar boğuk bir gıcırtıyla geriye çekildi. İçeriden yükselen kadim parşömen kokusu Kaelen'in yüzünde tanıdık bir tebessüm oluşturdu.",
                    "Taş kürsünün üzerinde duran siyah deri kaplı defteri eline aldı. Bu defter, Gölge Adımı tekniğinin eksiksiz orijinal kopyasıydı."
                ]
            ),
            5: (
                "Bölüm 5: İlk Düello ve Sessiz Fırtına",
                [
                    "Akşamüstü eğitim arenası yüzlerce öğrenciyle dolup taşmıştı. Marcus, elindeki gümüş işlemeli eğitim kılıcını savurarak Kaelen'e doğru işaret etti.",
                    "\"Sadece üç hamle, Kaelen! Eğer üç hamlem karşısında ayakta kalabilirsen bir daha karşına çıkmayacağım.\"",
                    "Hakem bayrağı indirdiği anda Marcus yıldırım hızıyla ileri atıldı. Kılıcı havayı yararak Kaelen'in omzuna doğru inerken, Kaelen yalnızca yarım adım yana kaydı. Gölge Adımı'nın ilk aşaması bile Marcus'un tüm hızını boşa çıkarmaya yetmişti.",
                    "İkinci hamlede Kaelen tahta kılıcını kaldırdı. Tahta kılıcın ucunda yoğunlaşan görünmez mana titreşimi, Marcus'un gümüş kılıcına çarptığı anda metal kılıç ortadan ikiye ayrıldı.",
                    "Tüm arena derin bir sessizliğe gömüldü. Kaelen tahta kılıcını kınına geri koyarken sakince konuştu: \"Üçüncü hamleye gerek kalmadı.\""
                ]
            ),
        }
        title, paras = sample_chapters.get(num, (
            f"Bölüm {num}: Yeni Ufuklar ve Kadim Sırlar",
            [
                f"Yolculuk {num}. bölümde daha da derinleşiyordu. Akademinin ötesindeki Kuzey Sıradağları'nda kadim kalıntılar uyanmaya başlamıştı.",
                "Rüzgar, yüksek kulelerin arasından geçerken geçmişin fısıltılarını taşıyordu. Her adımda Kül Çekirdeği biraz daha güçleniyor, eski müttefikler ve yeni sınavlar ufukta beliriyordu.",
                "Revs Novel Studio v0.2 ile reklamsız, kendi temanızda ve göz yormayan tipografi ayarlarıyla keyifli okumalar dileriz!"
            ]
        ))
        html_body = "\n".join(f"<p>{html.escape(p)}</p>" for p in paras)
        words = sum(len(p.split()) for p in paras)
        return {
            "num": num,
            "title": title,
            "paragraphs": paras,
            "content_html": html_body,
            "word_count": words,
            "reading_time_min": max(1, round(words / 180)),
            "source_url": f"revs://sample/{novel_slug}/{num}",
            "prev_url": f"revs://sample/{novel_slug}/{num - 1}" if num > 1 else "",
            "next_url": f"revs://sample/{novel_slug}/{num + 1}" if num < 7 else ""
        }

    @staticmethod
    def extract_best_image_url(img_el, base_url):
        """Web sitelerindeki img elemanından en yüksek çözünürlüklü kapak görseli URL'sini yakalar."""
        if not img_el:
            return ""
        candidates = []
        # 1. srcset ve data-srcset (200w, 300w, 600w gibi yüksek çözünürlükleri içerir)
        for attr in ("srcset", "data-srcset"):
            s_val = (img_el.get(attr) or "").strip()
            if s_val:
                best_u, best_w = "", -1
                for part in s_val.split(","):
                    entry = part.strip().split()
                    if not entry or not entry[0]:
                        continue
                    if any(skip in entry[0].lower() for skip in ("dflazy", "placeholder", "blank.gif", "spacer", "logo")):
                        continue
                    w_val = 0
                    if len(entry) > 1:
                        m_w = re.match(r'^(\d+)[wx]$', entry[1].lower())
                        if m_w:
                            w_val = int(m_w.group(1))
                    if w_val >= best_w:
                        best_w = w_val
                        best_u = entry[0]
                if best_u:
                    candidates.append(best_u)

        # 2. data-highres, data-original, data-src, data-lazy-src
        for attr in ("data-highres", "data-original", "data-src", "data-lazy-src", "data-full"):
            val = (img_el.get(attr) or "").strip()
            if val and not any(skip in val.lower() for skip in ("dflazy", "placeholder", "blank.gif", "spacer", "logo")):
                candidates.append(val)

        # 3. Standart src
        src = (img_el.get("src") or "").strip()
        if src and not any(skip in src.lower() for skip in ("dflazy", "placeholder", "blank.gif", "spacer", "logo")):
            candidates.append(src)

        if not candidates:
            return ""
        chosen = urllib.parse.urljoin(base_url, candidates[0])
        # WordPress ve web sitelerindeki küçük thumbnail kırpma eklerini (-100x150.jpg) ve ?w=... boyut parametrelerini temizle
        high_res = re.sub(r'-\d+x\d+(?=\.[a-zA-Z0-9]{3,4}(?:\?|$))', '', chosen)
        try:
            parsed = urllib.parse.urlsplit(high_res)
            if parsed.query:
                qs = [(k, v) for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
                      if k.lower() not in ("w", "h", "width", "height", "resize", "fit", "crop")]
                high_res = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(qs), parsed.fragment))
        except Exception:
            pass
        return high_res if high_res else chosen

    @classmethod
    def search_novels_online(cls, query):
        """
        Kullanıcı URL yerine doğrudan novel adı yazdığında (örn. 'Solo Leveling', 'Shadow Slave', 'Kül'):
        1) Yerleşik katalog ve popüler Keşfet serilerinde anında arama yapar (HD yerel kapaklar)
        2) Popüler novel sitelerinde (novgo.net, allnovelfull.com, wuxiaworld.site) paralel yüksek hızlı arama yapar.
        3) Çözünürlüğü yüksek kapakları seçer, mükerrerleri filtreler ve alaka düzeyine göre sıralar.
        """
        q = (query or "").strip()
        if not q:
            return {"success": False, "error": "Arama terimi boş olamaz."}

        results = []
        seen_urls = set()
        seen_titles = set()
        q_low = q.lower()

        # 1. Yerleşik katalog ve Keşfet listesinde anında eşleşenleri bul
        all_catalog = list(cls.STARTER_NOVELS)
        curated_samples = [
            {"title": "Shadow Slave", "author": "Guiltythree", "source_url": "https://novgo.net/shadow-slave.html", "cover_url": get_explore_cover_data_uri("shadow-slave.jpg") or "explore_covers/shadow-slave.jpg", "synopsis": "Growing up in poverty, Sunny never expected anything good from life..."},
            {"title": "Lord of the Mysteries", "author": "Cuttlefish That Loves Diving", "source_url": "https://novgo.net/lord-of-the-mysteries.html", "cover_url": get_explore_cover_data_uri("lord-of-the-mysteries.jpg") or "explore_covers/lord-of-the-mysteries.jpg", "synopsis": "With the rising tide of steam power and machinery, who can come close to being a Beyonder? Klein Moretti..."},
            {"title": "Reverend Insanity", "author": "Gu Zhen Ren", "source_url": "https://novgo.net/reverend-insanity.html", "cover_url": get_explore_cover_data_uri("reverend-insanity.jpg") or "explore_covers/reverend-insanity.jpg", "synopsis": "Fang Yuan awakens 500 years in the past with the Spring Autumn Cicada..."},
            {"title": "Mother of Learning", "author": "nobody103", "source_url": "https://novgo.net/mother-of-learning.html", "cover_url": get_explore_cover_data_uri("mother-of-learning.jpg") or "explore_covers/mother-of-learning.jpg", "synopsis": "Zorian Kazinski is a normal teenage mage studying at Cyoria Academy..."},
            {"title": "The Beginning After The End", "author": "TurtleMe", "source_url": "https://novgo.net/the-beginning-after-the-end.html", "cover_url": get_explore_cover_data_uri("the-beginning-after-the-end.jpg") or "explore_covers/the-beginning-after-the-end.jpg", "synopsis": "King Grey has unrivaled strength, wealth, and prestige..."},
            {"title": "Omniscient Reader's Viewpoint", "author": "Sing-Shong", "source_url": "https://novgo.net/omniscient-readers-viewpoint.html", "cover_url": get_explore_cover_data_uri("omniscient-readers-viewpoint.jpg") or "explore_covers/omniscient-readers-viewpoint.jpg", "synopsis": "Dokja was an average office worker whose sole interest was reading..."},
            {"title": "Solo Leveling (Only I Level Up)", "author": "Chugong", "source_url": "https://novgo.net/only-i-level-up.html", "cover_url": get_explore_cover_data_uri("only-i-level-up.jpg") or "explore_covers/only-i-level-up.jpg", "synopsis": "Sung Jinwoo, known as the Weakest Hunter of All Mankind..."},
            {"title": "Coiling Dragon", "author": "I Eat Tomatoes", "source_url": "https://novgo.net/coiling-dragon.html", "cover_url": get_explore_cover_data_uri("coiling-dragon.jpg") or "explore_covers/coiling-dragon.jpg", "synopsis": "Linley is a young noble of a once-legendary clan..."}
        ]
        for cs in curated_samples:
            if not any(c.get("title") == cs["title"] for c in all_catalog):
                all_catalog.append(cs)

        for item in all_catalog:
            t = item.get("title", "")
            s = item.get("synopsis", "")
            g = item.get("genres", [])
            if q_low in t.lower() or q_low in s.lower() or any(q_low in str(genre).lower() for genre in g):
                t_norm = re.sub(r'[^a-zA-Z0-9]', '', t).lower()
                if t_norm and t_norm not in seen_titles:
                    seen_titles.add(t_norm)
                    seen_urls.add(item.get("source_url", ""))
                    results.append({
                        "title": t,
                        "author": item.get("author", "Revs"),
                        "url": item.get("source_url", ""),
                        "cover_url": item.get("cover_url", ""),
                        "source": "Revs Katalog (Hazır)",
                        "score": 100
                    })

        # 2. Popüler novel sitelerinde paralel hızlı arama
        endpoints = [
            ("https://novgo.net/search?keyword=" + urllib.parse.quote(q), "novgo.net"),
            ("https://allnovelfull.com/search?keyword=" + urllib.parse.quote(q), "allnovelfull.com"),
            ("https://wuxiaworld.site/?s=" + urllib.parse.quote(q) + "&post_type=wp-manga", "wuxiaworld.site"),
        ]

        from concurrent.futures import ThreadPoolExecutor

        def _scrape_endpoint(ep):
            s_url, s_dom = ep
            ep_out = []
            try:
                raw_html, final_u = safe_http_request(s_url, timeout=6, use_webview_fallback=False)
                if raw_html and not _is_cloudflare_blocked(raw_html):
                    soup = BeautifulSoup(raw_html, "html.parser")
                    if s_dom in ("novgo.net", "allnovelfull.com"):
                        for img in soup.find_all("img"):
                            parent_a = img.find_parent("a")
                            href = parent_a.get("href") if parent_a else ""
                            if href and href.endswith(".html") and not any(k in href.lower() for k in ("chapter", "bolum", "genre", "tag", "privacy", "terms", "contact", "dmca")):
                                full_u = urllib.parse.urljoin(final_u, href)
                                title_cand = (img.get("alt") or parent_a.get_text(strip=True) or href).strip()
                                cover = cls.extract_best_image_url(img, final_u)
                                cand_slug = sanitize_slug(title_cand)
                                for c_key, c_val in _EXPLORE_COVER_CACHE.items():
                                    if c_key and (c_key in cand_slug or cand_slug in c_key):
                                        cover = c_val
                                        break
                                if title_cand and full_u:
                                    ep_out.append({
                                        "title": title_cand,
                                        "author": s_dom,
                                        "url": full_u,
                                        "cover_url": cover,
                                        "source": s_dom
                                    })
                                    if len(ep_out) >= 12:
                                        break
                    elif s_dom == "wuxiaworld.site":
                        for item_el in soup.select(".c-tabs-item__content, .tab-item"):
                            a_tag = item_el.find("h3").find("a") if item_el.find("h3") else item_el.find("a")
                            if not a_tag:
                                continue
                            href = a_tag.get("href", "")
                            title = a_tag.get_text(strip=True)
                            img = item_el.find("img")
                            cover = cls.extract_best_image_url(img, final_u) if img else ""
                            cand_slug = sanitize_slug(title)
                            for c_key, c_val in _EXPLORE_COVER_CACHE.items():
                                if c_key and (c_key in cand_slug or cand_slug in c_key):
                                    cover = c_val
                                    break
                            if href and title:
                                ep_out.append({
                                    "title": title,
                                    "author": "WuxiaWorld",
                                    "url": href,
                                    "cover_url": cover,
                                    "source": s_dom
                                })
                                if len(ep_out) >= 8:
                                    break
            except Exception:
                pass
            return ep_out

        try:
            with ThreadPoolExecutor(max_workers=3) as executor:
                scraped_lists = list(executor.map(_scrape_endpoint, endpoints))

            for ep_res in scraped_lists:
                for r in ep_res:
                    t_norm = re.sub(r'[^a-zA-Z0-9]', '', r["title"]).lower()
                    if not t_norm or t_norm in seen_titles or r["url"] in seen_urls:
                        continue
                    seen_titles.add(t_norm)
                    seen_urls.add(r["url"])

                    score = 10
                    if r["title"].lower() == q_low:
                        score = 90
                    elif r["title"].lower().startswith(q_low):
                        score = 70
                    elif q_low in r["title"].lower():
                        score = 50
                    r["score"] = score
                    results.append(r)
        except Exception:
            pass

        results.sort(key=lambda x: x.get("score", 0), reverse=True)
        return {"success": True, "query": q, "results": results[:24]}

    @classmethod
    def probe_novel_url(cls, url_or_query):
        """
        Verilen Novel URL'sini (veya arama kelimesini) analiz eder:
        - Yönlendirmeleri (Redirect) takip eder, www farklarını tolere eder.
        - Madara AJAX (/ajax/chapters/ ve admin-ajax.php), MangaStream (#chapterlist / .eplister),
          NovelFull/NovelBin (/ajax/chapter-archive), <select> kutuları ve __NEXT_DATA__ JSON yapılarını çözer.
        - Eğer tek bir bölüm sayfası verilmişse bile ya ana seriyi/select listesini bulur ya da o bölümü hazırlar.
        """
        raw_inp = (url_or_query or "").strip()
        if not raw_inp:
            return {"success": False, "error": "Lütfen bir novel bağlantısı (URL) veya novel adı girin."}

        if raw_inp.startswith("revs://sample"):
            slug = raw_inp.split("revs://sample/")[-1].strip("/").split("/")[0] or "kulleriyle-dogan-hukumdar"
            return cls.get_sample_novel_payload(slug)

        # Eğer URL değilse (boşluk içeriyor veya nokta yoksa) örnek/arama kontrolü yap
        if not raw_inp.startswith(("http://", "https://")) and (" " in raw_inp or "." not in raw_inp):
            for st in cls.STARTER_NOVELS:
                if raw_inp.lower() in st["title"].lower() or raw_inp.lower() in st["id"]:
                    return cls.get_sample_novel_payload(st["id"])
            return {
                "success": False,
                "error": f"'{raw_inp}' bir web adresi (URL) değil. Lütfen novelin web adresini (https://...) yapıştırın."
            }

        url = raw_inp if raw_inp.startswith(("http://", "https://")) else ("https://" + raw_inp)

        if _scrapers_pkg is not None:
            return _scrapers_pkg.probe_novel(url)

        raw_html, final_url = safe_http_request(url, timeout=25, use_webview_fallback=True)
        if not raw_html or len(raw_html.strip()) < 50:
            return {
                "success": False,
                "error": "Siteye ulaşılamadı veya bağlantı zaman aşımına uğradı. URL'yi kontrol edin ya da 'Manuel Novel/Bölüm Ekle' özelliğini kullanın."
            }

        return cls.parse_novel_page_html(raw_html, final_url)

    @classmethod
    def parse_novel_page_html(cls, raw_html, base_url):
        if _scrapers_pkg is not None:
            adapter = _scrapers_pkg.resolve_adapter(base_url, html=raw_html)
            return adapter.parse_probe_html(raw_html, base_url)
        parsed_u = urllib.parse.urlparse(base_url)
        domain = normalize_host(parsed_u.netloc)
        origin = f"{parsed_u.scheme}://{parsed_u.netloc}"

        dom = _DeepNovelDOMParser()
        try:
            dom.feed(raw_html)
        except Exception:
            pass

        # 1. Başlık Tespiti
        h1_title = ""
        m_h1 = re.search(r'(?i)<h1[^>]*>([\s\S]*?)</h1>', raw_html)
        if m_h1:
            h1_clean = re.sub(r'<[^>]+>', ' ', m_h1.group(1))
            h1_clean = " ".join(html.unescape(h1_clean).split()).strip()
            if h1_clean and len(h1_clean) < 140:
                h1_title = h1_clean

        meta_t = (
            dom.meta.get("og:title")
            or dom.meta.get("twitter:title")
            or dom.title
            or ""
        ).strip()
        if meta_t:
            meta_t = re.sub(
                r"\s*[\|\-–—]\s*(?:Türkçe\s*Light\s*Novel|TR\s*Novel|Novel\s*Oku|Epik\s*Novel|Webnovel|Royal\s*Road|Light\s*Novel\s*Pub|Light\s*Novel\s*World|Read\s*Light\s*Novel|NovelBin|FreeWebNovel|BoxNovel|WuxiaWorld|Oku|İndir).*$",
                "", meta_t, flags=re.I
            ).strip()
            meta_t = html.unescape(meta_t)

        title = meta_t or h1_title or "İsimsiz Novel"
        # Eğer başlık jenerikse ya da domain ile aynıysa, h1 veya URL yolundan özel novel adını al
        norm_t = sanitize_slug(title).replace("-", "")
        norm_dom = sanitize_slug(domain).replace("-", "")
        if (norm_t in (norm_dom, "lotmreader", "lotm", "reader", "novels", "webnovel", "lightnovel", "home", "index", "isimsiznovel") or not norm_t):
            if h1_title and sanitize_slug(h1_title).replace("-", "") not in (norm_dom, "lotmreader", "lotm"):
                title = h1_title
            else:
                base_path_clean = parsed_u.path.strip("/")
                if base_path_clean:
                    path_parts = [p for p in base_path_clean.split("/") if p and p.lower() not in ("novel", "series", "book", "read", "c", "ch", "chapter")]
                    if path_parts:
                        cand_raw = path_parts[0]
                        cand_clean = re.sub(r"(?i)[-_]?(?:chapter|bolum|ch)[-_]?\d+.*$", "", cand_raw).strip()
                        derived_t = (cand_clean or cand_raw).replace("-", " ").replace("_", " ").title()
                        if derived_t:
                            title = derived_t
        title = html.unescape(title) or "İsimsiz Novel"

        # 2. Kapak Görseli Tespiti
        cover_url = dom.meta.get("og:image") or dom.meta.get("twitter:image") or ""
        if not cover_url:
            for src, alt, cls_name in dom.images:
                comb = f"{src} {alt} {cls_name}".lower()
                if any(k in comb for k in ("cover", "kapak", "poster", "summary_image", "book-img", "novel-cover", "wp-post-image", "thumb")):
                    cover_url = src
                    break
        if cover_url:
            cover_url = urllib.parse.urljoin(base_url, cover_url)

        # 3. Özet (Synopsis) Tespiti
        synopsis = dom.meta.get("og:description") or dom.meta.get("description") or ""
        m_syn = re.search(
            r'(?i)<div[^>]+class=["\'][^"\']*(?:summary__content|description-summary|novel-synopsis|synopsis|entry-content_wrap|book-intro|summary-content|desc-text|novelexcerpt)[^"\']*["\'][^>]*>([\s\S]*?)</div>',
            raw_html
        )
        if m_syn:
            syn_clean = re.sub(r"<[^>]+>", " ", m_syn.group(1))
            syn_clean = " ".join(html.unescape(syn_clean).split()).strip()
            if len(syn_clean) > len(synopsis):
                synopsis = syn_clean
        synopsis = html.unescape(synopsis).strip() or "Bu novel için özet bilgisi bulunmuyor."

        # 4. Yazar ve Durum Tespiti
        author = dom.meta.get("author") or dom.meta.get("book:author") or ""
        if not author:
            m_auth = re.search(r'(?i)(?:Yazar|Author|Yazarlar)\s*[:<\s/a-z0-9="\'-]*?>\s*([^<\n\r]{2,60})<', raw_html)
            if m_auth:
                author = html.unescape(m_auth.group(1)).strip()
        if not author:
            author = domain

        status = "Devam Ediyor"
        if re.search(r"(?i)\b(tamamlandı|completed|bitti|finished)\b", raw_html):
            status = "Tamamlandı"

        # 5. Ek AJAX Bölüm Listesi Kaynaklarını Kontrol Et (Madara WP & NovelFull/NovelBin)
        extra_links = []
        extra_options = []

        # 5a. WordPress Madara AJAX (/ajax/chapters/ ve /wp-admin/admin-ajax.php)
        if any(k in raw_html for k in ("wp-manga", "manga-chapters-holder", "c-chapter-read", "madara")):
            ajax_url_1 = base_url.split("?")[0].rstrip("/") + "/ajax/chapters/"
            ajax_html, _ = safe_http_request(
                ajax_url_1, timeout=14,
                extra_headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                post_data={}, use_webview_fallback=False
            )
            if (not ajax_html or "<a" not in ajax_html) and dom.post_id:
                ajax_url_2 = f"{origin}/wp-admin/admin-ajax.php"
                ajax_html, _ = safe_http_request(
                    ajax_url_2, timeout=14,
                    extra_headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                    post_data={"action": "manga_get_chapters", "manga": dom.post_id},
                    use_webview_fallback=False
                )
            if ajax_html and "<a" in ajax_html:
                ajax_dom = _DeepNovelDOMParser()
                try:
                    ajax_dom.feed(ajax_html)
                    for al in ajax_dom.links:
                        al["in_ch_box"] = True
                    extra_links.extend(ajax_dom.links)
                except Exception:
                    pass

        # 5b. NovelBin / NovelFull / ReadNovelFull AJAX (/ajax/chapter-archive veya /ajax-chapter-option)
        if dom.novel_id_attr:
            for ajax_path in (
                f"/ajax/chapter-archive?novelId={dom.novel_id_attr}",
                f"/ajax-chapter-option?novelId={dom.novel_id_attr}",
                f"/ajax/chapter-option?novelId={dom.novel_id_attr}",
            ):
                nf_html, _ = safe_http_request(
                    origin + ajax_path, timeout=14,
                    extra_headers={"X-Requested-With": "XMLHttpRequest", "Referer": base_url},
                    use_webview_fallback=False
                )
                if nf_html and ("<a" in nf_html or "<option" in nf_html):
                    nf_dom = _DeepNovelDOMParser()
                    try:
                        nf_dom.feed(nf_html)
                        for al in nf_dom.links:
                            al["in_ch_box"] = True
                        extra_links.extend(nf_dom.links)
                        extra_options.extend(nf_dom.options)
                    except Exception:
                        pass
                    break

        all_links = extra_links + dom.links
        all_options = extra_options + dom.options

        # 6. Bölüm Adaylarını Ayıkla (Önce <select><option>, sonra Bölüm Konteynerindeki <a>, sonra Genel <a>)
        chapter_candidates = []
        seen_urls = set()

        base_path = parsed_u.path.rstrip("/")
        novel_slug_hint = base_path.split("/")[-1].lower() if base_path else ""
        if novel_slug_hint in ("", "novel", "manga", "seri", "kitap", "book"):
            parts = [p for p in base_path.split("/") if p]
            novel_slug_hint = parts[-1].lower() if parts else ""

        def _add_candidate(raw_href, raw_title, priority_box=False):
            if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
                return
            full_u = urllib.parse.urljoin(base_url, raw_href)
            p_lnk = urllib.parse.urlparse(full_u)
            if not is_same_site(p_lnk.netloc, parsed_u.netloc):
                return
            if full_u.split("#")[0].rstrip("/") == base_url.split("#")[0].rstrip("/"):
                return

            low_path = urllib.parse.unquote(p_lnk.path).lower()
            if any(skip in low_path for skip in (
                "/login", "/register", "/wp-admin", "/wp-login", "/tag/", "/genre/",
                "/category/", "/kategori/", "/author/", "/user/", "/profile", "/contact",
                "/privacy", "/dmca", "/comment", "/feed", ".jpg", ".png", ".css", ".js",
                "/bookmark", "/search", "/arama", "/hakkimizda", "/discord"
            )):
                return

            txt = (raw_title or "").strip()
            combined = f"{txt} {low_path}".lower()

            is_ch = False
            if priority_box:
                # Bölüm listesi kutusunun (#chapterlist, .eplister, .wp-manga-chapter vb.) içindeyse doğrudan bölümdür!
                if re.search(r"\d+", combined) or any(k in combined for k in ("bolum", "bölüm", "chapter", "ch", "ep", "kısım", "prolog", "prologue")):
                    is_ch = True
            else:
                if any(k in combined for k in ("bolum", "bölüm", "chapter", "ch-", "ch_", "/ch/", "ep-", "episode", "kisim", "kısım", "prolog")):
                    is_ch = True
                elif novel_slug_hint and len(novel_slug_hint) >= 3 and novel_slug_hint in low_path and re.search(r"\d+", low_path):
                    is_ch = True

            if is_ch:
                norm_u = full_u.split("#")[0].rstrip("/")
                if norm_u in seen_urls:
                    return
                seen_urls.add(norm_u)
                ch_title = txt if len(txt) >= 1 else low_path.strip("/").split("/")[-1].replace("-", " ").title()
                chapter_candidates.append({
                    "title": html.unescape(ch_title),
                    "url": full_u,
                    "from_box": priority_box
                })

        # 6a. <option value="..."> (Birçok novel sitesinde tüm bölümler select içinde yer alır)
        for opt in all_options:
            val = opt.get("value", "")
            if val and ("/" in val or "bolum" in val.lower() or "chapter" in val.lower()):
                _add_candidate(val, opt.get("text", ""), priority_box=True)

        # 6b. Bölüm kutusu içindeki linkler
        for lnk in all_links:
            if lnk.get("in_ch_box"):
                _add_candidate(lnk.get("href", ""), lnk.get("text") or lnk.get("title", ""), priority_box=True)

        # 6c. Eğer bölüm kutusundan yeterli bölüm çıkmadıysa tüm sayfa linklerini tara
        if len(chapter_candidates) < 3:
            for lnk in all_links:
                if not lnk.get("in_ch_box"):
                    _add_candidate(lnk.get("href", ""), lnk.get("text") or lnk.get("title", ""), priority_box=False)

        # 6d. Next.js (__NEXT_DATA__) JSON içinden bölüm listesi kontrolü
        if len(chapter_candidates) < 2:
            m_next = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>([\s\S]*?)</script>', raw_html)
            if m_next:
                try:
                    nd = json.loads(m_next.group(1))
                    nd_str = json.dumps(nd)
                    for m_ch in re.finditer(r'"(?:slug|url|href)"\s*:\s*"([^"]*(?:chapter|bolum|ch-)[^"]*)"', nd_str, re.I):
                        u_cand = m_ch.group(1)
                        _add_candidate(u_cand, u_cand.split("/")[-1].replace("-", " ").title(), priority_box=True)
                except Exception:
                    pass

        is_single = False
        if len(chapter_candidates) <= 2 and len([b for b in dom.blocks if len(b["text"]) > 60]) >= 4:
            # Kullanıcı doğrudan bir bölüm okuma sayfasının linkini yapıştırmış!
            is_single = True
            ch_num = cls.extract_chapter_number(title, base_url, 1)
            chapter_candidates = [{
                "num": ch_num,
                "title": title if re.search(r"(?i)(?:bölüm|bolum|chapter)", title) else f"Bölüm {ch_num}: {title}",
                "url": base_url
            }]
        else:
            # Yeniden eskiye sıralıysa (Bölüm 150 -> Bölüm 1) ters çevir
            if len(chapter_candidates) >= 2:
                first_n = cls.extract_chapter_number(chapter_candidates[0]["title"], chapter_candidates[0]["url"], -1)
                last_n = cls.extract_chapter_number(chapter_candidates[-1]["title"], chapter_candidates[-1]["url"], -1)
                if first_n > 0 and last_n > 0 and first_n > last_n:
                    chapter_candidates.reverse()

            numbered = []
            for idx, item in enumerate(chapter_candidates, 1):
                c_num = cls.extract_chapter_number(item["title"], item["url"], idx)
                c_title = item["title"].strip()
                if re.match(r"^\d+(?:\.\d+)?$", c_title):
                    c_title = f"Bölüm {c_title}"
                elif not re.search(r"(?i)(?:bölüm|bolum|chapter|ch\.?\s*\d|prolog)", c_title):
                    c_title = f"Bölüm {c_num}: {c_title}"
                numbered.append({
                    "num": c_num,
                    "title": c_title,
                    "url": item["url"],
                    "_idx": idx
                })

            numbered.sort(key=lambda x: (float(x["num"]), x["_idx"]))
            used_nums = set()
            final_chapters = []
            for idx, ch in enumerate(numbered, 1):
                n = ch["num"]
                if n in used_nums:
                    n = idx
                used_nums.add(n)
                final_chapters.append({
                    "num": n,
                    "title": ch["title"],
                    "url": ch["url"]
                })
            chapter_candidates = final_chapters

        if not chapter_candidates:
            is_single = True
            chapter_candidates = [{
                "num": 1,
                "title": f"Bölüm 1: {title}",
                "url": base_url
            }]

        return {
            "success": True,
            "id": sanitize_slug(title),
            "title": title,
            "author": author,
            "status": status,
            "genres": ["Web Novel"],
            "synopsis": synopsis,
            "cover_url": cover_url,
            "source_url": base_url,
            "source_domain": domain,
            "is_single_chapter": is_single,
            "chapters": chapter_candidates
        }

    @classmethod
    def _finalize_chapter_payload(cls, data):
        paragraphs = list(data.get("paragraphs") or [])
        cleaned = []
        for ln in paragraphs:
            s = str(ln or "").strip()
            if not s:
                continue
            if any(re.search(j_pat, s) for j_pat in cls.JUNK_LINE_PATTERNS):
                continue
            if cleaned and cleaned[-1] == s:
                continue
            cleaned.append(s)

        while cleaned and any(re.search(j_pat, cleaned[0]) for j_pat in cls.JUNK_LINE_PATTERNS):
            cleaned.pop(0)
        while cleaned and any(re.search(j_pat, cleaned[-1]) for j_pat in cls.JUNK_LINE_PATTERNS):
            cleaned.pop()

        cleaned = cls.reflow_broken_sentences(cleaned)
        if not cleaned:
            cleaned = ["Bu bölümün metin içeriği ayrıştırılamadı veya bölüm boş."]

        data["paragraphs"] = cleaned
        data["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in cleaned)
        wc = sum(len(p.split()) for p in cleaned)
        data["word_count"] = wc
        data["reading_time_min"] = max(1, round(wc / 180))
        lang_info = NovelTranslationEngine.detect_language(" ".join(cleaned[:10]))
        data["detected_lang"] = lang_info["code"]
        data["detected_lang_name"] = lang_info["name"]
        return data

    @classmethod
    def fetch_and_clean_chapter(cls, url, fallback_title="", chapter_num=1):
        url = (url or "").strip()
        if url.startswith("revs://sample"):
            parts = url.replace("revs://sample/", "").strip("/").split("/")
            slug = parts[0] if len(parts) > 0 else "kulleriyle-dogan-hukumdar"
            return cls.get_sample_chapter_content(chapter_num, novel_slug=slug)

        if _scrapers_pkg is not None:
            data = _scrapers_pkg.fetch_chapter(url, fallback_title=fallback_title, chapter_num=chapter_num)
            return cls._finalize_chapter_payload(data)

        raw_html, final_url = safe_http_request(url, timeout=25, use_webview_fallback=True)
        if not raw_html:
            raise RuntimeError(f"Bölüm sayfası indirilemedi: {url}")

        return cls.clean_chapter_html(raw_html, final_url, fallback_title=fallback_title, chapter_num=chapter_num)

    @classmethod
    def clean_chapter_html(cls, raw_html, source_url="", fallback_title="", chapter_num=1):
        """
        İç içe <div> etiketlerinde asla erken kesilmeyen, modüler 3 katmanlı adaptör
        ve BeautifulSoup motorunu kullanan %100 reklamsız metin çıkarıcı.
        """
        if _scrapers_pkg is not None:
            data = _scrapers_pkg.clean_chapter_html(raw_html, source_url=source_url, fallback_title=fallback_title, chapter_num=chapter_num)
            return cls._finalize_chapter_payload(data)

        dom = _DeepNovelDOMParser()
        try:
            dom.feed(raw_html)
        except Exception:
            pass

        page_title = fallback_title or dom.meta.get("og:title") or dom.title or f"Bölüm {chapter_num}"
        page_title = html.unescape(re.sub(r"\s*[\|\-–—]\s*.*$", "", page_title)).strip()

        prev_url = ""
        next_url = ""
        for lnk in dom.links:
            t_low = f"{lnk.get('text', '')} {lnk.get('class', '')} {lnk.get('id', '')} {lnk.get('title', '')}".lower()
            href = lnk.get("href", "")
            if not href or href.startswith(("#", "javascript:")):
                continue
            if not prev_url and any(k in t_low for k in ("önceki", "onceki", "prev", "previous", "geri", "prev_page", "btn-prev")):
                prev_url = urllib.parse.urljoin(source_url, href)
            if not next_url and any(k in t_low for k in ("sonraki", "next", "ileri", "next_page", "btn-next")):
                next_url = urllib.parse.urljoin(source_url, href)

        # Önce hedef okuma konteyneri (in_target=True) içindeki blokları al
        target_blocks = [b["text"] for b in dom.blocks if b.get("in_target")]
        total_target_chars = sum(len(x) for x in target_blocks)

        if total_target_chars >= 120:
            candidate_lines = target_blocks
        else:
            # Hedef class adı standart dışıysa tüm temiz blokları al
            candidate_lines = [b["text"] for b in dom.blocks]

        paragraphs = []
        seen_set = set()
        for ln in candidate_lines:
            ln = ln.strip()
            if not ln:
                continue
            # Sayfa başlığının birebir tekrarıysa ve ilk satırsa atla
            if len(paragraphs) == 0 and ln.lower() == page_title.lower():
                continue
            skip_line = False
            for j_pat in cls.JUNK_LINE_PATTERNS:
                if re.search(j_pat, ln):
                    skip_line = True
                    break
            if skip_line:
                continue
            if len(ln) < 3 and not any(c in ln for c in ('"', "'", "“", "”", "!", "?")):
                continue
            # Ardışık birebir tekrarları önle
            if paragraphs and paragraphs[-1] == ln:
                continue
            paragraphs.append(ln)

        # Bölüm başındaki ve sonundaki navigasyon/başlık kırıntılarını temizle
        while paragraphs and any(re.search(j_pat, paragraphs[0]) for j_pat in cls.JUNK_LINE_PATTERNS):
            paragraphs.pop(0)
        while paragraphs and any(re.search(j_pat, paragraphs[-1]) for j_pat in cls.JUNK_LINE_PATTERNS):
            paragraphs.pop()

        # Kırık cümleleri ve satır sonu kaydırmalarını birleştir
        paragraphs = cls.reflow_broken_sentences(paragraphs)

        if not paragraphs:
            paragraphs = ["Bu bölümün metin içeriği ayrıştırılamadı veya bölüm boş."]

        content_html = "\n".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)
        word_count = sum(len(p.split()) for p in paragraphs)
        reading_time_min = max(1, round(word_count / 180))

        lang_info = NovelTranslationEngine.detect_language(" ".join(paragraphs[:10]))
        return {
            "num": chapter_num,
            "title": page_title,
            "paragraphs": paragraphs,
            "content_html": content_html,
            "word_count": word_count,
            "reading_time_min": reading_time_min,
            "detected_lang": lang_info["code"],
            "detected_lang_name": lang_info["name"],
            "source_url": source_url,
            "prev_url": prev_url,
            "next_url": next_url
        }



# ==================== DETAYLI ÇEVİRİ TELEMETRİ & CANLI LOGLAMA MOTORU ====================
class TranslationTelemetryLogger:
    """
    Kapsamlı Çeviri Telemetri ve Detaylı Loglama Motoru:
    - data/translation_detailed.log (Sistem yöneticisi okunabilir log, UTF-8)
    - data/translation_telemetry.jsonl (Yapılandırılmış son 500 olay)
    - RAM'de son 300 olay (Thread-safe)
    - Canlı model kota/soğuma durumu ve performans istatistikleri
    """
    _LOCK = threading.Lock()
    _EVENTS = collections.deque(maxlen=300)
    _DATA_DIR = APP_DATA_STORAGE_DIR
    _TEXT_LOG_PATH = TRANSLATION_DETAILED_LOG_FILE
    _JSONL_LOG_PATH = TRANSLATION_TELEMETRY_JSONL_FILE
    _DAILY_USAGE_FILE = DAILY_QUOTA_USAGE_FILE
    _DAILY_USAGE_CACHE = {}
    _INITIALIZED = False
    ALL_MODELS = [
        "gemini-cli-oauth",
        "gemini-flash-lite-latest",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-flash-latest",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash",
        "gemini-3.7-flash"
    ]

    MODEL_RPD_LIMITS = {
        "gemini-flash-lite-latest": 500,
        "gemini-3.5-flash-lite": 500,
        "gemini-3.1-flash-lite": 500,
        "gemini-3.1-flash-lite-preview": 500,
        "gemini-flash-latest": 20,
        "gemini-3.6-flash": 20,
        "gemini-3.8-flash": 20,
        "gemini-3-flash-preview": 20,
        "gemini-3.5-flash": 20,
        "gemini-3.7-flash": 20,
    }

    @classmethod
    def _get_current_quota_day_key(cls):
        return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=8)).strftime("%Y-%m-%d")

    @classmethod
    def _get_drive_usage_file(cls):
        try:
            drive_folder = find_desktop_drive_folder()
            if drive_folder and os.path.isdir(drive_folder):
                studio_dir = os.path.join(drive_folder, "Revs Novel Studio")
                os.makedirs(studio_dir, exist_ok=True)
                return os.path.join(studio_dir, "daily_quota_usage.json")
        except Exception:
            pass
        return None

    @classmethod
    def _load_daily_usage(cls):
        local_data = {}
        try:
            if os.path.isfile(cls._DAILY_USAGE_FILE):
                with open(cls._DAILY_USAGE_FILE, "r", encoding="utf-8") as f:
                    local_data = json.load(f)
        except Exception:
            local_data = {}

        drive_fp = cls._get_drive_usage_file()
        drive_data = {}
        if drive_fp and os.path.isfile(drive_fp):
            try:
                with open(drive_fp, "r", encoding="utf-8") as f:
                    drive_data = json.load(f)
            except Exception:
                drive_data = {}

        merged = {}
        all_days = set(list(local_data.keys()) + list(drive_data.keys()))
        for day in all_days:
            merged[day] = {}
            l_day = local_data.get(day, {})
            d_day = drive_data.get(day, {})
            all_models = set(list(l_day.keys()) + list(d_day.keys()))
            for m in all_models:
                merged[day][m] = max(int(l_day.get(m, 0)), int(d_day.get(m, 0)))
        return merged

    @classmethod
    def _save_daily_usage(cls, data):
        try:
            os.makedirs(cls._DATA_DIR, exist_ok=True)
            with open(cls._DAILY_USAGE_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

        try:
            drive_fp = cls._get_drive_usage_file()
            if drive_fp:
                with open(drive_fp, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
        except Exception:
            pass

    @classmethod
    def mark_model_daily_exhausted(cls, model_name: str, max_rpd: int = None):
        cls._ensure_init()
        day_key = cls._get_current_quota_day_key()
        if max_rpd is None or max_rpd <= 0:
            max_rpd = cls.MODEL_RPD_LIMITS.get(model_name, 500)
        with cls._LOCK:
            if day_key not in cls._DAILY_USAGE_CACHE:
                cls._DAILY_USAGE_CACHE[day_key] = {}
            cls._DAILY_USAGE_CACHE[day_key][model_name] = max(
                int(cls._DAILY_USAGE_CACHE[day_key].get(model_name, 0)),
                int(max_rpd)
            )
            cls._save_daily_usage(cls._DAILY_USAGE_CACHE)

    @classmethod
    def get_today_model_usage(cls, model_name: str) -> int:
        cls._ensure_init()
        day_key = cls._get_current_quota_day_key()
        with cls._LOCK:
            return int(cls._DAILY_USAGE_CACHE.get(day_key, {}).get(model_name, 0))

    @classmethod
    def estimate_cli_remaining_pct(cls, cli_used: int, real_cli_quota=None, now=None):
        """Gemini CLI OAuth için kalan yüzdeyi ve soğuma durumunu hesaplar."""
        now_ts = time.time() if now is None else now
        cd_until = NovelTranslationEngine._KEY_MODEL_COOLDOWN.get(("oauth", "gemini-cli-oauth"), 0.0)
        if cd_until > now_ts:
            return 0, True, cd_until - now_ts, False
        if real_cli_quota and "remaining_fraction" in real_cli_quota:
            rem_frac = max(0.0, min(1.0, float(real_cli_quota["remaining_fraction"])))
            baseline = NovelTranslationEngine._REAL_CLI_QUOTA_CACHE.get("baseline_local_used", cli_used)
            delta = max(0, cli_used - baseline)
            rem_pct = round(max(0.0, min(100.0, rem_frac * 100.0 - delta * 0.1)), 1)
            return rem_pct, False, 0.0, True
        rem_pct = round(max(0.0, 100.0 - cli_used * 0.1), 1)
        return rem_pct, False, 0.0, False

    @classmethod
    def _ensure_init(cls):
        if cls._INITIALIZED:
            return
        with cls._LOCK:
            if cls._INITIALIZED:
                return
            cls._INITIALIZED = True
            try:
                os.makedirs(cls._DATA_DIR, exist_ok=True)
                if os.path.isfile(cls._JSONL_LOG_PATH):
                    with open(cls._JSONL_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
                        lines = [l.strip() for l in f if l.strip()]
                    for l in lines[-300:]:
                        try:
                            cls._EVENTS.append(json.loads(l))
                        except Exception:
                            pass
            except Exception:
                pass

            try:
                day_key = cls._get_current_quota_day_key()
                disk_usage = cls._load_daily_usage()
                day_counts = disk_usage.get(day_key, {})

                jsonl_today_counts = collections.defaultdict(int)
                if os.path.isfile(cls._JSONL_LOG_PATH):
                    with open(cls._JSONL_LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                record = json.loads(line)
                                if record.get("type") == "STEP" and str(record.get("status_code")) in ("200", 200):
                                    ts_str = record.get("timestamp")
                                    if ts_str:
                                        rec_dt = datetime.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                                        rec_day = (rec_dt - datetime.timedelta(hours=11)).strftime("%Y-%m-%d")
                                        if rec_day == day_key:
                                            m_name = record.get("model")
                                            if m_name:
                                                jsonl_today_counts[m_name] += 1
                            except Exception:
                                pass

                merged_counts = {}
                all_tracked = set(cls.ALL_MODELS) | set(day_counts.keys()) | set(jsonl_today_counts.keys())
                for m in all_tracked:
                    merged_counts[m] = max(int(day_counts.get(m, 0)), int(jsonl_today_counts.get(m, 0)))

                disk_usage[day_key] = merged_counts
                cls._DAILY_USAGE_CACHE = disk_usage
                cls._save_daily_usage(disk_usage)
            except Exception:
                pass

    @classmethod
    def log_step(cls, novel_title="", chapter_title="", chunk_idx="", stage="", model="",
                 key_mask="", pacer_wait_sec=0.0, cooldown_wait_sec=0.0, http_duration_sec=0.0,
                 status_code=200, est_input_tokens=0, est_output_tokens=0, error_type="",
                 error_detail="", cooldown_applied_sec=0.0):
        cls._ensure_init()
        now_dt = datetime.datetime.now()
        ts = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        tm = now_dt.strftime("%H:%M:%S")

        detail_txt = error_detail or ""
        if status_code == 200 and not detail_txt:
            detail_txt = f"HTTP: {float(http_duration_sec or 0.0):.1f}s | Pacer: {float(pacer_wait_sec or 0.0):.1f}s | ~{int(est_input_tokens or 0)}->{int(est_output_tokens or 0)} tok"

        evt = {
            "type": "STEP",
            "timestamp": ts,
            "time": tm,
            "novel_title": novel_title or "",
            "chapter_title": chapter_title or "Bölüm ?",
            "chunk_idx": chunk_idx or "1/1",
            "stage": stage or "Aşama 1",
            "model": model or "gemini",
            "key_mask": key_mask or "...",
            "pacer_wait_sec": round(float(pacer_wait_sec or 0.0), 2),
            "cooldown_wait_sec": round(float(cooldown_wait_sec or 0.0), 2),
            "http_duration_sec": round(float(http_duration_sec or 0.0), 2),
            "status_code": status_code,
            "est_input_tokens": int(est_input_tokens or 0),
            "est_output_tokens": int(est_output_tokens or 0),
            "error_type": error_type or "",
            "error_detail": detail_txt,
            "detail": detail_txt,
            "cooldown_applied_sec": round(float(cooldown_applied_sec or 0.0), 1)
        }

        with cls._LOCK:
            cls._EVENTS.append(evt)
            c_title = evt["chapter_title"]
            c_idx = evt["chunk_idx"]
            stg = evt["stage"]
            mdl = evt["model"]
            p_wait = evt["pacer_wait_sec"]
            c_wait = evt["cooldown_wait_sec"]
            h_sec = evt["http_duration_sec"]
            sc = evt["status_code"]
            in_t = evt["est_input_tokens"]
            out_t = evt["est_output_tokens"]
            err_t = evt["error_type"]
            err_d = evt["error_detail"]
            cd_app = evt["cooldown_applied_sec"]

            if sc == 200:
                line = f"[{ts}] [ADIM] {c_title} | {c_idx} | {stg} | Model: {mdl} | Pacer Bekleme: {p_wait:.1f}s | Kota Bekleme: {c_wait:.1f}s | HTTP: {h_sec:.1f}s | Durum: 200 OK (~{in_t} -> ~{out_t} token)\n"
                try:
                    day_key = cls._get_current_quota_day_key()
                    if day_key not in cls._DAILY_USAGE_CACHE:
                        cls._DAILY_USAGE_CACHE[day_key] = {}
                    cur = int(cls._DAILY_USAGE_CACHE[day_key].get(mdl, 0)) + 1
                    cls._DAILY_USAGE_CACHE[day_key][mdl] = cur
                    cls._save_daily_usage(cls._DAILY_USAGE_CACHE)
                except Exception:
                    pass
            elif sc == 429 or "429" in str(err_t) or "TPM" in str(err_t) or "RPM" in str(err_t) or "RPD" in str(err_t):
                cd_label = f"{int(cd_app)}s RAM" if cd_app <= 90.0 else f"{int(cd_app)}s Disk (RPD)"
                line = f"[{ts}] [UYARI-429] {c_title} | {c_idx} | {stg} | Model: {mdl} | Hata: {err_t} ({err_d}) | Soğuma: {cd_label}\n"
            else:
                line = f"[{ts}] [HATA-{sc}] {c_title} | {c_idx} | {stg} | Model: {mdl} | Hata: {err_t} ({err_d})\n"

            cls._append_log_files(line, evt)

    @classmethod
    def log_wait(cls, novel_title="", chapter_title="", chunk_idx="", wait_sec=0.0, reason=""):
        cls._ensure_init()
        now_dt = datetime.datetime.now()
        ts = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        tm = now_dt.strftime("%H:%M:%S")
        evt = {
            "type": "WAIT",
            "timestamp": ts,
            "time": tm,
            "novel_title": novel_title or "",
            "chapter_title": chapter_title or "Bölüm ?",
            "chunk_idx": chunk_idx or "1/1",
            "wait_sec": round(float(wait_sec or 0.0), 2),
            "reason": reason or "",
            "detail": reason or "",
            "error_detail": reason or ""
        }
        with cls._LOCK:
            cls._EVENTS.append(evt)
            line = f"[{ts}] [BEKLEME] {evt['chapter_title']} | {evt['chunk_idx']} | {reason}\n"
            cls._append_log_files(line, evt)

    @classmethod
    def log_chapter_summary(cls, novel_title="", chapter_title="", total_duration_sec=0.0,
                            net_http_sec=0.0, total_wait_sec=0.0, stage3_morph_ms=0.0,
                            paragraph_count=0, chunk_count=1, models_used=None,
                            failed_attempts_count=0, failed_attempts_summary="", final_status=""):
        cls._ensure_init()
        now_dt = datetime.datetime.now()
        ts = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        tm = now_dt.strftime("%H:%M:%S")
        models = models_used or []
        models_str = ", ".join(models) if models else "gemini"
        summary_detail = f"Toplam: {float(total_duration_sec or 0.0):.1f}s (Net LLM: {float(net_http_sec or 0.0):.1f}s, Bekleme: {float(total_wait_sec or 0.0):.1f}s, Morfoloji: {float(stage3_morph_ms or 0.0):.0f}ms) | {int(paragraph_count or 0)} prg"

        evt = {
            "type": "CHAPTER_SUMMARY",
            "timestamp": ts,
            "time": tm,
            "novel_title": novel_title or "",
            "chapter_title": chapter_title or "Bölüm ?",
            "total_duration_sec": round(float(total_duration_sec or 0.0), 2),
            "net_http_sec": round(float(net_http_sec or 0.0), 2),
            "total_wait_sec": round(float(total_wait_sec or 0.0), 2),
            "stage3_morph_ms": round(float(stage3_morph_ms or 0.0), 1),
            "paragraph_count": int(paragraph_count or 0),
            "chunk_count": int(chunk_count or 1),
            "model": models_str,
            "models_used": models,
            "detail": summary_detail,
            "error_detail": summary_detail,
            "failed_attempts_count": int(failed_attempts_count or 0),
            "failed_attempts_summary": failed_attempts_summary or "",
            "final_status": final_status or "SUCCESS (Gemini AI)"
        }

        with cls._LOCK:
            cls._EVENTS.append(evt)
            c_title = evt["chapter_title"]
            tot = evt["total_duration_sec"]
            net_h = evt["net_http_sec"]
            t_wait = evt["total_wait_sec"]
            morph_ms = evt["stage3_morph_ms"]
            fails = evt["failed_attempts_count"]
            stat = evt["final_status"]
            line = f"[{ts}] [BÖLÜM ÖZETİ] {c_title} {stat} | Toplam: {tot:.1f}s (Net LLM: {net_h:.1f}s, Pacer/Kota Bekleme: {t_wait:.1f}s, Morfoloji: {morph_ms:.0f}ms) | Modeller: {models_str} | Hata/Tekrar: {fails}\n"
            cls._append_log_files(line, evt)

    @classmethod
    def _append_log_files(cls, line, evt):
        try:
            os.makedirs(cls._DATA_DIR, exist_ok=True)
            with open(cls._TEXT_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
        try:
            with open(cls._JSONL_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(evt, ensure_ascii=False) + "\n")
        except Exception:
            pass

    @classmethod
    def get_telemetry_data(cls, keys=None, force_probe=False):
        cls._ensure_init()
        with cls._LOCK:
            raw_events = list(cls._EVENTS)

        steps = [e for e in raw_events if e.get("type") == "STEP"]
        summaries = [e for e in raw_events if e.get("type") == "CHAPTER_SUMMARY"]

        total_chapters = len(summaries)
        avg_ch_dur = round(sum(s.get("total_duration_sec", 0.0) for s in summaries) / max(1, total_chapters), 1) if total_chapters else 0.0
        avg_wait = round(sum(s.get("total_wait_sec", 0.0) for s in summaries) / max(1, total_chapters), 1) if total_chapters else 0.0
        last_dur = round(summaries[-1].get("total_duration_sec", 0.0), 1) if summaries else 0.0

        ok_count = sum(1 for st in steps if st.get("status_code") == 200)
        c429_count = sum(1 for st in steps if st.get("status_code") == 429 or "429" in str(st.get("error_type", "")))
        succ_rate = round((ok_count / max(1, ok_count + c429_count)) * 100, 1)

        ALL_MODELS = [
            m for m in getattr(cls, "ALL_MODELS", [
                "gemini-cli-oauth",
                "gemini-flash-lite-latest",
                "gemini-3.5-flash-lite",
                "gemini-3.1-flash-lite",
                "gemini-3.1-flash-lite-preview",
                "gemini-flash-latest",
                "gemini-3.6-flash",
                "gemini-3.8-flash",
                "gemini-3-flash-preview",
                "gemini-3.5-flash",
                "gemini-3.7-flash"
            ]) if "/" not in m
        ]

        parsed_keys = []
        if isinstance(keys, str):
            parsed_keys = [k.strip() for k in keys.split(",") if k.strip()]
        elif isinstance(keys, (list, tuple, set)):
            parsed_keys = [k for k in keys if isinstance(k, str) and k.strip()]

        now = time.time()
        cli_available = bool(NovelTranslationEngine._find_gemini_cli_executable())
        cli_enabled = getattr(NovelTranslationEngine, "USE_GEMINI_CLI", False)
        real_cli_quota = NovelTranslationEngine.probe_real_antigravity_quota(force=force_probe)
        fmt_num = lambda n: f"{int(n):,}".replace(",", ".")
        model_status_list = []
        for m in ALL_MODELS:
            m_steps = [st for st in steps if st.get("model") == m]
            m_ok = sum(1 for st in m_steps if st.get("status_code") == 200)
            m_429 = sum(1 for st in m_steps if st.get("status_code") == 429)
            used_today = cls.get_today_model_usage(m)
            actual_ok = max(m_ok, used_today)
            limit_label = ""
            rem_pct = None

            if m == "gemini-cli-oauth":
                limit_label = "OAuth Kota (%)"
                max_rpd = None
                rem_rpd = None
                is_avail = cli_available or bool(NovelTranslationEngine._GEMINI_CLI_PATH) or used_today > 0
                if not is_avail:
                    rem_pct = 0
                    status_text = "CLI BULUNAMADI"
                    badge = "cooldown"
                    rem_s = 0.0
                elif not cli_enabled:
                    rem_pct = round(max(0.0, 100.0 - used_today * 0.1), 1)
                    status_text = "DEVRE DIŞI (Ayarlardan Kapalı)"
                    badge = "cooldown"
                    rem_s = 0.0
                else:
                    rem_pct, is_cli_cd, cd_rem_s, is_real = cls.estimate_cli_remaining_pct(
                        used_today, real_cli_quota=real_cli_quota, now=now
                    )
                    if is_cli_cd:
                        rem_s = cd_rem_s
                        status_text = f"%0 — Soğumada ({int(rem_s)}s kaldı • Oturum: {m_ok} istek)"
                        badge = "cooldown"
                    elif is_real:
                        if rem_pct > 0:
                            status_text = f"AKTİF (Gerçek Sunucu Kotası: %{rem_pct:g} Kaldı • Oturum: {m_ok} istek)"
                            badge = "active"
                        else:
                            status_text = f"%0 Kaldı — Sunucuda Tükendi (Oturum: {m_ok} istek)"
                            badge = "exhausted"
                        rem_s = 0.0
                    else:
                        if rem_pct > 0:
                            status_text = f"AKTİF (%{rem_pct:g} Kaldı • Oturum: {m_ok} istek)"
                            badge = "active"
                        else:
                            status_text = f"%0 Kaldı — Tahminî Günlük Limit Dolu (Oturum: {m_ok} istek)"
                            badge = "exhausted"
                        rem_s = 0.0
            elif m in NovelTranslationEngine._INVALID_MODELS:
                limit_label = "Desteklenmiyor (404)"
                max_rpd = 0
                rem_rpd = 0
                status_text = "DESTEKLENMİYOR (404)"
                badge = "exhausted"
                rem_s = 0.0
            else:
                key_mult = max(1, len(parsed_keys))
                base_rpd = cls.MODEL_RPD_LIMITS.get(m, 20)
                max_rpd = base_rpd * key_mult
                limit_label = f"{fmt_num(max_rpd)} RPD"
                rem_rpd = max(0, max_rpd - used_today)

                cd_until = 0.0
                if parsed_keys:
                    cd_until = max([NovelTranslationEngine._KEY_MODEL_COOLDOWN.get((k, m), 0.0) for k in parsed_keys], default=0.0)
                else:
                    cd_until = max([val for (k, mod), val in NovelTranslationEngine._KEY_MODEL_COOLDOWN.items() if mod == m], default=0.0)

                if cd_until <= now:
                    if rem_rpd > 0:
                        status_text = f"AKTİF (Kalan: {fmt_num(rem_rpd)} / {fmt_num(max_rpd)} RPD)"
                        badge = "active"
                    else:
                        status_text = f"GÜNLÜK LİMİT DOLU (0 / {fmt_num(max_rpd)} RPD — Sunucuda Tükendi)"
                        badge = "exhausted"
                    rem_s = 0.0
                else:
                    rem_s = cd_until - now
                    if rem_s <= 90.0:
                        status_text = f"DAKİKALIK SOĞUMA ({int(rem_s)}s kaldı | Kalan: {fmt_num(rem_rpd)} / {fmt_num(max_rpd)})"
                        badge = "cooldown"
                    else:
                        dt = datetime.datetime.fromtimestamp(cd_until)
                        status_text = f"GÜNLÜK LİMİT DOLU (Yarın {dt.strftime('%H:%M')}'a kadar | Kalan: {fmt_num(rem_rpd)} / {fmt_num(max_rpd)})"
                        badge = "exhausted"

            model_status_list.append({
                "model": m,
                "status": status_text,
                "badge": badge,
                "rem_sec": round(rem_s, 1),
                "ok_count": actual_ok,
                "fail_count": m_429,
                "limit_label": limit_label,
                "remaining_pct": rem_pct,
                "daily_limit": max_rpd,
                "daily_used": used_today,
                "daily_remaining": rem_rpd
            })

        return {
            "events": list(reversed(raw_events[-200:])),
            "stats": {
                "total_chapters": total_chapters,
                "avg_chapter_duration_sec": avg_ch_dur,
                "avg_wait_sec": avg_wait,
                "last_chapter_duration_sec": last_dur,
                "total_200_ok": ok_count,
                "total_429": c429_count,
                "success_rate_pct": succ_rate
            },
            "model_status": model_status_list,
            "log_file_path": os.path.abspath(cls._TEXT_LOG_PATH)
        }

    @classmethod
    def clear_telemetry(cls):
        cls._ensure_init()
        with cls._LOCK:
            cls._EVENTS.clear()
            try:
                day_key = cls._get_current_quota_day_key()
                if day_key in cls._DAILY_USAGE_CACHE:
                    cls._DAILY_USAGE_CACHE[day_key] = {}
                    cls._save_daily_usage(cls._DAILY_USAGE_CACHE)
            except Exception:
                pass
            try:
                os.makedirs(cls._DATA_DIR, exist_ok=True)
                with open(cls._TEXT_LOG_PATH, "w", encoding="utf-8") as f:
                    f.write(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [SİSTEM] Çeviri logları sıfırlandı.\n")
                with open(cls._JSONL_LOG_PATH, "w", encoding="utf-8") as f:
                    f.write("")
            except Exception:
                pass
        return True

    @classmethod
    def get_log_file_path(cls):
        return os.path.abspath(cls._TEXT_LOG_PATH)


# ==================== OTOMATİK DİL ALGILAMA & GEMINI 3.8 + AKILLI ÇEVİRİ MOTORU (v0.5) ====================
class NovelTranslationEngine:
    """
    v0.5 Çeviri Motoru:
    1) Otomatik Dil Algılama (TR, EN, KO, ZH, JA, RU, ES, FR vb.)
    2) Gemini API Akıllı Model Çözücü (gemini-3.8-flash varsayılan + 404 durumunda hata mesajındaki
       önerilen modeli veya /v1beta/models listesindeki aktif modeli otomatik bulup anında yeniden deneme!)
    3) API'siz (Ücretsiz) Çok Katmanlı Çeviri Motoru:
       - 'sl=auto' hatasını önlemek için açık kaynak dil kodu (sl=en / sl=tr) kullanır.
       - 'Bölüm X:' önekini ayırıp başlığı çevirdikten sonra tekrar birleştirir.
       - Sözlük terimlerini çeviri öncesinde Türkçe kelime olarak değil, nötr yer tutucu (__GL0__)
         veya çeviri sonrası eşleştirme ile uygular; böylece çeviri motoru cümleyi Türkçe sanıp atlamaz!
       - POST translate.googleapis.com -> clients5.google.com -> MyMemory -> Yerleşik Edebi Çeviri yedek zinciri.
    """

    LANG_NAMES = {
        "tr": "Türkçe (TR)",
        "en": "İngilizce (EN)",
        "ko": "Korece (KO)",
        "zh": "Çince (ZH)",
        "ja": "Japonca (JA)",
        "ru": "Rusça (RU)",
        "es": "İspanyolca (ES)",
        "fr": "Fransızca (FR)",
        "de": "Almanca (DE)",
        "auto": "Bilinmeyen"
    }

    TR_WORDS = {
        "ve", "bir", "bu", "için", "ile", "olarak", "ama", "daha", "çok", "dedi",
        "içinde", "doğru", "kadar", "sonra", "önce", "onun", "gibi", "olan",
        "ancak", "kendi", "üzerine", "gözlerini", "bölüm", "değil", "var", "yok"
    }
    EN_WORDS = {
        "the", "and", "of", "to", "in", "was", "his", "her", "that", "with",
        "from", "said", "looked", "chapter", "had", "for", "not", "but", "they",
        "you", "this", "have", "into", "would", "could", "their", "eyes", "mana",
        "webnovel", "recommended", "illustrations", "notes", "upon", "above"
    }

    _DISCOVERED_GEMINI_MODEL = None
    _DISCOVERED_MODELS_LIST = None
    _INVALID_MODELS = {
        "gemini-4-hydrogen", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro",
        "gemini-omni-1.1-flash", "gemini-omni-1.2-flash", "gemini-omni-flash-preview",
        "gemini-3.1-pro-preview-customtools", "gemini-3.1-pro-preview"
    }
    _GEMINI_PACER_LOCK = threading.Lock()
    _LAST_REQUEST_TS = 0.0

    COMMON_EN_VOCABULARY = {
        'the', 'be', 'to', 'of', 'and', 'a', 'in', 'that', 'have', 'i', 'it', 'for', 'not', 'on', 'with', 'he', 'as', 'you',
        'do', 'at', 'this', 'but', 'his', 'by', 'from', 'they', 'we', 'say', 'her', 'she', 'or', 'an', 'will', 'my', 'one',
        'all', 'would', 'there', 'their', 'what', 'so', 'up', 'out', 'if', 'about', 'who', 'get', 'which', 'go', 'me', 'when',
        'make', 'can', 'like', 'time', 'no', 'just', 'him', 'know', 'take', 'people', 'into', 'year', 'your', 'good', 'some',
        'could', 'them', 'see', 'other', 'than', 'then', 'now', 'look', 'only', 'come', 'its', 'over', 'think', 'also', 'back',
        'after', 'use', 'two', 'how', 'our', 'work', 'first', 'well', 'way', 'even', 'new', 'want', 'because', 'any', 'these',
        'give', 'day', 'most', 'us', 'mind', 'place', 'things', 'thing', 'something', 'everything', 'nothing', 'anything',
        'mirror', 'words', 'word', 'thoughts', 'thought', 'based', 'certain', 'unexpected', 'real', 'abilities', 'ability',
        'underground', 'emergency', 'center', 'person', 'plans', 'plan', 'changes', 'change', 'stage', 'hint', 'sudden',
        'didn', 'don', 'doesn', 'won', 'wasn', 'weren', 'hasn', 'haven', 'hadn', 'shouldn', 'wouldn', 'couldn', 'cannot',
        'yes', 'yeah', 'right', 'left', 'still', 'almost', 'already', 'soon', 'later', 'never', 'always', 'often',
        'sometimes', 'today', 'tonight', 'tomorrow', 'yesterday', 'inside', 'outside', 'around', 'upon', 'onto', 'within',
        'desire', 'psychological', 'hospital', 'team', 'face', 'eyes', 'eye', 'hand', 'hands', 'head', 'voice', 'sound',
        'door', 'room', 'house', 'street', 'city', 'world', 'stone', 'sword', 'paper', 'letter', 'step', 'steps',
        'walk', 'walked', 'stand', 'stood', 'sit', 'sat', 'run', 'ran', 'fall', 'fell', 'hear', 'heard', 'watch', 'watched',
        'seem', 'seemed', 'appear', 'appeared', 'feel', 'felt', 'find', 'found', 'show', 'showed', 'ask', 'asked',
        'answer', 'answered', 'reply', 'replied', 'tell', 'told', 'speak', 'spoke', 'talk', 'talked', 'call', 'called',
        'leave', 'left', 'return', 'returned', 'stay', 'stayed', 'wait', 'waited', 'stop', 'stopped', 'start', 'started',
        'begin', 'began', 'open', 'opened', 'close', 'closed', 'hold', 'held', 'turn', 'turned', 'bring', 'brought',
        'keep', 'kept', 'let', 'help', 'helped', 'save', 'saved', 'kill', 'killed', 'die', 'died', 'live', 'lived',
        'reach', 'reached', 'pass', 'passed', 'pull', 'pulled', 'push', 'pushed', 'break', 'broke', 'broken',
        'cut', 'send', 'sent', 'build', 'built', 'understand', 'understood', 'remember', 'remembered',
        'forget', 'forgot', 'forgotten', 'follow', 'followed', 'lead', 'led', 'create', 'created', 'allow', 'allowed',
        'alright', 'prank', 'dream', 'dreams', 'sun', 'moon', 'star', 'stars',
        'light', 'dark', 'darkness', 'shadow', 'shadows', 'fire', 'water', 'wind', 'earth', 'blood', 'flesh', 'bone',
        'heart', 'soul', 'body', 'corpse', 'life', 'death', 'truth', 'secret', 'secrets', 'power', 'powers',
        'force', 'energy', 'matter', 'form', 'space', 'history', 'memory', 'memories', 'danger', 'dangers', 'hidden',
        'magazine', 'kingdom', 'continent', 'northern', 'republic', 'southern', 'undercurrents', 'attempt', 'lick',
        'different', 'monster', 'getting', 'actually', 'spring', 'suspect', 'straightforward', 'celebration',
        'scene', 'moment', 'minutes', 'minute', 'hour', 'hours', 'seconds', 'second', 'front', 'behind', 'side',
        'sides', 'corner', 'ground', 'floor', 'wall', 'walls', 'ceiling', 'window', 'windows', 'glass',
        'table', 'chair', 'bed', 'clothes', 'coat', 'hat', 'shoes', 'pocket', 'bag', 'box', 'cup',
        'morning', 'afternoon', 'evening', 'night', 'midnight', 'dawn', 'dusk', 'air', 'breath', 'sigh', 'sighs',
        'smile', 'smiles', 'laughed', 'laugh', 'gaze', 'glance', 'expression', 'tone', 'feeling', 'sense',
        'reason', 'matter', 'situation', 'problem', 'trouble', 'case', 'fact', 'point', 'state', 'condition',
        'action', 'reaction', 'result', 'effect', 'manner', 'course', 'part', 'parts', 'piece', 'pieces',
        'group', 'member', 'members', 'line', 'lines', 'name', 'names', 'title', 'number', 'numbers',
        'level', 'levels', 'kind', 'kinds', 'type', 'types', 'sort', 'sorts', 'degree', 'rate', 'speed',
        'high', 'low', 'deep', 'shallow', 'wide', 'narrow', 'long', 'short', 'big', 'small', 'large', 'tiny',
        'heavy', 'strong', 'weak', 'hard', 'soft', 'thick', 'thin', 'hot', 'cold', 'warm', 'cool',
        'bright', 'dim', 'clear', 'vague', 'loud', 'quiet', 'silent', 'fast', 'slow', 'quick', 'calm',
        'strange', 'weird', 'normal', 'ordinary', 'common', 'rare', 'special', 'simple', 'complex',
        'easy', 'difficult', 'possible', 'impossible', 'true', 'false', 'fine', 'great',
        # Kurgusal tek kelimelik cins isimler (asla tek başına sözlüğe girip ZXGLOSS ile bozulamaz)
        'potion', 'spirit', 'mirror', 'dream', 'abyss', 'scales', 'charm', 'corpse', 'eyeball',
        'barrier', 'corridor', 'elevator', 'ward', 'dean', 'mother', 'child', 'god', 'devil',
        'demoness', 'witch', 'sequence', 'pathway'
    }

    SINGLE_COMMON_NOUN_KEYS = {
        'potion', 'spirit', 'mirror', 'dream', 'abyss', 'scales', 'charm', 'amulet',
        'barrier', 'corridor', 'elevator', 'ward', 'dean', 'mother', 'father', 'child',
        'god', 'goddess', 'devil', 'demoness', 'witch', 'hunter', 'spectator', 'seer',
        'tyrant', 'priest', 'warrior', 'bard', 'cleric', 'sorcerer', 'king', 'queen',
        'emperor', 'empress', 'prince', 'princess', 'lord', 'lady', 'duke', 'earl',
        'baron', 'sequence', 'pathway', 'catastrophe', 'affliction', 'despair',
        'monarch', 'sovereign', 'deity', 'primordial'
    }

    SINGLE_COMMON_NOUN_VALUES = {
        'ayna', 'iksir', 'ruh', 'rüya', 'ruya', 'uçurum', 'ucurum', 'pullar', 'tılsım',
        'tilsim', 'büyü', 'buyu', 'yol', 'sıra', 'sira', 'şeytan', 'seytan', 'cadı',
        'cadi', 'tanrı', 'tanri', 'tanrıça', 'tanrica', 'ana', 'anne', 'baba', 'çocuk',
        'cocuk', 'hükümdar', 'hukumdar', 'kral', 'kraliçe', 'kralice', 'iblis', 'iblise'
    }

    START_BLACKLIST = {'unless', 'since', 'recalling', 'getting', 'am', 'is', 'are', 'was', 'were', 'had', 'have', 'having', 'with', 'without', 'because', 'although', 'though', 'while', 'when', 'if', 'then', 'so', 'and', 'but', 'or', 'at', 'in', 'on', 'by', 'for', 'from', 'to', 'into', 'onto', 'upon', 'about', 'after', 'before', 'praise', 'trap', 'event', 'even', 'many', 'more', 'most', 'some', 'any'}
    END_BLACKLIST = {'at', 'the', 'a', 'an', 'of', 'in', 'on', 'with', 'to', 'and', 'or', 'within', 'for', 'from', 'by', 'upon', 'into', 'onto', 'about', 'as', 'than', 'so', 'then', 'if', 'but'}

    REVERSED_GLOSSARY_KEYS = {
        'haz cadısı', 'aşkın', 'papaz', 'eski han', 'savoie çetesi', 'zehirli mahmuz çetesi',
        'altın horoz hanı', 'rüya harabeleri', 'alevli canavar', 'düşmüş merkür', 'görünmezlik',
        'avcı yolu', 'siyah diken sembolü', 'ateş kuzgunları', 'kırmızı çizmeli', 'avcı ötesi',
        'sıra ötesi', 'dizinin ötesindekiler', 'aşkın silahı'
    }

    SENTENCE_FRAGMENT_WORDS = {
        'continues', 'spinning', 'despite', 'drinking', 'activating', 'send',
        'recalling', 'getting', 'happens', 'looking', 'walking', 'running',
        'talking', 'standing', 'sitting', 'eating', 'holding'
    }

    DISALLOWED_SINGLE_WORDS = {
        'doctor', 'reporter', 'secretary', 'patient', 'professor', 'biologist', 'psychiatrist',
        'butler', 'servants', 'shepherd', 'cathedral', 'church', 'sanctuary', 'hammer', 'lion',
        'gardener', 'superintendent', 'actor', 'actors', 'recipient', 'scrooge', 'courtesan',
        'booth', 'cologne', 'lightning', 'miracle', 'rebirth', 'provocation', 'invisibility',
        'lie', 'error', 'undying', 'saint', 'bishop', 'murals', 'vermin', 'pillar', 'prototype',
        'guardian', 'keeper', 'gatekeeper', 'sage', 'alchemist', 'artisan', 'trolley', 'stele',
        'reaper', 'genie', 'brokers', 'wanderer', 'sufferer', 'abomination', 'planter', 'wraith',
        'traveler', 'wander', 'conqueror', 'blasphemer', 'cataclysm', 'druid', 'discerner',
        'lightseeker', 'glory', 'angel', 'assassin', 'observer', 'cupid', 'inquisition',
        'psychic', 'arcane', 'creature', 'padre', 'demigod', 'hypnotist', 'dancer', 'pugilist',
        'notary', 'giant', 'clown', 'magician', 'purifier', 'purifiers', 'bestower', 'bestowed',
        'boon', 'grafting', 'isotope', 'warlock', 'academy', 'vortex', 'clairvoyant', 'soothsayer',
        'cogitation', 'orderly', 'ascetic', 'gourmet', 'placate', 'precision', 'plague',
        'instigator', 'unaging', 'unshadowed', 'corruptor', 'destroyer', 'contractee', 'grafted',
        'parasitized', 'instigation', 'informatize', 'mysticologist', 'pallbearer', 'conspirer',
        'initiates', 'villain', 'sower', 'mirror', 'potion', 'charm', 'abyss', 'dream'
    }

    GLOSSARY_TITLE_PREFIX_RE = re.compile(
        r"^(?:the|mr\.?|mrs\.?|ms\.?|miss|madame|madam|ma['’]?am|maam|(?:lady|lord)(?!\s+of\b)|sir|captain|"
        r"inspector|archbishop|pope|king|queen|prince|princess|duke|duchess|earl|"
        r"count|countess|baron|baroness|viscount|marquis|father|mother|saint|"
        r"saintess|elder|master|grandmaster|deacon|bishop|cardinal|reverend|"
        r"doctor|dr\.?|professor|prof\.?)\s+",
        re.IGNORECASE,
    )

    GLOSSARY_CANON_PREFIX_RE = re.compile(
        r"^(?:the|mr\.?|mrs\.?|ms\.?|miss|madame|madam|ma['’]?am|maam|sir|(?:lord|lady)(?!\s+of\b))\s+",
        re.IGNORECASE,
    )

    GLOSSARY_HONORIFIC_START_RE = re.compile(
        r"^(?:mr\.?|mrs\.?|ms\.?|miss|madame|madam|ma['’]?am|maam|sir|(?:lord|lady)(?!\s+of\b))\s+",
        re.IGNORECASE,
    )

    GLOSSARY_NON_PLURAL_WORDS = {
        "hermes", "series", "species", "lens", "news", "mars", "chaos", "abyss",
        "atlas", "pualis", "edwards", "james", "charles", "thomas", "louis",
        "lucas", "marcus", "paris", "means", "corps", "arms", "woods", "clothes",
        "glasses", "chess", "dress", "cross", "glass", "grass", "brass", "class",
        "pass", "mass", "boss", "loss", "moss", "kiss", "miss", "bliss", "hiss",
        "status", "virus", "focus", "bonus", "genus", "nexus", "lotus", "radius",
        "cactus", "campus", "chorus", "circus", "citrus", "corpus", "exodus",
        "fungus", "genius", "hiatus", "magus", "minus", "mucus", "nimbus", "opus",
        "plus", "sinus", "surplus", "venus", "basis", "crisis", "oasis", "thesis",
        "axis", "iris", "ibis", "aegis", "mantis", "pelvis", "tennis", "genesis",
        "nemesis", "synthesis", "analysis", "paralysis", "cosmos", "ethos", "pathos",
        "logos", "minos", "chronos", "thanatos", "canvas", "texas", "kansas", "gas",
    }

    GLOSSARY_TURKISH_KEY_SUFFIXES = {
        "caddesi", "sokağı", "sokagi", "meydanı", "meydani", "tarikatı", "tarikati",
        "kilisesi", "madenleri", "barı", "bari", "derneği", "dernegi", "şirketi",
        "sirketi", "çetesi", "cetesi", "loncası", "loncasi", "ailesi", "hanı", "hani",
        "kulesi", "yolu", "iksiri", "tılsımı", "tilsimi", "bölümü", "bolumu",
        "sarayı", "sarayi", "ormanı", "ormani", "adası", "adasi", "limanı", "limani",
        "köprüsü", "koprusu", "kalesi", "tapınağı", "tapinagi", "şehri", "sehri",
        "kasabası", "kasabasi", "köyü", "koyu", "ülkesi", "ulkesi", "imparatorluğu",
        "imparatorlugu", "krallığı", "kralligi", "grubu", "takımı", "takimi",
        "departmanı", "departmani", "olayı", "olayi", "yöntemi", "yontemi",
    }

    GLOSSARY_LORE_MARKERS = {
        "abyss", "abyssal", "demonic", "demon", "demoness", "beyonder", "spirit",
        "astral", "mystic", "mystical", "arcane", "sacred", "divine", "cursed",
        "ancient", "celestial", "eternal", "eldritch", "shadow", "soul", "potion",
        "charm", "artifact", "pathway", "sequence", "order", "sect", "church",
        "cult", "society", "brotherhood", "gang", "mob", "guild", "clan", "empire",
        "kingdom", "tarot", "ritual", "sealed", "uniqueness", "angel", "saint",
        "monarch", "sovereign", "primordial", "blasphemy", "catastrophe", "calamity",
        "crimson", "transmigration", "sefirah", "castle", "fool", "hermit", "chariot",
        "tower", "dagger", "dragon", "warlock", "vampire", "zombie", "wraith",
        "puppet", "marionette", "oracle", "prophet", "alchemist", "witch", "occult",
    }

    GLOSSARY_BLOAT_PROFESSIONS = {
        "professor", "lecturer", "instructor", "teacher", "student", "doctor",
        "physician", "surgeon", "nurse", "lawyer", "attorney", "judge", "accountant",
        "engineer", "architect", "journalist", "reporter", "editor", "secretary",
        "manager", "director", "administrator", "clerk", "cashier", "waiter",
        "waitress", "bartender", "chef", "cook", "baker", "butcher", "tailor",
        "barber", "driver", "coachman", "sailor", "fisherman", "farmer", "miner",
        "worker", "laborer", "merchant", "trader", "shopkeeper", "policeman",
        "detective", "constable", "sergeant", "corporal", "soldier", "officer",
        "butler", "maid", "servant", "footman", "valet", "chauffeur", "gardener",
        "janitor", "librarian", "dentist", "pharmacist", "psychiatrist",
        "psychologist", "therapist", "biologist", "chemist", "physicist",
        "historian", "scientist", "researcher", "technician", "mechanic",
        "carpenter", "plumber", "electrician", "mason", "blacksmith", "intern",
        "resident", "dean", "principal", "counselor", "advisor", "consultant",
        "inspector", "superintendent", "commissioner", "mayor", "governor",
        "minister", "ambassador", "senator", "congressman", "representative",
        "assistant", "associate", "apprentice", "trainee",
    }

    GLOSSARY_BLOAT_PROF_MODIFIERS = {
        "associate", "assistant", "senior", "junior", "chief", "head", "deputy",
        "vice", "former", "retired", "young", "old", "local", "private", "personal",
        "family", "royal", "imperial", "military", "police", "medical", "general",
        "clinical", "visiting", "emeritus", "female", "male", "tall", "short",
        "chief", "executive", "managing", "acting", "part-time", "full-time",
        "university", "college", "school", "hospital", "clinic", "office",
        "department", "administrative", "administration", "sales", "marketing",
    }

    GLOSSARY_BLOAT_FOOD_DRINK = {
        "whiskey", "whisky", "vodka", "brandy", "cognac", "rum", "gin", "tequila",
        "absinthe", "champagne", "bourbon", "liqueur", "cocktail", "martini",
        "beer", "ale", "lager", "stout", "cider", "wine", "coffee", "espresso",
        "latte", "cappuccino", "tea", "juice", "milk", "cream", "soda", "lemonade",
        "soup", "stew", "broth", "salad", "sandwich", "burger", "steak", "roast",
        "bacon", "sausage", "ham", "pork", "beef", "mutton", "lamb", "chicken",
        "duck", "turkey", "salmon", "tuna", "shrimp", "oyster", "lobster", "crab",
        "bread", "toast", "baguette", "croissant", "bun", "pastry", "pie", "tart",
        "cake", "cookie", "biscuit", "muffin", "pancake", "waffle", "pudding",
        "custard", "chocolate", "candy", "caramel", "jam", "jelly", "honey",
        "butter", "cheese", "yogurt", "egg", "omelette", "omelet", "pasta",
        "noodle", "rice", "porridge", "oatmeal", "cereal", "potato", "fries",
        "carrot", "onion", "garlic", "tomato", "cabbage", "spinach", "mushroom",
        "bean", "pea", "corn", "fennel", "pepper", "spice", "cinnamon", "vanilla",
        "mint", "ginger", "apple", "orange", "lemon", "lime", "grape", "peach",
        "pear", "plum", "cherry", "strawberry", "berry", "banana", "melon",
        "olive", "almond", "walnut", "peanut", "sugar", "salt", "vinegar", "sauce",
        "gravy", "ketchup", "mustard", "mayonnaise", "breakfast", "lunch", "dinner",
        "supper", "dessert", "snack", "meal", "appetizer", "beverage", "drink",
        "liqueur", "espresso", "mojito", "margarita", "sangria", "punch",
    }

    GLOSSARY_BLOAT_SUBJECTS = {
        "medicine", "mathematics", "math", "physics", "chemistry", "biology",
        "botany", "zoology", "anatomy", "physiology", "pathology", "pharmacology",
        "surgery", "psychology", "sociology", "anthropology", "archaeology",
        "history", "geography", "geology", "astronomy", "economics", "finance",
        "accounting", "marketing", "management", "jurisprudence", "philosophy",
        "logic", "ethics", "literature", "linguistics", "grammar", "rhetoric",
        "music", "painting", "sculpture", "architecture", "engineering",
        "mechanics", "optics", "thermodynamics", "electricity", "magnetism",
        "statistics", "calculus", "algebra", "geometry", "trigonometry",
        "arithmetic", "science", "education", "pedagogy", "theology", "politics",
        "diplomacy", "etiquette", "cooking", "sewing", "gardening", "farming",
        "navigation", "carpentry", "masonry", "law", "nursing", "dentistry",
    }

    GLOSSARY_BLOAT_SUBJECT_MODIFIERS = {
        "basic", "elementary", "introductory", "intermediate", "advanced", "applied",
        "general", "modern", "classical", "theoretical", "experimental", "clinical",
        "practical", "fundamental", "organic", "inorganic", "human", "world",
        "comparative", "forensic", "internal", "preventive", "social", "political",
        "natural", "physical", "pure", "linear", "discrete", "quantum", "molecular",
        "cellular", "marine", "european", "western", "eastern", "contemporary",
    }

    GLOSSARY_COLOR_DESCRIPTIVE_RE = re.compile(
        r"(?i)\b[a-z]+-(?:colored|coloured|hued|tinted|toned|shaped|sized|length|style|like|looking|haired|eyed|skinned|faced|sleeved|rimmed|patterned)\b"
    )

    GLOSSARY_BLOAT_ORDINARY_MODIFIERS = {
        "aqua", "red", "blue", "green", "yellow", "black", "white", "gray", "grey",
        "brown", "purple", "violet", "pink", "orange", "gold", "golden", "silver",
        "dark", "light", "bright", "dim", "pale", "deep", "shallow", "small", "big",
        "large", "tiny", "huge", "tall", "short", "long", "wide", "narrow", "thick",
        "thin", "heavy", "old", "new", "young", "wooden", "metal", "iron", "steel",
        "stone", "brick", "glass", "paper", "leather", "cloth", "silk", "cotton",
        "wool", "plastic", "rubber", "front", "back", "side", "main", "upper",
        "lower", "left", "right", "inner", "outer", "hot", "cold", "warm", "cool",
        "wet", "dry", "clean", "dirty", "empty", "full", "broken", "damaged",
        "ordinary", "normal", "common", "simple", "plain", "fresh", "sweet", "sour",
        "bitter", "salty", "spicy", "roasted", "baked", "fried", "boiled", "iced",
        "administrative", "administration", "emergency", "medical", "public",
        "private", "local", "national", "central", "regional",
    }

    GLOSSARY_BLOAT_ORDINARY_HEADS = {
        "vortex", "table", "chair", "desk", "bed", "sofa", "couch", "door", "window",
        "wall", "floor", "ceiling", "roof", "stairs", "staircase", "corridor",
        "hallway", "room", "bedroom", "bathroom", "kitchen", "office", "alley",
        "bottle", "cup", "mug", "glass", "plate", "bowl", "spoon", "fork", "knife",
        "bag", "box", "case", "trunk", "chest", "basket", "coat", "jacket", "shirt",
        "dress", "skirt", "pants", "trousers", "hat", "cap", "shoes", "boots",
        "gloves", "scarf", "belt", "watch", "clock", "lamp", "lantern", "candle",
        "pen", "pencil", "notebook", "diary", "letter", "note", "newspaper",
        "magazine", "carriage", "train", "car", "wagon", "cart", "boat", "coin",
        "key", "lock", "chain", "rope", "wire", "cloth", "towel", "blanket",
        "pillow", "curtain", "carpet", "rug", "mirror", "frame", "picture", "photo",
        "group", "team", "department", "center", "centre", "station", "incident",
        "event", "method", "problem", "issue", "matter", "situation", "plan", "idea",
        "report", "record", "file", "document", "form", "list", "schedule", "price",
        "cost", "fee", "tax", "rent", "salary", "wage", "weather", "rain", "snow",
        "wind", "cloud", "fog", "mist", "smoke", "dust", "mud", "sand", "rock",
        "tree", "bush", "flower", "grass", "leaf", "branch", "root", "bird", "dog",
        "cat", "horse", "rat", "mouse", "bug", "insect", "hair", "eyes", "face",
        "hand", "finger", "arm", "leg", "foot", "voice", "smile", "laugh", "tear",
    }

    GLOSSARY_GENERIC_STEMS = {
        "man", "men", "woman", "women", "boy", "girl", "child", "king", "queen",
        "world", "city", "town", "village", "house", "room", "door", "hand",
        "head", "eye", "eyes", "heart", "mind", "soul", "body", "blood", "water",
        "fire", "wind", "earth", "light", "dark", "night", "day", "time", "year",
        "life", "death", "power", "force", "order", "group", "team", "book",
        "page", "word", "name", "place", "thing", "things", "way", "road", "path",
        "part", "side", "end", "start", "work", "star", "sun", "moon", "tower",
        "hermit", "wheel", "strength", "justice", "temperance", "devil", "hanged",
        "fool", "magician", "emperor", "empress", "lovers", "judgment", "judgement",
    }

    @classmethod
    def canonicalize_glossary_key(cls, raw_key):
        """
        Kavram sözlüğü anahtarını kök hâline indirger:
        - Baştaki The / Mr. / Mrs. / Ms. / Miss / Madame / Madam / Ma'am / Sir / Lord / Lady öneklerini soyar.
        - İç ve sondaki 's / ’s / s' iyelik takılarını ve basit çoğul (-s / -es / -ies) takılarını normalize eder.
        - 'Church of The Fool' == 'Church of Fool', 'April Fool's' == 'April Fools' == 'April's Fool'
          ve 'The Hermit' == 'Ma'am Hermit' == 'Hermit' eşleşmelerini tek kökte birleştirir.
        """
        if not raw_key:
            return ""
        st = str(raw_key).lower().replace("’", "'").replace("‘", "'").strip()
        st = re.sub(r"\s+", " ", st)
        prev = None
        while prev != st:
            prev = st
            st = cls.GLOSSARY_CANON_PREFIX_RE.sub("", st).strip()
        # 'of the' -> 'of'
        st = re.sub(r"\bof\s+the\b", "of", st)
        # İyelik eklerini soy ('s ve çoğul iyelik s')
        st = re.sub(r"(?<=[a-z])'s(?=$|\s|[^a-z])", "", st)
        st = re.sub(r"(?<=[a-z])(?<!s)s'(?=$|\s|[^a-z])", "", st)
        st = st.rstrip("'")
        st = re.sub(r"\s+", " ", st).strip()
        if not st:
            return ""
        parts = st.split(" ")
        last = parts[-1]
        if len(last) >= 4 and last not in cls.GLOSSARY_NON_PLURAL_WORDS:
            if len(last) >= 5 and last.endswith("ies"):
                parts[-1] = last[:-3] + "y"
            elif re.search(r"(?:ch|sh|x|z|ss)es$", last) and len(last) >= 5:
                parts[-1] = last[:-2]
            elif last.endswith("s") and last[-2] not in ("s", "u", "i", "o", "a", "'"):
                parts[-1] = last[:-1]
        return " ".join(parts).strip()

    @staticmethod
    def _norm_gloss_key(s):
        if not s:
            return ""
        st = str(s).lower().replace("’", "'").replace("‘", "'").strip()
        st = re.sub(r"^the\s+", "", st)
        st = re.sub(r"\s+", " ", st).strip()
        return st

    @classmethod
    def _split_glossary_aliases(cls, raw_key):
        if not raw_key:
            return []
        parts = [re.sub(r"\s+", " ", p).strip() for p in str(raw_key).split("|")]
        return [p for p in parts if p]

    @classmethod
    def _glossary_stem(cls, phrase):
        if not phrase:
            return ""
        st = str(phrase).lower().replace("’", "'").replace("‘", "'").strip()
        st = re.sub(r"\s+", " ", st)
        prev = None
        while prev != st:
            prev = st
            st = cls.GLOSSARY_TITLE_PREFIX_RE.sub("", st).strip()
        st = re.sub(r"'s$", "", st).strip()
        return st

    @classmethod
    def _build_canon_match_regex(cls, canon_phrase):
        """Kök terimi metinde iyelik ('s / s'), ara 'the' ve basit çoğul toleransıyla arayan regex parçası üretir."""
        tokens = [t for t in str(canon_phrase or "").split() if t]
        if not tokens:
            return ""
        pieces = []
        for idx, tok in enumerate(tokens):
            is_last = (idx == len(tokens) - 1)
            if is_last:
                if tok.endswith("y") and len(tok) >= 4:
                    pieces.append(rf"(?:{re.escape(tok[:-1])}(?:y|ies)|{re.escape(tok)})(?:'s|s'|es|s)?")
                else:
                    pieces.append(rf"{re.escape(tok)}(?:'s|s'|es|s)?")
            else:
                if tok == "of":
                    pieces.append(r"of(?:\s+the)?")
                else:
                    pieces.append(rf"{re.escape(tok)}(?:'s|s'|s)?")
        return r"\s+".join(pieces)

    @classmethod
    def extract_relevant_glossary(cls, glossary_dict, full_text):
        """
        Bölüm metninde geçen kavramları kök bazlı eşleştirmeyle yakalar:
        - Kullanıcının elle eklediği tek kelimelik ve k==v kayıtlarını korur (is_ai_new=False).
        - '|' ile ayrılmış çoklu varyantları (ör. 'Mr. Chariot | The Chariot') destekler.
        - Kök normalizasyonu (canonicalize_glossary_key) sayesinde sözlükte yalnızca 'Hermit' veya 'Fool'
          kayıtlı olsa bile metindeki 'The Hermit', 'Ma'am Hermit', 'The Fool', 'Mr. Fool', 'Fool's'
          kullanımlarını otomatik eşleştirir; 'Madame Pualis' <-> 'Pualis' ve 'April Fool's' <-> 'April Fools'
          varyantlarını yakalar.
        - Prompt'a asla tüm glossary.json basılmaz; yalnızca bu bölümde geçen terimler döndürülür.
        """
        clean_gloss = cls.clean_glossary_dict(glossary_dict or {}, is_ai_new=False)
        if not clean_gloss or not full_text:
            return {}
        text_norm = str(full_text).replace("’", "'").replace("‘", "'")
        text_lower = text_norm.lower()
        relevant = {}

        title_prefix_group = (
            r"(?:the|mr\.?|mrs\.?|ms\.?|miss|madame|madam|ma['’]?am|maam|lady|lord|sir|"
            r"captain|inspector|archbishop|pope|king|queen|prince|princess|"
            r"duke|duchess|earl|count|countess|baron|baroness|viscount|marquis|"
            r"father|mother|saint|saintess|elder|master|grandmaster|deacon|"
            r"bishop|cardinal|reverend|doctor|dr\.?|professor|prof\.?)"
        )

        for k, v in clean_gloss.items():
            aliases = cls._split_glossary_aliases(k)
            matched = False
            for alias in aliases:
                al_low = alias.lower().replace("’", "'").replace("‘", "'")
                canon = cls.canonicalize_glossary_key(alias)
                stem = cls._glossary_stem(alias)
                root = canon or stem or al_low
                if not root:
                    continue

                # 1. Doğrudan alias eşleşmesi (çoğul/iyelik toleranslı)
                # Tek kelimelik jenerik köklerde (ör. 'Fool', 'Hermit') sıradan küçük harfli
                # cümle kullanımını ('a fool') hariç tutup büyük harf veya önekli kullanımı önceliklendir.
                is_single_generic = (" " not in root and root in cls.GLOSSARY_GENERIC_STEMS)
                if not is_single_generic and al_low in text_lower:
                    if re.search(rf"(?<![a-z0-9]){re.escape(al_low)}(?:'s|s'|es|s)?(?![a-z0-9])", text_lower):
                        matched = True
                        break

                # 2. Kök bazlı eşleştirme:
                #    - Tek kelimelik jenerik/sembolik unvanlar ('Fool', 'Hermit', 'Justice'):
                #      a) Herhangi bir The/Mr./Ma'am/Madam/Lady/Lord/Sir + Kök (büyük/küçük harf fark etmez)
                #      b) Büyük harfle başlayan yalın/iyelikli kullanım (ör. "Fool's", "Hermit")
                if is_single_generic:
                    if root in text_lower:
                        if re.search(rf"(?<![a-z0-9]){title_prefix_group}\s+{re.escape(root)}(?:'s|s'|es|s)?(?![a-z0-9])", text_lower):
                            matched = True
                            break
                        cap_root = root[0].upper() + root[1:]
                        if re.search(rf"(?<![A-Za-z0-9]){re.escape(cap_root)}(?:'s|s'|es|s)?(?![A-Za-z0-9])", text_norm):
                            matched = True
                            break
                else:
                    # Çok kelimelik veya jenerik olmayan kökler (ör. 'pualis', 'beyonder', 'april fool', 'aurora order')
                    root_pat = cls._build_canon_match_regex(root)
                    if root_pat:
                        # Önce hızlı substring ön filtresi (ilk token veya 4+ harfli kök)
                        first_tok = root.split()[0]
                        check_tok = first_tok[:-1] if len(first_tok) >= 5 and first_tok.endswith("y") else first_tok
                        if check_tok in text_lower:
                            if re.search(rf"(?<![a-z0-9])(?:{title_prefix_group}\s+)?{root_pat}(?![a-z0-9])", text_lower):
                                matched = True
                                break
            if matched:
                relevant[k] = v
        return relevant

    @classmethod
    def _has_turkish_key_corruption(cls, k_clean, v_clean):
        """Anahtar tarafında Türkçe ek/karakter veya ters kayıt bozukluğu olup olmadığını denetler."""
        if re.search(r"[çğıöşüÇĞİÖŞÜ]", k_clean):
            return True
        norm_k = cls._norm_gloss_key(k_clean)
        if norm_k in cls.REVERSED_GLOSSARY_KEYS:
            return True
        # Anahtarın son kelimesi Türkçe yer/kurum/kategori eki ise (ör. 'Avenue du Marché Caddesi' -> 'Avenue du Marché')
        key_tokens = [t.lower() for t in re.findall(r"[A-Za-zçğıöşüÇĞİÖŞÜ]+", k_clean)]
        if key_tokens and key_tokens[-1] in cls.GLOSSARY_TURKISH_KEY_SUFFIXES:
            return True
        if len(key_tokens) >= 2 and any(t in cls.GLOSSARY_TURKISH_KEY_SUFFIXES for t in key_tokens):
            if v_clean.lower() in k_clean.lower():
                return True
        if (cls.detect_language(k_clean)["code"] == "tr" and
            cls.detect_language(v_clean)["code"] == "en" and
            not re.search(r"[çğıöşüÇĞİÖŞÜ]", v_clean)):
            return True
        return False

    @classmethod
    def classify_glossary_bloat(cls, k_clean, v_clean, existing_canon=None):
        """
        Bir kavram sözlüğü adayının AI otomatik eklemesi için şişkinlik/gürültü/kopya/ters kayıt
        olup olmadığını sınıflandırır. (is_bloat: bool, reason: str) döndürür.
        """
        k_clean = re.sub(r"\s+", " ", str(k_clean or "")).strip()
        v_clean = re.sub(r"\s+", " ", str(v_clean or "")).strip()
        if not k_clean or not v_clean or len(k_clean) < 2 or len(k_clean) > 65:
            return True, "invalid_length"

        if cls._has_turkish_key_corruption(k_clean, v_clean):
            return True, "reversed_or_turkish_key"

        norm_k = cls._norm_gloss_key(k_clean)
        if k_clean[0].islower() and norm_k != "beyonder":
            return True, "lowercase_start"

        words = [w.lower() for w in re.findall(r"[a-zA-Z]+", k_clean)]
        if not words:
            return True, "no_alpha"
        if any(w in cls.SENTENCE_FRAGMENT_WORDS for w in words):
            return True, "sentence_fragment"
        if any(punc in k_clean for punc in (',', ';', '!', '?')) or re.search(r'\d+-\d+', k_clean):
            return True, "punctuation_or_range"

        canon_k = cls.canonicalize_glossary_key(k_clean)
        if not canon_k:
            return True, "empty_canonical"

        if existing_canon is not None and canon_k in existing_canon:
            return True, "duplicate_root"

        if norm_k in cls.DISALLOWED_SINGLE_WORDS or canon_k in cls.DISALLOWED_SINGLE_WORDS:
            return True, "disallowed_single"

        if k_clean.lower() == v_clean.lower():
            return True, "identical_kv"

        # Hitap ön ekli kayıtlar (Mr./Mrs./Ms./Miss/Madame/Madam/Ma'am/Sir/Lord/Lady) AI sözlüğüne girmez
        if cls.GLOSSARY_HONORIFIC_START_RE.match(k_clean):
            return True, "honorific_variant"

        canon_words = [w.lower() for w in re.findall(r"[a-zA-Z]+", canon_k)]
        if len(canon_words) < 2 or len(canon_words) > 4:
            return True, "word_count"

        if words[0] in cls.START_BLACKLIST or words[-1] in cls.END_BLACKLIST:
            return True, "stopword_boundary"
        if any(w in ('didn', 'don', 'doesn', 'won', 'couldn', 'shouldn', 'wouldn', 'wasn', 'weren', 'hasn', 'haven', 'hadn', 'cannot') for w in words):
            return True, "contraction_fragment"

        has_lore_marker = any(w in cls.GLOSSARY_LORE_MARKERS for w in words)

        # 1. Renk / görünüm sıfat tamlamaları (ör. 'Aqua-colored vortex', 'Silver-haired man')
        if cls.GLOSSARY_COLOR_DESCRIPTIVE_RE.search(k_clean):
            return True, "descriptive_phrase"

        # 2. Yiyecek / içecek (ör. 'Apple Whiskey Sour', 'Whiskey Sour', 'Absinthe fennel')
        if not has_lore_marker and any(w in cls.GLOSSARY_BLOAT_FOOD_DRINK for w in words):
            return True, "food_drink"

        # 3. Sıradan meslek / akademik unvanlar (ör. 'Associate Professor', 'Assistant Director')
        if not has_lore_marker:
            if canon_k in cls.GLOSSARY_BLOAT_PROFESSIONS:
                return True, "profession"
            if len(canon_words) == 2 and canon_words[-1] in cls.GLOSSARY_BLOAT_PROFESSIONS:
                if canon_words[0] in cls.GLOSSARY_BLOAT_PROF_MODIFIERS or canon_words[0] in cls.GLOSSARY_BLOAT_ORDINARY_MODIFIERS:
                    return True, "profession"

        # 4. Ders / bilim / alan adları (ör. 'Basic Medicine', 'Applied Mathematics')
        if not has_lore_marker:
            if len(canon_words) <= 3 and canon_words[-1] in cls.GLOSSARY_BLOAT_SUBJECTS:
                if canon_words[0] in cls.GLOSSARY_BLOAT_SUBJECT_MODIFIERS or len(canon_words) == 1:
                    return True, "academic_subject"

        # 5. Tek seferlik sıradan nesne veya cümle-durumu (sentence-case) jenerik tamlamalar
        #    (ör. 'Academy group', 'Vortex incident', 'Administrative department', 'Dark alley', 'Wooden table')
        if not has_lore_marker:
            if canon_words[-1] in cls.GLOSSARY_BLOAT_ORDINARY_HEADS:
                # Başında sıradan sıfat/renk/malzeme varsa veya son kelime küçük harfle başlıyorsa reddet
                raw_alpha_tokens = re.findall(r"[A-Za-z]+", k_clean)
                last_raw_lower = bool(raw_alpha_tokens and raw_alpha_tokens[-1][0].islower())
                if canon_words[0] in cls.GLOSSARY_BLOAT_ORDINARY_MODIFIERS or last_raw_lower:
                    return True, "ordinary_phrase"
                if len(canon_words) == 2 and canon_words[-1] in ("group", "team", "department", "incident", "event", "method", "center", "centre", "room", "office", "table", "chair", "coat", "shirt", "cup", "bottle"):
                    return True, "ordinary_phrase"

        return False, ""

    @classmethod
    def clean_glossary_dict(cls, gloss_dict, is_ai_new=True, existing_glossary=None):
        """
        Kavram defterine sıradan İngilizce kelimelerin, cümle parçalarının, şişkinlik kategorilerinin,
        kök kopyalarının veya bozuk/ters çevirilerin girmesini engeller.
        - is_ai_new=True iken sıkı kürasyon uygular, mevcut sözlüğün kök kopyalarını (The/Mr./'s/çoğul)
          ve tek seferlik sıradan ifadeleri (meslek, yiyecek/içecek, sıfat tamlaması, ders adı) reddeder.
        - is_ai_new=False iken (kullanıcı kayıtları) k == v ve özel tekil kayıtları korur.
        """
        cleaned = {}
        existing_canon = set()
        if is_ai_new and existing_glossary:
            for ek in existing_glossary.keys():
                for alias in cls._split_glossary_aliases(ek):
                    ck = cls.canonicalize_glossary_key(alias)
                    if ck:
                        existing_canon.add(ck)
        seen_canon = set()

        for k, v in (gloss_dict or {}).items():
            k_clean = re.sub(r"\s+", " ", str(k or "")).strip()
            v_clean = re.sub(r"\s+", " ", str(v or "")).strip()
            if not k_clean or not v_clean or len(k_clean) < 2 or len(k_clean) > 65:
                continue

            norm_k = cls._norm_gloss_key(k_clean)

            # Özel Kural: Beyonder ve Beyonder türevleri sabitlemesi
            if norm_k == "beyonder":
                if is_ai_new:
                    continue
                k_clean = "Beyonder"
                v_clean = "Beyonder"
            elif norm_k == "beyonder weapon":
                k_clean = "Beyonder weapon"
                v_clean = "Beyonder silahı"
            elif norm_k == "beyonder characteristics":
                k_clean = "Beyonder characteristics"
                v_clean = "Beyonder özellikleri"
            elif norm_k in ("sequence beyonder", "sequence beyonders", "hunter beyonder"):
                continue

            # 1. Ters Kayıt / Türkçe Anahtar Engeli (HEM mevcut sözlükte HEM yeni terimlerde)
            if cls._has_turkish_key_corruption(k_clean, v_clean):
                continue

            # 2. Küçük Harfli Cins İsim Tamlamaları ve Cümle Parçası Engeli (HEM mevcut HEM yeni terimlerde)
            if k_clean[0].islower() and norm_k != "beyonder":
                continue

            words = [w.lower() for w in re.findall(r"[a-zA-Z]+", k_clean)]
            if not words:
                continue

            if any(w in cls.SENTENCE_FRAGMENT_WORDS for w in words):
                continue
            if any(punc in k_clean for punc in (',', ';', '!', '?')) or re.search(r'\d+-\d+', k_clean):
                continue

            # 3. Yapay zeka yeni terim eklerken (is_ai_new=True) kök normalizasyonu + sıkı kürasyon:
            if is_ai_new:
                # Baştaki 'The ' artikelini çok kelimelik kavramlarda kök hâle indirge (ör. 'The Aurora Order' -> 'Aurora Order')
                if re.match(r"^the\s+", k_clean, re.IGNORECASE):
                    stripped_the = re.sub(r"^the\s+", "", k_clean, flags=re.IGNORECASE).strip()
                    stripped_words = re.findall(r"[a-zA-Z]+", stripped_the)
                    if len(stripped_words) >= 2 and stripped_the[0].isupper():
                        k_clean = stripped_the

                is_bloat, _reason = cls.classify_glossary_bloat(
                    k_clean, v_clean, existing_canon=(existing_canon | seen_canon)
                )
                if is_bloat:
                    continue

                canon_k = cls.canonicalize_glossary_key(k_clean)
                if canon_k:
                    seen_canon.add(canon_k)

            cleaned[k_clean] = v_clean
        return cleaned
    DE_WORDS = {"der", "die", "das", "und", "nicht", "ich", "ist", "ein", "eine", "mit", "sich", "auf", "den", "dem", "war", "aber"}
    ES_WORDS = {"el", "la", "los", "las", "que", "por", "para", "con", "una", "del", "pero", "como", "más", "sus", "había"}
    FR_WORDS = {"le", "la", "les", "des", "est", "dans", "une", "pour", "avec", "vous", "mais", "comme", "était", "qui", "sur"}

    @classmethod
    def detect_language(cls, text):
        sample = str(text or "").strip()[:4000]
        if not sample:
            return {"code": "tr", "name": cls.LANG_NAMES["tr"]}
        # Başlıktaki 'Bölüm 1:' gibi önekleri dil tespitinden çıkar ki İngilizce başlıklar Türkçe sanılmasın
        sample_clean = re.sub(r"(?i)^\s*bölüm\s*\d+\s*[:\-–—]?\s*", "", sample)

        ko_cnt = len(re.findall(r"[\uac00-\ud7af]", sample_clean))
        ja_cnt = len(re.findall(r"[\u3040-\u30ff]", sample_clean))
        zh_cnt = len(re.findall(r"[\u4e00-\u9fff]", sample_clean))
        ru_cnt = len(re.findall(r"[\u0400-\u04ff]", sample_clean))

        if ko_cnt > 15:
            return {"code": "ko", "name": cls.LANG_NAMES["ko"]}
        if ja_cnt > 15:
            return {"code": "ja", "name": cls.LANG_NAMES["ja"]}
        if zh_cnt > 15:
            return {"code": "zh", "name": cls.LANG_NAMES["zh"]}
        if ru_cnt > 20:
            return {"code": "ru", "name": cls.LANG_NAMES["ru"]}

        words = re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜäöüßÄÖÜñáéíóúÁÉÍÓÚàèìòùâêîôûçœ]+", sample_clean.lower())
        tr_score = sum(2 for w in words if w in cls.TR_WORDS) + len(re.findall(r"[ğşıİçöüĞŞÇÖÜ]", sample_clean))
        en_score = sum(2 for w in words if w in cls.EN_WORDS)
        de_score = sum(2 for w in words if w in cls.DE_WORDS) + len(re.findall(r"[äöüßÄÖÜ]", sample_clean)) * 2
        es_score = sum(2 for w in words if w in cls.ES_WORDS) + len(re.findall(r"[ñ¿¡áéíóú]", sample_clean.lower())) * 2
        fr_score = sum(2 for w in words if w in cls.FR_WORDS) + len(re.findall(r"[éèêëàâçœîôù]", sample_clean.lower())) * 2

        scores = {
            "tr": tr_score,
            "en": en_score,
            "de": de_score,
            "es": es_score,
            "fr": fr_score,
        }
        best_code = max(scores, key=lambda c: scores[c])
        if scores[best_code] <= 0:
            return {"code": "tr", "name": cls.LANG_NAMES["tr"]}
        # EN/TR geriye uyumluluğu: sadece diğer diller açıkça öndeyse onları seç
        if best_code in ("de", "es", "fr") and scores[best_code] > max(en_score, tr_score) + 2:
            return {"code": best_code, "name": cls.LANG_NAMES.get(best_code, best_code.upper())}
        if en_score > tr_score:
            return {"code": "en", "name": cls.LANG_NAMES["en"]}
        return {"code": "tr", "name": cls.LANG_NAMES["tr"]}

    @classmethod
    def is_source_same_as_target(cls, text, target_lang):
        """
        Kaynak bölümün dili hafif kural/alfabe/stopword algılayıcıyla hedef dille aynı mı kontrol eder.
        Örn: İngilizce kaynak + hedef 'English' -> True (0 ms / 0 API kotası pass-through).
        """
        sample = str(text or "").strip()
        if not sample:
            return False
        t_info = resolve_target_lang_info(target_lang)
        if t_info["is_original"]:
            return True
        target_iso = t_info["iso_code"]
        det = cls.detect_language(sample)
        det_code = (det or {}).get("code", "")
        if not det_code or not target_iso:
            return False
        if det_code == target_iso:
            # Çok kısa ve belirsiz metinlerde yanlış pozitif engelle
            if len(sample) < 12:
                return False
            return True
        return False

    _KEY_MODEL_LAST_TS = {}
    _KEY_MODEL_COOLDOWN = {}
    _KEY_MODEL_429_COUNT = {}
    _KEY_ROTATION_IDX = 0
    _LITE_ROTATION_IDX = 0
    _GEMMA_ROTATION_IDX = 0
    _TELEMETRY_EVENTS = TranslationTelemetryLogger._EVENTS
    _GEMINI_CLI_PATH = None
    USE_GEMINI_CLI = False
    CLI_MODEL = "auto"
    CLI_EFFORT = ""
    _CLI_MODELS_CACHE = {"ts": 0.0, "models": [], "items": []}
    _LAST_CLI_MODEL_USED = ""
    _DISCOVERED_MODELS_TS = 0.0
    _LAST_DISCOVERY_LIVE = False
    SAFE_API_ALIAS_MODELS = [
        "gemini-flash-lite-latest",
        "gemini-flash-latest",
    ]

    @classmethod
    def _get_daily_reset_timestamp(cls):
        """Google AI Studio günlük RPD kotaları için Pasifik Gece Yarısı (UTC 08:00) veya maks now + 14400s hesaplar."""
        now = time.time()
        try:
            import datetime
            utc_now = datetime.datetime.now(datetime.timezone.utc)
            target = utc_now.replace(hour=8, minute=0, second=0, microsecond=0)
            if target <= utc_now:
                target += datetime.timedelta(days=1)
            target_ts = target.timestamp()
            return min(target_ts, now + 14400.0)
        except Exception:
            return now + 14400.0

    @classmethod
    def _clean_expired_cooldowns(cls):
        """Zamanı dolmuş cooldown kayıtlarını RAM'den ve quota_cooldowns.json dosyasından siler."""
        now = time.time()
        # 1. RAM temizliği
        expired_keys = [k for k, exp in cls._KEY_MODEL_COOLDOWN.items() if now >= exp]
        for k in expired_keys:
            cls._KEY_MODEL_COOLDOWN.pop(k, None)
            cls._KEY_MODEL_429_COUNT.pop(k, None)

        # 2. Disk temizliği (data/quota_cooldowns.json)
        try:
            if os.path.isfile(QUOTA_COOLDOWNS_FILE):
                with open(QUOTA_COOLDOWNS_FILE, "r", encoding="utf-8") as f:
                    disk_data = json.load(f)
                if isinstance(disk_data, dict):
                    valid_disk = {}
                    changed = False
                    for entry_k, exp in disk_data.items():
                        if isinstance(exp, (int, float)) and now < exp:
                            valid_disk[entry_k] = exp
                        else:
                            changed = True
                    if changed:
                        os.makedirs(os.path.dirname(QUOTA_COOLDOWNS_FILE), exist_ok=True)
                        with open(QUOTA_COOLDOWNS_FILE, "w", encoding="utf-8") as f:
                            json.dump(valid_disk, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def _record_disk_cooldown(cls, key_hash, model_name, expires_at):
        """RPD günlük kota aşımını data/quota_cooldowns.json dosyasına kaydeder."""
        try:
            os.makedirs(os.path.dirname(QUOTA_COOLDOWNS_FILE), exist_ok=True)
            disk_data = {}
            if os.path.isfile(QUOTA_COOLDOWNS_FILE):
                try:
                    with open(QUOTA_COOLDOWNS_FILE, "r", encoding="utf-8") as f:
                        disk_data = json.load(f)
                except Exception:
                    disk_data = {}
            entry_key = f"{key_hash}::{model_name}"
            disk_data[entry_key] = float(expires_at)
            with open(QUOTA_COOLDOWNS_FILE, "w", encoding="utf-8") as f:
                json.dump(disk_data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def clear_all_quota_cooldowns(cls):
        """Tüm model limit, sayaç ve soğuma kayıtlarını RAM'den ve diskten tamamen temizler."""
        cls._KEY_MODEL_COOLDOWN.clear()
        cls._KEY_MODEL_429_COUNT.clear()
        cls._KEY_MODEL_LAST_TS.clear()
        cls._INVALID_MODELS = {
            "gemini-4-hydrogen", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro",
            "gemini-omni-1.1-flash", "gemini-omni-1.2-flash", "gemini-omni-flash-preview",
            "gemini-3.1-pro-preview-customtools", "gemini-3.1-pro-preview"
        }
        try:
            if os.path.isfile(QUOTA_COOLDOWNS_FILE):
                os.makedirs(os.path.dirname(QUOTA_COOLDOWNS_FILE), exist_ok=True)
                with open(QUOTA_COOLDOWNS_FILE, "w", encoding="utf-8") as f:
                    json.dump({}, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def _parse_api_keys(cls, raw_key_str):
        if not raw_key_str:
            return []
        keys = [k.strip() for k in re.split(r"[,;\s\r\n]+", str(raw_key_str)) if k.strip() and len(k.strip()) >= 15]
        return keys if keys else ([str(raw_key_str).strip()] if str(raw_key_str).strip() else [])

    @classmethod
    def discover_available_gemini_models(cls, api_key, force_refresh=False):
        """
        Google AI Studio /v1beta/models uç noktasından bu API anahtarına AÇIK olan
        generateContent destekli aktif metin modellerini canlı çeker ve en efektif
        sırayla döndürür. Anahtar yoksa veya çevrimdışıysa güvenli hareketli alias
        listesine (gemini-flash-lite-latest, gemini-flash-latest) düşer.
        """
        now_ts = time.time()
        if (
            not force_refresh
            and cls._DISCOVERED_MODELS_LIST
            and (now_ts - float(cls._DISCOVERED_MODELS_TS or 0.0) < 300.0)
        ):
            return [m for m in cls._DISCOVERED_MODELS_LIST if m not in cls._INVALID_MODELS]

        keys = cls._parse_api_keys(api_key)
        if not keys:
            cls._LAST_DISCOVERY_LIVE = False
            return [m for m in cls.SAFE_API_ALIAS_MODELS if m not in cls._INVALID_MODELS]

        sess = cls._get_http_session()
        preferred_order = [
            # 1) Hareketli aliaslar ve yüksek günlük kotalı Flash-Lite modelleri (500 RPD)
            "gemini-flash-lite-latest",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.1-flash-lite-preview",
            # 2) Standart Flash modelleri (20 RPD)
            "gemini-flash-latest",
            "gemini-3.6-flash",
            "gemini-3.8-flash",
            "gemini-3-flash-preview",
            "gemini-3.5-flash",
            "gemini-3.7-flash",
        ]
        discovered = []
        live_ok = False
        for k in keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000&key={urllib.parse.quote(k)}"
            try:
                txt = ""
                if sess:
                    resp = sess.get(url, timeout=8)
                    if resp.status_code == 200:
                        txt = resp.text
                else:
                    txt, _ = safe_http_request(url, timeout=8, use_webview_fallback=False)
                if not txt:
                    continue
                data = json.loads(txt)
                avail_set = set()
                for m in data.get("models", []):
                    name = str(m.get("name", "")).replace("models/", "").strip()
                    methods = m.get("supportedGenerationMethods") or []
                    if name and "generateContent" in methods:
                        avail_set.add(name)
                if avail_set:
                    live_ok = True
                for pm in preferred_order:
                    if pm in avail_set and pm not in discovered and pm not in cls._INVALID_MODELS:
                        discovered.append(pm)
                # Google yeni bir flash/pro/lite metin modeli açtıysa onu da listeye ekle
                for name in sorted(avail_set):
                    low = name.lower()
                    if "gemma" in low:
                        continue
                    if "gemini" in low and ("flash" in low or "pro" in low or "lite" in low):
                        if not any(bad in low for bad in (
                            "tts", "audio", "vision", "imagen", "veo", "embedding", "aqa", "image",
                            "1.0", "1.5", "2.0-flash", "2.0-flash-lite", "computer-use", "robotics",
                            "nano-banana", "exp", "thinking", "lyria", "transcribe", "deep-research",
                            "antigravity", "omni", "customtools", "2.5-", "pro-preview", "pro-latest",
                            "hydrogen", "2.6-", "2.7-"
                        )):
                            if name not in discovered and name not in cls._INVALID_MODELS:
                                discovered.append(name)
                if discovered:
                    break
            except Exception:
                continue

        cls._LAST_DISCOVERY_LIVE = bool(live_ok and discovered)
        if not discovered:
            discovered = [
                "gemini-flash-lite-latest",
                "gemini-flash-latest",
                "gemini-3.5-flash-lite",
                "gemini-3.1-flash-lite",
                "gemini-3.1-flash-lite-preview",
                "gemini-3.6-flash",
                "gemini-3.8-flash",
                "gemini-3-flash-preview",
                "gemini-3.5-flash",
                "gemini-3.7-flash",
            ]

        cls._DISCOVERED_MODELS_LIST = discovered
        cls._DISCOVERED_MODELS_TS = now_ts
        valid_ones = [m for m in discovered if m not in cls._INVALID_MODELS]
        if valid_ones:
            cls._DISCOVERED_GEMINI_MODEL = valid_ones[0]
        return valid_ones

    @classmethod
    def _pick_best_api_flash_model(cls, models_list):
        """404 oto-kurtarma için aktif modellerden en uygun flash-lite / flash modelini seçer."""
        valid = [m for m in (models_list or []) if m and m not in cls._INVALID_MODELS and m != "gemini-cli-oauth"]
        if not valid:
            return ""
        for pred in (
            lambda s: "flash-lite" in s and "latest" in s,
            lambda s: "flash-lite" in s or ("flash" in s and "lite" in s),
            lambda s: "flash" in s and "latest" in s,
            lambda s: "flash" in s,
            lambda s: True,
        ):
            for m in valid:
                if pred(m.lower()):
                    return m
        return valid[0]

    @classmethod
    def _find_gemini_cli_executable(cls):
        """
        Google Antigravity CLI (agy.exe) ve @google/gemini-cli
        çalıştırılabilir dosyasını tespit eder ve önbelleğe alır.
        Öncelik: agy.exe (Antigravity CLI)
        """
        if cls._GEMINI_CLI_PATH and os.path.isfile(cls._GEMINI_CLI_PATH):
            return cls._GEMINI_CLI_PATH

        localappdata = os.path.expandvars(r"%LOCALAPPDATA%")
        userprofile = os.path.expandvars(r"%USERPROFILE%")
        appdata = os.path.expandvars(r"%APPDATA%")

        # 1. Antigravity CLI (agy.exe) yolları (En yüksek öncelik)
        agy_candidates = [
            os.path.join(localappdata, "agy", "bin", "agy.exe"),
            os.path.join(localappdata, "Antigravity", "agy.exe"),
            os.path.join(localappdata, "Programs", "Antigravity", "bin", "agy.exe"),
            os.path.join(localappdata, "Programs", "Antigravity", "bin", "antigravity.cmd"),
            os.path.join(userprofile, ".local", "bin", "agy.exe"),
            shutil.which("agy.exe"),
            shutil.which("agy")
        ]
        for p in agy_candidates:
            if p and os.path.isfile(p):
                cls._GEMINI_CLI_PATH = p
                return p

        # 2. Eski gemini.cmd yolları (Fallback)
        gemini_candidates = [
            shutil.which("gemini.cmd"),
            shutil.which("gemini.exe"),
            shutil.which("gemini.ps1"),
            shutil.which("gemini"),
            os.path.join(appdata, "npm", "gemini.cmd"),
            os.path.join(appdata, "npm", "gemini.ps1"),
            os.path.join(appdata, "npm", "gemini"),
            os.path.join(localappdata, "npm", "gemini.cmd"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "nodejs", "gemini.cmd"),
            os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "nodejs", "gemini.cmd"),
        ]
        for p in gemini_candidates:
            if p and os.path.isfile(p):
                cls._GEMINI_CLI_PATH = p
                return p

        if sys.platform == "win32":
            try:
                c_flags = 0x08000000
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "(Get-Command agy, gemini -ErrorAction SilentlyContinue | Select-Object -First 1).Source"],
                    capture_output=True, text=True, timeout=3, creationflags=c_flags
                )
                out_p = (res.stdout or "").strip()
                if out_p and os.path.isfile(out_p):
                    cls._GEMINI_CLI_PATH = out_p
                    return out_p
            except Exception:
                pass

        return None

    @classmethod
    def _parse_available_cli_models(cls, raw_text):
        """
        agy.exe hata çıktısındaki 'Available models:' bölümünü veya 'agy models'
        tab-ayrımlı çıktısını ayrıştırıp geçerli model adlarını döndürür.
        Hem çok satırlı hem de tek satırda yan yana gelen modelleri destekler.
        """
        if not raw_text:
            return []
        text = str(raw_text)
        # JSON envelope içinde kaçışlı error alanı varsa çöz
        extracted_err = ""
        try:
            m_json = re.search(r"\{[\s\S]*\}", text)
            if m_json:
                env = json.loads(m_json.group(0))
                if isinstance(env, dict) and env.get("error"):
                    extracted_err = str(env.get("error"))
        except Exception:
            pass

        scan_sources = [extracted_err, text] if extracted_err else [text]
        models = []
        seen = set()

        def _add_model(m_name):
            cand = re.sub(r"\s+", " ", str(m_name or "").strip().strip('"\'.,;'))
            if not cand or len(cand) < 2 or len(cand) > 80:
                return
            low = cand.lower()
            if any(noise in low for noise in (
                "available models", "invalid model", "not recognized", "fetching available",
                "at line:", "categoryinfo", "fullyqualifiederrorid", "remoteexception",
                "duration_seconds", "finished_reason", "conversation_id", "usage:"
            )):
                return
            if cand.startswith(("{", "}", "[", "]", "+ ", "~")):
                return
            if cand not in seen:
                seen.add(cand)
                models.append(cand)

        for src in scan_sources:
            if not src:
                continue
            normalized = src.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\r\n", "\n")
            m_avail = re.search(r"Available\s+models\s*:\s*([\s\S]+)", normalized, re.I)
            if m_avail:
                block = m_avail.group(1)
                # JSON sonu veya PowerShell hata bloğu başlangıcında kes
                block = re.split(r'(?:"\s*,\s*"duration_seconds"|^\s*At\s+line:\d+|^\s*\+\s+)', block, maxsplit=1, flags=re.M | re.I)[0]
                for raw_ln in block.splitlines():
                    ln = raw_ln.strip().lstrip("-*•").strip()
                    if not ln:
                        continue
                    # Tek satırda parantezli modeller yan yana ise böl:
                    # örn: "Gemini 4 Neon (High) Gemini 4 Neon (Medium)"
                    parts = re.split(r"(?<=\))\s+(?=[A-Z])", ln)
                    for p in parts:
                        _add_model(p)
                if models:
                    return models

        # Fallback: 'agy models' sekme ayrımlı çıktısı (id\tDisplay Name)
        for raw_ln in text.replace("\r\n", "\n").splitlines():
            if "\t" in raw_ln:
                cols = [c.strip() for c in raw_ln.split("\t") if c.strip()]
                if len(cols) >= 2:
                    _add_model(cols[1])
                elif cols:
                    _add_model(cols[0])
        return models

    @classmethod
    def _pick_best_cli_model(cls, models_list):
        """
        Keşfedilen CLI modelleri arasından en uygun hızlı/dengeli modeli seçer:
        Low / Medium / Flash öncelikli, yoksa ilk geçerli model; boşsa ''.
        """
        valid = [str(m).strip() for m in (models_list or []) if str(m or "").strip()]
        if not valid:
            return ""
        predicates = (
            lambda s: "flash" in s and ("low" in s or "lite" in s),
            lambda s: "gemini" in s and "low" in s,
            lambda s: "low" in s,
            lambda s: "gemini" in s and "medium" in s,
            lambda s: "medium" in s,
            lambda s: "flash" in s,
            lambda s: "gemini" in s,
            lambda s: True,
        )
        for pred in predicates:
            for m in valid:
                if pred(m.lower()):
                    return m
        return valid[0]

    @classmethod
    def list_cli_models(cls, force_refresh=False):
        """
        Antigravity CLI (agy.exe) üzerinden kullanılabilir güncel modelleri keşfeder
        ve RAM önbelleğinde saklar.
        """
        now_ts = time.time()
        cli_bin = cls._find_gemini_cli_executable()
        if (
            not force_refresh
            and cls._CLI_MODELS_CACHE.get("models")
            and (now_ts - float(cls._CLI_MODELS_CACHE.get("ts", 0.0)) < 300.0)
        ):
            return {
                "success": True,
                "path": cli_bin,
                "source": "cache",
                "models": list(cls._CLI_MODELS_CACHE["models"]),
                "items": list(cls._CLI_MODELS_CACHE.get("items") or []),
            }

        if not cli_bin:
            return {"success": False, "path": None, "source": "none", "models": [], "items": []}

        is_agy = "agy" in os.path.basename(cli_bin).lower()
        models = []
        items = []
        if is_agy:
            try:
                env = os.environ.copy()
                env["NO_COLOR"] = "1"
                env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
                creationflags = 0x08000000 if sys.platform == "win32" else 0
                proc = subprocess.run(
                    [cli_bin, "models"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=8,
                    env=env,
                    creationflags=creationflags,
                )
                out_txt = (proc.stdout or b"").decode("utf-8", errors="replace")
                err_txt = (proc.stderr or b"").decode("utf-8", errors="replace")
                seen = set()
                for ln in out_txt.replace("\r\n", "\n").splitlines():
                    ln_s = ln.strip()
                    if not ln_s or "\t" not in ln_s:
                        continue
                    parts = [p.strip() for p in ln_s.split("\t") if p.strip()]
                    if len(parts) >= 2:
                        m_id, m_label = parts[0], parts[1]
                        if m_label not in seen:
                            seen.add(m_label)
                            models.append(m_label)
                            items.append({"id": m_id, "label": m_label})
                if not models:
                    parsed = cls._parse_available_cli_models(out_txt + "\n" + err_txt)
                    for m in parsed:
                        models.append(m)
                        items.append({"id": m, "label": m})
            except Exception:
                pass

        if models:
            cls._CLI_MODELS_CACHE = {"ts": now_ts, "models": list(models), "items": list(items)}
        elif cls._CLI_MODELS_CACHE.get("models"):
            models = list(cls._CLI_MODELS_CACHE["models"])
            items = list(cls._CLI_MODELS_CACHE.get("items") or [])

        return {
            "success": True,
            "path": cli_bin,
            "source": "live" if models else "empty",
            "models": models,
            "items": items,
        }

    @classmethod
    def _build_agy_cli_flags(cls, cli_model=None, cli_effort=None):
        """
        agy.exe için komut satırı bayraklarını oluşturur:
        - cli_model 'auto' veya boşsa --model bayrağı HİÇ eklenmez.
        - cli_effort boşsa --effort bayrağı KESİNLİKLE eklenmez.
        """
        raw_model = cls.CLI_MODEL if cli_model is None else cli_model
        model_val = str(raw_model or "").strip()
        if model_val.lower() in ("", "auto", "default", "none"):
            model_val = ""

        raw_effort = cls.CLI_EFFORT if cli_effort is None else cli_effort
        effort_val = str(raw_effort or "").strip()
        if effort_val.lower() in ("", "auto", "default"):
            effort_val = ""

        flags = []
        if model_val:
            flags.extend(["--model", model_val])
        if effort_val:
            flags.extend(["--effort", effort_val])
        flags.extend(["--output-format", "json"])
        return flags, model_val, effort_val

    @classmethod
    def _persist_cli_heal_state(cls, new_model, discovered_models=None):
        """Self-healing sonrası güncellenen CLI modelini ve keşfedilen listeyi ayarlara kaydeder."""
        resolved = str(new_model or "auto").strip() or "auto"
        cls.CLI_MODEL = resolved
        if discovered_models:
            cls._CLI_MODELS_CACHE = {
                "ts": time.time(),
                "models": list(discovered_models),
                "items": [{"id": m, "label": m} for m in discovered_models],
            }
        try:
            if _APP_API_REF is not None and isinstance(getattr(_APP_API_REF, "_settings", None), dict):
                _APP_API_REF._settings["cli_model"] = resolved
                if discovered_models:
                    _APP_API_REF._settings["cached_cli_models"] = list(discovered_models)
                _APP_API_REF._save_settings()
        except Exception:
            pass

    @classmethod
    def _call_gemini_cli_oauth(cls, system_instruction, user_prompt, timeout=60,
                               cli_model=None, cli_effort=None, _allow_heal_retry=True):
        """
        Kullanıcının Antigravity CLI (agy.exe) / Google Hesabı OAuth oturumuyla
        arka planda sessizce (CREATE_NO_WINDOW) çeviri isteği yürütür.
        Varsayılan 'auto' modunda --model göndermeden agy varsayılan modeliyle çalışır;
        özel bir model geçersiz çıkarsa Available models listesini ayrıştırıp
        otomatik olarak uygun modeli seçer, ayarlara kaydeder ve tek sefer sessizce yeniden dener.
        """
        cli_bin = cls._find_gemini_cli_executable()
        if not cli_bin:
            raise FileNotFoundError("Antigravity / Gemini CLI çalıştırılabilir dosyası bulunamadı (agy.exe veya gemini.cmd yüklü değil).")

        full_prompt = (
            f"{system_instruction}\n\n"
            f"[SOURCE JSON PAYLOAD]:\n{user_prompt}\n\n"
            f"YANITI SADECE GEÇERLİ BİR JSON NESNESİ OLARAK DÖNDÜR, KOD BLOĞU DIŞINDA AÇIKLAMA YAZMA."
        )

        env = os.environ.copy()
        env.pop("GEMINI_API_KEY", None)
        env.pop("GOOGLE_API_KEY", None)
        env["GEMINI_CLI_TRUST_WORKSPACE"] = "true"
        env["NO_COLOR"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["LANG"] = "en_US.UTF-8"
        cli_dir = os.path.dirname(cli_bin)
        env["PATH"] = cli_dir + os.pathsep + env.get("PATH", "")

        creationflags = 0x08000000 if sys.platform == "win32" else 0
        is_agy = "agy" in os.path.basename(cli_bin).lower()
        ps_prefix = "[Console]::InputEncoding = [Console]::OutputEncoding = $OutputEncoding = [System.Text.Encoding]::UTF8; "

        agy_flags, eff_model, eff_effort = cls._build_agy_cli_flags(cli_model=cli_model, cli_effort=cli_effort)
        cls._LAST_CLI_MODEL_USED = eff_model if eff_model else "Otomatik (CLI Varsayılanı)"

        def _ps_quote(val):
            return "'" + str(val).replace("'", "''") + "'"

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as tf:
            tf.write(full_prompt)
            tmp_path = tf.name

        try:
            if is_agy:
                ps_flag_parts = []
                for tok in agy_flags:
                    if tok.startswith("--"):
                        ps_flag_parts.append(tok)
                    else:
                        ps_flag_parts.append(_ps_quote(tok))
                flags_str = " ".join(ps_flag_parts)
                ps_script = f'{ps_prefix}Get-Content -LiteralPath "{tmp_path}" -Raw -Encoding UTF8 | & "{cli_bin}" {flags_str}'
            else:
                ps_script = f'{ps_prefix}$p = Get-Content -LiteralPath "{tmp_path}" -Raw -Encoding UTF8; & "{cli_bin}" --skip-trust -p $p'

            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                env=env,
                creationflags=creationflags
            )
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass

        out_text = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        err_text = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        combined_err = f"{err_text}\n{out_text}".strip()

        envelope_err = ""
        if proc.returncode == 0 and out_text:
            if is_agy:
                try:
                    envelope = json.loads(out_text)
                    if isinstance(envelope, dict):
                        if envelope.get("model"):
                            cls._LAST_CLI_MODEL_USED = str(envelope.get("model")).strip()
                        if str(envelope.get("status", "")).upper() == "ERROR" or (envelope.get("error") and not envelope.get("response")):
                            envelope_err = str(envelope.get("error") or out_text)
                        else:
                            resp_content = envelope.get("response") or envelope.get("result") or envelope.get("text")
                            if resp_content:
                                return str(resp_content).strip()
                except Exception:
                    pass
            if not envelope_err:
                return out_text

        final_err_blob = envelope_err or combined_err
        err_low = final_err_blob.lower()
        is_invalid_model_err = (
            "invalid model selection" in err_low
            or "is not recognized as a known model" in err_low
            or "not recognized" in err_low
        )

        # Kendini İyileştiren (Self-Healing) Yedek: Geçersiz özel modelde Available models'ı ayrıştırıp tek sefer yeniden dene
        if is_agy and _allow_heal_retry and is_invalid_model_err and eff_model:
            parsed_models = cls._parse_available_cli_models(final_err_blob)
            healed_model = cls._pick_best_cli_model(parsed_models)
            # Eğer ayrıştırılan model zaten denediğimizle aynıysa veya hiç ayrıştırılamadıysa 'auto' (--model olmadan) kullan
            if not healed_model or healed_model.lower() == eff_model.lower():
                healed_model = "auto"
            cls._persist_cli_heal_state(healed_model, discovered_models=parsed_models)
            return cls._call_gemini_cli_oauth(
                system_instruction,
                user_prompt,
                timeout=timeout,
                cli_model=healed_model,
                cli_effort=eff_effort,
                _allow_heal_retry=False,
            )

        err_msg = final_err_blob or f"Çıkış kodu {proc.returncode}"
        raise RuntimeError(f"CLI hatası (kod {proc.returncode}): {err_msg[:300]}")

    _REAL_CLI_QUOTA_CACHE = {"ts": 0.0, "data": None, "baseline_local_used": 0}

    @classmethod
    def probe_real_antigravity_quota(cls, force=False):
        """
        Antigravity IDE / language_server_windows_x64.exe Connect-RPC veya agy.exe CLI üzerinden
        Google sunucusundaki gerçek kalan kota yüzdesini (remainingFraction) ve resetTime'ı çeker.
        RAM'de 45 saniye önbellekler.
        """
        now = time.time()
        if not force and cls._REAL_CLI_QUOTA_CACHE.get("data") and (now - cls._REAL_CLI_QUOTA_CACHE.get("ts", 0.0) < 45.0):
            return cls._REAL_CLI_QUOTA_CACHE["data"]

        # Method A: Yerel Connect-RPC Port & Token Taraması (~30ms)
        try:
            ps_script = """Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'language_server|agy' } | ForEach-Object { $p = $_.ProcessId; $cmd = $_.CommandLine; $ports = (Get-NetTCPConnection -State Listen -OwningProcess $p -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort -Unique) -join ','; [PSCustomObject]@{ pid = $p; cmd = $cmd; ports = $ports } } | ConvertTo-Json -Compress"""
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                creationflags=0x08000000 if sys.platform == "win32" else 0,
                timeout=4
            )
            if proc.returncode == 0 and proc.stdout.strip():
                try:
                    proc_items = json.loads(proc.stdout)
                    if isinstance(proc_items, dict):
                        proc_items = [proc_items]
                except Exception:
                    proc_items = []

                ctx = ssl._create_unverified_context()
                for item in proc_items:
                    cmd = item.get("cmd") or ""
                    ports_str = item.get("ports") or ""
                    m_csrf = re.search(r"--csrf_token\s+([a-zA-Z0-9\-]+)", cmd)
                    csrf = m_csrf.group(1) if m_csrf else ""
                    if not csrf:
                        continue
                    ports = [p.strip() for p in ports_str.split(",") if p.strip()]
                    for port in ports:
                        for scheme in ("http", "https"):
                            url = f"{scheme}://127.0.0.1:{port}/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
                            req = urllib.request.Request(
                                url,
                                data=b"{}",
                                headers={
                                    "Connect-Protocol-Version": "1",
                                    "Content-Type": "application/json",
                                    "X-Codeium-Csrf-Token": csrf
                                }
                            )
                            try:
                                with urllib.request.urlopen(req, timeout=1.5, context=ctx if scheme == "https" else None) as resp:
                                    if resp.status == 200:
                                        payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                                        groups = payload.get("response", {}).get("groups", [])
                                        for g in groups:
                                            g_name = (g.get("displayName") or "").lower()
                                            if "gemini" in g_name and "argon" not in g_name:
                                                buckets = g.get("buckets", [])
                                                fractions = [float(b["remainingFraction"]) for b in buckets if "remainingFraction" in b]
                                                if fractions:
                                                    rem_frac = min(fractions)
                                                    reset_times = [b.get("resetTime") for b in buckets if b.get("resetTime")]
                                                    res = {
                                                        "remaining_fraction": rem_frac,
                                                        "reset_time": reset_times[0] if reset_times else None,
                                                        "source": "language_server_rpc",
                                                        "group": g.get("displayName")
                                                    }
                                                    baseline = TranslationTelemetryLogger.get_today_model_usage("gemini-cli-oauth")
                                                    cls._REAL_CLI_QUOTA_CACHE = {
                                                        "ts": now,
                                                        "data": res,
                                                        "baseline_local_used": baseline
                                                    }
                                                    return res
                            except Exception:
                                pass
        except Exception:
            pass

        # Method B: CLI Fallback (agy -p /usage --output-format json)
        try:
            agy_bin = cls._find_gemini_cli_executable()
            if agy_bin:
                env = os.environ.copy()
                env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
                proc = subprocess.run(
                    [agy_bin, "-p", "/usage", "--output-format", "json"],
                    capture_output=True,
                    text=True,
                    env=env,
                    creationflags=0x08000000 if sys.platform == "win32" else 0,
                    timeout=5
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    try:
                        data = json.loads(proc.stdout)
                        rem = data.get("remainingFraction") or data.get("remaining_fraction")
                        if rem is not None:
                            res = {
                                "remaining_fraction": float(rem),
                                "reset_time": data.get("resetTime") or data.get("reset_time"),
                                "source": "agy_cli_usage"
                            }
                            baseline = TranslationTelemetryLogger.get_today_model_usage("gemini-cli-oauth")
                            cls._REAL_CLI_QUOTA_CACHE = {
                                "ts": now,
                                "data": res,
                                "baseline_local_used": baseline
                            }
                            return res
                    except Exception:
                        pass
        except Exception:
            pass

        return None

    @classmethod
    def _build_cascade_candidates(cls, api_key, requested_model, preferred_slot=0):
        cls._clean_expired_cooldowns()
        live_models = cls.discover_available_gemini_models(api_key)
        req = (requested_model or "").strip().replace("models/", "")

        # 1) lite_group (500 RPD / 15 RPM / 250K TPM + Hareketli Alias + Gemini CLI OAuth):
        base_lite = []
        if getattr(cls, "USE_GEMINI_CLI", False) and cls._find_gemini_cli_executable():
            base_lite.append("gemini-cli-oauth")
        base_lite.extend([
            "gemini-flash-lite-latest",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.1-flash-lite-preview",
        ])
        lite_group = [m for m in base_lite if m not in cls._INVALID_MODELS]

        # 2) std_flash_group (20 RPD / 5 RPM / 250K TPM Text-Out + Hareketli Alias):
        std_flash_group = [
            m for m in (
                "gemini-flash-latest",
                "gemini-3.6-flash",
                "gemini-3.8-flash",
                "gemini-3-flash-preview",
                "gemini-3.5-flash",
                "gemini-3.7-flash",
            ) if m not in cls._INVALID_MODELS
        ]

        # live_models içinden gelen ve henüz gruplarda olmayan modelleri uygun katmana dahil et
        for lm in (live_models or []):
            lm_low = lm.lower()
            if lm in cls._INVALID_MODELS or any(bad in lm_low for bad in ("omni", "customtools", "2.5-", "pro-preview", "pro-latest", "hydrogen", "2.6-", "2.7-")) or lm in lite_group or lm in std_flash_group:
                continue
            if "lite" in lm_low:
                lite_group.append(lm)
            else:
                std_flash_group.append(lm)

        # Kullanıcının elle girdiği özel bir model varsa (ve geçersiz değilse) ilk sıraya ekle
        explicit_custom = False
        if req and req.lower() not in ("auto", "default") and req not in cls._INVALID_MODELS:
            if req == "gemini-cli-oauth" and not getattr(cls, "USE_GEMINI_CLI", False):
                req = "gemini-flash-lite-latest"
            else:
                explicit_custom = True

        ordered_pool = []
        if explicit_custom and req not in ordered_pool:
            ordered_pool.append(req)
        for g in (lite_group, std_flash_group):
            for m in g:
                if m not in ordered_pool and m not in cls._INVALID_MODELS:
                    ordered_pool.append(m)

        if not getattr(cls, "USE_GEMINI_CLI", False):
            ordered_pool = [m for m in ordered_pool if m != "gemini-cli-oauth"]
            if req == "gemini-cli-oauth":
                req = "gemini-flash-lite-latest"

        if not req or req.lower() in ("auto", "default") or req in cls._INVALID_MODELS:
            req = ordered_pool[0] if ordered_pool else "gemini-flash-lite-latest"

        cascade = []
        if req and req not in cls._INVALID_MODELS:
            cascade.append(req)
        for m in ordered_pool:
            if m not in cascade:
                cascade.append(m)

        if not getattr(cls, "USE_GEMINI_CLI", False):
            cascade = [m for m in cascade if m != "gemini-cli-oauth"]

        now = time.time()
        keys = cls._parse_api_keys(api_key)
        def _is_cooled(m_name):
            if m_name == "gemini-cli-oauth":
                return cls._KEY_MODEL_COOLDOWN.get(("oauth", m_name), 0.0) > now
            if not keys:
                return False
            return all(cls._KEY_MODEL_COOLDOWN.get((k, m_name), 0.0) > now for k in keys)

        # Katman bazlı hazır model listeleri oluştur
        lite_ready = [m for m in lite_group if not _is_cooled(m)]
        flash_ready = [m for m in std_flash_group if not _is_cooled(m)]

        # Deterministik slot kaydırması her katmanın kendi içinde bağımsız yapılır;
        # 20 RPD standart modeller asla 500 RPD lite modellerin önüne geçemez!
        if preferred_slot and len(lite_ready) >= 2:
            s_lite = int(preferred_slot) % len(lite_ready)
            lite_ready = lite_ready[s_lite:] + lite_ready[:s_lite]
        if preferred_slot and len(flash_ready) >= 2:
            s_flash = int(preferred_slot) % len(flash_ready)
            flash_ready = flash_ready[s_flash:] + flash_ready[:s_flash]

        ready_models = []
        if explicit_custom and req not in cls._INVALID_MODELS and not _is_cooled(req):
            ready_models.append(req)
        for m in (lite_ready + flash_ready):
            if m not in ready_models:
                ready_models.append(m)
        cooled_models = [m for m in cascade if _is_cooled(m) and m not in ready_models]

        return (ready_models + cooled_models)[:16]

    @classmethod
    def _pace_key_model_pair(cls, api_key_single, model_name):
        """
        Modele göre Google AI Studio gerçek RPM ve TPM limitlerini bağımsız takip eder:
        - flash-lite: min_interval = 4.0 saniye
        - 3.6-flash / 3-flash / pro: min_interval = 12.0 saniye
        Farklı iki modele giden istekler birbirini bloklamaz!
        """
        pair = (api_key_single, model_name)
        m_low = (model_name or "").lower()

        if "gemini-cli" in m_low or "oauth" in m_low:
            min_interval = 2.0
        elif any(k in m_low for k in ("flash-lite", "lite")):
            min_interval = 4.0
        elif any(k in m_low for k in ("3.6-flash", "3.8-flash", "3-flash", "pro")):
            min_interval = 12.0
        else:
            min_interval = 4.0

        with cls._GEMINI_PACER_LOCK:
            now = time.time()
            cd_until = cls._KEY_MODEL_COOLDOWN.get(pair, 0.0)
            if cd_until > now:
                return False, cd_until - now, 0.0
            last_ts = cls._KEY_MODEL_LAST_TS.get(pair, 0.0)
            elapsed = now - last_ts
            pacer_wait = 0.0
            if elapsed < min_interval:
                pacer_wait = round(min_interval - elapsed, 2)
                time.sleep(pacer_wait)
            cls._KEY_MODEL_LAST_TS[pair] = time.time()
            cls._LAST_REQUEST_TS = cls._KEY_MODEL_LAST_TS[pair]
            return True, 0.0, pacer_wait

    @classmethod
    def _pace_gemini_request(cls, api_key=None):
        with cls._GEMINI_PACER_LOCK:
            now = time.time()
            elapsed = now - cls._LAST_REQUEST_TS
            if elapsed < 3.6:
                time.sleep(3.6 - elapsed)
            cls._LAST_REQUEST_TS = time.time()

    @staticmethod
    def _parse_json_safely(raw_text):
        t = (raw_text or "").strip()
        t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.I)
        t = re.sub(r"\s*```$", "", t)

        # 1. Aşama: Geçersiz JSON escape karakterlerini onar (Invalid \escape) ve kontrol karakterlerini temizle
        def _repair_escapes(s):
            fixed = re.sub(r'\\(?![/\"\\bfnrtu]|u[0-9a-fA-F]{4})', r'\\\\', s)
            fixed = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', fixed)
            return fixed

        repaired_t = _repair_escapes(t)
        parsed = None
        try:
            parsed = json.loads(repaired_t)
        except Exception:
            try:
                candidate = re.sub(r",\s*([\}\]])", r"\1", repaired_t)
                parsed = json.loads(candidate)
            except Exception:
                m = re.search(r"\{[\s\S]*\}", repaired_t)
                if m:
                    try:
                        candidate = re.sub(r",\s*([\}\]])", r"\1", m.group(0))
                        parsed = json.loads(candidate)
                    except Exception:
                        pass
                if not parsed:
                    m_arr = re.search(r"\[[\s\S]*\]", repaired_t)
                    if m_arr:
                        try:
                            candidate = re.sub(r",\s*([\}\]])", r"\1", m_arr.group(0))
                            parsed = json.loads(candidate)
                        except Exception:
                            pass

        # 2. Aşama: Eğer json.loads hala başarısızsa regex ile tamamlanmış string elemanlarını kurtar!
        if not parsed:
            paras = []
            title = ""
            m_title = re.search(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"', repaired_t)
            if m_title:
                title = m_title.group(1).replace(r'\"', '"').replace(r'\\', '\\')

            p_match = re.search(r'"paragraphs"\s*:\s*\[([\s\S]*?)(?:\]|\Z)', repaired_t)
            content_to_scan = p_match.group(1) if p_match else repaired_t

            found_strings = re.findall(r'"((?:[^"\\]|\\.)*)"', content_to_scan)
            for fs in found_strings:
                clean_s = fs.replace(r'\"', '"').replace(r'\\', '\\').replace(r'\n', '\n').strip()
                if clean_s and clean_s != title:
                    paras.append(clean_s)

            if paras:
                parsed = {"paragraphs": paras}
                if title:
                    parsed["title"] = title
            else:
                lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
                parsed = {"paragraphs": lines if lines else [t]}

        if isinstance(parsed, list):
            if len(parsed) == 1 and isinstance(parsed[0], dict):
                return parsed[0]
            return {"paragraphs": parsed}
        return parsed if isinstance(parsed, dict) else {"paragraphs": [str(parsed)]}

    _THREAD_LOCAL = threading.local()

    @classmethod
    def call_gemini_json(cls, api_key, model_name, system_instruction, user_prompt, timeout=45, preferred_slot=0,
                         novel_title="", chapter_title="", chunk_idx="", stage=""):
        cls._clean_expired_cooldowns()
        keys = cls._parse_api_keys(api_key)
        has_cli = bool(getattr(cls, "USE_GEMINI_CLI", False) and cls._find_gemini_cli_executable())
        if not keys and not has_cli:
            raise ValueError("Gemini API anahtarı girilmemiş.")
        if not keys:
            keys = ["oauth_session"]

        candidate_models = cls._build_cascade_candidates(api_key, model_name, preferred_slot=preferred_slot)
        if not getattr(cls, "USE_GEMINI_CLI", False):
            candidate_models = [m for m in candidate_models if m != "gemini-cli-oauth"]

        sess = cls._get_http_session()
        per_model_timeout = max(30, min(int(timeout or 45), 60))
        last_error = None

        safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
        ]

        did_live_404_refresh = False
        req_clean = (model_name or "").strip().replace("models/", "")

        for attempt_pass in range(3):
            short_cooldowns = []
            m_idx = 0
            while m_idx < len(candidate_models):
                cur_model = candidate_models[m_idx]
                m_idx += 1
                if cur_model in cls._INVALID_MODELS:
                    continue

                if cur_model == "gemini-cli-oauth":
                    if not getattr(cls, "USE_GEMINI_CLI", False):
                        continue
                    key_mask = "OAuth"
                    ok_to_send, rem_cd, pacer_wait = cls._pace_key_model_pair("oauth", cur_model)
                    if not ok_to_send:
                        if 0.0 < rem_cd <= 90.0:
                            short_cooldowns.append(rem_cd)
                        continue

                    t_req_start = time.time()
                    try:
                        raw_cli_out = cls._call_gemini_cli_oauth(
                            system_instruction, user_prompt, timeout=per_model_timeout + 15
                        )
                        dur = round(time.time() - t_req_start, 2)
                        est_in_tok = len(user_prompt) // 4
                        est_out_tok = len(raw_cli_out) // 4 if raw_cli_out else 0

                        parsed_json = cls._parse_json_safely(raw_cli_out)
                        if not parsed_json or (not isinstance(parsed_json, dict) and not isinstance(parsed_json, list)):
                            raise ValueError("Gemini CLI çıktısı geçerli JSON formatında değil.")

                        cls._DISCOVERED_GEMINI_MODEL = cur_model
                        cls._THREAD_LOCAL.last_gemini_model = cur_model
                        TranslationTelemetryLogger.log_step(
                            novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                            stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                            cooldown_wait_sec=0.0, http_duration_sec=dur, status_code=200,
                            est_input_tokens=est_in_tok, est_output_tokens=est_out_tok,
                            error_type="", error_detail="", cooldown_applied_sec=0.0
                        )
                        return parsed_json
                    except Exception as ce:
                        dur = round(time.time() - t_req_start, 2)
                        err_str = str(ce)
                        is_quota = any(w in err_str.lower() for w in ("429", "resourceexhausted", "quota", "rate limit", "exhausted"))
                        if is_quota:
                            cd_sec = 25.0
                            cls._KEY_MODEL_COOLDOWN[("oauth", cur_model)] = time.time() + cd_sec
                            short_cooldowns.append(cd_sec)
                            last_error = f"Gemini CLI OAuth Hız Sınırı ({int(cd_sec)}s)"
                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                cooldown_wait_sec=0.0, http_duration_sec=dur, status_code=429,
                                est_input_tokens=len(user_prompt) // 4, est_output_tokens=0,
                                error_type="CLI_QUOTA", error_detail="Gemini CLI OAuth Kota Sınırı",
                                cooldown_applied_sec=cd_sec
                            )
                        else:
                            cd_sec = 15.0
                            cls._KEY_MODEL_COOLDOWN[("oauth", cur_model)] = time.time() + cd_sec
                            short_cooldowns.append(cd_sec)
                            last_error = f"Gemini CLI: {err_str[:120]}"
                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                cooldown_wait_sec=0.0, http_duration_sec=dur, status_code="CLI_ERROR",
                                est_input_tokens=len(user_prompt) // 4, est_output_tokens=0,
                                error_type="CLI_ERROR", error_detail=err_str[:80],
                                cooldown_applied_sec=cd_sec
                            )
                        continue

                for k_offset in range(len(keys)):
                    cur_key = keys[(cls._KEY_ROTATION_IDX + k_offset) % len(keys)]
                    pair = (cur_key, cur_model)
                    key_mask = "..." + cur_key[-4:] if len(cur_key) >= 4 else "..."
                    ok_to_send, rem_cd, pacer_wait = cls._pace_key_model_pair(cur_key, cur_model)
                    if not ok_to_send:
                        if 0.0 < rem_cd <= 90.0:
                            short_cooldowns.append(rem_cd)
                        continue

                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{cur_model}:generateContent?key={urllib.parse.quote(cur_key)}"
                    payload = {
                        "systemInstruction": {"parts": [{"text": system_instruction}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {
                            "temperature": 0.35,
                            "maxOutputTokens": 8192,
                            "responseMimeType": "application/json"
                        },
                        "safetySettings": safety_settings
                    }

                    t_req_start = time.time()
                    try:
                        if sess:
                            resp = sess.post(url, json=payload, timeout=per_model_timeout)
                            status_code = resp.status_code
                            resp_text = resp.text
                        else:
                            data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                            req = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
                            ctx = ssl.create_default_context()
                            ctx.check_hostname = False
                            ctx.verify_mode = ssl.CERT_NONE
                            with urllib.request.urlopen(req, timeout=per_model_timeout, context=ctx) as r:
                                status_code = r.status
                                resp_text = r.read().decode("utf-8", errors="replace")
                        http_dur = round(time.time() - t_req_start, 2)

                        est_in_tok = len(user_prompt) // 4
                        est_out_tok = len(resp_text) // 4 if resp_text else 0

                        if status_code == 200:
                            cls._KEY_MODEL_429_COUNT.pop(pair, None)
                            resp_obj = json.loads(resp_text)
                            candidates = resp_obj.get("candidates") or []
                            if not candidates:
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=200,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type="EMPTY_RESPONSE", error_detail="Boş aday döndü"
                                )
                                last_error = f"{cur_model} boş aday döndürdü."
                                continue
                            parts = candidates[0].get("content", {}).get("parts") or []
                            non_thought = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
                            text_out = "".join(non_thought).strip() if non_thought else "".join(p.get("text", "") for p in parts).strip()
                            if not text_out:
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=200,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type="EMPTY_RESPONSE", error_detail="Boş metin döndü"
                                )
                                last_error = f"{cur_model} boş metin döndürdü."
                                continue
                            parsed_json = cls._parse_json_safely(text_out)
                            cls._DISCOVERED_GEMINI_MODEL = cur_model
                            cls._THREAD_LOCAL.last_gemini_model = cur_model
                            cls._KEY_ROTATION_IDX = (cls._KEY_ROTATION_IDX + 1) % len(keys)

                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=200,
                                est_input_tokens=est_in_tok, est_output_tokens=len(text_out) // 4,
                                error_type="", error_detail="", cooldown_applied_sec=0.0
                            )
                            return parsed_json

                        elif status_code in (404, 400):
                            low_err = (resp_text or "").lower()
                            if status_code == 404 or "not found" in low_err or "not_found" in low_err or "not supported" in low_err or "deprecated" in low_err:
                                cls._INVALID_MODELS.add(cur_model)
                                last_error = f"Model bulunamadı ({cur_model})"
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type="HTTP_ERROR", error_detail="Model desteklenmiyor / 404 (Oto-Kurtarma)", cooldown_applied_sec=0.0
                                )
                                # 404 / NOT_FOUND Oto-Kurtarma: /v1beta/models üzerinden en uygun aktif flash-lite/flash modelini bulup kaydet ve devam et
                                if not did_live_404_refresh and cur_key != "oauth_session":
                                    did_live_404_refresh = True
                                    try:
                                        fresh_models = cls.discover_available_gemini_models(cur_key, force_refresh=True)
                                        best_repl = cls._pick_best_api_flash_model(fresh_models)
                                        inject_list = []
                                        if best_repl and best_repl not in cls._INVALID_MODELS:
                                            inject_list.append(best_repl)
                                        for fm in (fresh_models or []):
                                            if fm not in cls._INVALID_MODELS and fm not in inject_list:
                                                inject_list.append(fm)
                                        # Henüz denenmemiş veya adaylarda olmayan taze modelleri best_repl en önde olacak şekilde sıraya yerleştir
                                        tried_prefix = list(candidate_models[:m_idx])
                                        remaining_tail = [m for m in candidate_models[m_idx:] if m not in cls._INVALID_MODELS]
                                        rebuilt_tail = []
                                        for fm in inject_list:
                                            if fm not in tried_prefix and fm not in rebuilt_tail and fm not in cls._INVALID_MODELS:
                                                rebuilt_tail.append(fm)
                                        for rm in remaining_tail:
                                            if rm not in rebuilt_tail:
                                                rebuilt_tail.append(rm)
                                        candidate_models[m_idx:] = rebuilt_tail
                                        if best_repl and _APP_API_REF is not None and isinstance(getattr(_APP_API_REF, "_settings", None), dict):
                                            saved_m = str(_APP_API_REF._settings.get("gemini_model") or "").strip()
                                            if not saved_m or saved_m == cur_model or cur_model == req_clean or saved_m in cls._INVALID_MODELS:
                                                _APP_API_REF._settings["gemini_model"] = best_repl
                                            if fresh_models:
                                                _APP_API_REF._settings["cached_gemini_models"] = list(fresh_models)
                                            _APP_API_REF._save_settings()
                                    except Exception:
                                        pass
                                break
                            elif "api_key_invalid" in low_err or "key not valid" in low_err:
                                cls._KEY_MODEL_COOLDOWN[pair] = time.time() + 3600.0
                                last_error = "Geçersiz API Anahtarı!"
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type="HTTP_ERROR", error_detail="Geçersiz API Anahtarı", cooldown_applied_sec=3600.0
                                )
                                continue
                            else:
                                last_error = f"HTTP {status_code} ({cur_model}): {resp_text[:140]}"
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type="HTTP_ERROR", error_detail=resp_text[:80], cooldown_applied_sec=0.0
                                )
                                continue

                        elif status_code in (500, 502, 503):
                            cd_sec = 12.0
                            cls._KEY_MODEL_COOLDOWN[pair] = time.time() + cd_sec
                            short_cooldowns.append(cd_sec)
                            last_error = f"Google Sunucu Yoğun (HTTP {status_code}) - {cur_model}"
                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                est_input_tokens=est_in_tok, est_output_tokens=0,
                                error_type="SERVER_BUSY", error_detail=f"HTTP {status_code} Geçici Sunucu Hatası", cooldown_applied_sec=cd_sec
                            )
                            continue

                        elif status_code == 429:
                            low_err = (resp_text or "").lower()
                            is_per_minute = any(k in resp_text for k in ("PerMinute", "per_minute", "TokensPerModelPerMinute", "RequestsPerMinute")) and not any(k in resp_text for k in ("PerDay", "per_day", "RequestsPerDay"))
                            is_per_day = any(k in resp_text for k in ("PerDay", "per_day", "RequestsPerDay", "limit: 0"))

                            if is_per_minute and not is_per_day:
                                cd_sec = 20.0
                                try:
                                    m_delay = re.search(r'"retryDelay":\s*"(\d+)s?"', resp_text)
                                    if m_delay:
                                        cd_sec = max(5.0, min(float(m_delay.group(1)), 35.0))
                                except Exception:
                                    pass
                                cls._KEY_MODEL_COOLDOWN[pair] = time.time() + cd_sec
                                short_cooldowns.append(cd_sec)
                                last_error = f"Dakikalık hız sınırı ({cur_model} - {int(cd_sec)}s)"
                                err_type = "PER_MINUTE_TPM" if "TokensPer" in resp_text else "PER_MINUTE_RPM"
                                err_detail = "TokensPerModelPerMinute" if err_type == "PER_MINUTE_TPM" else "RequestsPerMinute"
                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type=err_type, error_detail=err_detail, cooldown_applied_sec=cd_sec
                                )
                                continue
                            else:
                                cur_cnt = cls._KEY_MODEL_429_COUNT.get(pair, 0) + 1
                                cls._KEY_MODEL_429_COUNT[pair] = cur_cnt
                                if is_per_day or cur_cnt >= 3:
                                    exp_ts = cls._get_daily_reset_timestamp()
                                    cls._KEY_MODEL_COOLDOWN[pair] = exp_ts
                                    key_hash = cur_key[-8:] if len(cur_key) >= 8 else cur_key
                                    cls._record_disk_cooldown(key_hash, cur_model, exp_ts)
                                    TranslationTelemetryLogger.mark_model_daily_exhausted(cur_model, TranslationTelemetryLogger.MODEL_RPD_LIMITS.get(cur_model, 20))
                                    last_error = f"Günlük limit doldu ({cur_model})"
                                    err_type = "PER_DAY_RPD"
                                    cd_sec = max(0.0, exp_ts - time.time())
                                else:
                                    cd_sec = 20.0
                                    cls._KEY_MODEL_COOLDOWN[pair] = time.time() + cd_sec
                                    short_cooldowns.append(cd_sec)
                                    last_error = f"Kota sınırı ({cur_model})"
                                    err_type = "PER_MINUTE_RPM"

                                TranslationTelemetryLogger.log_step(
                                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                    stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                    cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                    est_input_tokens=est_in_tok, est_output_tokens=0,
                                    error_type=err_type, error_detail="RequestsPerDay (Günlük Limit)" if err_type == "PER_DAY_RPD" else "Kota Sınırı",
                                    cooldown_applied_sec=cd_sec
                                )
                                continue
                        else:
                            last_error = f"HTTP {status_code} ({cur_model})"
                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_idx,
                                stage=stage, model=cur_model, key_mask=key_mask, pacer_wait_sec=pacer_wait,
                                cooldown_wait_sec=0.0, http_duration_sec=http_dur, status_code=status_code,
                                est_input_tokens=est_in_tok, est_output_tokens=0,
                                error_type="HTTP_ERROR", error_detail=f"HTTP {status_code}", cooldown_applied_sec=0.0
                            )
                            continue
                    except Exception as e:
                        http_dur = round(time.time() - t_req_start, 2)
                        sc_tag = "TIMEOUT" if "timed out" in str(e).lower() else "ERROR"
                        cd_sec = 12.0
                        cls._KEY_MODEL_COOLDOWN[pair] = time.time() + cd_sec
                        short_cooldowns.append(cd_sec)
                        TranslationTelemetryLogger.log_step(
                            novel_title=novel_title,
                            chapter_title=chapter_title,
                            chunk_idx=chunk_idx,
                            stage=stage,
                            model=cur_model,
                            key_mask=key_mask,
                            pacer_wait_sec=pacer_wait,
                            cooldown_wait_sec=0.0,
                            http_duration_sec=http_dur,
                            status_code=sc_tag,
                            est_input_tokens=len(user_prompt) // 4,
                            est_output_tokens=0,
                            error_type="HTTP_ERROR",
                            error_detail=str(e)[:80],
                            cooldown_applied_sec=cd_sec
                        )
                        last_error = f"{cur_model}: {str(e)[:120]}"
                        continue

            # Dakikalık limit (short_cooldowns <= 90s) varsa bekle, günlük limiti ASLA bekleme!
            if attempt_pass < 2 and short_cooldowns:
                min_short_cd = min(short_cooldowns)
                wait_s = min(min_short_cd + 0.8, 35.0)
                TranslationTelemetryLogger.log_wait(
                    novel_title=novel_title,
                    chapter_title=chapter_title,
                    chunk_idx=chunk_idx,
                    wait_sec=wait_s,
                    reason=f"Dakikalık TPM/RPM doldu, {wait_s:.1f}s beklendi"
                )
                time.sleep(wait_s)
                cls._clean_expired_cooldowns()
                continue

        # Tüm aday modellerin günlük limitleri dolmuş mu kontrol et (RPD tükenmesi)
        now_ts = time.time()
        active_candidates = [m for m in candidate_models if m not in cls._INVALID_MODELS]
        all_daily = bool(active_candidates) and all(
            all(cls._KEY_MODEL_COOLDOWN.get((k, m), 0.0) - now_ts > 90.0 for k in keys)
            for m in active_candidates
        )
        if all_daily:
            raise RuntimeError("GÜNLÜK_KOTA_DOLDU: Tüm aktif Gemini modellerinin günlük limitleri (RPD) doldu. Devam etmek için Ayarlar'dan yeni bir API anahtarı ekleyebilir veya günlük kota sıfırlamasını bekleyebilirsiniz.")

        raise RuntimeError(last_error or "Tüm aktif Gemini modelleri denendi ancak yanıt alınamadı.")

    @classmethod
    def _build_universal_english_prompts(cls, cur_glossary=None, target_name="English"):
        """
        Katman 2 — Evrensel İngilizce Edebi Sistem Promptu:
        Türkçe dışındaki tüm hedef diller (English, Deutsch, Español, Français, Русский
        veya kullanıcının serbest yazdığı herhangi bir dil) için İngilizce talimatlı
        edebi web novel çeviri şablonu üretir. Türkçe'ye özgü dilbilgisi/ek kuralları içermez.
        """
        cur_glossary = cur_glossary or {}
        t_label = str(target_name or "English").strip() or "English"
        g_lines = "\n".join(f'- "{k}" => "{v}"' for k, v in list(cur_glossary.items())[:120])
        if not g_lines:
            g_lines = "(No custom glossary overrides for this chapter; preserve character and place names consistently.)"

        universal_rules = (
            f"LITERARY WEB NOVEL TRANSLATION RULES (TARGET LANGUAGE: {t_label}):\n"
            f"1. LITERARY VOICE & FLOW: Produce vivid, idiomatic, publication-grade literary prose in {t_label}. "
            f"Preserve atmospheric tension, dialogue rhythm, emotional nuance, and natural internal monologue cadence.\n"
            f"2. PROPER NOUNS & CONSISTENCY: Keep character names, surnames, and iconic place names consistent across every paragraph. "
            f"Adapt honorifics, titles, organizations, artifacts, and fantasy power-system terms naturally into {t_label} while strictly honoring the active glossary below.\n"
            f"3. EXACT 1-TO-1 PARAGRAPH ALIGNMENT: Translate EVERY item in 'paragraphs' in the exact same order and exact same count. "
            f"Never merge, drop, summarize, or invent paragraphs. Never translate or output 'previous_context_do_not_translate'.\n"
            f"4. ZERO LEAKAGE: Do not leave untranslated source-language common words, and do not add translator notes or markdown outside the JSON object.\n"
        )

        glossary_block = (
            f"ACTIVE CHAPTER GLOSSARY FOR {t_label} (STRICT CONSISTENCY):\n"
            f"{g_lines}\n"
        )

        glossary_curation = (
            f"GLOSSARY CURATION (new_glossary):\n"
            f"- Only add newly introduced, story-critical proper terms (power systems, factions, artifacts, symbolic titles) with their canonical {t_label} rendering.\n"
            f"- Never add everyday nouns, ordinary phrases, food/drinks, or duplicates of existing glossary terms. If none are needed, return {{}}.\n"
        )

        s_turbo = (
            f"You are an award-winning literary fantasy translator and senior web novel editor specializing in {t_label}.\n"
            f"TASK: Translate the provided web novel chapter into natural, immersive, publication-quality {t_label} prose.\n\n"
            f"{universal_rules}\n"
            f"{glossary_block}\n"
            f"{glossary_curation}\n"
            f"OUTPUT FORMAT: Return ONLY a valid JSON object with no extra prose:\n"
            f'{{"title": "Translated chapter title in {t_label}", "paragraphs": ["Paragraph 1 in {t_label}", "Paragraph 2 in {t_label}", ...], "new_glossary": {{"Canonical Source Term": "{t_label} Rendering"}}}}\n'
        )

        s_l1 = (
            f"You are a professional literary web novel translator and localization specialist for {t_label}.\n"
            f"TASK: Produce an accurate, lore-faithful, fluent literary draft in {t_label} preserving every nuance, dialogue beat, and paragraph boundary.\n\n"
            f"{universal_rules}\n"
            f"{glossary_block}\n"
            f"{glossary_curation}\n"
            f"OUTPUT FORMAT: Return ONLY a valid JSON object:\n"
            f'{{"title": "Translated chapter title in {t_label}", "paragraphs": ["Paragraph 1 in {t_label}", "Paragraph 2 in {t_label}", ...], "new_glossary": {{"Canonical Source Term": "{t_label} Rendering"}}}}\n'
        )

        s_l2_combined = (
            f"You are a chief literary fiction editor and master stylist in {t_label}.\n"
            f"TASK: Compare the original source paragraphs ('original_source') with the Stage 1 draft ('stage1_draft') and polish the text into seamless, expressive, natural {t_label} fiction without losing meaning or altering paragraph count.\n\n"
            f"{universal_rules}\n"
            f"{glossary_block}\n"
            f"OUTPUT FORMAT: Return ONLY a valid JSON object:\n"
            f'{{"paragraphs": ["Polished paragraph 1 in {t_label}", "Polished paragraph 2 in {t_label}", ...]}}\n'
        )
        return (s_turbo, s_l1, s_l2_combined)

    @classmethod
    def _build_prompts(cls, cur_glossary=None, target_name="Türkçe"):
        """
        İki Katmanlı Çeviri Prompt Üreticisi:
        - Katman 1 (Türkçe hedef): Mevcut Türkçe altın standart edebi prompt %100 korunur.
        - Katman 2 (Diğer tüm diller + serbest giriş): Evrensel İngilizce edebi sistem promptu üretilir.
        """
        if not is_turkish_target(target_name):
            t_info = resolve_target_lang_info(target_name)
            return cls._build_universal_english_prompts(cur_glossary=cur_glossary, target_name=t_info["label"])

        cur_glossary = cur_glossary or {}
        g_lines = "\n".join(f'- "{k}" => "{v}"' for k, v in list(cur_glossary.items())[:120])
        if not g_lines:
            g_lines = "(Bu bölüm için özel sözlük kuralı yok; aşağıdaki adlandırma kurallarına tam uyulacaktır.)"

        naming_rules = (
            f"ADLANDIRMA, UNVAN VE KAVRAM SÖZLÜĞÜ KURALLARI (KESİN ÖNCELİK):\n"
            f"1. KİŞİ ADLARI: Özel kişi adları ve soyadları her zaman orijinal bırakılır (ör. Lumian Lee, Klein Moretti, Edwina Edwards, Pualis).\n"
            f"2. HİTAP UNVANLARI: Yalnızca hitap ön ekleri Türkçeleştirilir, sonrasındaki isim veya kod adı bozulmaz: "
            f"'Mr.' -> 'Bay', 'Madame / Madam / Mrs. / Ma\\'am' -> 'Madam', 'Miss / Ms.' -> 'Bayan', 'Sir' -> 'Sör' "
            f"(ör. 'Madame Pualis' -> 'Madam Pualis').\n"
            f"3. MEKAN, TOPLULUK VE KURULUŞLAR: Özel ad kısmı orijinal kalır, yalnızca tür/kategori kelimesi Türkçeleştirilir "
            f"(ör. 'Aurora Order' -> 'Aurora Tarikatı', 'Albert Mines' -> 'Albert Madenleri', 'Alone Bar' -> 'Alone Barı' — ASLA 'Yalnız Bar' yapma; "
            f"şehir/ülke adları orijinal kalır: 'Backlund' -> 'Backlund').\n"
            f"4. SEMBOLİK UNVANLAR VE 'The' ARTİKELİ:\n"
            f"   - Aşağıdaki sözlükte kullanıcı tercihi varsa (ör. 'Hermit => Hermit', 'Fool => Aptal'), metinde 'The', 'Mr.', 'Ma\\'am', 'Madam', 'Lady', 'Lord' veya iyelik ('s) ekleriyle birlikte geçse bile o karara %100 uyulur "
            f"('The Hermit' -> 'Hermit', 'Ma\\'am Hermit' -> 'Madam Hermit', 'The Fool' -> 'Aptal', 'Mr. Fool' -> 'Bay Aptal', 'Fool\\'s' -> 'Aptal\\'ın' — sözlükte 'Hermit => Hermit' varken ASLA 'Münzevi' yazma, 'Fool => Aptal' varken ASLA 'Bay Fool' bırakma!).\n"
            f"   - Sözlükte özel bir kural yoksa sembolik unvanlar doğal Türkçeye çevrilebilir ('Justice' -> 'Adalet', 'The Justice Audrey' -> 'Adalet Audrey', 'Hanged Man' -> 'Asılmış Adam'); İngilizcedeki 'The' artikeli asla çeviriyi veya sözlük eşleşmesini bozamaz.\n"
        )

        glossary_curation_rules = (
            f"SIKI SÖZLÜK KÜRASYONU (new_glossary KURALLARI):\n"
            f"- EKLEME (KESİNLİKLE YASAK): Sıradan günlük kelimeler, meslekler ('Associate Professor'), yiyecek/içecekler ('Apple Whiskey Sour'), "
            f"sıfat/renk tamlamaları ('Aqua-colored vortex'), ders/alan adları ('Basic Medicine'), tek seferlik sıradan nesneler, "
            f"kişi adları veya hitaplı varyantlar ('Madame Pualis', 'Mr. Fool', 'Ma\\'am Hermit'), mevcut bir sözlük teriminin 'The / Mr. / \\'s / çoğul' varyantları "
            f"veya ters/bozuk Türkçe anahtarlı kayıtlar ('Avenue du Marché Caddesi -> Avenue du Marché').\n"
            f"- EKLE (YALNIZCA YALIN KÖK HÂLDE, başında The/Mr./Madam olmadan): Yalnızca sözlükte henüz bulunmayan, kitaba özgü güç sistemi terimleri, "
            f"tekrar eden özel kuruluş/tarikat/yer kararları (ör. 'Aurora Order': 'Aurora Tarikatı', 'Albert Mines': 'Albert Madenleri'), "
            f"özel eser/iksir/tılsım adları ve bölümler arası tutarlılığı kritik olan yeni sembolik unvanlar. Gerçekten yeni ve kritik bir kavram yoksa new_glossary boş {{}} bırak!\n"
        )

        calque_rules = (
            f"YASAKLI CALQUE VE MOTAMOT ÇEVİRİ DÜZELTMELERİ:\n"
            f"   - 'mind raced / thoughts raced' -> 'zihni yarıştı' YASAKTIR! 'zihninden binbir düşünce geçti' / 'düşünceler zihnine hücum etti' yaz.\n"
            f"   - 'lump in her/his throat' -> 'boğazında bir şişlik hissetti' YASAKTIR! 'boğazı düğümlendi' yaz.\n"
            f"   - 'found himself / herself' -> 'kendini ... buldu' YASAKTIR! Doğal durum fiiliyle bağla.\n"
            f"   - 'blood ran cold' -> 'iliklerine kadar dondu' / 'kanının çekildiğini hissetti'.\n"
            f"   - 'heart skipped a beat' -> 'yüreği ağzına geldi' / 'kalbi tekledi'.\n"
            f"   - 'narrowed his eyes' -> 'gözlerini kıstı'; 'took a deep breath' -> 'derin bir nefes çekti'; 'could not help but' -> 'kendini alamadı'; 'fell silent' -> 'sessizliğe gömüldü'; 'lost in thought' -> 'derin düşüncelere daldı'; 'broke into a cold sweat' -> 'soğuk terler dökmeye başladı'.\n"
        )

        lore_and_grammar = (
            f"KURGU LORE VE DİLBİLGİSİ KURALLARI:\n"
            f"- TÜRKÇE CÜMLE DİZİLİMİ: Kurallı, doğal ve akıcı Türkçe cümle dizilimi (Özne + Tümleç + Yüklem) kullan; yüklemden sonra kopuk nesne sarkıtma.\n"
            f"- EŞYA / TILSIM / İKSİR: Fiziksel 'Charm' -> 'Tılsım' ('Ice Mirror Charm' -> 'Buz Aynası Tılsımı'); '... Potion' -> '... İksiri' ('Affliction Potion' -> 'Istırap İksiri').\n"
            f"- NOVEL LORE: Sequence -> Sıra (ASLA 'Dizi' değil: 'Sequence 2 Beyonder' -> '2. Sıra Beyonder' veya 'Sıra 2 Beyonder'), Pathway -> Yol, Potion -> İksir, Spirit Body -> Ruh Beden, Spirit World -> Ruhlar Dünyası, Mirror World -> Ayna Dünyası.\n"
            f"- BEYONDER KURALI: 'Beyonder' ve 'Beyonders' kelimelerini ASLA 'Aşkın' veya 'Ötesi' diye çevirme; her zaman 'Beyonder' / 'Beyonder\\'lar' olarak koru ('official Beyonders' -> 'resmî Beyonder\\'lar', 'Beyonder weapon' -> 'Beyonder silahı', 'Beyonder characteristics' -> 'Beyonder özellikleri').\n"
            f"- CİNS İSİMLERE KESME İŞARETİ YASAĞI: 'İksir\\'yi', 'Ayna\\'nin', 'Ruh\\'sinin' yazma; 'İksirini', 'Aynanın', 'Ruhunun' şeklinde doğal kaynaştırma ekleriyle çekimle.\n"
            f"- SIRADAN SÖZCÜKLERİ İNGİLİZCE BIRAKMA: Günlük İngilizce kelimeleri eksiksiz Türkçeleştir.\n"
        )

        glossary_block = (
            f"BU BÖLÜM İÇİN AKTİF KAVRAM SÖZLÜĞÜ (KÖK BAZLI EŞLEŞME — %100 UYULACAK):\n"
            f"Aşağıdaki sözlük kararları metinde farklı önek ('The', 'Mr.', 'Madam', 'Ma\\'am', 'Lady', 'Lord') veya iyelik/çoğul ekiyle geçse bile KÖK olarak birebir uygulanır:\n"
            f"{g_lines}\n"
        )

        s_turbo = (
            f"Sen ödüllü bir fantastik edebiyat çevirmeni, usta bir Türk edebiyatı roman yazarı ve kıdemli bir deyim bilimcisisin.\n"
            f"GÖREVİN: Verilen yabancı dildeki novel metnini, anlam bütünlüğünü ve kurgusal atmosferini koruyarak Türk okurunun zevkle okuyacağı, yaşayan, akıcı, zengin ve sürükleyici bir {target_name} edebiyat romanına dönüştürmektir.\n\n"
            f"{naming_rules}\n"
            f"{lore_and_grammar}\n"
            f"{calque_rules}\n"
            f"{glossary_block}\n"
            f"{glossary_curation_rules}\n"
            f"ÖNCEKİ SAHNE BAĞLAMI: 'previous_context_do_not_translate' dizisi yalnızca sahne devamlılığını ve konuşanı anlaman içindir; bu alanı ASLA çıktıya dahil etme, yalnızca 'paragraphs' dizisindeki paragrafları aynı sayıda ve sırada çevir.\n"
            f"UTF-8 TÜRKÇE HARF KURALI: Yanıtında KESİNLİKLE tam Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü, Ç, Ğ, Ö, Ş, Ü) kullan; asla noktasız ASCII Türkçe ('Buyucu', 'basini', 'durtulerine', 'cunku') yazma!\n"
            f"YANIT FORMATI: SADECE aşağıdaki geçerli JSON formatında yanıt ver:\n"
            f'{{"title": "Bölüm Başlığı", "paragraphs": ["1. paragraf çevirisi", "2. paragraf çevirisi", ...], "new_glossary": {{"Yalın Kök Kavram": "Türkçe Karşılığı"}}}}\n'
        )

        s_l1 = (
            f"Sen ödüllü bir fantastik edebiyat çevirmeni ve profesyonel novel yerelleştirme (localization) uzmanısın.\n"
            f"GÖREVİN: Verilen yabancı dildeki kaynak novel metnini, kurgusal atmosferi, karakter duygularını ve terminolojiyi eksiksiz anlayarak aslına sadık bir {target_name} taslağına dönüştürmektir.\n\n"
            f"{naming_rules}\n"
            f"{lore_and_grammar}\n"
            f"{glossary_block}\n"
            f"{glossary_curation_rules}\n"
            f"ÖNCEKİ SAHNE BAĞLAMI: 'previous_context_do_not_translate' dizisi yalnızca sahne devamlılığını anlaman içindir; çıktıya dahil etme, yalnızca 'paragraphs' dizisini aynı sayıda ve sırada çevir.\n"
            f"UTF-8 TÜRKÇE HARF KURALI: Yanıtında KESİNLİKLE tam Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü, Ç, Ğ, Ö, Ş, Ü) kullan; asla noktasız ASCII Türkçe ('Buyucu', 'basini', 'durtulerine', 'cunku') yazma!\n"
            f"YANIT FORMATI: SADECE aşağıdaki geçerli JSON şemasında yanıt ver:\n"
            f'{{"title": "Bölüm Başlığı", "paragraphs": ["1. paragraf çevirisi", "2. paragraf çevirisi", ...], "new_glossary": {{"Yalın Kök Kavram": "Türkçe Karşılığı"}}}}\n'
        )

        s_l2_combined = (
            f"Sen Türk edebiyatının en seçkin fantastik kurgu roman editörü, usta bir yazar ve kıdemli Çeviri Başredaktörüsün.\n"
            f"GÖREVİN: Orijinal İngilizce metin ('original_english') ile 1. aşama Türkçe taslağını ('stage1_turkish') yan yana inceleyerek; anlam kaybı olmadan metni nefes alan, yaşayan, zengin, akıcı, kurallı (Özne + Tümleç + Yüklem) bir edebiyat başyapıtına dönüştürmektir.\n\n"
            f"{naming_rules}\n"
            f"{lore_and_grammar}\n"
            f"{calque_rules}\n"
            f"{glossary_block}\n"
            f"'previous_context_do_not_translate' yalnızca sahne devamlılığı içindir, çıktıya dahil etme; 'paragraphs' dizisini aynı sayıda ve sırada döndür.\n"
            f"UTF-8 TÜRKÇE HARF KURALI: Yanıtında KESİNLİKLE tam Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü, Ç, Ğ, Ö, Ş, Ü) kullan; asla noktasız ASCII Türkçe ('Buyucu', 'basini', 'durtulerine', 'cunku') yazma!\n"
            f"YANIT FORMATI: SADECE aşağıdaki geçerli JSON formatında yanıt ver:\n"
            f'{{"paragraphs": ["1. paragraf edebi çevirisi", "2. paragraf edebi çevirisi", ...]}}\n'
        )
        return (s_turbo, s_l1, s_l2_combined)

    COMMON_NOUN_STEMS = {
        'iksir', 'ayna', 'ruh', 'rüya', 'ruya', 'uçurum', 'ucurum', 'şeytan', 'seytan',
        'şeytanlık', 'seytanlik', 'pulları', 'pullari', 'şeytanı', 'seytani', 'dünya', 'dunya',
        'ağaç', 'agac', 'hastane', 'beden', 'kapı', 'kapi', 'kılıç', 'kilic', 'kule', 'büyü', 'buyu',
        'yol', 'sıra', 'sira', 'kitap', 'oda', 'saray', 'cadı', 'cadi', 'canavar', 'göz', 'goz',
        'döngü', 'dongu', 'açlık', 'aclik', 'ahmaklık', 'ahmaklik', 'kaçınılmazlık', 'kacinilmazlik', 'sütun', 'sutun',
        'lütuf', 'lutuf', 'büyüsü', 'buyusu',
        'ebe', 'papaz', 'rahip', 'başrahip', 'basrahip', 'çoban', 'coban', 'hizmetli', 'yabancı', 'yabanci',
        'avcı', 'avci', 'dansçı', 'dansci', 'gardiyan', 'şövalye', 'sovalye', 'büyücü', 'buyucu',
        'suikastçı', 'suikastci', 'korsan', 'amiral', 'general', 'sapkın', 'sapkin', 'fanatik'
    }

    @classmethod
    def fix_turkish_glossary_suffixes(cls, text: str) -> str:
        """
        Kavram sözlüğü yer tutucusu (ZXGLOSS) veya çeviri sonrası kalan cins isimlerdeki
        biçimsiz kesme işareti ve ek uyumsuzluklarını kusursuz Türkçe morfolojisine göre onarır.
        Örn: 'Despair İksir'yi' -> 'Umutsuzluk İksirini', 'Ruh'sinin' -> 'Ruhunun',
             'rüya'de' -> 'rüyada', 'Ejderha Pulları'den' -> 'Ejderha Pullarından',
             'Umutsuzluğun Şeytanı'ye' -> 'Umutsuzluğun Şeytanına', 'Ayna'nin' -> 'Aynanın',
             'İlkel Şeytanlık'nin' -> 'İlkel Şeytanlığın', 'Uçurum'nin' -> 'Uçurumun'.
        """
        if not text:
            return ""
        t = str(text)

        phrase_reps = [
            (r"\bDespair\s+İksir(?:'|’)?(?:yi|i|in|ini|e|ine|ye|den|inden|nin|inin)?\b", "Umutsuzluk İksirini"),
            (r"\bTwo\s+of\s+Cups\b", "Kupa İkilisi"),
            (r"\bTraveler'?s\s+Bag\b", "Gezgin Çantası"),
        ]
        for pat, rep in phrase_reps:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)

        COMMON_NOUN_STEMS = {
            'iksir', 'ayna', 'ruh', 'rüya', 'ruya', 'uçurum', 'ucurum', 'şeytan', 'seytan',
            'şeytanlık', 'seytanlik', 'pulları', 'pullari', 'şeytanı', 'seytani', 'dünya', 'dunya',
            'ağaç', 'agac', 'hastane', 'beden', 'kapı', 'kapi', 'kılıç', 'kilic', 'kule', 'büyü', 'buyu',
            'yol', 'sıra', 'sira', 'kitap', 'oda', 'saray', 'cadı', 'cadi', 'canavar', 'göz', 'goz',
            'döngü', 'dongu', 'açlık', 'aclik', 'ahmaklık', 'ahmaklik', 'kaçınılmazlık', 'kacinilmazlik', 'sütun', 'sutun',
            'lütuf', 'lutuf', 'büyüsü', 'buyusu',
            'ebe', 'papaz', 'rahip', 'başrahip', 'basrahip', 'çoban', 'coban', 'hizmetli', 'yabancı', 'yabanci',
            'avcı', 'avci', 'dansçı', 'dansci', 'gardiyan', 'şövalye', 'sovalye', 'büyücü', 'buyucu',
            'suikastçı', 'suikastci', 'korsan', 'amiral', 'general', 'sapkın', 'sapkin', 'fanatik'
        }

        def _repl(m):
            full_match = m.group(0)
            stem = m.group(1).strip()
            sfx = m.group(2).lower()

            last_word = stem.split()[-1].lower() if stem else ""
            if last_word not in COMMON_NOUN_STEMS and stem.lower() not in COMMON_NOUN_STEMS:
                return full_match

            vowels = re.findall(r'[aıoueiöüAIOUEİÖÜ]', stem)
            last_v = vowels[-1].lower() if vowels else 'e'
            is_back = last_v in ('a', 'ı', 'o', 'u')
            ends_vowel = stem[-1].lower() in ('a', 'ı', 'o', 'u', 'e', 'i', 'ö', 'ü')

            if last_v in ('a', 'ı'):
                v_4 = 'ı'
            elif last_v in ('o', 'u'):
                v_4 = 'u'
            elif last_v in ('ö', 'ü'):
                v_4 = 'ü'
            else:
                v_4 = 'i'

            stem_softened = stem
            if stem.endswith(('k', 'K')) and sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün', 'ye', 'ya', 'e', 'a', 'yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü', 'ini', 'ını'):
                stem_softened = stem[:-1] + ('ğ' if stem[-1].islower() else 'Ğ')

            # Genitive
            if sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün'):
                if stem.lower().endswith(('ı', 'i', 'u', 'ü')) and any(w in stem.lower() for w in ('pullar', 'şeytan', 'dünya')):
                    return f"{stem_softened}n{v_4}n"
                if ends_vowel:
                    return f"{stem_softened}n{v_4}n"
                else:
                    return f"{stem_softened}{v_4}n"

            # Accusative
            elif sfx in ('yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü', 'ini', 'ını'):
                if stem.lower().endswith(('ı', 'i', 'u', 'ü')) and any(w in stem.lower() for w in ('pullar', 'şeytan')):
                    return f"{stem_softened}{'nı' if is_back else 'ni'}"
                elif stem.lower().endswith('iksir'):
                    return f"{stem_softened}ini"
                elif ends_vowel:
                    return f"{stem_softened}y{v_4}"
                else:
                    return f"{stem_softened}{v_4}"

            # Dative
            elif sfx in ('ye', 'ya', 'e', 'a', 'ne', 'na'):
                if stem.lower().endswith(('ı', 'i', 'u', 'ü')):
                    return f"{stem_softened}{'na' if is_back else 'ne'}"
                elif ends_vowel:
                    return f"{stem_softened}{'ya' if is_back else 'ye'}"
                else:
                    return f"{stem_softened}{'a' if is_back else 'e'}"

            # Locative
            elif sfx in ('de', 'da', 'te', 'ta', 'nde', 'nda'):
                if stem.lower().endswith(('ı', 'i', 'u', 'ü')):
                    return f"{stem_softened}{'nda' if is_back else 'nde'}"
                elif stem[-1].lower() in ('f', 's', 't', 'k', 'ç', 'ş', 'h', 'p'):
                    return f"{stem}{'ta' if is_back else 'te'}"
                else:
                    return f"{stem}{'da' if is_back else 'de'}"

            # Ablative
            elif sfx in ('den', 'dan', 'ten', 'tan', 'nden', 'ndan'):
                if stem.lower().endswith(('ı', 'i', 'u', 'ü')):
                    return f"{stem_softened}{'ndan' if is_back else 'nden'}"
                elif stem[-1].lower() in ('f', 's', 't', 'k', 'ç', 'ş', 'h', 'p'):
                    return f"{stem}{'tan' if is_back else 'ten'}"
                else:
                    return f"{stem}{'dan' if is_back else 'den'}"

            # Possessive genitive
            elif sfx in ('sinin', 'sının', 'sunun', 'sünün'):
                if stem.lower().endswith('ruh'):
                    return f"{stem}unun"
                return f"{stem}{'unun' if is_back else 'inin'}"

            return full_match

        pattern = r"\b([A-ZÇĞİÖŞÜa-zçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]+)*)['’](nin|nın|nun|nün|in|ın|un|ün|yi|yı|yu|yü|i|ı|u|ü|ini|ını|ye|ya|e|a|ne|na|de|da|te|ta|nde|nda|den|dan|ten|tan|nden|ndan|sinin|sının|sunun|sünün)\b"
        t = re.sub(pattern, _repl, t)

        # Özel isim ve unvanlarda apostroflu eklerin 4'lü ünlü uyumu (örn. Yüce Ana'in -> Yüce Ana'nın, Franca'nin -> Franca'nın, Roger'e -> Roger'a)
        def _fix_pn_suffix(m):
            stem = m.group(1)
            sfx = m.group(2).lower()
            vowels = re.findall(r'[aıoueiöüAIOUEİÖÜ]', stem)
            last_v = vowels[-1].lower() if vowels else 'e'
            is_back = last_v in ('a', 'ı', 'o', 'u')
            # Roger gibi isimlerde kalın ünlü uyumunu koru (Roger'a, Roger'ı, Roger'dan)
            if re.search(r'(?i)\broger\b', stem):
                is_back = True
                last_v = 'a'
            ends_vowel = stem[-1].lower() in ('a', 'ı', 'o', 'u', 'e', 'i', 'ö', 'ü')
            is_hard_consonant = stem[-1].lower() in ('f', 's', 't', 'k', 'ç', 'ş', 'h', 'p')
            if last_v in ('a', 'ı'):
                v_4 = 'ı'
            elif last_v in ('o', 'u'):
                v_4 = 'u'
            elif last_v in ('ö', 'ü'):
                v_4 = 'ü'
            else:
                v_4 = 'i'

            if re.search(r'[bcdfghjklmnpqrstvwxzBCDFGHJKLMNPQRSTVWXZ]y$', stem):
                ends_vowel = True
                last_v = 'i'
                is_back = False
                v_4 = 'i'

            # Tek harfli özel isim / kısaltma ek uyumu (örn: "Bay K'ın" -> "Bay K'nin", "Bay B'a" -> "Bay B'ye")
            last_w = stem.split()[-1] if stem else ""
            if len(last_w) == 1 and last_w.lower() not in ('a', 'ı', 'o', 'u', 'e', 'i', 'ö', 'ü'):
                ends_vowel = True
                last_v = 'e'
                is_back = False
                v_4 = 'i'
                is_hard_consonant = False

            # Stem COMMON_NOUN_STEMS içinde ise kesme işaretini kaldırarak bitişik çekimle (Ebe'ye -> Ebeye)
            if stem.lower() in COMMON_NOUN_STEMS:
                stem_softened = stem
                if stem.endswith(('k', 'K')) and sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün', 'ye', 'ya', 'e', 'a', 'yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü', 'ini', 'ını'):
                    stem_softened = stem[:-1] + ('ğ' if stem[-1].islower() else 'Ğ')

                if sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün'):
                    return f"{stem_softened}n{v_4}n" if ends_vowel else f"{stem_softened}{v_4}n"
                elif sfx in ('ye', 'ya', 'e', 'a', 'ne', 'na'):
                    return f"{stem_softened}{'ya' if is_back else 'ye'}" if ends_vowel else f"{stem_softened}{'a' if is_back else 'e'}"
                elif sfx in ('yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü'):
                    return f"{stem_softened}y{v_4}" if ends_vowel else f"{stem_softened}{v_4}"
                elif sfx in ('de', 'da', 'te', 'ta', 'nde', 'nda'):
                    if is_hard_consonant:
                        return f"{stem}{'ta' if is_back else 'te'}"
                    return f"{stem}{'da' if is_back else 'de'}"
                elif sfx in ('den', 'dan', 'ten', 'tan', 'nden', 'ndan'):
                    if is_hard_consonant:
                        return f"{stem}{'tan' if is_back else 'ten'}"
                    return f"{stem}{'dan' if is_back else 'den'}"

            if sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün'):
                if ends_vowel and sfx in ('in', 'ın', 'un', 'ün'):
                    return f"{stem}'n{v_4}n"
                elif not ends_vowel and sfx in ('nin', 'nın', 'nun', 'nün'):
                    return f"{stem}'{v_4}n"
                elif sfx in ('nin', 'nın', 'nun', 'nün'):
                    return f"{stem}'n{v_4}n"
                elif sfx in ('in', 'ın', 'un', 'ün'):
                    return m.group(0)
            elif sfx in ('ye', 'ya', 'e', 'a'):
                if ends_vowel and sfx in ('e', 'a'):
                    return f"{stem}'{'ya' if is_back else 'ye'}"
                elif not ends_vowel and sfx in ('ye', 'ya'):
                    return f"{stem}'{'a' if is_back else 'e'}"
                return f"{stem}'{'ya' if is_back else 'ye'}" if ends_vowel else f"{stem}'{'a' if is_back else 'e'}"
            elif sfx in ('yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü'):
                return f"{stem}'y{v_4}" if ends_vowel else f"{stem}'{v_4}"
            elif sfx in ('de', 'da', 'te', 'ta'):
                if is_hard_consonant:
                    return f"{stem}'{'ta' if is_back else 'te'}"
                return f"{stem}'{'da' if is_back else 'de'}"
            elif sfx in ('den', 'dan', 'ten', 'tan'):
                if is_hard_consonant:
                    return f"{stem}'{'tan' if is_back else 'ten'}"
                return f"{stem}'{'dan' if is_back else 'den'}"
            return m.group(0)

        pn_pattern = r"\b([A-ZÇĞİÖŞÜ][a-zA-ZçğıöşüÇĞİÖŞÜ0-9]*(?:\s+[A-ZÇĞİÖŞÜ][a-zA-ZçğıöşüÇĞİÖŞÜ0-9]*)*)['’‘](nin|nın|nun|nün|in|ın|un|ün|ye|ya|e|a|yi|yı|yu|yü|i|ı|u|ü|de|da|te|ta|den|dan|ten|tan)\b"
        return re.sub(pn_pattern, _fix_pn_suffix, t)

    @classmethod
    def refine_turkish_prose_and_suffixes(cls, text: str) -> str:
        """
        Türkçe fantastik novel çevirilerinde makine çevirisi, sözlük eklemesi veya calque
        kaynaklı kalan biçimsiz ekleri, İngilizce kalıntılarını ve yapay kalıpları kusursuz edebi Türkçeye dönüştürür.
        """
        if not text:
            return ""
        t = cls.fix_turkish_glossary_suffixes(str(text))

        # 1. Calque / Motamot kalıp değişimleri
        calques = [
            (r'\bresm[iî]\s+Aşkınlar([a-zçğıöşü]*)\b', r"resmî Beyonder'lar\1"),
            (r'\bAşkın\s+(silahı|özellikleri|yolu|güçleri|yaratıkları|alemi|dünyası|savaşçısı|avcısı)\b', r"Beyonder \1"),
            (r'\bYüksek\s+Sıralı\s+Aşkın\b', r"Yüksek Sıralı Beyonder"),
            (r'\bDüşük\s+Sıralı\s+Aşkın\b', r"Düşük Sıralı Beyonder"),
            (r'\bOrta\s+Sıralı\s+Aşkın\b', r"Orta Sıralı Beyonder"),
            (r'\b(\d+)\.\s*Dizi\b', r'\1. Sıra'),
            (r'\bDizi\s+(\d+)\b', r'Sıra \1'),
            (r'\bzihn[iı]\s+sayısız\s+düşünceyle\s+yarış[ıi]yordu\b', 'zihninden sayısız düşünce hızla geçiyordu'),
            (r'\bzihn[iı](?:\s+\S+){1,3}\s+yarış[ıi]yordu\b', 'düşünceler zihnine hücum ediyordu'),
            (r'\b(?:[Zz]ihn|[Mm]ind)(?:\'?[si]*)\s+yar[ıi][sş]t[ıi]\b', 'zihninden binbir düşünce geçti'),
            (r'\b(?:[Zz]ihn|[Mm]ind)(?:\'?[si]*)\s+yar[ıi][sş][ıi]yordu\b', 'zihni fırtınalı bir hızla çalışıyordu'),
            (r'\b([Dd]üşünceler)i\s+yar[ıi][sş]t[ıi]\b', r'\1 zihnine hücum etti'),
            (r'\biçinde\s+bir\s+şişlik\s+hissetti\s+boğaz\b', 'boğazı düğümlendi'),
            (r'\bboğazında\s+bir\s+şişlik\s+hissetti\b', 'boğazı düğümlendi'),
            (r'\bboğazında\s+bir\s+yumru\s+hissetti\b', 'boğazı düğümlendi'),
            (r'\bTake\'ye\s+bir\s+bakış\s+attı\b', 'şöyle bir göz attı'),
            (r'\bTake\'ye\s+baktı\b', 'göz ucuyla baktı'),
            (r'\bSudden\s+şoku\b', 'Bu ani şok'),
            (r'\bUnexpected\s+keşifleri\b', 'Beklenmedik keşifler'),
            (r'\bUnexpected\s+idi\b', 'beklenmedik bir durumdu'),
        ]
        for pat, rep in calques:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)

        # 2. Küçük yazım, ünlü düşmesi ve dilbilgisi düzeltmeleri
        prose_fixes = [
            (r'\bomuzunu\b', 'omzunu'),
            (r'\bomuzuna\b', 'omzuna'),
            (r'\bomuzundan\b', 'omzundan'),
            (r'\bsıritti\b', 'sırıttı'),
            (r'\bsıritarak\b', 'sırıtarak'),
            (r'\bönümüzüdeki\b', 'önümüzdeki'),
            (r'\blütufarın\b', 'lütufların'),
            (r'\bon altı patların\b', 'on adet altıpatların'),
            (r'\bbir sonraki soru sordu\b', 'bir sonraki soruyu sordu'),
        ]
        for pat, rep in prose_fixes:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)

        # 3. İngilizce sözcük kalıntıları ve garip ekler
        eng_leftovers = [
            (r'\bWhether\'nin\b', 'olup olmadığının'),
            (r'\bWhether\'ye\b', 'olup olmadığına'),
            (r'\bWhether\b', 'olup olmadığı'),
            (r'\bSomething\s+onun\b', 'onun'),
            (r'\bDidn\s+“?', 'farkında değildi '),
            (r'\bDon\'ye\s+sahip\s+değilim\b', 'sahip değilim'),
            (r'\bAbilities\b', 'yetenek'),
            (r'\bEmergency\s+Center\'de\b', 'Acil Servis merkezinde'),
            (r'\bEmergency\s+Center\'e\b', 'Acil Servis merkezine'),
            (r'\bPsychological\s+travmaları\b', 'Psikolojik travmaları'),
            (r'\bAbyss\s+Desire\b', 'Uçurum Arzusu'),
            (r'\bUnderground\'ye\b', 'yeraltına'),
            (r'\bUnderground\s+alanı\b', 'yeraltı alanı'),
            (r'\bReal\s+Dünya\'de\b', 'Gerçek Dünyada'),
            (r'\bReal\s+Dünya\'nin\b', 'Gerçek Dünyanın'),
            (r'\bReal\s+nedir\?\s*objektif\?\b', 'Gerçek amaç neydi?'),
            (r'\bCertain\s+Dream\b', 'Belirli Rüya'),
            (r'\bMirror\b', 'Ayna'),
            (r'Phew\s*(?:…|\.{2,3})?', 'Oh be...'),
        ]
        for pat, rep in eng_leftovers:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)

        # Tırnak içi kaynaştırma kayması ('eben'in -> 'ebe'nin)
        quote_pat = r"(['’‘])([A-Za-zÇĞİÖŞÜçğıöşü]+[aeıioöuüAEIİOÖUÜ])n\1['’]?(in|ın|un|ün)\b"
        def _quote_repl(m):
            q = m.group(1)
            word = m.group(2)
            sfx = m.group(3)
            vowels = re.findall(r'[aıoueiöüAIOUEİÖÜ]', word)
            last_v = vowels[-1].lower() if vowels else 'e'
            if last_v in ('a', 'ı'):
                v_4 = 'ı'
            elif last_v in ('o', 'u'):
                v_4 = 'u'
            elif last_v in ('ö', 'ü'):
                v_4 = 'ü'
            else:
                v_4 = 'i'
            if q in ("'", '"'):
                return f"{q}{word}{q}n{v_4}n"
            elif q == '‘':
                return f"‘{word}’'n{v_4}n"
            elif q == '’':
                return f"’{word}’'n{v_4}n"
            return f"'{word}'n{v_4}n"
        t = re.sub(quote_pat, _quote_repl, t)

        # 4. Kurgusal isimlerde apostrof sonrası eklerin Türkçe ses uyumu (Örn: Franca'nin -> Franca'nın, Roger'e -> Roger'a, Kara Akrep'den -> Kara Akrep'ten)
        def _fix_pn_suffix(m):
            stem = m.group(1)
            sfx = m.group(2).lower()
            vowels = re.findall(r'[aıoueiöüAIOUEİÖÜ]', stem)
            last_v = vowels[-1].lower() if vowels else 'e'
            is_back = last_v in ('a', 'ı', 'o', 'u')
            # Roger gibi isimlerde kalın ünlü uyumunu koru (Roger'a, Roger'ı, Roger'dan)
            if re.search(r'(?i)\broger\b', stem):
                is_back = True
                last_v = 'a'
            ends_vowel = stem[-1].lower() in ('a', 'ı', 'o', 'u', 'e', 'i', 'ö', 'ü')
            is_hard_consonant = stem[-1].lower() in ('f', 's', 't', 'k', 'ç', 'ş', 'h', 'p')
            if last_v in ('a', 'ı'):
                v_4 = 'ı'
            elif last_v in ('o', 'u'):
                v_4 = 'u'
            elif last_v in ('ö', 'ü'):
                v_4 = 'ü'
            else:
                v_4 = 'i'

            if re.search(r'[bcdfghjklmnpqrstvwxzBCDFGHJKLMNPQRSTVWXZ]y$', stem):
                ends_vowel = True
                last_v = 'i'
                is_back = False
                v_4 = 'i'
            # Tek harfli özel isim / kısaltma ek uyumu (örn: "Bay K'ın" -> "Bay K'nin", "Bay B'a" -> "Bay B'ye")
            last_w = stem.split()[-1] if stem else ""
            if len(last_w) == 1 and last_w.lower() not in ('a', 'ı', 'o', 'u', 'e', 'i', 'ö', 'ü'):
                ends_vowel = True
                last_v = 'e'
                is_back = False
                v_4 = 'i'
                is_hard_consonant = False


            # Stem COMMON_NOUN_STEMS içinde ise kesme işaretini kaldırarak bitişik çekimle (Ebe'ye -> Ebeye)
            if stem.lower() in cls.COMMON_NOUN_STEMS:
                stem_softened = stem
                if stem.endswith(('k', 'K')) and sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün', 'ye', 'ya', 'e', 'a', 'yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü', 'ini', 'ını'):
                    stem_softened = stem[:-1] + ('ğ' if stem[-1].islower() else 'Ğ')

                if sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün'):
                    return f"{stem_softened}n{v_4}n" if ends_vowel else f"{stem_softened}{v_4}n"
                elif sfx in ('ye', 'ya', 'e', 'a', 'ne', 'na'):
                    return f"{stem_softened}{'ya' if is_back else 'ye'}" if ends_vowel else f"{stem_softened}{'a' if is_back else 'e'}"
                elif sfx in ('yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü'):
                    return f"{stem_softened}y{v_4}" if ends_vowel else f"{stem_softened}{v_4}"
                elif sfx in ('de', 'da', 'te', 'ta', 'nde', 'nda'):
                    if is_hard_consonant:
                        return f"{stem}{'ta' if is_back else 'te'}"
                    return f"{stem}{'da' if is_back else 'de'}"
                elif sfx in ('den', 'dan', 'ten', 'tan', 'nden', 'ndan'):
                    if is_hard_consonant:
                        return f"{stem}{'tan' if is_back else 'ten'}"
                    return f"{stem}{'dan' if is_back else 'den'}"

            if sfx in ('nin', 'nın', 'nun', 'nün', 'in', 'ın', 'un', 'ün'):
                return f"{stem}'n{v_4}n" if ends_vowel else f"{stem}'{v_4}n"
            elif sfx in ('ye', 'ya', 'e', 'a'):
                return f"{stem}'{'ya' if is_back else 'ye'}" if ends_vowel else f"{stem}'{'a' if is_back else 'e'}"
            elif sfx in ('yi', 'yı', 'yu', 'yü', 'i', 'ı', 'u', 'ü'):
                return f"{stem}'y{v_4}" if ends_vowel else f"{stem}'{v_4}"
            elif sfx in ('de', 'da', 'te', 'ta'):
                if is_hard_consonant:
                    return f"{stem}'{'ta' if is_back else 'te'}"
                return f"{stem}'{'da' if is_back else 'de'}"
            elif sfx in ('den', 'dan', 'ten', 'tan'):
                if is_hard_consonant:
                    return f"{stem}'{'tan' if is_back else 'ten'}"
                return f"{stem}'{'dan' if is_back else 'den'}"
            return m.group(0)

        pn_pattern = r"\b([A-ZÇĞİÖŞÜ][a-zA-ZçğıöşüÇĞİÖŞÜ0-9]*(?:\s+[A-ZÇĞİÖŞÜ][a-zA-ZçğıöşüÇĞİÖŞÜ0-9]*)*)['’‘](nin|nın|nun|nün|in|ın|un|ün|ye|ya|e|a|yi|yı|yu|yü|i|ı|u|ü|de|da|te|ta|den|dan|ten|tan)\b"
        t = re.sub(pn_pattern, _fix_pn_suffix, t)

        t = re.sub(r'[ \t]{2,}', ' ', t)
        return t.strip()

    @classmethod
    def _clean_universal_glossary_dict(cls, raw_dict, existing_glossary=None):
        """Türkçe dışındaki hedef diller için sade sözlük temizliği (boş/aşırı uzun girdileri eler)."""
        if not isinstance(raw_dict, dict):
            return {}
        existing_low = {str(k).strip().lower() for k in (existing_glossary or {}) if str(k).strip()}
        cleaned = {}
        for k, v in raw_dict.items():
            ks = str(k or "").strip()
            vs = str(v or "").strip()
            if not ks or not vs or len(ks) > 80 or len(vs) > 120:
                continue
            if ks.lower() in existing_low:
                continue
            cleaned[ks] = vs
        return cleaned

    @classmethod
    def translate_chapter_with_gemini(cls, api_key, model_name, novel_title, chapter_title, paragraphs, target_lang, glossary_dict, mode="deep", prev_chapter_tail=None, allow_fallback=True):
        ch_t0 = time.time()
        t_info = resolve_target_lang_info(target_lang)
        is_tr = t_info["is_turkish"]
        target_name = t_info["label"]
        clean_paras = [str(p).strip() for p in (paragraphs or []) if str(p).strip()]
        if not clean_paras:
            clean_paras = ["..."]

        full_text_raw = (chapter_title or "") + " " + " ".join(clean_paras)

        # 0 ms / 0 API Kotası Orijinal Geçişi (Pass-Through):
        # Hedef 'original' ise veya kaynak metin hedef dille aynıysa AI'a hiç gitmeden döndür!
        if t_info["is_original"] or cls.is_source_same_as_target(full_text_raw, target_name):
            return {
                "title": chapter_title or "",
                "paragraphs": list(clean_paras),
                "new_glossary": {},
                "raw_new_glossary": {},
                "engine": "Original Pass-Through (0 Quota)",
                "pass_through": True,
                "translated_lang": "original" if t_info["is_original"] else target_name,
            }

        relevant_glossary = cls.extract_relevant_glossary(glossary_dict or {}, full_text_raw)
        glossary_lines = "\n".join(f'- "{k}" => "{v}"' for k, v in list(relevant_glossary.items())[:120])
        if not glossary_lines:
            glossary_lines = "(Karakter adları ve fantastik kavramlar orijinal korunacaktır.)" if is_tr else "(Preserve character and place names consistently.)"

        is_turbo = (mode == "turbo")

        def _build_prompts(cur_glossary):
            return cls._build_prompts(cur_glossary, target_name=target_name)

        def _clean_ai_glossary(raw_g):
            if is_tr:
                return cls.clean_glossary_dict(raw_g, is_ai_new=True, existing_glossary=glossary_dict)
            return cls._clean_universal_glossary_dict(raw_g, existing_glossary=glossary_dict)

        def _postprocess_paras(p_list):
            if is_tr:
                return [cls.refine_turkish_prose_and_suffixes(p) for p in p_list]
            return [re.sub(r"[ \t]{2,}", " ", str(p or "")).strip() for p in p_list if str(p or "").strip()]

        tail_ctx = [str(x).strip() for x in (prev_chapter_tail or []) if str(x).strip()][-2:]

        para_chunks = []
        chunk_size = 60 if is_turbo else 42
        for i in range(0, len(clean_paras), chunk_size):
            chunk = clean_paras[i:i + chunk_size]
            prev_ctx = clean_paras[max(0, i - 2):i] if i > 0 else tail_ctx
            para_chunks.append((i // chunk_size, chunk, prev_ctx))

        def _extract_paras(raw):
            paras = []
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, dict):
                        val = item.get("tr") if "tr" in item else item.get("text", "")
                        if val:
                            paras.append(str(val).strip())
                        elif "src" in item:
                            paras.append(str(item["src"]).strip())
                    elif isinstance(item, str) and item.strip():
                        paras.append(item.strip())
            elif isinstance(raw, str) and raw.strip():
                paras.append(raw.strip())
            return paras

        chunk_errors = []

        def _merge_immutable_glossary(base_gloss, incoming_gloss):
            merged = dict(base_gloss or {})
            existing_norms = (
                {cls._norm_gloss_key(k) for k in merged}
                | {cls.canonicalize_glossary_key(a) for k in merged for a in cls._split_glossary_aliases(k)}
                | {cls._norm_gloss_key(v) for v in merged.values()}
            )
            existing_norms.discard("")
            for k, v in (incoming_gloss or {}).items():
                k_clean = str(k).strip()
                v_clean = str(v).strip()
                if not k_clean or not v_clean:
                    continue
                nk = cls._norm_gloss_key(k_clean)
                ck = cls.canonicalize_glossary_key(k_clean)
                nv = cls._norm_gloss_key(v_clean)
                if nk not in existing_norms and ck not in existing_norms and nv not in existing_norms:
                    merged[k_clean] = v_clean
                    existing_norms.add(nk)
                    if ck:
                        existing_norms.add(ck)
                    existing_norms.add(nv)
            return merged

        def _process_chunk(chunk_info):
            chunk_gloss = dict(relevant_glossary)
            sys_turbo, sys_l1, sys_l2_combined = _build_prompts(chunk_gloss)
            c_idx, p_chunk, prev_ctx = chunk_info
            chunk_payload = {
                "novel_title": novel_title,
                "chapter_title": chapter_title if c_idx == 0 else f"{chapter_title} (Part {c_idx+1})",
                "target_language": target_name,
                "previous_context_do_not_translate": prev_ctx,
                "paragraphs": p_chunk
            }

            chunk_tag = f"Parça {c_idx+1}/{len(para_chunks)}"
            chunk_exec_meta = {"provider": None, "model": None}

            def _call_llm(sys_inst, payload_dict, t_out=45, pref_slot=0, stg=""):
                u_prompt = payload_dict if isinstance(payload_dict, str) else json.dumps(payload_dict, ensure_ascii=False)
                res_gem = cls.call_gemini_json(
                    api_key, model_name, sys_inst, u_prompt, timeout=t_out, preferred_slot=pref_slot,
                    novel_title=novel_title, chapter_title=chapter_title, chunk_idx=chunk_tag, stage=stg
                )
                chunk_exec_meta["provider"] = "gemini"
                chunk_exec_meta["model"] = getattr(cls._THREAD_LOCAL, "last_gemini_model", None) or cls._DISCOVERED_GEMINI_MODEL or model_name
                return res_gem

            if is_turbo:
                # TURBO MOD: 1 HTTP İsteği + 0ms Python Son-İşlemci
                try:
                    res_t = _call_llm(sys_turbo, chunk_payload, t_out=45, pref_slot=0, stg="Turbo")
                    c_title = (res_t.get("title") or "").strip() if c_idx == 0 else ""
                    raw_c_gloss = res_t.get("new_glossary") if isinstance(res_t.get("new_glossary"), dict) else {}
                    c_gloss = _clean_ai_glossary(raw_c_gloss)
                    raw_p = res_t.get("paragraphs") or res_t.get("items") or []
                    extracted = _extract_paras(raw_p)
                    if extracted and len(extracted) >= max(1, int(len(p_chunk) * 0.35)):
                        if not (is_tr and cls.detect_language(" ".join(extracted[:6])).get("code") == "en"):
                            t_m0 = time.time()
                            final_p = _postprocess_paras(extracted)
                            m_dur = (time.time() - t_m0) * 1000.0
                            return c_idx, final_p, c_title, c_gloss, False, m_dur, dict(chunk_exec_meta), dict(raw_c_gloss)
                except Exception as _ce:
                    chunk_errors.append(str(_ce))
            else:
                # DERİN MOD: 2 HTTP İsteği + 0ms Python Son-İşlemci
                # HTTP İsteği 1: Aşama 1 - Anlamsal & Lore Çevirisi (preferred_slot = c_idx)
                paras_l1 = []
                c_title = ""
                c_gloss = {}
                raw_c_gloss = {}
                try:
                    res1 = _call_llm(sys_l1, chunk_payload, t_out=45, pref_slot=c_idx, stg="Aşama 1 - Taslak")
                    c_title = (res1.get("title") or "").strip() if c_idx == 0 else ""
                    raw_c_gloss = res1.get("new_glossary") if isinstance(res1.get("new_glossary"), dict) else {}
                    c_gloss = _clean_ai_glossary(raw_c_gloss)
                    raw1 = res1.get("paragraphs") or res1.get("items") or []
                    extracted1 = _extract_paras(raw1)
                    if c_gloss:
                        chunk_gloss = _merge_immutable_glossary(chunk_gloss, c_gloss)
                        _, _, sys_l2_combined = _build_prompts(chunk_gloss)
                    if extracted1 and len(extracted1) >= max(1, int(len(p_chunk) * 0.35)):
                        if not (is_tr and cls.detect_language(" ".join(extracted1[:6])).get("code") == "en"):
                            paras_l1 = extracted1
                except Exception as _ce:
                    chunk_errors.append(str(_ce))

                if paras_l1:
                    # HTTP İsteği 2: Aşama 2 & 3 Birleşik (preferred_slot = c_idx + 1 ile çapraz hazır model)
                    active_paras = paras_l1
                    if is_tr:
                        l2_payload = {
                            "previous_context_do_not_translate": prev_ctx,
                            "original_english": p_chunk,
                            "stage1_turkish": paras_l1
                        }
                    else:
                        l2_payload = {
                            "target_language": target_name,
                            "previous_context_do_not_translate": prev_ctx,
                            "original_source": p_chunk,
                            "stage1_draft": paras_l1
                        }
                    try:
                        res2 = _call_llm(
                            sys_l2_combined, l2_payload,
                            t_out=45, pref_slot=c_idx + 1, stg="Aşama 2 - Edebi Başredaktör"
                        )
                        raw2 = res2.get("paragraphs") or res2.get("items") or []
                        extracted2 = _extract_paras(raw2)
                        if extracted2 and len(extracted2) >= max(1, int(len(p_chunk) * 0.35)):
                            if not (is_tr and cls.detect_language(" ".join(extracted2[:6])).get("code") == "en"):
                                active_paras = extracted2
                    except Exception as s2_err1:
                        try:
                            res2_retry = _call_llm(
                                sys_l2_combined, l2_payload,
                                t_out=45, pref_slot=c_idx + 2,
                                stg="Aşama 2 - Edebi Başredaktör (Yeniden Deneme)"
                            )
                            raw2_r = res2_retry.get("paragraphs") or res2_retry.get("items") or []
                            extracted2_r = _extract_paras(raw2_r)
                            if extracted2_r and len(extracted2_r) >= max(1, int(len(p_chunk) * 0.35)):
                                if not (is_tr and cls.detect_language(" ".join(extracted2_r[:6])).get("code") == "en"):
                                    active_paras = extracted2_r
                        except Exception as s2_err2:
                            TranslationTelemetryLogger.log_step(
                                novel_title=novel_title,
                                chapter_title=chapter_title,
                                chunk_idx=chunk_tag,
                                stage="Aşama 2 - Edebi Başredaktör",
                                model=chunk_exec_meta.get("model") or cls._DISCOVERED_GEMINI_MODEL or model_name,
                                key_mask="...",
                                http_duration_sec=0.0,
                                status_code="FALLBACK",
                                est_input_tokens=0,
                                est_output_tokens=0,
                                error_type="STAGE2_FALLBACK",
                                error_detail=f"Aşama 2 başarısız (1. deneme: {str(s2_err1)[:60]} | 2. deneme: {str(s2_err2)[:60]}); Aşama 1 çıktısı korunuyor."
                            )

                    # Aşama 3 (Python Son-İşlemci): Yalnızca Türkçe hedefte Türkçe morfoloji uygula
                    t_m0 = time.time()
                    final_p = _postprocess_paras(active_paras)
                    m_dur = (time.time() - t_m0) * 1000.0
                    return c_idx, final_p, c_title, c_gloss, False, m_dur, dict(chunk_exec_meta), dict(raw_c_gloss)

            # Gemini başarısız olursa veya İngilizce kalmışsa ASLA orijinal İngilizceyi Türkçe diye kaydetme;
            # yerel sözlük korumalı yedek çeviriyi çalıştır (eğer allow_fallback kapalıysa fallback çalıştırma):
            if not allow_fallback:
                return c_idx, [], "", {}, True, 0.0, None, {}
            fb = cls.translate_chapter_fallback_with_glossary(
                chapter_title if c_idx == 0 else "",
                p_chunk, t_info["iso_code"], relevant_glossary
            )
            c_paras = _postprocess_paras(fb.get("paragraphs", p_chunk))
            fb_ng = fb.get("new_glossary", {}) or {}
            return c_idx, c_paras, fb.get("title", ""), fb_ng, True, 0.0, None, dict(fb_ng)

        # Parçaları 429 TooManyRequests ve RPM kotasını aşmamak için ThreadPoolExecutor(max_workers=2) ile çalıştır
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as executor:
            chunk_results = list(executor.map(_process_chunk, para_chunks))

        chunk_results.sort(key=lambda x: x[0])

        all_tr_paras = []
        raw_new_glossary = {}
        collected_new_glossary = {}
        tr_title = chapter_title
        has_fallback = False

        for item in chunk_results:
            c_paras, c_title, c_gloss, fb_flag = item[1], item[2], item[3], item[4]
            c_raw_gloss = item[7] if len(item) > 7 and isinstance(item[7], dict) else {}
            all_tr_paras.extend(c_paras)
            if c_title and (not tr_title or tr_title == chapter_title):
                tr_title = c_title
            if c_raw_gloss:
                for rk, rv in c_raw_gloss.items():
                    if rk not in raw_new_glossary:
                        raw_new_glossary[rk] = rv
            if isinstance(c_gloss, dict) and c_gloss:
                collected_new_glossary = _merge_immutable_glossary(collected_new_glossary, c_gloss)
            if fb_flag:
                has_fallback = True

        any_ai_success = any(not item[4] for item in chunk_results)
        # KESİN GÜVENLİK KONTROLÜ: Eğer allow_fallback kapalıysa ve herhangi bir parça kota/hata nedeniyle başarısızsa bölümü kaydetmeden duraklat/hata döndür
        if not allow_fallback and (has_fallback or not all_tr_paras):
            err_joined = " | ".join(chunk_errors)
            is_daily = "GÜNLÜK_KOTA_DOLDU" in err_joined or "günlük limit" in err_joined.lower()
            is_quota = is_daily or any(k in err_joined.lower() for k in ("kota", "quota", "429", "rate limit", "too many requests"))
            if is_daily:
                return {
                    "success": False,
                    "daily_quota_exhausted": True,
                    "error": "Tüm Gemini modellerinin günlük kotası doldu! Devam etmek için Ayarlar'dan yeni bir API anahtarı ekleyebilir veya kota sıfırlamasını bekleyebilirsiniz."
                }
            elif is_quota:
                return {
                    "success": False,
                    "error": "Gemini API kotası dolu (yedek çeviri kapalı olduğu için bölüm atlandı)."
                }
            return {
                "success": False,
                "error": f"Gemini çeviri hatası: {chunk_errors[0][:150]}" if chunk_errors else "Gemini çevirisi tamamlanamadı."
            }

        # Eğer final paragraf listesi İngilizce kalmışsa veya boşsa fallback ile tamamla
        if not all_tr_paras or (target_lang == "tr" and cls.detect_language(" ".join(all_tr_paras[:10])).get("code") == "en"):
            if not allow_fallback:
                return {
                    "success": False,
                    "error": "Gemini API kotası dolu (yedek çeviri kapalı olduğu için bölüm atlandı)."
                }
            fb = cls.translate_chapter_fallback_with_glossary(chapter_title, clean_paras, target_lang, relevant_glossary)
            all_tr_paras = [cls.refine_turkish_prose_and_suffixes(p) for p in fb.get("paragraphs", clean_paras)]
            tr_title = fb.get("title", tr_title or chapter_title)
            any_ai_success = False

        used_m = cls._DISCOVERED_GEMINI_MODEL or model_name or "gemini-3.5-flash"
        if any_ai_success:
            actual_pairs = [
                (item[6]["provider"], item[6]["model"])
                for item in chunk_results
                if not item[4] and len(item) > 6 and isinstance(item[6], dict) and item[6].get("provider")
            ]
            actual_gem = next((m for p, m in reversed(actual_pairs) if p == "gemini" and m), None) or used_m
            engine_name = f"Gemini AI ({actual_gem})"
            final_st = "SUCCESS"
        else:
            err_hint = " | ".join(chunk_errors[:1]) if chunk_errors else ""
            if "429" in err_hint or "Kota" in err_hint or "rate limit" in err_hint.lower():
                engine_name = "Fallback (Google Translate - AI Kota Dolu)"
            else:
                engine_name = "Fallback (Google Translate)"
            final_st = "FALLBACK" if has_fallback else "FAILED"

        ch_total_dur = round(time.time() - ch_t0, 2)
        try:
            net_http = 0.0
            tot_wait = 0.0
            used_models_set = set()
            with TranslationTelemetryLogger._LOCK:
                for ev in TranslationTelemetryLogger._EVENTS:
                    if ev.get("chapter_title") == chapter_title and ev.get("type") in ("STEP", "WAIT"):
                        net_http += float(ev.get("http_duration_sec") or 0.0)
                        tot_wait += float(ev.get("pacer_wait_sec") or 0.0) + float(ev.get("cooldown_wait_sec") or 0.0) + float(ev.get("wait_sec") or 0.0)
                        if ev.get("model"):
                            used_models_set.add(ev["model"])

            tot_stage3_ms = sum(float(item[5]) for item in chunk_results if len(item) > 5)
            models_list = list(used_models_set) if used_models_set else ([used_m] if used_m else [])

            TranslationTelemetryLogger.log_chapter_summary(
                novel_title=novel_title,
                chapter_title=chapter_title,
                total_duration_sec=ch_total_dur,
                net_http_sec=round(net_http, 2),
                total_wait_sec=round(tot_wait, 2),
                stage3_morph_ms=round(tot_stage3_ms, 1),
                paragraph_count=len(all_tr_paras),
                chunk_count=len(para_chunks),
                models_used=models_list,
                failed_attempts_count=len(chunk_errors),
                final_status=final_st
            )
        except Exception:
            pass

        return {
            "title": tr_title or chapter_title,
            "paragraphs": all_tr_paras or clean_paras,
            "new_glossary": cls.clean_glossary_dict(collected_new_glossary, is_ai_new=True, existing_glossary=glossary_dict),
            "raw_new_glossary": raw_new_glossary,
            "injected_glossary": relevant_glossary,
            "engine": engine_name
        }

    @classmethod
    def repair_paragraphs_with_ai(
        cls,
        api_key,
        model_name,
        novel_title,
        chapter_title,
        all_tr_paras,
        bad_items,
        target_lang="tr",
        glossary_dict=None
    ):
        """
        Yalnızca hatalı bulunan paragrafları (öncesi/sonrası 1'er bağlam paragrafı + varsa orijinal metin ile)
        mevcut Gemini AI motoru üzerinden cerrahi olarak onarır.
        Sağlam paragraflara dokunmaz.
        """
        if not bad_items:
            return {"repaired_map": {}, "provider": None, "model": None}

        target_name = "Türkçe" if target_lang == "tr" else "English"
        clean_gloss = cls.clean_glossary_dict(glossary_dict or {}, is_ai_new=False)

        # Hatalı paragrafları indekse göre tekilleştir ve küçük batch'lere böl
        unique_bad = {}
        for item in bad_items:
            try:
                p_idx = int(item.get("idx"))
            except Exception:
                continue
            if 0 <= p_idx < len(all_tr_paras) and p_idx not in unique_bad:
                unique_bad[p_idx] = item

        ordered_items = [unique_bad[k] for k in sorted(unique_bad)]
        if not ordered_items:
            return {"repaired_map": {}, "provider": None, "model": None}

        batches = []
        curr_batch = []
        curr_tok = 0
        for item in ordered_items:
            p_idx = int(item["idx"])
            prev_txt = str(all_tr_paras[p_idx - 1]) if p_idx > 0 else ""
            next_txt = str(all_tr_paras[p_idx + 1]) if p_idx + 1 < len(all_tr_paras) else ""
            orig_txt = str(item.get("orig_text") or "")
            bad_txt = str(item.get("tr_text") or all_tr_paras[p_idx])
            item_tok = max(1, (len(prev_txt) + len(next_txt) + len(orig_txt) + len(bad_txt)) // 4)
            if curr_batch and (curr_tok + item_tok > 900 or len(curr_batch) >= 10):
                batches.append(curr_batch)
                curr_batch = []
                curr_tok = 0
            curr_batch.append({
                "idx": p_idx,
                "issue_code": str(item.get("code") or "QA_ISSUE"),
                "prev_context_reference_only": prev_txt,
                "next_context_reference_only": next_txt,
                "original_english": orig_txt,
                "faulty_turkish": bad_txt
            })
            curr_tok += item_tok
        if curr_batch:
            batches.append(curr_batch)

        repaired_map = {}
        used_provider = None
        used_model = None

        for b_idx, batch_entries in enumerate(batches):
            batch_text_raw = (
                chapter_title + " " +
                " ".join(
                    e["original_english"] + " " + e["faulty_turkish"]
                    for e in batch_entries
                )
            )
            rel_gloss = cls.extract_relevant_glossary(clean_gloss, batch_text_raw)
            g_lines = "\n".join(f'- "{k}" => "{v}"' for k, v in list(rel_gloss.items())[:80])
            if not g_lines:
                g_lines = "(Karakter ve yer adları orijinal korunacaktır.)"

            sys_inst = (
                f"Sen uzman bir fantastik edebiyat roman editörü ve çeviri onarım motorusun.\n"
                f"GÖREVİN: Verilen JSON listesindeki ('items_to_repair') yalnızca hatalı paragrafları {target_name} edebiyat kalitesine uygun biçimde onarmak/yeniden çevirmektir.\n\n"
                f"KESİN KURALLAR:\n"
                f"1. YALNIZCA VERİLEN İNDEKSLERİ ONAR: Her öğedeki 'prev_context_reference_only' ve 'next_context_reference_only' alanları sadece bağlam ve zamir takibi içindir; bunları ASLA çıktıya ekleme.\n"
                f"2. ANLAM VE BİÇİM ONARIMI: 'original_english' varsa ona sadık kalarak; Kiril/Arapça/CJK yabancı alfabeleri, noktasız ASCII Türkçeyi, çevrilmemiş İngilizce kısımları, anlamsız harf tekrarlarını (aaaaa/smash), satır bölünmelerini (\\n) ve site altbilgisi kalıntılarını ('BÖLÜM SONU', 'Önceki Bölüm', 'Ana Sayfa') tamamen temizleyip düzelt.\n"
                f"3. TERİM VE MORFOLOJİ: Özel isimleri koru; Sequence -> Sıra, Potion -> İksir, Charm -> Tılsım, Beyonder -> Beyonder kullan; Türkçe cins isimlere kesme işaretiyle ek getirme. Sözlük:\n{g_lines}\n"
                f"4. UTF-8 TÜRKÇE HARF KURALI: Yanıtında KESİNLİKLE tam Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü, Ç, Ğ, Ö, Ş, Ü) kullan; her öğeyi tek bir temiz paragraf olarak döndür (içinde '\\n' bırakma).\n"
                f"5. YANIT FORMATI: SADECE aşağıdaki geçerli JSON formatında yanıt ver:\n"
                f'{{"items": [{{"idx": 0, "tr": "Düzeltilmiş paragraf metni"}}]}}'
            )

            user_payload = {
                "novel_title": novel_title,
                "chapter_title": chapter_title,
                "target_language": target_name,
                "items_to_repair": batch_entries
            }
            user_prompt = json.dumps(user_payload, ensure_ascii=False)
            batch_tag = f"Onarım {b_idx+1}/{len(batches)}"

            res_obj = cls.call_gemini_json(
                api_key, model_name, sys_inst, user_prompt,
                timeout=45, preferred_slot=b_idx,
                novel_title=novel_title, chapter_title=chapter_title,
                chunk_idx=batch_tag, stage="Cerrahi Paragraf Onarımı"
            )
            used_provider = "gemini"
            used_model = getattr(cls._THREAD_LOCAL, "last_gemini_model", None) or cls._DISCOVERED_GEMINI_MODEL or model_name

            raw_items = []
            if isinstance(res_obj, dict):
                raw_items = res_obj.get("items") or res_obj.get("repairs") or res_obj.get("paragraphs") or []

            allowed_indices = {e["idx"] for e in batch_entries}
            matched_in_batch = {}
            if isinstance(raw_items, list):
                for item in raw_items:
                    if isinstance(item, dict) and "idx" in item:
                        try:
                            r_idx = int(item["idx"])
                        except Exception:
                            continue
                        if r_idx in allowed_indices:
                            val = item.get("tr") if "tr" in item else (item.get("text") or item.get("repaired_text") or "")
                            if str(val or "").strip():
                                matched_in_batch[r_idx] = str(val)
                if not matched_in_batch and len(raw_items) == len(batch_entries):
                    for pos_i, item in enumerate(raw_items):
                        val = item.get("tr") or item.get("text") or "" if isinstance(item, dict) else str(item or "")
                        if val.strip():
                            matched_in_batch[batch_entries[pos_i]["idx"]] = val

            for r_idx, r_txt in matched_in_batch.items():
                clean_txt = re.sub(r"\s*\n+\s*", " ", str(r_txt)).strip()
                if target_lang == "tr":
                    clean_txt = TranslationQAScanner._heal_text(clean_txt)
                    clean_txt = TranslationQAScanner.strip_site_footer_residual(clean_txt)
                if clean_txt:
                    repaired_map[r_idx] = clean_txt

        return {
            "repaired_map": repaired_map,
            "provider": used_provider,
            "model": used_model
        }

    @classmethod
    def audit_chapter_deep_with_ai(
        cls,
        api_key,
        model_name,
        novel_title,
        chapter_num,
        chapter_title,
        orig_paras,
        tr_paras,
        glossary_dict=None,
        engine_mode="cli",
        target_lang="tr",
    ):
        """
        Tek bir bölümü orijinal İngilizce metin + kanonik kavram sözlüğü ile karşılaştırarak
        AI (Gemini/Antigravity CLI veya API) üzerinden derinlemesine denetler.
        Yalnızca gerçek ince hata/öneri bulunan paragrafları yapılandırılmış öneri listesi olarak döndürür.
        """
        if not tr_paras:
            return {"success": True, "suggestions": [], "provider": engine_mode}

        orig_clean = NovelScraperEngine.reflow_broken_sentences(orig_paras or [])
        orig_aligned = list(orig_clean)
        if orig_aligned and len(orig_aligned) == len(tr_paras) + 1:
            _ch_head_re = re.compile(r"^(?:bölüm|chapter|kısım|part|ep(?:isode)?)\s+\d+", re.IGNORECASE)
            if _ch_head_re.match(orig_aligned[0].strip()):
                orig_aligned = orig_aligned[1:]

        full_text_raw = (chapter_title or "") + " " + " ".join(orig_aligned or []) + " " + " ".join(tr_paras or [])
        rel_gloss = cls.extract_relevant_glossary(glossary_dict or {}, full_text_raw)
        g_lines = "\n".join(f'- "{k}" => "{v}"' for k, v in list(rel_gloss.items())[:120])
        if not g_lines:
            g_lines = "(Sözlükte bu bölümle ilgili özel kayıt yok; tüm özel isimler orijinal korunmalıdır.)"

        sys_inst = (
            "Sen ödüllü bir Türkçe fantastik edebiyat başredaktörü ve çeviri kalite denetçisisin.\n"
            "GÖREVİN: Verilen orijinal İngilizce paragraflar ('en') ile Türkçe çevirilerini ('tr') karşılaştırıp "
            "YOKTAN HATA UYDURMADAN yalnızca gerçekten okuru rahatsız eden ince hataları tespit etmek ve düzeltme önermektir.\n\n"
            "YAKALAMAN GEREKEN HATA TÜRLERİ:\n"
            "1. TERİM/ÖZEL İSİM: Özel isimlerin, yer adlarının veya Tarot/kod adlarının yanlış/motamot çevrilmesi "
            "(ör. 'Mr. Chariot' / 'The Chariot' için 'Bay Araba' veya 'Savaş Arabası' yazılması) ya da aşağıdaki kanonik sözlükle çelişmesi.\n"
            "2. ÇEVİRİLMEMİŞ: Türkçe metinde İngilizce bırakılmış unvan, iksir, örgüt, sıra veya sıradan sözcükler "
            "(ör. 'The Chariot Lumian', 'Sequence 5', 'Affliction Potion', 'Poison Spur Mob').\n"
            "3. ANLAM/ÜSLUP: Anlam kayması, yanlış zamir/cinsiyet, motamot çeviri (calque: 'zihni yarıştı', 'kendini ... buldu'), "
            "kopuk veya bozuk Türkçe cümle dizilimi.\n"
            "4. EK/YAZIM: Cins isimlere yanlış kesme işareti ('İksir\'yi', 'Ayna\'nin'), bariz yazım veya noktasız Türkçe hatası.\n\n"
            f"KANONİK KAVRAM SÖZLÜĞÜ (Ön ek varyantlarıyla birlikte birebir uyulmalıdır):\n{g_lines}\n\n"
            "KESİN KURALLAR:\n"
            "- Sorunsuz veya zaten akıcı olan paragrafları ASLA listeye ekleme (gereksiz stil değişikliği yapma).\n"
            "- Mümkün olan her durumda tüm özel isimleri orijinal haliyle koru.\n"
            "- SADECE aşağıdaki geçerli JSON formatında yanıt ver:\n"
            '{"suggestions": [{"idx": 12, "category": "TERİM/ÖZEL İSİM", "reason": "Kısa ve net neden", "suggested_tr": "Düzeltilmiş tam paragraf metni"}]}'
        )

        # Paragrafları CLI/API bağlam sınırına uygun 30'arlı paketlere böl
        chunk_size = 30
        all_suggestions = []
        used_provider = engine_mode

        for start_i in range(0, len(tr_paras), chunk_size):
            end_i = min(len(tr_paras), start_i + chunk_size)
            items = []
            for p_idx in range(start_i, end_i):
                en_txt = str(orig_aligned[p_idx]) if p_idx < len(orig_aligned) else ""
                tr_txt = str(tr_paras[p_idx] or "")
                items.append({"idx": p_idx, "en": en_txt, "tr": tr_txt})

            payload = {
                "novel_title": novel_title,
                "chapter_num": chapter_num,
                "chapter_title": chapter_title,
                "paragraphs": items,
            }
            user_prompt = json.dumps(payload, ensure_ascii=False)
            res_obj = None

            if engine_mode == "cli":
                raw_out = cls._call_gemini_cli_oauth(sys_inst, user_prompt, timeout=90)
                used_provider = "gemini-cli"
                try:
                    res_obj = cls._parse_json_lenient(raw_out)
                except Exception:
                    m_json = re.search(r"\{[\s\S]*\}", str(raw_out or ""))
                    res_obj = json.loads(m_json.group(0)) if m_json else {}
            else:
                res_obj = cls.call_gemini_json(
                    api_key,
                    model_name,
                    sys_inst,
                    user_prompt,
                    timeout=75,
                    preferred_slot=0,
                    novel_title=novel_title,
                    chapter_title=chapter_title,
                    chunk_idx=f"Denetim {start_i+1}-{end_i}",
                    stage="Derin AI Novel Denetimi",
                )
                used_provider = getattr(cls._THREAD_LOCAL, "last_gemini_model", None) or model_name or "gemini"

            raw_sugs = []
            if isinstance(res_obj, dict):
                raw_sugs = res_obj.get("suggestions") or res_obj.get("issues") or res_obj.get("items") or []
            elif isinstance(res_obj, list):
                raw_sugs = res_obj

            if isinstance(raw_sugs, list):
                for s in raw_sugs:
                    if not isinstance(s, dict) or "idx" not in s:
                        continue
                    try:
                        p_idx = int(s["idx"])
                    except Exception:
                        continue
                    if not (start_i <= p_idx < end_i):
                        continue
                    cur_tr = str(tr_paras[p_idx] or "").strip()
                    sug_tr = re.sub(r"\s*\n+\s*", " ", str(s.get("suggested_tr") or s.get("tr") or "")).strip()
                    if not sug_tr or sug_tr == cur_tr:
                        continue
                    en_txt = str(orig_aligned[p_idx]) if p_idx < len(orig_aligned) else ""
                    cat = str(s.get("category") or "ANLAM/ÜSLUP").strip().upper()
                    reason = str(s.get("reason") or "AI kalite önerisi").strip()
                    all_suggestions.append({
                        "id": f"ch{chapter_num}_p{p_idx}",
                        "chapter_num": chapter_num,
                        "chapter_title": chapter_title,
                        "para_idx": p_idx,
                        "category": cat,
                        "reason": reason,
                        "orig_en": en_txt,
                        "current_tr": cur_tr,
                        "suggested_tr": sug_tr,
                        "status": "pending",
                    })

        return {"success": True, "suggestions": all_suggestions, "provider": used_provider}

    @classmethod
    def _offline_literary_fallback(cls, text, target_lang, glossary_dict):
        """İnternet/GTX erişimi olmadığında bile örnek ve temel İngilizce/Türkçe metinleri sözlükle çeviren yedek motor."""
        out = text
        for src_t, dst_t in sorted((glossary_dict or {}).items(), key=lambda x: len(x[0]), reverse=True):
            if src_t and dst_t:
                out = re.sub(re.escape(src_t), dst_t, out, flags=re.I)

        if target_lang == "tr":
            en_tr_phrases = [
                (r"(?i)\bWebnovel Recommended With Illustrations & Notes\b", "Görseller ve Notlarla Önerilen Web Roman"),
                (r"(?i)\bChapter\s*(\d+)\s*:", r"Bölüm \1:"),
                (r"(?i)\bThe Hourglass of the Sovereign\b", "Hükümdarın Kum Saati"),
                (r"(?i)\bAwakening in the Blood Tutorial\b", "Kanlı Başlangıç Sınavında Uyanış"),
                (r"(?i)\bThe Hidden Heritage of the Abyss\b", "Uçurumun Gizli Mirası"),
                (r"(?i)\bThe obsidian sky above the\b", "Üzerindeki obsidyen gökyüzü"),
                (r"(?i)\bshattered like brittle glass\b", "kırılgan bir cam gibi parçalandı"),
                (r"(?i)\bknelt upon the ruined altar\b", "yıkık sunağın üzerine diz çöktü"),
                (r"(?i)\bfeeling the cold blade of the\b", "soğuk kılıcını hissederek"),
                (r"(?i)\bpiercing his\b", "delip geçen"),
                (r"(?i)\bWhy did you betray the Covenant\?\b", "Neden Ahit'e ihanet ettiniz?"),
                (r"(?i)\bwhispered, his silver eyes fixed upon\b", "diye fısıldadı, gümüş gözlerini dikerek"),
                (r"(?i)\bBecause the\b", "Çünkü"),
                (r"(?i)\bonly has room for one immortal\b", "yalnızca tek bir ölümsüz için yere sahip"),
                (r"(?i)\breplied coldly\b", "soğukça yanıtladı"),
                (r"(?i)\bbelongs to the Grand Council now\b", "artık Yüce Konsey'e aittir"),
                (r"(?i)\bWith a defiant smile\b", "Meydan okuyan bir gülümsemeyle"),
                (r"(?i)\bcrushed the\b", "parçaladı"),
                (r"(?i)\bhidden within his gauntlet\b", "zırh eldiveninin içinde saklı olan"),
                (r"(?i)\bGolden runes erupted across the sanctum as time itself began to unwind\b", "Zamanın kendisi geriye sarılmaya başlarken kutsal alanda altın rünler patlak verdi"),
                (r"(?i)\bSystem Notification: Regression Protocol Activated\. Returning to Floor 1\b", "Sistem Bildirimi: Gerileme Protokolü Aktif Edildi. 1. Kata Dönülüyor"),
                (r"(?i)\bopened his eyes inside the dimly lit stone chamber\b", "loş ışıklı taş odanın içinde gözlerini açtı"),
                (r"(?i)\bwas intact, humming with the dormant power of the\b", "sapasağlamdı ve uyuyan gücüyle uğulduyordu"),
                (r"(?i)\bAround him, hundreds of newly summoned Challengers were panicking\b", "Etrafında yeni çağrılan yüzlerce Meydan Okuyucu panik içindeydi"),
                (r"(?i)\bWelcome to the\b", "Hoş geldiniz:"),
                (r"(?i)\bSurvive the Wave of\b", "Dalgalarına karşı hayatta kalın:"),
                (r"(?i)\bIn my previous life, seventy percent of the Challengers died in this very room\b", "Önceki hayatımda Meydan Okuyucuların yüzde yetmişi tam da bu odada ölmüştü"),
            ]
            for pat, rep in en_tr_phrases:
                out = re.sub(pat, rep, out)
        return out

    _HTTP_SESSION = None
    _SESSION_LOCK = threading.Lock()

    @classmethod
    def _get_http_session(cls):
        if cls._HTTP_SESSION is None:
            with cls._SESSION_LOCK:
                if cls._HTTP_SESSION is None:
                    try:
                        import requests
                        from requests.adapters import HTTPAdapter
                        from urllib3.util.retry import Retry
                        s = requests.Session()
                        adapter = HTTPAdapter(
                            pool_connections=20,
                            pool_maxsize=20,
                            max_retries=Retry(total=2, backoff_factor=0.2, status_forcelist=[500, 502, 503, 504])
                        )
                        s.mount("https://", adapter)
                        s.mount("http://", adapter)
                        s.headers.update({
                            "User-Agent": DEFAULT_USER_AGENT,
                            "Accept": "*/*",
                            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                        })
                        cls._HTTP_SESSION = s
                    except Exception:
                        cls._HTTP_SESSION = False
        return cls._HTTP_SESSION

    @classmethod
    def fast_remote_translate_text(cls, text, sl, tl, timeout=8, endpoint_hint=0):
        """
        Ultra hızlı, engelsiz Google Translate istemcisi.
        clients5 dict-chrome-ex -> clients5 gtx -> translate.google.com tw-ob -> offline fallback.
        HTTP Keep-Alive bağlantı havuzu ve dönel uç noktalar ile rate-limit koruması sağlar.
        """
        if not text or not text.strip():
            return text

        endpoints = [
            "https://clients5.google.com/translate_a/t?client=dict-chrome-ex",
            "https://clients5.google.com/translate_a/t?client=gtx",
            "https://translate.google.com/translate_a/t?client=tw-ob"
        ]

        sess = cls._get_http_session()
        if sess:
            for i in range(len(endpoints)):
                base_url = endpoints[(endpoint_hint + i) % len(endpoints)]
                url = f"{base_url}&sl={sl}&tl={tl}"
                try:
                    resp = sess.post(url, data={"q": text}, timeout=timeout)
                    if resp.status_code == 200:
                        raw = resp.text
                        if raw:
                            arr = json.loads(raw)
                            if isinstance(arr, list) and arr:
                                if isinstance(arr[0], str):
                                    res_str = arr[0].strip()
                                    if res_str:
                                        return res_str
                                elif isinstance(arr[0], list):
                                    res_str = "".join(x[0] for x in arr if isinstance(x, list) and x).strip()
                                    if res_str:
                                        return res_str
                except Exception:
                    continue

        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "*/*",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Content-Type": "application/x-www-form-urlencoded;charset=utf-8"
        }
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        data = urllib.parse.urlencode({"q": text}).encode("utf-8")

        for i in range(len(endpoints)):
            base_url = endpoints[(endpoint_hint + i) % len(endpoints)]
            url = f"{base_url}&sl={sl}&tl={tl}"
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                if raw:
                    arr = json.loads(raw)
                    if isinstance(arr, list) and arr:
                        if isinstance(arr[0], str):
                            res_str = arr[0].strip()
                            if res_str:
                                return res_str
                        elif isinstance(arr[0], list):
                            res_str = "".join(x[0] for x in arr if isinstance(x, list) and x).strip()
                            if res_str:
                                return res_str
            except Exception:
                continue

        return cls._offline_literary_fallback(text, tl, {})

    @classmethod
    def is_proper_noun_or_honorific(cls, term):
        """
        Terimin karakter adı, kişi adı, yer adı veya hitap (Mr., Miss, Madam, Captain vb.)
        olup olmadığını tespit eder.
        Kullanıcı isteği: Özel isim veya hitap ise sözlükte ASLA Türkçeye çevrilmez,
        orijinal adlandırması birebir korunur (ör. Franca, Klein Moretti, Miss Audrey, Madam Magician).
        Sıradan İngilizce kelimeler (Things, Mind, Mirror, Place vb.) ASLA özel isim sayılamaz!
        """
        t = re.sub(r"\s+", " ", str(term or "")).strip()
        if not t:
            return False

        words = [w.strip() for w in t.split() if w.strip()]
        words_lower = [w.lower() for w in re.findall(r'[a-zA-Z]+', t)]
        if not words_lower:
            return False

        # Kısaltmalar veya baş/son bağlaçları kesinlikle elenir
        if any(w in ('didn', 'don', 'doesn', 'won', 'couldn', 'shouldn', 'wouldn', 'wasn', 'weren', 'hasn', 'haven', 'hadn', 'cannot') for w in words_lower):
            return False
        if words_lower[0] in cls.START_BLACKLIST or words_lower[-1] in cls.END_BLACKLIST:
            return False

        honorifics = {
            'mr', 'mrs', 'miss', 'ms', 'madam', 'madame', 'sir', 'lord', 'lady',
            'captain', 'inspector', 'doctor', 'detective', 'professor', 'elder',
            'master', 'young master', 'senior', 'junior', 'saint', 'emperor', 'pope',
            'archbishop', 'bishop', 'priest', 'priestess', 'queen', 'king', 'prince', 'princess'
        }
        if words_lower[0] in honorifics:
            return True

        concept_kw = {
            'extraction', 'domain', 'slash', 'strike', 'core', 'tower', 'sect',
            'swallow', 'shield', 'breath', 'steps', 'array', 'potion', 'formula',
            'pathway', 'sequence', 'artifact', 'dagger', 'sword', 'staff', 'armor',
            'fist', 'palm', 'smelling', 'salts', 'creature', 'demon', 'dragon',
            'church', 'order', 'fetus', 'abyss', 'spirit', 'demoness', 'hunter',
            'diviner', 'clown', 'marionettist', 'bizarro', 'sorcerer',
            'mother', 'father', 'goddess', 'deity', 'primordial', 'affliction',
            'despair', 'catastrophe', 'charm', 'amulet', 'monarch', 'sovereign',
            'mob', 'gang', 'club', 'society', 'organization', 'association',
            'syndicate', 'cult', 'clan', 'guild', 'party', 'faction', 'school',
            'troupe', 'council', 'foundation', 'brotherhood', 'sisterhood',
            'alliance', 'league', 'union', 'band', 'corps', 'squad'
        }
        if any(w in concept_kw for w in words_lower):
            return False

        # Tireli özel isimler (Sung Jin-Woo, Jean-Luc vb.)
        if any('-' in w and w[0].isupper() for w in words):
            return True

        # Çok kelimeli özel isimler (Klein Moretti, Lumian Lee, Anthony Reid vb.)
        if 2 <= len(words) <= 4:
            if all(w[0].isupper() for w in words if len(w) > 1):
                if not all(w in cls.COMMON_EN_VOCABULARY for w in words_lower):
                    return True

        # Tek kelimelik gerçek karakter/yer adları (Franca, Lumian, Aurore, Roselle vb.)
        if len(words) == 1 and t[0].isupper():
            if words_lower[0] not in cls.COMMON_EN_VOCABULARY and len(t) >= 3:
                return True

        return False

    @classmethod
    def extract_and_translate_novel_terms(cls, paragraphs, chapter_title="", target_lang="tr", existing_glossary=None):
        """
        Web novel metninden karakter adlarını, büyü/yetenek isimlerini, unvanları ve fantastik kavramları
        otomatik tespit eder, hedef dile çevirir ve kavram sözlüğüne (glossary) ekler.
        Kullanıcı kuralı: Özel isim veya hitap yakalanırsa ASLA çevrilmez, orijinal adlandırma korunur!
        Sıradan İngilizce sözcükler kesinlikle sözlüğe alınmaz.
        """
        existing = dict(existing_glossary or {})
        existing_keys_lower = {re.sub(r"\s+", " ", str(k)).strip().lower(): v for k, v in existing.items()}
        
        clean_paras = [p.strip() for p in (paragraphs or []) if p and p.strip()]
        full_text = (chapter_title or "") + "\n" + "\n".join(clean_paras)

        stops = {
            'A', 'An', 'The', 'And', 'Or', 'But', 'If', 'Then', 'So', 'As', 'At', 'By', 'For', 'In', 'Of', 'On', 'To', 'With',
            'He', 'She', 'They', 'It', 'We', 'You', 'I', 'His', 'Her', 'Their', 'Its', 'Our', 'Your', 'My',
            'Him', 'Them', 'Us', 'Me', 'Who', 'Whom', 'Whose', 'Which', 'What', 'Where', 'When', 'Why', 'How',
            'This', 'That', 'These', 'Those', 'There', 'Here', 'Now', 'Then', 'Once', 'All', 'Both', 'Each', 'Every',
            'Other', 'Another', 'Such', 'No', 'Nor', 'Not', 'Only', 'Own', 'Same', 'So', 'Than', 'Too', 'Very',
            'Can', 'Will', 'Just', 'Should', 'Could', 'Would', 'May', 'Might', 'Must', 'Shall',
            'Is', 'Are', 'Was', 'Were', 'Be', 'Been', 'Being', 'Have', 'Has', 'Had', 'Do', 'Does', 'Did',
            'Say', 'Said', 'Says', 'Look', 'Looked', 'Looking', 'Come', 'Came', 'Coming', 'Go', 'Went', 'Gone',
            'After', 'Before', 'During', 'Under', 'Over', 'Above', 'Below', 'Between', 'Through', 'Without',
            'Because', 'Although', 'Though', 'Even', 'While', 'Meanwhile', 'Suddenly', 'Finally', 'However',
            'Inside', 'Outside', 'Around', 'Upon', 'Into', 'Onto', 'Within', 'About', 'Against', 'Along',
            'First', 'Second', 'Third', 'One', 'Two', 'Three', 'Four', 'Five', 'Ten', 'Hundred', 'Thousand',
            'Chapter', 'Volume', 'Book', 'Part', 'Page', 'Section', 'Episode', 'Prologue', 'Epilogue',
            'Yes', 'Yeah', 'No', 'Oh', 'Ah', 'Well', 'Right', 'Left', 'Still', 'Almost', 'Already', 'Soon',
            'Later', 'Never', 'Always', 'Often', 'Sometimes', 'Today', 'Tonight', 'Tomorrow', 'Yesterday'
        }

        term_scores = {}

        # 1. Köşeli veya özel parantezli yetenek/sistem/eşya adları: [Shadow Extraction], <Mana Core>, «Dragon Roar»
        for m in re.finditer(r'[\[\<\«\“\"]([A-Z][a-zA-Z0-9\-\'\s]{2,40})[\]\>\»\”\"]', full_text):
            raw_t = m.group(1)
            if "\n" not in raw_t and "\r" not in raw_t:
                t = re.sub(r"\s+", " ", raw_t).strip()
                if t and t not in stops and not t.isdigit() and len(t.split()) <= 4:
                    term_scores[t] = term_scores.get(t, 0) + 12

        # 2. Çok kelimeli büyük harfli fantastik isim ve tamlamalar (örn. 'Celestial Tower', 'Shadow Monarch', 'Grand Elder')
        for p in clean_paras:
            raw_multi = re.findall(
                r'\b[A-Z][a-zA-Z0-9\']*(?:-[A-Z][a-zA-Z0-9\']*)*(?:[^\S\r\n]+(?:of[^\S\r\n]+the|of|the)[^\S\r\n]+[A-Z][a-zA-Z0-9\']*(?:-[A-Z][a-zA-Z0-9\']*)*|[^\S\r\n]+[A-Z][a-zA-Z0-9\']*(?:-[A-Z][a-zA-Z0-9\']*)*)+\b',
                p
            )
            for m in raw_multi:
                words = [w.strip() for w in m.split() if w.strip()]
                clean_m = " ".join(words[1:]) if words and words[0] in stops and len(words) > 1 else " ".join(words)
                if 2 <= len(clean_m.split()) <= 4 and len(clean_m) >= 4:
                    words_low = [w.lower() for w in clean_m.split()]
                    if not all(w in cls.COMMON_EN_VOCABULARY for w in words_low):
                        term_scores[clean_m] = term_scores.get(clean_m, 0) + 4

        # 3. Tireli Asya/Novel isimleri: Sung Jin-Woo, Xiao-Yan
        for m in re.finditer(r'\b[A-Z][a-z]+-[A-Z][a-z]+(?:-[A-Z][a-z]+)?\b', full_text):
            t = m.group(0).strip()
            term_scores[t] = term_scores.get(t, 0) + 8

        # 4. Cümle başı olmayan gerçek karakter isimleri (Valen, Caelum, Audrey vb.)
        for m in re.finditer(r'(?<!\.\s)(?<!\?\s)(?<!\!\s)(?<!\n)\b[A-Z][a-z]{3,18}\b', full_text):
            w = m.group(0).strip()
            if w not in stops and w.lower() not in cls.COMMON_EN_VOCABULARY:
                term_scores[w] = term_scores.get(w, 0) + 1

        # Filtreleme: Zaten sözlükte olanları veya sıradan sözcükleri ele
        candidates = []
        for term, score in sorted(term_scores.items(), key=lambda x: (x[1], len(x[0])), reverse=True):
            clean_term = re.sub(r"\s+", " ", term).strip()
            if not clean_term or len(clean_term) < 3 or len(clean_term.split()) > 4:
                continue
            if clean_term.lower() in existing_keys_lower:
                continue
            if len(clean_term.split()) == 1 and (score < 2 or clean_term.lower() in cls.COMMON_EN_VOCABULARY):
                continue
            if clean_term in stops:
                continue
            if len(clean_term.split()) == 1 and any(clean_term in c and len(c.split()) > 1 for c in candidates):
                continue
            candidates.append(clean_term)
            if len(candidates) >= 15:
                break

        if not candidates:
            return {}

        det = cls.detect_language(full_text[:500])
        sl = det["code"]
        if sl == target_lang:
            sl = "en" if target_lang == "tr" else "tr"

        joined_terms = "\n".join(candidates)
        tr_joined = cls.fast_remote_translate_text(joined_terms, sl, target_lang, endpoint_hint=1)
        tr_list = [re.sub(r"\s+", " ", x).strip() for x in tr_joined.splitlines() if x.strip()]

        new_dict = {}
        for orig_t, trans_t in zip(candidates, tr_list):
            if cls.is_proper_noun_or_honorific(orig_t):
                new_dict[orig_t] = orig_t
            elif orig_t and trans_t and orig_t.lower() != trans_t.lower():
                new_dict[orig_t] = trans_t
            elif orig_t and trans_t and any(k in orig_t for k in ("-", "Lord", "Princess", "Saint", "Emperor", "God", "Dragon")):
                new_dict[orig_t] = trans_t

        return cls.clean_glossary_dict(new_dict)

    @classmethod
    def translate_chapter_fallback_with_glossary(cls, chapter_title, paragraphs, target_lang, glossary_dict, source_lang_hint="auto"):
        """
        API anahtarı olmadığında devreye giren Ultra Hızlı & Paralel & Otomatik Kavram Sözlüğü Üreten Çeviri Motoru:
        - Bölüm metnindeki özel isimleri ve novel terimlerini otomatik çıkarır, çevirir ve sözlüğe katar.
        - SADECE hedef dilde karşılığı olan terimler (k != v) ZXGLOSS yer tutucusuyla korunur.
        - Karakter adları (Lumian, Franca vb.) yapay sembol yerine doğrudan orijinal hâliyle bırakılır,
          böylece Türkçe ekler ('Lumian'a', 'Franca'ya') kusursuz ses uyumuyla çevrilir!
        """
        glossary = cls.clean_glossary_dict(glossary_dict or {})

        new_discovered_terms = cls.extract_and_translate_novel_terms(
            paragraphs, chapter_title=chapter_title, target_lang=target_lang, existing_glossary=glossary
        )
        if new_discovered_terms:
            glossary.update(new_discovered_terms)

        cleaned_glossary = cls.clean_glossary_dict(glossary)

        # SADECE çevrilmiş kavramlar (k != v) için token koruması yap (ör. Spectator -> Seyirci)
        # Orijinal kalan isimleri (Lumian -> Lumian) tokenleştirme ki Google Translate 'ZXGLOSS0XZ'ye' yerine doğru ses uyumu versin!
        diff_terms = {k: v for k, v in cleaned_glossary.items() if k.lower() != v.lower()}
        sorted_terms = sorted(diff_terms.keys(), key=lambda x: len(x), reverse=True)

        token_map = {}
        token_to_val = {}
        escaped_terms = []
        for idx, term in enumerate(sorted_terms):
            tok = f"ZXGLOSS{idx}XZ"
            token_map[term.lower()] = tok
            token_to_val[tok] = diff_terms[term]
            escaped_terms.append(re.escape(term))

        protect_regex = re.compile(r'\b(' + '|'.join(escaped_terms) + r')\b', re.IGNORECASE) if escaped_terms else None
        restore_regex = re.compile(r'ZXGLOSS\d+XZ')

        det = cls.detect_language(" ".join(paragraphs[:6]) + " " + chapter_title)
        sl = det["code"]
        if sl == target_lang:
            sl = "en" if target_lang == "tr" else "tr"

        def _protect_terms(text):
            if not protect_regex or not text:
                return text, {}
            used_tokens = {}
            def repl(m):
                k = m.group(0).lower()
                if k in token_map:
                    tok = token_map[k]
                    used_tokens[tok] = token_to_val[tok]
                    return tok
                return m.group(0)
            prot = protect_regex.sub(repl, text)
            return prot, used_tokens

        def _restore_terms(text, used_tokens):
            if not text or not used_tokens:
                return text
            restored = restore_regex.sub(lambda m: used_tokens.get(m.group(0), m.group(0)), text)
            if target_lang == "tr":
                restored = cls.fix_turkish_glossary_suffixes(restored)
            return restored

        prefix_match = re.match(r"(?i)^\s*(?:bölüm|bolum|chapter)\s*(\d+(?:\.\d+)?)\s*[:\-–—]?\s*(.*)$", chapter_title.strip())
        if prefix_match:
            ch_num_str = prefix_match.group(1)
            core_title = prefix_match.group(2).strip()
        else:
            ch_num_str = ""
            core_title = chapter_title.strip()

        if core_title:
            prot_t, t_tokens = _protect_terms(core_title)
            tr_core = cls.fast_remote_translate_text(prot_t, sl, target_lang, endpoint_hint=0)
            tr_core = _restore_terms(tr_core, t_tokens)
        else:
            tr_core = ""

        if ch_num_str:
            lbl = "Bölüm" if target_lang == "tr" else "Chapter"
            tr_title = f"{lbl} {ch_num_str}: {tr_core}" if tr_core else f"{lbl} {ch_num_str}"
        else:
            tr_title = tr_core or chapter_title

        clean_paras = [p.strip() for p in (paragraphs or []) if p and p.strip()]
        if not clean_paras:
            return {
                "title": tr_title,
                "paragraphs": paragraphs,
                "new_glossary": new_discovered_terms,
                "engine": "Yüksek Hızlı & Kavram Sözlüklü Akıllı Çeviri"
            }

        sep_token = "\n<<<SEG>>>\n"
        batches = []
        cur_batch = []
        cur_len = 0
        for p in clean_paras:
            p_len = len(p)
            if cur_len + p_len > 3500 and cur_batch:
                batches.append(cur_batch)
                cur_batch = []
                cur_len = 0
            cur_batch.append(p)
            cur_len += p_len
        if cur_batch:
            batches.append(cur_batch)

        from concurrent.futures import ThreadPoolExecutor

        def _translate_single_batch(args):
            b_idx, b_list = args
            joined_orig = sep_token.join(b_list)
            prot_joined, b_tokens = _protect_terms(joined_orig)
            tr_joined = cls.fast_remote_translate_text(prot_joined, sl, target_lang, endpoint_hint=b_idx % 3)
            tr_joined = _restore_terms(tr_joined, b_tokens)
            parts = [x.strip() for x in re.split(r"\s*<+\s*SEG\s*>+\s*", tr_joined, flags=re.I) if x.strip()]
            if len(parts) == len(b_list):
                return parts
            else:
                recovered = []
                for p in b_list:
                    pp, p_tok = _protect_terms(p)
                    tp = cls.fast_remote_translate_text(pp, sl, target_lang, endpoint_hint=b_idx % 3)
                    recovered.append(_restore_terms(tp, p_tok))
                return recovered

        max_workers = min(6, len(batches)) if batches else 1
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            batch_results = list(executor.map(_translate_single_batch, enumerate(batches)))

        translated_paras = []
        for res_part in batch_results:
            translated_paras.extend(res_part)

        if target_lang == "tr":
            translated_paras = [cls.fix_turkish_glossary_suffixes(p) for p in translated_paras]
            tr_title = cls.fix_turkish_glossary_suffixes(tr_title)

        return {
            "title": tr_title,
            "paragraphs": translated_paras or paragraphs,
            "new_glossary": new_discovered_terms,
            "engine": "Yüksek Hızlı & Kavram Sözlüklü Akıllı Çeviri"
        }


# ==================== DAHİLİ HTTP & ÇİFT YÖNLÜ JSON API SUNUCUSU ====================
class LocalNovelServerHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_HEAD(self):
        self._handle_request(send_body=False)

    def do_GET(self):
        self._handle_request(send_body=True)

    def do_POST(self):
        client_ip = self.client_address[0] if self.client_address else ""
        is_allowed = client_ip in ("127.0.0.1", "::1", "localhost") or client_ip.startswith(("127.", "::ffff:127.", "192.168.", "10.", "172."))
        if not is_allowed:
            self.send_error(403, "Yalnizca yerel ve LAN agi erisimi izinli")
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            method_name = parsed.path[len("/api/"):].strip("/")
            content_len = int(self.headers.get("Content-Length", 0) or 0)
            raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
            try:
                body_json = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except Exception:
                body_json = {}
            args = body_json.get("args", []) if isinstance(body_json, dict) else []
            kwargs = body_json.get("kwargs", {}) if isinstance(body_json, dict) else {}

            if _APP_API_REF is None or method_name.startswith("_") or not hasattr(_APP_API_REF, method_name):
                self._send_json({"success": False, "error": f"Bilinmeyen API metodu: {method_name}"}, status=404)
                return
            try:
                fn = getattr(_APP_API_REF, method_name)
                result = fn(*args, **kwargs)
                self._send_json(result, status=200)
            except Exception as e:
                self._send_json({"success": False, "error": str(e)}, status=500)
            return
        self.send_error(404, "Bulunamadi")

    def _send_json(self, obj, status=200):
        payload = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _build_boot_payload(self):
        """İlk kare anında çizim için <100ms hızla settings + kütüphane + geçmiş özetini üretir."""
        settings_data = _read_saved_settings_fast()
        library_summary = {"success": True, "novels": [], "library_dir": settings_data.get("library_dir", DEFAULT_LIBRARY_DIR)}
        history_summary = []
        bookmarks_summary = []

        if _APP_API_REF is not None:
            try:
                if _LIB_CACHE.get("data") is not None:
                    library_summary = _LIB_CACHE["data"]
                else:
                    library_summary = _APP_API_REF.get_library(force_refresh=False)
            except Exception:
                pass
            try:
                history_summary = list(getattr(_APP_API_REF, "_reading_history", []) or [])[:15]
            except Exception:
                pass
            try:
                bookmarks_summary = list(getattr(_APP_API_REF, "_bookmarks", []) or [])[:20]
            except Exception:
                pass
        else:
            try:
                if os.path.isfile(READING_HISTORY_FILE):
                    with open(READING_HISTORY_FILE, "r", encoding="utf-8") as f:
                        rh = json.load(f)
                    if isinstance(rh, list):
                        history_summary = rh[:15]
            except Exception:
                pass
            try:
                if os.path.isfile(BOOKMARKS_FILE):
                    with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                        bm = json.load(f)
                    if isinstance(bm, list):
                        bookmarks_summary = bm[:20]
            except Exception:
                pass

        lang_pref = str(settings_data.get("language") or "auto").strip().lower()
        if lang_pref not in ("auto", "tr", "en"):
            lang_pref = "auto"
        eff_lang = resolve_effective_language(lang_pref)
        target_lang = str(settings_data.get("translation_target_lang") or "Türkçe").strip() or "Türkçe"
        settings_data["language"] = lang_pref
        settings_data["effective_language"] = eff_lang
        settings_data["translation_target_lang"] = target_lang

        return {
            "language": lang_pref,
            "effective_language": eff_lang,
            "translation_target_lang": target_lang,
            "settings": settings_data,
            "library": library_summary,
            "reading_history": history_summary,
            "bookmarks": bookmarks_summary,
            "bookmarks_count": len(getattr(_APP_API_REF, "_bookmarks", bookmarks_summary) or []),
            "ts": round(time.time(), 3),
        }

    def _render_boot_index_html(self):
        index_fp = os.path.join(WEB_DIR, "index.html")
        with open(index_fp, "r", encoding="utf-8") as f:
            html_text = f.read()

        boot_payload = self._build_boot_payload()
        s = boot_payload.get("settings") or {}
        eff_lang = str(boot_payload.get("effective_language") or "tr").strip().lower()
        if eff_lang not in ("tr", "en"):
            eff_lang = "en"
        theme = str(s.get("theme") or "purple").strip().lower()
        bg_style = str(s.get("bg_style") or "aurora").strip().lower()
        bg_hex = get_theme_bg_color(theme)

        safe_lang = html.escape(eff_lang, quote=True)
        safe_theme = html.escape(theme, quote=True)
        safe_bg_style = html.escape(bg_style, quote=True)
        safe_bg_hex = html.escape(bg_hex, quote=True)

        new_html_tag = (
            f'<html lang="{safe_lang}" data-theme="{safe_theme}" data-bg-style="{safe_bg_style}" '
            f'class="theme-{safe_theme}" style="background-color:{safe_bg_hex};">'
        )
        html_text = re.sub(r"<html\b[^>]*>", new_html_tag, html_text, count=1, flags=re.I)

        boot_json = json.dumps(boot_payload, ensure_ascii=False).replace("</", "<\\/")
        boot_script = (
            f'<script>'
            f'window.__REVS_BOOT__={boot_json};'
            f'(function(){{'
            f'try{{'
            f'var s=(window.__REVS_BOOT__&&window.__REVS_BOOT__.settings)||{{}};'
            f'var th=s.theme||localStorage.getItem("revs_theme")||"{safe_theme}";'
            f'var bs=s.bg_style||localStorage.getItem("revs_bg_style")||"{safe_bg_style}";'
            f'var lg=(window.__REVS_BOOT__&&window.__REVS_BOOT__.effective_language)||"{safe_lang}";'
            f'document.documentElement.setAttribute("lang",lg);'
            f'document.documentElement.setAttribute("data-theme",th);'
            f'document.documentElement.setAttribute("data-bg-style",bs);'
            f'localStorage.setItem("revs_theme",th);'
            f'localStorage.setItem("revs_bg_style",bs);'
            f'localStorage.setItem("revs_effective_lang",lg);'
            f'}}catch(e){{}}'
            f'}})();'
            f'</script>'
        )

        if "<head>" in html_text:
            html_text = html_text.replace("<head>", "<head>\n  " + boot_script, 1)
        elif re.search(r"<head\b[^>]*>", html_text, flags=re.I):
            html_text = re.sub(r"(<head\b[^>]*>)", r"\1\n  " + boot_script, html_text, count=1, flags=re.I)

        return html_text.encode("utf-8")

    def _serve_index_html(self, send_body=True):
        index_fp = os.path.join(WEB_DIR, "index.html")
        if not os.path.isfile(index_fp):
            self.send_error(404, "index.html bulunamadi")
            return
        try:
            body_bytes = self._render_boot_index_html()
        except Exception:
            with open(index_fp, "rb") as f:
                body_bytes = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        if send_body:
            self.wfile.write(body_bytes)

    def _handle_request(self, send_body=True):
        client_ip = self.client_address[0] if self.client_address else ""
        is_allowed = client_ip in ("127.0.0.1", "::1", "localhost") or client_ip.startswith(("127.", "::ffff:127.", "192.168.", "10.", "172."))
        if not is_allowed:
            self.send_error(403, "Erisim reddedildi: Sadece yerel ag ve bilgisayar izinli.")
            return

        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/health":
            payload = json.dumps({"status": "ok", "app": "Revs Novel Studio", "version": APP_VERSION}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if send_body:
                self.wfile.write(payload)
            return

        if parsed.path.startswith("/api/") and _APP_API_REF is not None:
            method_name = parsed.path[len("/api/"):].strip("/")
            if not method_name.startswith("_") and hasattr(_APP_API_REF, method_name):
                try:
                    res = getattr(_APP_API_REF, method_name)()
                    if send_body:
                        self._send_json(res, 200)
                    return
                except Exception as e:
                    if send_body:
                        self._send_json({"success": False, "error": str(e)}, 500)
                    return

        if parsed.path == "/cover":
            fpath = qs.get("path", [""])[0]
            if not fpath or not os.path.isfile(fpath):
                self.send_error(404, "Kapak bulunamadi")
                return
            ext = os.path.splitext(fpath)[1].lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".ico"):
                self.send_error(403, "Gecersiz kapak uzantisi")
                return
            mime = mimetypes.guess_type(fpath)[0] or "image/jpeg"
            sz = os.path.getsize(fpath)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(sz))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.end_headers()
            if send_body:
                with open(fpath, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            return

        if parsed.path.startswith("/explore_covers/") or parsed.path.startswith("/web/explore_covers/"):
            fname = os.path.basename(parsed.path.split("?")[0])
            meipass = getattr(sys, "_MEIPASS", "")
            cand_dirs = [
                os.path.join(WEB_DIR, "explore_covers"),
                os.path.join(BASE_DIR, "web", "explore_covers"),
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "explore_covers"),
                os.path.join(os.getcwd(), "web", "explore_covers"),
                os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "web", "explore_covers"),
                os.path.join(meipass, "web", "explore_covers") if meipass else "",
                os.path.join(meipass, "explore_covers") if meipass else "",
            ]
            target_fp = None
            for cdir in cand_dirs:
                if not cdir or not os.path.isdir(cdir):
                    continue
                cand = os.path.abspath(os.path.join(cdir, fname))
                if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                    target_fp = cand
                    break
                try:
                    for r_fn in os.listdir(cdir):
                        if r_fn.lower() == fname.lower():
                            cand = os.path.abspath(os.path.join(cdir, r_fn))
                            if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                                target_fp = cand
                                break
                    if target_fp:
                        break
                except Exception:
                    pass

            if not target_fp:
                # Disk yolundan bulunamadıysa bellek içi Base64 katalog önbelleğinden al
                b64_data = get_explore_cover_data_uri(fname)
                if b64_data and "," in b64_data:
                    try:
                        raw_bytes = base64.b64decode(b64_data.split(",", 1)[-1])
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(raw_bytes)))
                        self.send_header("Cache-Control", "public, max-age=86400")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        if send_body:
                            self.wfile.write(raw_bytes)
                        return
                    except Exception:
                        pass

            if target_fp:
                mime = mimetypes.guess_type(target_fp)[0] or "image/jpeg"
                sz = os.path.getsize(target_fp)
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(sz))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                if send_body:
                    with open(target_fp, "rb") as f:
                        shutil.copyfileobj(f, self.wfile)
                return
            else:
                self.send_error(404, "Katalog kapagi bulunamadi")
                return

        if parsed.path == "/proxy_cover":
            remote_u = qs.get("url", [""])[0]
            if not remote_u or not remote_u.startswith(("http://", "https://")):
                self.send_error(400, "Gecersiz URL")
                return
            cache_dir = os.path.join(tempfile.gettempdir(), "revs_cover_cache")
            os.makedirs(cache_dir, exist_ok=True)
            u_hash = hashlib.md5(remote_u.encode("utf-8")).hexdigest()
            ext = os.path.splitext(urllib.parse.urlparse(remote_u).path)[1].lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                ext = ".jpg"
            cached_fp = os.path.join(cache_dir, f"{u_hash}{ext}")

            # Eger onceden onbelleklenmis dosya varsa ama gecersiz ise (HTML veya 0 byte) temizle
            if os.path.isfile(cached_fp):
                try:
                    with open(cached_fp, "rb") as cf:
                        head = cf.read(64)
                    if not _is_image_data(head):
                        os.remove(cached_fp)
                except Exception:
                    pass

            if not os.path.isfile(cached_fp) or os.path.getsize(cached_fp) == 0:
                safe_download_file(remote_u, cached_fp, timeout=14)

            if os.path.isfile(cached_fp) and os.path.getsize(cached_fp) > 0:
                try:
                    with open(cached_fp, "rb") as cf:
                        head = cf.read(64)
                    if not _is_image_data(head):
                        os.remove(cached_fp)
                        self.send_error(404, "Kapak gecersiz gorsel")
                        return
                except Exception:
                    self.send_error(404, "Kapak okunamadi")
                    return

                mime = mimetypes.guess_type(cached_fp)[0] or "image/jpeg"
                sz = os.path.getsize(cached_fp)
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(sz))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                if send_body:
                    with open(cached_fp, "rb") as f:
                        shutil.copyfileobj(f, self.wfile)
                return
            else:
                self.send_error(404, "Kapak indirilemedi")
                return

        if parsed.path in ("/", "/index.html", "/web/", "/web/index.html"):
            self._serve_index_html(send_body=send_body)
            return

        if parsed.path.startswith("/web/"):
            rel = urllib.parse.unquote(parsed.path[len("/web/"):]).lstrip("/\\")
            if rel in ("", "index.html"):
                self._serve_index_html(send_body=send_body)
                return
            target_fp = os.path.abspath(os.path.join(WEB_DIR, rel))
            web_root_abs = os.path.abspath(WEB_DIR)
            if not target_fp.startswith(web_root_abs + os.sep) and target_fp != web_root_abs:
                self.send_error(403, "Path traversal engellendi")
                return
            if not os.path.isfile(target_fp):
                self.send_error(404, "Dosya bulunamadi")
                return
            ext = os.path.splitext(target_fp)[1].lower()
            mime_map = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".svg": "image/svg+xml",
                ".ico": "image/x-icon",
            }
            mime = mime_map.get(ext) or mimetypes.guess_type(target_fp)[0] or "application/octet-stream"
            sz = os.path.getsize(target_fp)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(sz))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if send_body:
                with open(target_fp, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            return

        # Kök dizinden (/) erişildiğinde web/ statik dosyalarını (style.css, i18n.js, app.js, app_icon.png) da sun
        if parsed.path in ("/style.css", "/i18n.js", "/app.js", "/app_icon.png"):
            rel = parsed.path.lstrip("/")
            target_fp = os.path.abspath(os.path.join(WEB_DIR, rel))
            if os.path.isfile(target_fp):
                ext = os.path.splitext(target_fp)[1].lower()
                mime_map = {
                    ".css": "text/css; charset=utf-8",
                    ".js": "application/javascript; charset=utf-8",
                    ".png": "image/png",
                }
                mime = mime_map.get(ext) or "application/octet-stream"
                sz = os.path.getsize(target_fp)
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(sz))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                if send_body:
                    with open(target_fp, "rb") as f:
                        shutil.copyfileobj(f, self.wfile)
                return

        if parsed.path.startswith("/mobile/") or parsed.path == "/mobile":
            raw_rel = parsed.path[len("/mobile/"):] if parsed.path.startswith("/mobile/") else ""
            rel = urllib.parse.unquote(raw_rel).lstrip("/\\")
            if not rel:
                rel = "index.html"
            target_fp = os.path.abspath(os.path.join(MOBILE_DIR, rel))
            mobile_root_abs = os.path.abspath(MOBILE_DIR)
            if not target_fp.startswith(mobile_root_abs + os.sep) and target_fp != mobile_root_abs:
                self.send_error(403, "Path traversal engellendi")
                return
            if not os.path.isfile(target_fp):
                target_fp = os.path.join(MOBILE_DIR, "index.html")
            ext = os.path.splitext(target_fp)[1].lower()
            mime_map = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".svg": "image/svg+xml",
                ".ico": "image/x-icon",
            }
            mime = mime_map.get(ext) or mimetypes.guess_type(target_fp)[0] or "application/octet-stream"
            sz = os.path.getsize(target_fp)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(sz))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if send_body:
                with open(target_fp, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            return

        self.send_error(404, "Bulunamadi")


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        pass


def get_lan_ip():
    """Masaüstü bilgisayarın yerel ağdaki (Wi-Fi / Ethernet) IP adresini döndürür."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def start_local_server():
    global SERVER_PORT, _LOCAL_HTTP_SERVER
    if _LOCAL_HTTP_SERVER is not None and SERVER_PORT > 0:
        return SERVER_PORT

    # Baslangicta onbellekteki bozuk/HTML hata sayfasi kapaklari temizle
    try:
        cache_dir = os.path.join(tempfile.gettempdir(), "revs_cover_cache")
        if os.path.isdir(cache_dir):
            for fname in os.listdir(cache_dir):
                fp = os.path.join(cache_dir, fname)
                try:
                    if os.path.isfile(fp):
                        with open(fp, "rb") as cf:
                            h = cf.read(64)
                        if not _is_image_data(h):
                            os.remove(fp)
                except Exception:
                    pass
    except Exception:
        pass

    # 0.0.0.0 dinleyerek hem yerel bilgisayarın hem de aynı Wi-Fi ağındaki mobil telefonun bağlanmasını sağla
    # Sabit 8088 ve ardışık portları dene (Windows'ta SO_REUSEADDR aktif dinleyen portla çakışmasın diye önce port doluluk kontrolü yap)
    for candidate_port in [8088, 48850, 48851, 48852, 48853, 0]:
        if candidate_port > 0:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_sock:
                    probe_sock.settimeout(0.15)
                    if probe_sock.connect_ex(("127.0.0.1", candidate_port)) == 0:
                        continue
            except Exception:
                pass
        try:
            srv = ThreadedServer(("0.0.0.0", candidate_port), LocalNovelServerHandler)
            SERVER_PORT = srv.server_address[1]
            _LOCAL_HTTP_SERVER = srv
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            return SERVER_PORT
        except OSError:
            continue
        except Exception:
            continue
    return 0


# ==================== DISCORD RICH PRESENCE ====================
class DiscordRPCManager:
    DEFAULT_CLIENT_ID = "1569816064915939460"
    FALLBACK_CLIENT_IDS = ["1569816064915939460", "1558766453484822649", "383226320970055681"]

    def __init__(self, client_id=None):
        self.client_id = str(client_id or self.DEFAULT_CLIENT_ID).strip()
        self.pipe = None
        self.connected = False
        self._lock = threading.Lock()
        self.running = True
        self.last_activity = None
        self._daemon_started = False

    def start_auto_daemon(self):
        if self._daemon_started:
            return
        self._daemon_started = True

        def _loop():
            while self.running:
                if not self.connected:
                    if self.connect():
                        if self.last_activity:
                            self._push_activity(self.last_activity)
                        else:
                            self.update_presence("Revs Novel Studio", "Kütüphanede Geziniyor")
                time.sleep(5)

        threading.Thread(target=_loop, daemon=True).start()

    def connect(self, target_client_id=None):
        with self._lock:
            if target_client_id:
                self.client_id = str(target_client_id).strip()
            if self.connected and self.pipe:
                return True
            cids = [self.client_id] + [fid for fid in self.FALLBACK_CLIENT_IDS if fid != self.client_id]
            for cid in cids:
                for i in range(10):
                    prefixes = [
                        chr(92) + chr(92) + "." + chr(92) + "pipe" + chr(92) + "discord-ipc-",
                        chr(92) + chr(92) + "?" + chr(92) + "pipe" + chr(92) + "discord-ipc-"
                    ] if sys.platform == "win32" else [
                        os.path.join(os.environ.get("XDG_RUNTIME_DIR", "") or "/tmp", "discord-ipc-")
                    ]
                    for pfx in prefixes:
                        pipe_name = pfx + str(i)
                        try:
                            if sys.platform == "win32":
                                self.pipe = open(pipe_name, "r+b", buffering=0)
                            else:
                                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                                try:
                                    s.connect(pipe_name)
                                    self.pipe = s
                                except Exception:
                                    try: s.close()
                                    except Exception: pass
                                    raise
                            self._send(0, {"v": 1, "client_id": str(cid)})
                            op, length, data = self._read()
                            if op == 1:
                                self.connected = True
                                self.client_id = str(cid)
                                return True
                            else:
                                if self.pipe:
                                    try: self.pipe.close()
                                    except Exception: pass
                                self.pipe = None
                        except Exception:
                            if self.pipe:
                                try: self.pipe.close()
                                except Exception: pass
                            self.pipe = None
            self.connected = False
            return False

    def _send(self, op, payload):
        data = json.dumps(payload).encode("utf-8")
        hdr = struct.pack("<II", op, len(data))
        if hasattr(self.pipe, "write"):
            self.pipe.write(hdr + data)
            self.pipe.flush()
        elif hasattr(self.pipe, "sendall"):
            self.pipe.sendall(hdr + data)

    def _read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.pipe.read(n - len(buf)) if hasattr(self.pipe, "read") else self.pipe.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Pipe kapandi")
            buf += chunk
        return buf

    def _read(self):
        hdr = self._read_exact(8)
        op, length = struct.unpack("<II", hdr)
        data = self._read_exact(length)
        return op, length, json.loads(data.decode("utf-8"))

    def update_presence(self, details, state=None):
        self.last_activity = {"details": details, "state": state, "start_time": time.time()}
        def _bg():
            if not self.connected:
                if not self.connect():
                    return
            self._push_activity(self.last_activity)
        threading.Thread(target=_bg, daemon=True).start()

    def _push_activity(self, act):
        if not act or not self.connected:
            return
        payload = {
            "cmd": "SET_ACTIVITY",
            "args": {
                "pid": os.getpid(),
                "activity": {
                    "details": str(act.get("details", "Revs Novel Studio"))[:127],
                    "state": str(act.get("state", "Novel Okuyor"))[:127],
                    "timestamps": {"start": int(act.get("start_time", time.time()))},
                    "assets": {"large_image": "revs_logo", "large_text": "Revs Novel Studio v0.9"}
                }
            },
            "nonce": str(time.time())
        }
        try:
            with self._lock:
                self._send(1, payload)
                try: self._read()
                except Exception: pass
        except Exception:
            self.connected = False
            if self.pipe:
                try: self.pipe.close()
                except Exception: pass
            self.pipe = None

    def test_connection(self, cid=None):
        if cid:
            self.client_id = str(cid).strip()
        if self.pipe:
            try: self.pipe.close()
            except Exception: pass
            self.pipe = None
        self.connected = False
        ok = self.connect(self.client_id)
        if ok:
            self.update_presence("Revs Novel Studio", "Bağlantı Testi Başarılı!")
            return True, f"Discord bağlantısı başarılı! (Kimlik: {self.client_id})"
        return False, "Discord açık değil veya bağlantı kurulamadı."


def clean_and_flow_paragraphs(text):
    """PDF veya e-kitaplardan gelen ham metinlerdeki satır bölünmelerini, hece kesilmelerini ve ligatürleri temizleyip akıcı paragraflar oluşturur."""
    if not text:
        return []
    if isinstance(text, (list, tuple)):
        text = "\n\n".join(str(x) for x in text if str(x).strip())
    elif isinstance(text, str) and text.strip().startswith("['") and text.strip().endswith("']"):
        try:
            import ast
            parsed = ast.literal_eval(text.strip())
            if isinstance(parsed, (list, tuple)):
                text = "\n\n".join(str(x) for x in parsed if str(x).strip())
        except Exception:
            pass
    import unicodedata
    # 1. Unicode NFC normalizasyonu (birleşik aksanları tek koda dönüştürür, font kaymalarını önler)
    text = unicodedata.normalize('NFC', str(text))
    # 2. Görünmez karakterleri ve boşluk varyantlarını temizle
    text = text.replace('\u00ad', '').replace('\ufeff', '').replace('\u200b', '')
    text = text.replace('\u00a0', ' ').replace('\u2009', ' ').replace('\u202f', ' ')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    # 3. Satır sonu tireli kelimeleri birleştir (örn: içe-\nriye -> içeriye)
    text = re.sub(r'([a-zA-ZğüşıöçĞÜŞİÖÇIİ])[-—]\s*\n\s*([a-zA-ZğüşıöçĞÜŞİÖÇIİ])', r'\1\2', text)
    # Türkçe eklerin satır başında kalmasını düzelt
    text = re.sub(r'\b([a-zA-ZğüşıöçĞÜŞİÖÇIİ]{3,})\s*\n\s*(nın|nin|nun|nün|dan|den|tan|ten|ye|ya|e|a|lar|ler|da|de|ta|te|riye|mıştı|mişti|muştu|müştü|acaktı|ecekti)\b', r'\1\2', text, flags=re.I)
    # Yaygın OCR/PDF glif ve hece ayrılma hataları
    text = re.sub(r'\bBö\s+lüm\b', 'Bölüm', text, flags=re.I)
    text = re.sub(r'\biçe\s+riye\b', 'içeriye', text, flags=re.I)
    text = re.sub(r'\bol\s+acaktı\b', 'olacaktı', text, flags=re.I)
    text = re.sub(r'\bdedek\s+tif\b', 'dedektif', text, flags=re.I)
    text = re.sub(r'\başılanmı\s+ştı\b', 'aşılanmıştı', text, flags=re.I)
    text = re.sub(r'\bhavası\s+nın\b', 'havasının', text, flags=re.I)
    text = re.sub(r'\bdeğiJ\b', 'değil', text)
    text = re.sub(r"\bPoirot'\s+ya\b", "Poirot'ya", text)
    # Noktalama işaretlerinden önceki gereksiz boşlukları temizle ('kapattı .' -> 'kapattı.')
    text = re.sub(r'\s+([.,!?:;])', r'\1', text)

    # 4. Paragrafları ayır ve satırları akıcı birleştir
    blocks = re.split(r'\n\s*\n+', text)
    paragraphs = []
    for block in blocks:
        lines = [l.strip() for l in block.split('\n') if l.strip()]
        if not lines:
            continue
        filtered = [l for l in lines if not re.match(r'^\d+(\s+\d+)*$', l)]
        if not filtered:
            continue

        cur = []
        for line in filtered:
            is_dialogue = bool(re.match(r'^[«"“\'\—\-]', line))
            if is_dialogue and cur:
                p = ' '.join(cur).strip()
                p = re.sub(r'\s{2,}', ' ', p)
                if p:
                    paragraphs.append(p)
                cur = [line]
            else:
                cur.append(line)
        if cur:
            p = ' '.join(cur).strip()
            p = re.sub(r'\s{2,}', ' ', p)
            if p:
                paragraphs.append(p)
    return NovelScraperEngine.reflow_broken_sentences(paragraphs)


# ==================== 5-KATMANLI ÇEVİRİ KALİTE DENETÇİSİ & OTOMATİK ONARIM MOTORU ====================
class TranslationQAScanner:
    """
    5-Katmanlı Çeviri Kalite Denetçisi ve Otomatik Onarım Motoru.
    0 API kotası harcayarak saniyeler içinde tüm çevrilmiş bölümleri denetler
    ve 2-seviyeli (Seviye 1: Otomatik onarılabilir, Seviye 2: Yeniden çeviri gerekli)
    ayrıntılı kalite raporu üretir.
    """
    DOTTED_TURKISH_CHARS = set("çğıİöşüÇĞÖŞÜ")
    ASCII_TURKISH_KEYWORDS = re.compile(
        r"\b(icin|degil|basini|gozlerini|muddet|buyucu|oyle|boyle|cunku|karsi|dogru|ustune|soyledi|dusundu|yalnizca|gercek|sozlerini|yuzunden)\b",
        re.IGNORECASE
    )

    @classmethod
    def check_ascii_turkish_paragraph(cls, p: str):
        """
        Katman 1: Paragraftaki toplam harf sayısı >= 60 iken Türkçe noktalı harflerin
        oranı < 0.015 (%1.5) ise ve en az 2 noktasız Türkçe kelime geçiyorsa yakalar.
        """
        if not p:
            return False, 0.0, []
        letters = [c for c in p if c.isalpha()]
        if len(letters) >= 60:
            dotted = [c for c in letters if c in cls.DOTTED_TURKISH_CHARS]
            ratio = len(dotted) / len(letters)
            if ratio < 0.015:
                matches = cls.ASCII_TURKISH_KEYWORDS.findall(p)
                if len(matches) >= 2:
                    return True, ratio, matches
            return False, ratio, []
        return False, 0.0, []

    @classmethod
    def _heal_text(cls, t: str) -> str:
        if not t:
            return ""
        # 1. Bozuk yer tutucu kalıntılarını temizle
        t = re.sub(r"ZXGLOSS[A-Z0-9_]*", "", t)
        t = re.sub(r"__GL[A-Z0-9_]+__?", "", t)
        t = re.sub(r"\[\[GLOSSARY_[^\]]+\]\]", "", t)

        # 2. Lore ve terim düzeltmeleri
        t = re.sub(r"\bAşkınlar\b", "Beyonder'lar", t)
        t = re.sub(r"\bAşkınların\b", "Beyonder'ların", t)
        t = re.sub(r"\bAşkınlara\b", "Beyonder'lara", t)
        t = re.sub(r"\bAşkınları\b", "Beyonder'ları", t)
        t = re.sub(r"\bbir Aşkın\b", "bir Beyonder", t)
        t = re.sub(r"\bresm[iî]\s+Aşkınlar\b", "resmî Beyonder'lar", t, flags=re.IGNORECASE)
        t = re.sub(r"\bresm[iî]\s+Aşkın\b", "resmî Beyonder", t, flags=re.IGNORECASE)
        t = re.sub(r"\bAşkın\s+(özellik|silah|güç|yol|seviye|iksir|kural|alemi|dünyası|savaşçısı|avcısı)", r"Beyonder \1", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(\d+)\.\s*Dizi\b", r"\1. Sıra", t, flags=re.IGNORECASE)
        t = re.sub(r"\bDizi\s+(\d+)\b", r"Sıra \1", t, flags=re.IGNORECASE)

        # 3. Morfoloji, apostrof ve ek uyumu düzeltmeleri (3 geçişli idempotent sabitleme)
        for _ in range(3):
            prev = t
            t = NovelTranslationEngine.refine_turkish_prose_and_suffixes(t)
            t = NovelTranslationEngine.fix_turkish_glossary_suffixes(t)
            if t == prev:
                break
        return t

    FOREIGN_SCRIPT_RE = re.compile(
        r"[\u0400-\u04FF\u0600-\u06FF\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uF900-\uFAFF]"
    )
    EMPTY_COMMA_SEQ_RE = re.compile(r"(?:,\s*){3,}")
    RAW_MARKDOWN_JSON_RE = re.compile(
        r"(?i)```(?:json)?|\{\s*:\s*\[|\{\s*\"(?:paragraphs|items|title|new_glossary)\"\s*:"
    )
    _FOOTER_NAV_TOKEN = (
        r"BÖLÜM\s+SONU|"
        r"(?:Önceki|Sonraki)\s+Bölüm(?:\s*\d+)?|"
        r"Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası"
    )
    FOOTER_RESIDUAL_RE = re.compile(
        r"(?i:\bBÖLÜM\s+SONU\b"
        r"|\b(?:Önceki|Sonraki)\s+Bölüm\s+\d+\b"
        r"|[\|/\-•«»←→·—]\s*(?:Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası|Önceki\s+Bölüm|Sonraki\s+Bölüm)\b"
        r"|\b(?:Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası)\s*[\|/\-•«»←→·—]"
        r"|(?:^|[\.\!\?\:\;\s])(?:Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası)\s*$)"
        r"|\b(?:Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası)\b"
    )
    _FOOTER_ONLY_LINE_RE = re.compile(
        rf"(?i)^\s*[\|/\-•«»←→·—\s]*(?:{_FOOTER_NAV_TOKEN})(?:[\s\|/\-•«»←→·—\d]+(?:{_FOOTER_NAV_TOKEN}))*[\s\|/\-•«»←→·—\.\d]*$"
    )
    _FOOTER_END_CHAIN_RE = re.compile(
        rf"(?:"
        rf"(?i:(?:\bBÖLÜM\s+SONU\.?|\b(?:Önceki|Sonraki)\s+Bölüm\s+\d+)(?:[\s\|/\-•«»←→·—\d]+(?:{_FOOTER_NAV_TOKEN}))*)"
        rf"|(?i:\b(?:{_FOOTER_NAV_TOKEN})(?:[\s\|/\-•«»←→·—]+(?:{_FOOTER_NAV_TOKEN}))+)"
        rf"|(?i:[\|/\•«»←→·—]\s*(?:{_FOOTER_NAV_TOKEN})(?:[\s\|/\-•«»←→·—\d]+(?:{_FOOTER_NAV_TOKEN}))*)"
        rf"|(?:(?:(?<=^)|(?<=[\.\!\?\:\;\s]))\b(?:Ana\s+Sayfa|Yollar\s+Rehberi|Görsel\s+Galerisi|Dünya\s+Haritası|Önceki\s+Bölüm|Sonraki\s+Bölüm))"
        rf")[\s\|/\-•«»←→·—\.]*$"
    )

    @classmethod
    def strip_site_footer_residual(cls, text: str) -> str:
        """
        Son paragraflardaki site navigasyon/altbilgi kalıntılarını hikâye metnine ve
        Yazarın Notu / doğal cümlelere dokunmadan kırpar; tamamen altbilgiyse boş string döndürür.
        """
        if not text:
            return ""
        s = str(text).strip()
        if not s:
            return ""
        if cls._FOOTER_ONLY_LINE_RE.match(s) or NovelScraperEngine.is_junk_line(s):
            return ""
        for _ in range(3):
            m = cls._FOOTER_END_CHAIN_RE.search(s)
            if not m:
                break
            s_new = s[:m.start()].rstrip(" \t\r\n|/•«»←→·—-")
            if s_new == s:
                break
            s = s_new
            if not s or cls._FOOTER_ONLY_LINE_RE.match(s):
                return ""
        return s.strip()

    @classmethod
    def _build_glossary_qa_index(cls, glossary_dict: dict):
        """
        Sözlük terimlerini tüm novel taraması boyunca tek seferde O(1) hash indeksi olarak derler.
        False-alarm önleme kuralları:
        - Ters (TR -> EN) kayıtları ('Yalan' -> 'Lie', 'Kilise' -> 'Church' vb.) ve tek kelimelik
          cins isimleri tamamen atlar.
        - Yalnızca en az 2 kelimelik İngilizce/yabancı tamlama ve unvanları ('The Chariot',
          'Mr. Chariot', 'Poison Spur Mob' vb.) tarar.
        """
        exact_self_mapped = set()
        ci_terms = {}   # lower -> (src_term, exp_tr)
        cs_terms = {}   # exact -> (src_term, exp_tr) for 'The <Stem>'

        cleaned_gloss = NovelTranslationEngine.clean_glossary_dict(glossary_dict or {}, is_ai_new=False)
        # Döngüsel / ters kayıt koruması (ör. 'Salle de Bal Brise' => 'Brise Balo Salonu' VE 'Brise Balo Salonu' => 'Salle de Bal Brise'):
        # Herhangi bir kaydın hedef (Türkçe) değeri olan ifadeyi asla "çevrilmemiş kaynak terim" sayma!
        all_target_vals_cf = {str(v or "").strip().casefold() for v in cleaned_gloss.values() if str(v or "").strip()}
        for gk, gv in cleaned_gloss.items():
            gv_s = str(gv or "").strip()
            if not gv_s:
                continue
            # Ters kayıt koruması: anahtar Türkçe karakter içeriyorsa atla
            if re.search(r"[çğıöşüÇĞİÖŞÜ]", str(gk)):
                continue
            aliases = NovelTranslationEngine._split_glossary_aliases(gk)
            for al in aliases:
                al_s = str(al or "").strip()
                if not al_s:
                    continue
                al_cf = al_s.casefold()
                if al_cf == gv_s.casefold() or al_cf in gv_s.casefold() or al_cf in all_target_vals_cf:
                    exact_self_mapped.add(al_cf)
                    continue
                # Tek kelimelik kayıtları (Yalan/Kilise/Katedral vb.) false-alarm riskinden dolayı atla;
                # yalnızca 2+ kelimelik unvan/örgüt/kavram tamlamalarını kontrol et
                words = re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü]+", al_s)
                if len(words) < 2:
                    continue
                if al_cf not in ci_terms:
                    ci_terms[al_cf] = (al_s, gv_s)
                stem = NovelTranslationEngine._glossary_stem(al_s)
                if stem != al_s.lower() and len(stem) >= 4:
                    cap_stem = stem[0].upper() + stem[1:]
                    the_var = f"The {cap_stem}"
                    if the_var.casefold() != gv_s.casefold() and the_var.casefold() not in exact_self_mapped:
                        cs_terms[the_var] = (the_var, gv_s)

        for sm in exact_self_mapped:
            ci_terms.pop(sm, None)

        word_tok_re = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü0-9]+")
        ci_by_first = {}
        for al_cf, (src_t, exp_t) in ci_terms.items():
            m_fw = word_tok_re.search(al_cf)
            if not m_fw:
                continue
            fw = m_fw.group(0)
            ci_by_first.setdefault(fw, []).append((al_cf, src_t, exp_t))

        cs_by_stem = {}
        for the_var, pair in cs_terms.items():
            parts = the_var.split(" ", 1)
            if len(parts) == 2:
                cs_by_stem[parts[1]] = pair

        return {
            "exact_self_mapped": exact_self_mapped,
            "ci_by_first": ci_by_first,
            "ci_first_set": frozenset(ci_by_first.keys()),
            "cs_by_stem": cs_by_stem,
        }

    @classmethod
    def scan_chapter(cls, orig_data: dict, tr_data: dict, glossary_dict: dict = None, glossary_qa_index: dict = None) -> dict:
        tr_paras = tr_data.get("paragraphs") or []
        orig_paras = orig_data.get("paragraphs") or []
        orig_clean = NovelScraperEngine.reflow_broken_sentences(orig_paras)
        engine = str(tr_data.get("engine") or "").strip()
        ch_num = orig_data.get("num") or tr_data.get("num")
        ch_title = tr_data.get("title") or orig_data.get("title") or f"Bölüm {ch_num}"

        issues = []
        issue_codes = []
        sample_snippet = ""
        sample_severity = 0
        severity = 0
        bad_para_map = {}

        orig_aligned = list(orig_clean)
        if orig_aligned and len(orig_aligned) == len(tr_paras) + 1:
            _ch_head_re = re.compile(r"^(?:bölüm|chapter|kısım|part|ep(?:isode)?)\s+\d+", re.IGNORECASE)
            if _ch_head_re.match(orig_aligned[0].strip()):
                orig_aligned = orig_aligned[1:]

        def _get_orig_para(p_idx):
            if 0 <= p_idx < len(orig_aligned):
                return str(orig_aligned[p_idx])
            if 0 <= p_idx < len(orig_paras):
                return str(orig_paras[p_idx])
            return ""

        def set_snippet(p_idx, text, sev):
            nonlocal sample_snippet, sample_severity
            if sev > sample_severity or not sample_snippet:
                prefix = f"[Paragraf {p_idx+1}]: " if p_idx >= 0 else ""
                sample_snippet = f"{prefix}{str(text).strip()[:200]}"
                sample_severity = sev

        def mark_bad_para(p_idx, code, text, sev):
            if p_idx < 0 or p_idx >= len(tr_paras):
                return
            prev = bad_para_map.get(p_idx)
            if prev is None or sev > prev[0]:
                bad_para_map[p_idx] = (sev, code, str(text))

        # Katman 1 — Noktasız (ASCII) Türkçe Bozulması Tespiti (Seviye 2)
        ascii_paras = []
        for idx, p in enumerate(tr_paras):
            is_ascii, ratio, kw_matches = cls.check_ascii_turkish_paragraph(p)
            if is_ascii:
                ascii_paras.append(idx + 1)
                set_snippet(idx, p, 2)
                mark_bad_para(idx, "ASCII_TURKISH", p, 2)

        if ascii_paras:
            issue_codes.append("ASCII_TURKISH")
            issues.append(f"Noktasız (ASCII) Türkçe: {len(ascii_paras)} paragrafta kodlama kaybı tespit edildi (örn: Paragraf {ascii_paras[0]}).")
            severity = max(severity, 2)

        # Katman 1.5 — Yabancı Alfabe Sızması Tespiti (Kiril, Arapça, CJK/Hangul - Seviye 2)
        foreign_script_paras = []
        for idx, p in enumerate(tr_paras):
            if p and cls.FOREIGN_SCRIPT_RE.search(str(p)):
                foreign_script_paras.append(idx + 1)
                set_snippet(idx, p, 2)
                mark_bad_para(idx, "FOREIGN_SCRIPT", p, 2)

        if foreign_script_paras:
            issue_codes.append("FOREIGN_SCRIPT")
            issues.append(f"Yabancı Alfabe Sızması (Kiril/Arapça/CJK): {len(foreign_script_paras)} paragrafta yabancı karakter tespit edildi (örn: Paragraf {foreign_script_paras[0]}).")
            severity = max(severity, 2)

        # Katman 2 — Eksik / Yarıda Kesilmiş Bölüm Tespiti (Seviye 2)
        orig_words = sum(len(p.split()) for p in orig_clean)
        tr_words = sum(len(p.split()) for p in tr_paras)
        is_truncated = False
        trunc_msg = ""
        if (len(orig_clean) >= 12 and orig_words >= 150) or orig_words >= 300:
            word_ratio = tr_words / max(1, orig_words)
            para_ratio = len(tr_paras) / max(1, len(orig_clean))
            if word_ratio < 0.45 or para_ratio < 0.48:
                is_truncated = True
                pct = int(min(word_ratio, para_ratio) * 100)
                trunc_msg = f"Eksik / Yarıda Kesilmiş Çeviri (%{pct} uzunluk: {tr_words}/{orig_words} kelime, {len(tr_paras)}/{len(orig_clean)} paragraf)."

        if is_truncated:
            issue_codes.append("TRUNCATED_CHAPTER")
            issues.append(trunc_msg)
            severity = max(severity, 2)
            set_snippet(-1, f"[Bölüm Özeti]: {trunc_msg}", 2)

        # Katman 2.5 — Paragraf İçi Kırık Satır / Parça Bozulması (\n kalıntısı - Seviye 2)
        newline_paras = []
        for idx, p in enumerate(tr_paras):
            if "\n" in p:
                newline_paras.append(idx + 1)
                set_snippet(idx, p, 2)
                mark_bad_para(idx, "PARTIAL_FALLBACK_OR_BROKEN_CHUNK", p, 2)

        if newline_paras:
            issue_codes.append("PARTIAL_FALLBACK_OR_BROKEN_CHUNK")
            issues.append(f"Paragraf İçi Kırık Satır / Parça Bozulması: {len(newline_paras)} paragrafta '\\n' satır bölünmesi tespit edildi (örn: Paragraf {newline_paras[0]}).")
            severity = max(severity, 2)

        # Katman 2.6 — Kayıp Paragraf / Ardışık Boş Virgül Dizisi & Ham Markdown/JSON Sızıntısı (Seviye 2)
        raw_json_comma_paras = []
        for idx, p in enumerate(tr_paras):
            p_str = str(p or "")
            if cls.EMPTY_COMMA_SEQ_RE.search(p_str) or cls.RAW_MARKDOWN_JSON_RE.search(p_str):
                raw_json_comma_paras.append(idx + 1)
                set_snippet(idx, p_str, 2)
                mark_bad_para(idx, "MISSING_PARA_OR_RAW_JSON", p_str, 2)

        if raw_json_comma_paras:
            issue_codes.append("MISSING_PARA_OR_RAW_JSON")
            issues.append(
                f"Kayıp Paragraf / Ham JSON veya Virgül Bozulması: {len(raw_json_comma_paras)} paragrafta "
                f"boş virgül dizisi veya ham markdown/JSON sızıntısı tespit edildi (örn: Paragraf {raw_json_comma_paras[0]})."
            )
            severity = max(severity, 2)

        # Katman 2.7 — Mükerrer Blok / Çift Basım & Sonsuz Döngü Tespiti (Seviye 2)
        _tok_re = re.compile(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+")
        para_tokens = []
        all_words = []
        word_para_idx = []
        for idx, p in enumerate(tr_paras):
            toks = _tok_re.findall(str(p or "").lower())
            para_tokens.append(toks)
            for tk in toks:
                all_words.append(tk)
                word_para_idx.append(idx)

        dup_para_indices = set()

        def _jaccard(s1, s2):
            if not s1 or not s2:
                return 0.0
            inter = len(s1 & s2)
            if inter == 0:
                return 0.0
            return inter / float(len(s1 | s2))

        # Yöntem A: 15 kelimelik kayan pencereler (adım=5); iki ardışık çakışmayan pencere (30 kelime) yüksek Jaccard (>=0.65)
        win_len = 15
        win_step = 5
        span_jump = win_len // win_step  # 3 (ardışık pencere başlangıcı = start + 15)
        if len(all_words) >= win_len * 4:
            win_starts = list(range(0, len(all_words) - win_len + 1, win_step))
            win_sets = [set(all_words[ws:ws + win_len]) for ws in win_starts]
            inv_idx = collections.defaultdict(list)
            for w_i, w_set in enumerate(win_sets):
                if len(w_set) < 4:
                    continue
                anchors = [w for w in w_set if len(w) >= 4] or list(w_set)
                for tok in anchors:
                    inv_idx[tok].append(w_i)
            max_df = max(8, int(len(win_sets) * 0.35))
            n_wins = len(win_sets)
            checked_pairs = set()
            for i in range(n_wins - span_jump):
                if len(win_sets[i]) < 4 or len(win_sets[i + span_jump]) < 4:
                    continue
                anchors_i = [w for w in win_sets[i] if len(w) >= 4] or list(win_sets[i])
                cand_hits = set()
                for tok in anchors_i:
                    post = inv_idx.get(tok, [])
                    if len(post) <= max_df:
                        for j in post:
                            if j >= i + (span_jump * 2):
                                cand_hits.add(j)
                for j in cand_hits:
                    if j + span_jump >= n_wins:
                        continue
                    pair_key = (i, j)
                    if pair_key in checked_pairs:
                        continue
                    checked_pairs.add(pair_key)
                    if _jaccard(win_sets[i], win_sets[j]) >= 0.65 and _jaccard(win_sets[i + span_jump], win_sets[j + span_jump]) >= 0.65:
                        dup_w_start = win_starts[j]
                        dup_w_end = min(len(all_words), win_starts[j + span_jump] + win_len)
                        for w_pos in range(dup_w_start, dup_w_end):
                            dup_para_indices.add(word_para_idx[w_pos])

        # Yöntem B: 3+ ardışık paragraftan oluşan (>=20 kelime) mükerrer bloklar
        n_tr_p = len(para_tokens)
        if n_tr_p >= 6:
            para_sets = [set(toks) for toks in para_tokens]
            for p_i in range(n_tr_p - 5):
                if sum(len(para_tokens[p_i + k]) for k in range(3)) < 20:
                    continue
                if not all(len(para_sets[p_i + k]) >= 3 for k in range(3)):
                    continue
                for p_j in range(p_i + 3, n_tr_p - 2):
                    if all(
                        len(para_sets[p_j + k]) >= 3 and _jaccard(para_sets[p_i + k], para_sets[p_j + k]) >= 0.65
                        for k in range(3)
                    ):
                        for k in range(3):
                            dup_para_indices.add(p_j + k)

        if dup_para_indices:
            sorted_dup = sorted(dup_para_indices)
            for p_idx in sorted_dup:
                mark_bad_para(p_idx, "DUPLICATE_BLOCK_OR_LOOP", tr_paras[p_idx], 2)
            set_snippet(sorted_dup[0], tr_paras[sorted_dup[0]], 2)
            issue_codes.append("DUPLICATE_BLOCK_OR_LOOP")
            issues.append(
                f"Mükerrer Blok / Çift Basım veya Döngü: {len(sorted_dup)} paragrafta tekrar eden blok tespit edildi "
                f"(örn: Paragraf {sorted_dup[0] + 1})."
            )
            severity = max(severity, 2)

        # Katman 3 — İngilizce Sızıntı, Bozuk Sözlük Yer Tutucusu ve Kısmi / Tam Fallback Tespiti (Seviye 2)
        if engine and "gemini" not in engine.lower():
            issue_codes.append("FALLBACK_ENGINE")
            issues.append(f"Fallback / API Dışı Çeviri Motoru: {engine}")
            severity = max(severity, 2)
            set_snippet(-1, f"[Motor]: {engine}", 2)

        # Kısmi Fallback: Nokta/soru işaretinden sonra küçük harfle başlayan kopuk cümleler veya motamot kalıplar
        partial_fallback_motamot_re = re.compile(
            r"(?-i:\b[Pp]apaz\s+[Mm]i\b)|\b(Büyücü'dir|Kilisesi'sinden|iki elinizle çatallayın|daha önce görüldü\.|Kapıyı çalın! Kapıyı çalın!)\b",
            re.IGNORECASE
        )
        broken_case_paras = []
        for idx, p in enumerate(tr_paras):
            temp = re.sub(r"\b(vb|vs|dr|av|sn|prof|doç|sf|bkz|ör)\.\s*", " ", p, flags=re.IGNORECASE)
            temp = re.sub(r"\.{2,}\s*", " ", temp)
            temp = re.sub(r"\b\d+\.\s+", " ", temp)
            temp = re.sub(r"[!?]+[\"'”’»]?\s+(?:diye|dedi|sordu|mırıldandı|düşündü|içinden\s+geçirdi)\b", " ", temp)
            if re.search(r"[.!?]\s+[a-zçğıöşü]{2,}", temp):
                broken_case_paras.append(idx + 1)
                set_snippet(idx, p, 2)

        motamot_paras = []
        for idx, p in enumerate(tr_paras):
            if partial_fallback_motamot_re.search(p):
                motamot_paras.append(idx)
                set_snippet(idx, p, 2)

        if len(broken_case_paras) >= 2:
            for p_num in broken_case_paras:
                mark_bad_para(p_num - 1, "PARTIAL_FALLBACK_ENGINE", tr_paras[p_num - 1], 2)
        for p_idx in motamot_paras:
            mark_bad_para(p_idx, "PARTIAL_FALLBACK_ENGINE", tr_paras[p_idx], 2)

        if len(broken_case_paras) >= 2 or motamot_paras:
            if "PARTIAL_FALLBACK_ENGINE" not in issue_codes:
                issue_codes.append("PARTIAL_FALLBACK_ENGINE")
                reasons = []
                if len(broken_case_paras) >= 2:
                    reasons.append(f"{len(broken_case_paras)} paragrafta nokta sonrası küçük harf kopukluğu")
                if motamot_paras:
                    reasons.append("motamot makine çevirisi kalıbı")
                issues.append(f"Kısmi Fallback / Makine Çevirisi Tespit Edildi ({', '.join(reasons)} - Bölümün bir parçası Google Translate ile çevrilmiş).")
                severity = max(severity, 2)

        eng_leak_paras = []
        has_placeholder = False
        for idx, p in enumerate(tr_paras):
            words = p.split()
            is_eng_p = False
            if len(words) >= 12:
                ld = NovelTranslationEngine.detect_language(p)
                if ld.get("code") == "en":
                    eng_leak_paras.append(idx + 1)
                    set_snippet(idx, p, 2)
                    mark_bad_para(idx, "ENGLISH_LEAK", p, 2)
                    is_eng_p = True
            if re.search(r"ZXGLOSS|__GL[A-Z0-9_]+|\[\[GLOSSARY_", p):
                has_placeholder = True
                set_snippet(idx, p, 2)
                if not is_eng_p:
                    mark_bad_para(idx, "ENGLISH_LEAK", p, 2)

        if eng_leak_paras:
            issue_codes.append("ENGLISH_LEAK")
            issues.append(f"Çevrilmemiş İngilizce: {len(eng_leak_paras)} paragraf tam İngilizce kalmış (örn: Paragraf {eng_leak_paras[0]}).")
            severity = max(severity, 2)

        if has_placeholder:
            if "ENGLISH_LEAK" not in issue_codes:
                issue_codes.append("ENGLISH_LEAK")
            issues.append("Bozuk Sözlük Yer Tutucusu (ZXGLOSS kalıntısı).")
            severity = max(severity, 2)

        # Katman 4 — Ek Uyumu, Kesme İşareti ve Lore Terim Denetimi (Seviye 1)
        morph_lore_count = 0
        for idx, p in enumerate(tr_paras):
            p_healed = cls._heal_text(p)
            if p_healed != p:
                morph_lore_count += 1
                set_snippet(idx, p, 1)
                mark_bad_para(idx, "MORPHOLOGY_AND_LORE", p, 1)

        if morph_lore_count > 0:
            issue_codes.append("MORPHOLOGY_AND_LORE")
            issues.append(f"Ek Uyumu & Terim Hatası: {morph_lore_count} paragrafta otomatik onarılabilir ek/kesme/terim hatası (Bay K'ın, Aurore'un, 5. Dizi vb.).")
            severity = max(severity, 1)

        # Katman 5 — Kırık Satır ve Site Navigasyon Çöpü / Altbilgi Kalıntısı Denetimi (Seviye 1)
        junk_lines = 0
        footer_residual_count = 0
        tail_start = max(0, len(tr_paras) - 3)
        for idx, p in enumerate(tr_paras):
            p_str = str(p or "").strip()
            if NovelScraperEngine.is_junk_line(p_str):
                junk_lines += 1
                set_snippet(idx, p_str, 1)
                mark_bad_para(idx, "BROKEN_LINES_OR_JUNK", p_str, 1)
            elif idx >= tail_start and cls.strip_site_footer_residual(p_str) != p_str:
                footer_residual_count += 1
                set_snippet(idx, p_str, 1)
                mark_bad_para(idx, "BROKEN_LINES_OR_JUNK", p_str, 1)

        reflowed = NovelScraperEngine.reflow_broken_sentences(tr_paras)
        broken_lines = len(reflowed) != len(tr_paras)
        if junk_lines > 0 or footer_residual_count > 0 or broken_lines:
            issue_codes.append("BROKEN_LINES_OR_JUNK")
            j_parts = []
            if junk_lines: j_parts.append(f"{junk_lines} navigasyon çöpü satırı")
            if footer_residual_count: j_parts.append(f"{footer_residual_count} son paragrafta site altbilgisi kalıntısı")
            if broken_lines: j_parts.append("kırık satır reflow birleştirme ihtiyacı")
            issues.append(f"Kırık Satır & Çöp: {', '.join(j_parts)}.")
            severity = max(severity, 1)

        # Katman 6 — Anlamsız Harf Tekrarı (6+ aynı harf), Klavye Rastgeleliği (Smash) ve Bozuk Metin Tespiti (Seviye 2)
        corrupted_paras = []
        allowed_interj = re.compile(
            r"^(?:[mM]{1,5}|[tT][ıiIİ]?[sS]{1,5}|[sSşŞ]+[hH]*|[sS][hH]{1,5}|[aA]{1,5}|[aA]+[hH]+|[oO]{1,5}|[oO]+[hH]+|"
            r"[eE]{1,5}|[eE]+[hH]+|[uUüÜ]+[fF]*|[uU][gG][hH]{1,5}|[tT][cC][hH]{1,5}|[hH][mM][pP][hH]{1,4}|"
            r"[hH][ıiIİuU]?[mM]{1,5}|[zZ]{1,5}|[bB][rR]{1,5}|[gG][rR]{1,5}|[pP][fF]{1,5}[tT]?|"
            r"[pP][sS]{1,5}[tT]?|[bB][zZ]{1,5}|[fF][sS]{1,5})$",
            re.IGNORECASE
        )
        censored_mask_re = re.compile(r"^(?:[xX]{4,}|\*{4,})$")
        smash_re = re.compile(r"(asdf|qwer|zxcv|jklş|fdsa)", re.IGNORECASE)
        consonant_cluster_re = re.compile(r"\b[bcçdfgğhjklmnprsştvyzqxwBCÇDFGĞHJKLMNPRSŞTVYZQXW]{5,}\b")
        raw_code_re = re.compile(r"\{\s*\"paragraphs\"|<\/p>|<\/div>")

        for idx, p in enumerate(tr_paras):
            has_corrupt = False
            words = p.split()
            orig_p_lower = _get_orig_para(idx).lower()
            # 1. 6+ kesintisiz harf tekrarı (kesme işareti ve tire parçaları ayrı incelenir; ünlemler, sansür maskeleri ve kaynak metindeki eşleşmeler muaftır)
            for w in words:
                sub_parts = re.split(r"['’‘\-]+", w)
                for part in sub_parts:
                    raw_tok = part.strip(".,;:!?\"'()[]{}«»“”‘’")
                    clean_w = re.sub(r"[^\w]", "", part)
                    if censored_mask_re.match(raw_tok) or (clean_w and censored_mask_re.match(clean_w)):
                        continue
                    if not clean_w:
                        continue
                    m_rep = re.search(r"([A-Za-zçğıöşüÇĞİÖŞÜ])\1{5,}", clean_w)
                    if m_rep:
                        if m_rep.group(0).lower() in orig_p_lower or clean_w.lower() in orig_p_lower:
                            continue
                        if not allowed_interj.match(clean_w):
                            has_corrupt = True
                            break
                if has_corrupt:
                    break

            # 2. Klavye rastgeleliği (asdf, jklş, 5+ sessiz harf kümesi - ünlemler, maskeler ve orijinal metin kalıpları hariç)
            if not has_corrupt:
                if smash_re.search(p):
                    has_corrupt = True
                else:
                    for w in words:
                        sub_parts = re.split(r"['’‘\-]+", w)
                        for part in sub_parts:
                            raw_tok = part.strip(".,;:!?\"'()[]{}«»“”‘’")
                            clean_w = re.sub(r"[^\w]", "", part)
                            if censored_mask_re.match(raw_tok) or (clean_w and censored_mask_re.match(clean_w)):
                                continue
                            if not clean_w:
                                continue
                            if consonant_cluster_re.search(clean_w) and not allowed_interj.match(clean_w):
                                if clean_w.lower() in orig_p_lower:
                                    continue
                                has_corrupt = True
                                break
                        if has_corrupt:
                            break

            # 3. Aşırı uzun anlamsız kelime (len > 30, URL, maskeler ve kaynak metin kelimeleri hariç)
            if not has_corrupt:
                for w in words:
                    raw_w = w.strip(".,;:!?\"'()[]{}«»“”‘’")
                    if censored_mask_re.match(raw_w):
                        continue
                    if len(w) > 30 and not w.startswith(("http://", "https://", "ftp://")):
                        if raw_w.lower() in orig_p_lower:
                            continue
                        has_corrupt = True
                        break

            # 4. Kırık karakter veya JSON/HTML kalıntısı
            if not has_corrupt:
                if "\ufffd" in p or raw_code_re.search(p):
                    has_corrupt = True

            if has_corrupt:
                corrupted_paras.append(idx + 1)
                set_snippet(idx, p, 2)
                mark_bad_para(idx, "CORRUPTED_TEXT_OR_GIBBERISH", p, 2)

        if corrupted_paras:
            issue_codes.append("CORRUPTED_TEXT_OR_GIBBERISH")
            issues.append(f"Anlamsız Metin / Harf Tekrarı Bozulması: {len(corrupted_paras)} paragrafta tespit edildi (örn: Paragraf {corrupted_paras[0]}).")
            severity = max(severity, 2)

        # Katman 7 — Çevrilmemiş Unvan / Yarı İngilizce Terim & Sözlük Uyumsuzluğu Tespiti (Seviye 1, Hızlı Birleşik Regex)
        untrans_title_re = re.compile(
            r"\bThe\s+(?:Chariot|Fool|World|Star|Sun|Moon|Magician|Justice|Judgment|Judgement|"
            r"Hermit|Hanged\s+Man|Emperor|Empress|Tower|Devil|Temperance|Lovers|Strength|"
            r"Wheel\s+of\s+Fortune|High\s+Priestess|Hierophant|Death)\b"
        )
        semi_en_term_re = re.compile(
            r"\b(?:Sequence\s+\d+|[A-Z][a-z]+\s+(?:Potion|Pathway|Charm))\b"
        )

        g_idx = glossary_qa_index
        if g_idx is None and isinstance(glossary_dict, dict) and glossary_dict:
            g_idx = cls._build_glossary_qa_index(glossary_dict)
        exact_self_mapped = (g_idx or {}).get("exact_self_mapped") or set()
        ci_by_first = (g_idx or {}).get("ci_by_first") or {}
        ci_first_set = (g_idx or {}).get("ci_first_set") or frozenset()
        cs_by_stem = (g_idx or {}).get("cs_by_stem") or {}

        # Bölüm düzeyinde O(1) token kesişimi ile ultra hızlı ön-eleme
        chapter_joined = "\n".join(str(p or "") for p in tr_paras)
        has_title_hit = ("The " in chapter_joined) and bool(untrans_title_re.search(chapter_joined))
        has_semi_hit = bool(semi_en_term_re.search(chapter_joined))

        # Sadece bölümde ilk kelimesi gerçekten geçen sözlük adaylarını daralt
        active_ci_candidates = []
        if ci_first_set:
            ch_low = chapter_joined.casefold()
            ch_words = set(re.findall(r"[a-zçğıöşü0-9]+", ch_low))
            hit_fws = ch_words & ci_first_set
            for fw in hit_fws:
                for al_cf, src_t, exp_t in ci_by_first[fw]:
                    if al_cf in ch_low:
                        active_ci_candidates.append((al_cf, src_t, exp_t, re.compile(rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9]){re.escape(al_cf)}(?![A-Za-zÇĞİÖŞÜçğıöşü0-9])")))

        active_cs_candidates = []
        if cs_by_stem and "The " in chapter_joined:
            for m_the in re.finditer(r"\bThe\s+([A-Z][a-zA-Z0-9]+)\b", chapter_joined):
                pair = cs_by_stem.get(m_the.group(1))
                if pair:
                    active_cs_candidates.append((pair[0], pair[1]))

        untrans_paras = []
        untrans_examples = []
        if has_title_hit or has_semi_hit or active_ci_candidates or active_cs_candidates:
            for idx, p in enumerate(tr_paras):
                p_str = str(p or "")
                if not p_str:
                    continue
                found_note = None

                if has_title_hit and "The " in p_str:
                    m_title = untrans_title_re.search(p_str)
                    if m_title and m_title.group(0).casefold() not in exact_self_mapped:
                        found_note = f"'{m_title.group(0)}'"

                if not found_note and has_semi_hit:
                    m_semi = semi_en_term_re.search(p_str)
                    if m_semi and m_semi.group(0).casefold() not in exact_self_mapped:
                        found_note = f"'{m_semi.group(0)}'"

                if not found_note and active_cs_candidates and "The " in p_str:
                    for the_var, exp_tr in active_cs_candidates:
                        if the_var in p_str:
                            found_note = f"'{the_var}' → beklenen '{exp_tr}'"
                            break

                if not found_note and active_ci_candidates:
                    p_low = p_str.casefold()
                    for al_cf, src_t, exp_t, pat in active_ci_candidates:
                        if al_cf in p_low and pat.search(p_low):
                            found_note = f"'{src_t}' → beklenen '{exp_t}'"
                            break

                if found_note:
                    untrans_paras.append(idx + 1)
                    if len(untrans_examples) < 3:
                        untrans_examples.append(f"{found_note} (Paragraf {idx + 1})")
                    set_snippet(idx, p_str, 1)
                    mark_bad_para(idx, "UNTRANSLATED_TERM_OR_GLOSSARY_MISMATCH", p_str, 1)

        if untrans_paras:
            issue_codes.append("UNTRANSLATED_TERM_OR_GLOSSARY_MISMATCH")
            ex_txt = ", ".join(untrans_examples)
            issues.append(f"Çevrilmemiş Unvan / Sözlük Uyumsuzluğu: {len(untrans_paras)} paragrafta tespit edildi (örn: {ex_txt}).")
            severity = max(severity, 1)

        is_clean = (len(issues) == 0)
        final_snippet = sample_snippet
        if not final_snippet and tr_paras:
            final_snippet = f"[Paragraf 1]: {tr_paras[0][:200]}"

        bad_paragraphs = [
            {
                "idx": p_idx,
                "code": info[1],
                "severity": info[0],
                "tr_text": info[2],
                "orig_text": _get_orig_para(p_idx)
            }
            for p_idx, info in sorted(bad_para_map.items())
        ]
        bad_paragraph_indices = [b["idx"] for b in bad_paragraphs]

        return {
            "num": ch_num,
            "title": ch_title,
            "is_clean": is_clean,
            "severity": severity,
            "issues": issues,
            "issue_codes": issue_codes,
            "bad_paragraphs": bad_paragraphs,
            "bad_paragraph_indices": bad_paragraph_indices,
            "sample_snippet": final_snippet,
            "tr_paras_count": len(tr_paras),
            "orig_paras_count": len(orig_clean),
            "tr_words": tr_words,
            "orig_words": orig_words,
            "engine": engine
        }

    @classmethod
    def auto_heal_chapter(cls, tr_data: dict, glossary_qa_index: dict = None) -> tuple:
        old_paras = list(tr_data.get("paragraphs") or [])
        old_title = str(tr_data.get("title") or "")

        # 0. Paragraf içi kırık \n, stringified list ve temizlik (0 kotayla tek tıkla onarım)
        normalized_paras = []
        fixes_count = 0
        for p in old_paras:
            s_p = str(p).strip()
            if (s_p.startswith("['") or s_p.startswith('["')) and (s_p.endswith("']") or s_p.endswith('"]')):
                try:
                    import ast
                    parsed = ast.literal_eval(s_p)
                    if isinstance(parsed, (list, tuple)):
                        for sub in parsed:
                            clean_sub = re.sub(r"\s*\n+\s*", " ", str(sub)).strip()
                            if clean_sub:
                                normalized_paras.append(clean_sub)
                        fixes_count += 1
                        continue
                except Exception:
                    pass
            clean_p = re.sub(r"\s*\n+\s*", " ", s_p).strip()
            if clean_p != s_p:
                fixes_count += 1
            if clean_p:
                normalized_paras.append(clean_p)

        # 1. Navigasyon çöplerini temizle
        cleaned_paras = [p for p in normalized_paras if str(p).strip() and not NovelScraperEngine.is_junk_line(p)]
        if len(cleaned_paras) != len(normalized_paras):
            fixes_count += abs(len(cleaned_paras) - len(normalized_paras))

        # 2. Kırık satırları birleştir (reflow)
        reflowed = NovelScraperEngine.reflow_broken_sentences(cleaned_paras)

        # 3. Terim ve morfoloji düzeltmeleri
        healed_paras = []
        fixes_count = 0
        if len(reflowed) != len(old_paras) or reflowed != old_paras:
            fixes_count += abs(len(reflowed) - len(old_paras)) + 1

        # Sözlük / Katman 7 otomatik onarım adaylarını bölüm bazında O(1) daralt
        g_idx = glossary_qa_index or {}
        ci_by_first = g_idx.get("ci_by_first") or {}
        ci_first_set = g_idx.get("ci_first_set") or frozenset()
        cs_by_stem = g_idx.get("cs_by_stem") or {}

        heal_joined = "\n".join(str(p or "") for p in reflowed)
        active_ci_heal = []
        if ci_first_set:
            h_low = heal_joined.casefold()
            h_words = set(re.findall(r"[a-zçğıöşü0-9]+", h_low))
            for fw in (h_words & ci_first_set):
                for al_cf, src_t, exp_t in ci_by_first[fw]:
                    if al_cf in h_low:
                        active_ci_heal.append((
                            al_cf,
                            exp_t,
                            re.compile(rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9]){re.escape(src_t)}(?![A-Za-zÇĞİÖŞÜçğıöşü0-9])", re.IGNORECASE),
                        ))
            active_ci_heal.sort(key=lambda x: len(x[0]), reverse=True)

        active_cs_heal = []
        if cs_by_stem and "The " in heal_joined:
            seen_the = set()
            for m_the in re.finditer(r"\bThe\s+([A-Z][a-zA-Z0-9]+)\b", heal_joined):
                pair = cs_by_stem.get(m_the.group(1))
                if pair and pair[0] not in seen_the:
                    seen_the.add(pair[0])
                    active_cs_heal.append((
                        pair[0],
                        pair[1],
                        re.compile(rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9]){re.escape(pair[0])}(?![A-Za-zÇĞİÖŞÜçğıöşü0-9])"),
                    ))

        seq_num_re = re.compile(r"\bSequence\s+(\d+)\b")

        def _apply_katman7_heal(txt: str) -> str:
            cur = txt
            if "Sequence " in cur:
                cur = seq_num_re.sub(r"\1. Sıra", cur)
            if active_cs_heal and "The " in cur:
                for the_var, exp_t, pat in active_cs_heal:
                    if the_var in cur:
                        cur = pat.sub(lambda _: exp_t, cur)
            if active_ci_heal:
                cur_low = cur.casefold()
                for al_cf, exp_t, pat in active_ci_heal:
                    if al_cf in cur_low:
                        cur = pat.sub(lambda _: exp_t, cur)
                        cur_low = cur.casefold()
            return cur

        for p in reflowed:
            p_new = cls._heal_text(p)
            p_k7 = _apply_katman7_heal(p_new)
            if p_k7 != p_new:
                p_new = cls._heal_text(p_k7)
            if p_new != p:
                fixes_count += 1
            healed_paras.append(p_new)

        # 3.5 Son 3 paragrafta site navigasyon/altbilgi kalıntısı temizliği (tam altbilgiyse silinir)
        tail_heal_start = max(0, len(healed_paras) - 3)
        tail_cleaned_paras = []
        for idx_h, p in enumerate(healed_paras):
            if idx_h >= tail_heal_start:
                p_cleaned = cls.strip_site_footer_residual(p)
                if p_cleaned != str(p).strip():
                    fixes_count += 1
                if p_cleaned:
                    tail_cleaned_paras.append(p_cleaned)
            else:
                tail_cleaned_paras.append(p)
        healed_paras = tail_cleaned_paras

        # 4. Son kontrol: Çöp ve kırık satır reflow birleştirme
        final_paras = [p for p in healed_paras if str(p).strip() and not NovelScraperEngine.is_junk_line(p)]
        final_paras = NovelScraperEngine.reflow_broken_sentences(final_paras)
        if len(final_paras) != len(healed_paras) or final_paras != healed_paras:
            fixes_count += 1

        healed_title = cls._heal_text(old_title)
        if healed_title != old_title:
            fixes_count += 1

        if final_paras != old_paras or healed_title != old_title:
            fixes_count = max(1, fixes_count)

        new_tr_data = dict(tr_data)
        new_tr_data["title"] = healed_title
        new_tr_data["paragraphs"] = final_paras
        new_tr_data["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in final_paras)
        new_tr_data["word_count"] = sum(len(p.split()) for p in final_paras)
        new_tr_data["ts"] = time.time()

        return new_tr_data, fixes_count

    @classmethod
    def scan_novel(cls, ndir: str, target_lang="tr") -> dict:
        ch_dir = os.path.join(ndir, "chapters")
        if not os.path.isdir(ch_dir):
            return {
                "success": False,
                "error": "Bölüm klasörü bulunamadı.",
                "total_translated": 0,
                "clean_chapters_count": 0,
                "level1_auto_fixable_count": 0,
                "level2_retranslate_count": 0,
                "level1_chapters": [],
                "level2_chapters": [],
                "all_reports": []
            }

        idx_fp = os.path.join(ndir, "chapters_index.json")
        idx_map = {}
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    for ch in json.load(f):
                        if isinstance(ch, dict) and "num" in ch:
                            idx_map[str(ch["num"])] = ch
            except Exception:
                pass

        all_files = os.listdir(ch_dir)
        orig_files = [f for f in all_files if f.startswith("ch_") and not f.endswith("_TR.json") and not f.endswith("_EN.json") and f.endswith(".json")]
        if not orig_files:
            orig_files = [f for f in all_files if f.startswith("chapter_") and not f.endswith("_TR.json") and not f.endswith("_EN.json") and f.endswith(".json")]

        for c_num_str, c_info in idx_map.items():
            cfn = c_info.get("file_name")
            if cfn and cfn not in orig_files and os.path.isfile(os.path.join(ch_dir, cfn)):
                orig_files.append(cfn)

        orig_files.sort(key=lambda x: int(re.findall(r"\d+", x)[0]) if re.findall(r"\d+", x) else 999999)

        novel_glossary = {}
        gloss_fp = os.path.join(ndir, "glossary.json")
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as gf:
                    g_raw = json.load(gf)
                    if isinstance(g_raw, dict):
                        novel_glossary = g_raw
            except Exception:
                novel_glossary = {}

        novel_glossary_qa_index = cls._build_glossary_qa_index(novel_glossary)

        total_translated = 0
        clean_chapters = []
        level1_chapters = []
        level2_chapters = []
        all_reports = []

        for fn in orig_files:
            fp = os.path.join(ch_dir, fn)
            nums = re.findall(r"\d+", fn)
            fallback_num = int(nums[0]) if nums else 0

            orig_data = None
            orig_corrupt = False
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    orig_data = json.load(f)
            except Exception:
                orig_corrupt = True

            c_num = (orig_data.get("num") if orig_data else None) or fallback_num
            ch_info = idx_map.get(str(c_num)) or {}
            saved_langs = ch_info.get("saved_langs") or []
            is_recorded_translated = target_lang in saved_langs or "tr" in saved_langs

            base_no_ext = os.path.splitext(fn)[0]
            tr_cand_fp = os.path.join(ch_dir, f"{base_no_ext}_{target_lang.upper()}.json")
            disk_tr = None
            disk_tr_corrupt = False

            if os.path.isfile(tr_cand_fp):
                try:
                    with open(tr_cand_fp, "r", encoding="utf-8") as tf:
                        disk_tr = json.load(tf)
                except Exception:
                    disk_tr_corrupt = True

            # 1. Kritik JSON Bozulması Tespiti (Seviye 2)
            if orig_corrupt:
                total_translated += 1
                report = {
                    "num": c_num,
                    "title": f"Bölüm {c_num} (Bozuk Dosya)",
                    "is_clean": False,
                    "severity": 2,
                    "issues": [f"Kritik Dosya / JSON Bozulması: '{fn}' dosyası okunamıyor veya bozulmuş."],
                    "issue_codes": ["CORRUPTED_JSON"],
                    "bad_paragraphs": [],
                    "bad_paragraph_indices": [],
                    "sample_snippet": "Dosya okunamıyor (JSONDecodeError)",
                    "tr_paras_count": 0,
                    "orig_paras_count": 0,
                    "tr_words": 0,
                    "orig_words": 0,
                    "engine": "unknown",
                    "file_name": fn
                }
                all_reports.append(report)
                level2_chapters.append(report)
                continue

            if disk_tr_corrupt:
                total_translated += 1
                report = {
                    "num": c_num,
                    "title": orig_data.get("title") or f"Bölüm {c_num}",
                    "is_clean": False,
                    "severity": 2,
                    "issues": [f"Kritik Çeviri Dosyası Bozulması: '{os.path.basename(tr_cand_fp)}' çeviri dosyası bozulmuş."],
                    "issue_codes": ["CORRUPTED_TR_JSON"],
                    "bad_paragraphs": [],
                    "bad_paragraph_indices": [],
                    "sample_snippet": "Çeviri dosyası okunamıyor (JSONDecodeError)",
                    "tr_paras_count": 0,
                    "orig_paras_count": len(orig_data.get("paragraphs") or []),
                    "tr_words": 0,
                    "orig_words": sum(len(p.split()) for p in (orig_data.get("paragraphs") or [])),
                    "engine": "unknown",
                    "file_name": fn
                }
                all_reports.append(report)
                level2_chapters.append(report)
                continue

            translations = orig_data.get("translations") or {}
            embedded_tr = translations.get(target_lang)

            # Dosya Değiştirilme Zamanı (mtime) ile en güncel çeviriyi seç
            tr_data = None
            if disk_tr and embedded_tr:
                try:
                    d_mtime = os.path.getmtime(tr_cand_fp)
                    o_mtime = os.path.getmtime(fp)
                    tr_data = disk_tr if d_mtime >= o_mtime else embedded_tr
                except Exception:
                    tr_data = disk_tr
            else:
                tr_data = disk_tr or embedded_tr

            if not tr_data or not tr_data.get("paragraphs"):
                if is_recorded_translated:
                    total_translated += 1
                    report = {
                        "num": c_num,
                        "title": orig_data.get("title") or f"Bölüm {c_num}",
                        "is_clean": False,
                        "severity": 2,
                        "issues": ["Kayıtlı Çeviri Eksik: Bölüm çevrilmiş olarak işaretlenmiş fakat paragraf metinleri boş veya silinmiş."],
                        "issue_codes": ["EMPTY_OR_MISSING_TRANSLATION"],
                        "bad_paragraphs": [],
                        "bad_paragraph_indices": [],
                        "sample_snippet": "Çeviri paragrafları boş",
                        "tr_paras_count": 0,
                        "orig_paras_count": len(orig_data.get("paragraphs") or []),
                        "tr_words": 0,
                        "orig_words": sum(len(p.split()) for p in (orig_data.get("paragraphs") or [])),
                        "engine": "unknown",
                        "file_name": fn
                    }
                    all_reports.append(report)
                    level2_chapters.append(report)
                continue

            total_translated += 1
            report = cls.scan_chapter(orig_data, tr_data, glossary_qa_index=novel_glossary_qa_index)

            # Hem disk_tr hem embedded_tr varsa ve paragrafları farklıysa, ikisini de tara ve daha yüksek hatayı al
            if disk_tr and embedded_tr and disk_tr.get("paragraphs") != embedded_tr.get("paragraphs"):
                alt_report = cls.scan_chapter(orig_data, embedded_tr if tr_data is disk_tr else disk_tr, glossary_qa_index=novel_glossary_qa_index)
                if alt_report["severity"] > report["severity"]:
                    other_report = report
                    report = alt_report
                else:
                    other_report = alt_report
                for isc in other_report.get("issue_codes", []):
                    if isc not in report["issue_codes"]:
                        report["issue_codes"].append(isc)
                for ism in other_report.get("issues", []):
                    if ism not in report["issues"]:
                        report["issues"].append(ism)
                merged_bad = {b["idx"]: b for b in (report.get("bad_paragraphs") or [])}
                for b in (other_report.get("bad_paragraphs") or []):
                    cur_b = merged_bad.get(b["idx"])
                    if cur_b is None or b.get("severity", 0) > cur_b.get("severity", 0):
                        merged_bad[b["idx"]] = b
                report["bad_paragraphs"] = [merged_bad[k] for k in sorted(merged_bad)]
                report["bad_paragraph_indices"] = [b["idx"] for b in report["bad_paragraphs"]]
                report["is_clean"] = (len(report["issues"]) == 0)

            report["file_name"] = fn
            report["num"] = c_num
            all_reports.append(report)

            if report["severity"] == 2:
                level2_chapters.append(report)
            elif report["severity"] == 1:
                level1_chapters.append(report)
            else:
                clean_chapters.append(report)

        return {
            "success": True,
            "total_translated": total_translated,
            "clean_chapters_count": len(clean_chapters),
            "level1_auto_fixable_count": len(level1_chapters),
            "level2_retranslate_count": len(level2_chapters),
            "level1_chapters": level1_chapters,
            "level2_chapters": level2_chapters,
            "all_reports": all_reports
        }

    @classmethod
    def auto_heal_novel(cls, ndir: str, target_lang="tr") -> dict:
        ch_dir = os.path.join(ndir, "chapters")
        if not os.path.isdir(ch_dir):
            return {"success": False, "error": "Bölüm klasörü bulunamadı."}

        novel_glossary = {}
        gloss_fp = os.path.join(ndir, "glossary.json")
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as gf:
                    g_raw = json.load(gf)
                    if isinstance(g_raw, dict):
                        novel_glossary = g_raw
            except Exception:
                novel_glossary = {}
        novel_glossary_qa_index = cls._build_glossary_qa_index(novel_glossary)

        all_files = os.listdir(ch_dir)
        orig_files = [f for f in all_files if f.startswith("ch_") and not f.endswith("_TR.json") and not f.endswith("_EN.json") and f.endswith(".json")]
        if not orig_files:
            orig_files = [f for f in all_files if f.startswith("chapter_") and not f.endswith("_TR.json") and not f.endswith("_EN.json") and f.endswith(".json")]

        idx_fp = os.path.join(ndir, "chapters_index.json")
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    for ch in json.load(f):
                        cfn = ch.get("file_name") if isinstance(ch, dict) else None
                        if cfn and cfn not in orig_files and os.path.isfile(os.path.join(ch_dir, cfn)):
                            orig_files.append(cfn)
            except Exception:
                pass

        healed_count = 0
        total_fixes = 0

        for fn in orig_files:
            fp = os.path.join(ch_dir, fn)
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    orig_data = json.load(f)
            except Exception:
                continue

            translations = orig_data.get("translations") or {}
            tr_data = translations.get(target_lang)

            base_no_ext = os.path.splitext(fn)[0]
            tr_cand_fp = os.path.join(ch_dir, f"{base_no_ext}_{target_lang.upper()}.json")
            disk_tr = None
            if os.path.isfile(tr_cand_fp):
                try:
                    with open(tr_cand_fp, "r", encoding="utf-8") as tf:
                        disk_tr = json.load(tf)
                except Exception:
                    pass

            target_tr_data = None
            if disk_tr and tr_data:
                try:
                    d_mtime = os.path.getmtime(tr_cand_fp)
                    o_mtime = os.path.getmtime(fp)
                    target_tr_data = disk_tr if d_mtime >= o_mtime else tr_data
                except Exception:
                    d_ts = float(disk_tr.get("ts", 0) or 0)
                    t_ts = float(tr_data.get("ts", 0) or 0)
                    target_tr_data = disk_tr if d_ts >= t_ts else tr_data
            else:
                target_tr_data = disk_tr or tr_data

            if not target_tr_data or not target_tr_data.get("paragraphs"):
                continue

            healed_obj, fixes = cls.auto_heal_chapter(target_tr_data, glossary_qa_index=novel_glossary_qa_index)
            need_sync = bool(
                disk_tr and tr_data and disk_tr.get("paragraphs") != tr_data.get("paragraphs")
            ) or (os.path.isfile(tr_cand_fp) and tr_data is None) or (tr_data is not None and not os.path.isfile(tr_cand_fp))
            if fixes > 0 or need_sync:
                if fixes > 0:
                    healed_count += 1
                    total_fixes += fixes

                translations[target_lang] = healed_obj
                orig_data["translations"] = translations
                try:
                    with open(fp, "w", encoding="utf-8") as f:
                        json.dump(orig_data, f, indent=2, ensure_ascii=False)
                except Exception:
                    pass

                try:
                    with open(tr_cand_fp, "w", encoding="utf-8") as tf:
                        json.dump(healed_obj, tf, indent=2, ensure_ascii=False)
                except Exception:
                    pass

        return {
            "success": True,
            "healed_chapters_count": healed_count,
            "total_fixes_applied": total_fixes
        }


# ==================== UYGULAMA API KÖPRÜSÜ (AppApi) ====================
class AppApi:
    def __init__(self):
        global _APP_API_REF
        _APP_API_REF = self
        self._is_pinned = False
        self._download_queue = []
        self._queue_lock = threading.Lock()
        self._is_queue_running = True
        self._active_downloads = 0
        self._settings = self._load_settings()
        self._bookmarks = self._load_bookmarks()
        self._reading_history = self._load_reading_history()

        self._ensure_starter_sample_novels()

        self._discord = DiscordRPCManager(self._settings.get("discord_client_id"))
        if self._settings.get("discord_enabled", True):
            self._discord.start_auto_daemon()

        self._worker_thread = threading.Thread(target=self._queue_worker_loop, daemon=True)
        self._worker_thread.start()

    def _load_settings(self):
        default = {
            "library_dir": DEFAULT_LIBRARY_DIR,
            "desktop_drive_dir": find_desktop_drive_folder(),
            "auto_sync_desktop_drive": True,
            "max_concurrent": 2,
            "language": DEFAULT_SETTINGS.get("language", "auto"),
            "translation_target_lang": DEFAULT_SETTINGS.get("translation_target_lang", "Türkçe"),
            "theme": "purple",
            "bg_style": "aurora",
            "bg_custom_path": "",
            "bg_custom_url": "",
            "bg_opacity": 22,
            "bg_blur": 4,
            "library_view_mode": "grid",
            "reader_theme": "app-theme",
            "reader_font_family": "georgia",
            "reader_font_size": 19,
            "reader_line_height": 1.85,
            "reader_max_width": 780,
            "reader_para_spacing": 18,
            "reader_text_align": "left",
            "reader_text_color": "auto",
            "reader_custom_bg": "",
            "reader_auto_mark_read": True,
            "gemini_api_key": "",
            "gemini_model": "gemini-flash-lite-latest",
            "cached_gemini_models": [],
            "preferred_translate_lang": "tr",
            "auto_translate_on_download": "none",
            "auto_learn_glossary": True,
            "allow_fallback_translate": False,
            "translation_mode": "deep",
            "use_gemini_cli": False,
            "cli_model": "auto",
            "cli_effort": "",
            "cached_cli_models": [],
            "discord_enabled": True,
            "discord_client_id": DiscordRPCManager.DEFAULT_CLIENT_ID,
            "shortcuts": {
                "prev_chapter": "ArrowLeft",
                "next_chapter": "ArrowRight",
                "toggle_reader_focus": "KeyF",
                "toggle_autoscroll": "KeyS",
                "bookmark_chapter": "KeyB"
            }
        }
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    lib_cand = str(data.get("library_dir") or "").strip()
                    if lib_cand:
                        _drive, _ = os.path.splitdrive(lib_cand)
                        if _drive and not os.path.exists(_drive + os.sep):
                            lib_cand = ""
                    if not lib_cand:
                        lib_cand = DEFAULT_LIBRARY_DIR
                    data["library_dir"] = ensure_library_directories(lib_cand)
                    default.update(data)
            except Exception:
                pass
        if str(default.get("discord_client_id") or "").strip() in ("", "1558766453484822649"):
            default["discord_client_id"] = DiscordRPCManager.DEFAULT_CLIENT_ID
        if default.get("gemini_model") in ("auto", "", "gemini-2.5-flash"):
            default["gemini_model"] = "gemini-flash-lite-latest"
        cli_m_raw = str(default.get("cli_model") or "").strip()
        if cli_m_raw.lower() in ("", "default"):
            default["cli_model"] = "auto"
        else:
            default["cli_model"] = cli_m_raw
        default["cli_effort"] = str(default.get("cli_effort") or "").strip()
        lang_pref = str(default.get("language") or "auto").strip().lower()
        if lang_pref not in ("auto", "tr", "en"):
            lang_pref = "auto"
        default["language"] = lang_pref
        default["effective_language"] = resolve_effective_language(lang_pref)
        t_target = str(default.get("translation_target_lang") or "").strip()
        default["translation_target_lang"] = t_target if t_target else "Türkçe"
        default["library_dir"] = ensure_library_directories(default.get("library_dir"))
        if default.get("bg_custom_path") and os.path.isfile(default["bg_custom_path"]) and SERVER_PORT > 0:
            default["bg_custom_url"] = f"http://127.0.0.1:{SERVER_PORT}/cover?path={urllib.parse.quote(default['bg_custom_path'])}"
        NovelTranslationEngine.USE_GEMINI_CLI = bool(default.get("use_gemini_cli", False))
        NovelTranslationEngine.CLI_MODEL = default["cli_model"]
        NovelTranslationEngine.CLI_EFFORT = default["cli_effort"]
        return default

    def _save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _load_bookmarks(self):
        if os.path.exists(BOOKMARKS_FILE):
            try:
                with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                    bms = json.load(f)
                    if isinstance(bms, list):
                        return bms
            except Exception:
                pass
        return []

    def _save_bookmarks(self):
        try:
            with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._bookmarks, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _load_reading_history(self):
        if os.path.exists(READING_HISTORY_FILE):
            try:
                with open(READING_HISTORY_FILE, "r", encoding="utf-8") as f:
                    hist = json.load(f)
                    if isinstance(hist, list):
                        return hist
            except Exception:
                pass
        return []

    def _save_reading_history(self):
        try:
            with open(READING_HISTORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self._reading_history[:150], f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _novels_root(self):
        lib_dir = ensure_library_directories(self._settings.get("library_dir"))
        return os.path.join(lib_dir, "Novels")

    def _resolve_novel_dir(self, novel_id):
        """
        Verilen novel_id'nin disk üzerindeki gerçek klasör yolunu ve güncel id'sini döndürür: (ndir, actual_id).
        Kullanıcı Windows Dosya Gezgini'nde klasör adını manuel değiştirmişse veya arayüzden eski ID/başlık gelirse
        klasörü otomatik bulur, novel_meta.json dosyasını klasör adıyla senkronize eder (self-healing).
        """
        if not novel_id:
            return None, None
        s_id = str(novel_id).strip()
        novels_dir = self._novels_root()
        if not os.path.isdir(novels_dir):
            return None, None

        # 1. Doğrudan tam klasör adı eşleşmesi
        p1 = os.path.join(novels_dir, s_id)
        if os.path.isdir(p1) and (os.path.isfile(os.path.join(p1, "novel_meta.json")) or os.path.isdir(os.path.join(p1, "chapters"))):
            return p1, s_id

        # 2. sanitize_slug ile klasör adı eşleşmesi
        slug = sanitize_slug(s_id)
        if slug:
            p2 = os.path.join(novels_dir, slug)
            if os.path.isdir(p2) and (os.path.isfile(os.path.join(p2, "novel_meta.json")) or os.path.isdir(os.path.join(p2, "chapters"))):
                return p2, slug

        # 3. Kütüphanedeki tüm klasörleri tara (büyük/küçük harf duyarsız, meta.id / meta.title veya previous_ids eşleşmesi)
        s_id_low = s_id.lower()
        for entry in os.listdir(novels_dir):
            edir = os.path.join(novels_dir, entry)
            if not os.path.isdir(edir):
                continue
            meta_fp = os.path.join(edir, "novel_meta.json")
            ch_dir = os.path.join(edir, "chapters")
            if not os.path.isfile(meta_fp) and not os.path.isdir(ch_dir):
                continue

            matched = False
            if entry.lower() == s_id_low or (slug and sanitize_slug(entry) == slug):
                matched = True

            meta_id = ""
            meta_title = ""
            prev_ids = []
            m = None
            if os.path.isfile(meta_fp):
                try:
                    with open(meta_fp, "r", encoding="utf-8") as f:
                        m = json.load(f)
                except Exception:
                    try:
                        with open(meta_fp, "r", encoding="utf-8") as f:
                            raw = f.read().strip()
                        m, _ = json.JSONDecoder().raw_decode(raw)
                    except Exception:
                        m = None

            if isinstance(m, dict):
                meta_id = str(m.get("id", "")).strip()
                meta_title = str(m.get("title", "")).strip()
                prev_ids = [str(x).strip().lower() for x in (m.get("previous_ids") or [])]

            if (
                matched
                or (meta_id and meta_id.lower() == s_id_low)
                or (meta_id and slug and sanitize_slug(meta_id) == slug)
                or (meta_title and meta_title.lower() == s_id_low)
                or (meta_title and slug and sanitize_slug(meta_title) == slug)
                or s_id_low in prev_ids
                or (slug and slug in prev_ids)
            ):
                # Self-heal: Disk klasör adı farklıysa meta.id'yi klasör adıyla senkronize et
                if isinstance(m, dict) and m.get("id") != entry:
                    old_mid = m.get("id")
                    prev_s = set(m.get("previous_ids") or [])
                    if old_mid:
                        prev_s.add(str(old_mid).strip())
                    m["previous_ids"] = list(prev_s)
                    m["id"] = entry
                    try:
                        with open(meta_fp, "w", encoding="utf-8") as wf:
                            json.dump(m, wf, indent=2, ensure_ascii=False)
                    except Exception:
                        pass
                return edir, entry

        return None, None

    def _ensure_starter_sample_novels(self):
        """İlk kurulumda kütüphane boşsa 3 başlangıç novelini ve bölümlerini hazırlar."""
        try:
            novels_dir = self._novels_root()
            if os.path.isdir(novels_dir) and any(os.path.isdir(os.path.join(novels_dir, d)) for d in os.listdir(novels_dir)):
                return
            for st_idx, st in enumerate(NovelScraperEngine.STARTER_NOVELS):
                sample = NovelScraperEngine.get_sample_novel_payload(st["id"])
                novel_id = st["id"]
                ndir = os.path.join(novels_dir, novel_id)
                ch_dir = os.path.join(ndir, "chapters")
                os.makedirs(ch_dir, exist_ok=True)

                chapters_index = []
                for ch_meta in sample["chapters"][:5]:
                    c_num = ch_meta["num"]
                    c_data = NovelScraperEngine.get_sample_chapter_content(c_num, novel_slug=novel_id)
                    fname = f"ch_{int(c_num):04d}.json"
                    atomic_write_json(os.path.join(ch_dir, fname), c_data)
                    chapters_index.append({
                        "num": c_num,
                        "title": c_data["title"],
                        "url": ch_meta["url"],
                        "downloaded": True,
                        "is_read": (c_num <= 2 if st_idx == 0 else c_num == 1),
                        "word_count": c_data["word_count"],
                        "reading_time_min": c_data["reading_time_min"],
                        "file_name": fname
                    })
                for ch_meta in sample["chapters"][5:]:
                    chapters_index.append({
                        "num": ch_meta["num"],
                        "title": ch_meta["title"],
                        "url": ch_meta["url"],
                        "downloaded": False,
                        "is_read": False,
                        "word_count": 0,
                        "reading_time_min": 0,
                        "file_name": ""
                    })

                meta = {
                    "id": novel_id,
                    "title": st["title"],
                    "author": st["author"],
                    "status": st["status"],
                    "genres": st["genres"],
                    "synopsis": st["synopsis"],
                    "cover_url": "",
                    "local_cover": "",
                    "source_url": st["source_url"],
                    "source_domain": st["source_domain"],
                    "category": st["category"],
                    "is_favorite": st["is_favorite"],
                    "total_chapters": len(chapters_index),
                    "downloaded_count": 5,
                    "read_count": sum(1 for x in chapters_index if x["is_read"]),
                    "last_read_chapter": 2 if st_idx == 0 else 1,
                    "last_read_scroll_pct": 0,
                    "last_read_ts": time.time() - (st_idx * 120),
                    "created_ts": time.time(),
                    "updated_ts": time.time()
                }
                with open(os.path.join(ndir, "novel_meta.json"), "w", encoding="utf-8") as mf:
                    json.dump(meta, mf, indent=2, ensure_ascii=False)
                with open(os.path.join(ndir, "chapters_index.json"), "w", encoding="utf-8") as ix:
                    json.dump(chapters_index, ix, indent=2, ensure_ascii=False)
                gloss_fp = os.path.join(ndir, "glossary.json")
                if not os.path.isfile(gloss_fp):
                    default_gloss = {
                        "Celestial Tower": "Göksel Kule",
                        "Mana Core": "Mana Çekirdeği",
                        "Shadow Monarch": "Gölge Hükümdarı",
                        "Eternal Throne": "Ebedi Taht",
                        "Forbidden Hourglass": "Yasaklı Kum Saati",
                        "Blood Tutorial": "Kanlı Başlangıç Sınavı",
                        "Shadow Hound": "Gölge Tazısı",
                        "Phantom Step": "Hayalet Adımı"
                    } if novel_id == "shadow-of-the-eternal-throne" else {
                        "Kül Çekirdeği": "Ash Core",
                        "Ebedi Uçurum": "Eternal Abyss",
                        "Gölge Adımı": "Shadow Step",
                        "Işık Mızrağı": "Spear of Light"
                    }
                    with open(gloss_fp, "w", encoding="utf-8") as gf:
                        json.dump(default_gloss, gf, indent=2, ensure_ascii=False)
        except Exception:
            pass

    # ---------------- NOVEL ANALİZ, ARAMA & İNDİRME API ----------------
    def probe_novel_url(self, url):
        return NovelScraperEngine.probe_novel_url(url)

    def search_novels_online(self, query):
        return NovelScraperEngine.search_novels_online(query)

    def download_novel_chapters(self, novel_data, selected_chapters=None, start_now=True, chain_count=0):
        if not isinstance(novel_data, dict):
            return {"success": False, "error": "Geçersiz novel verisi."}

        title = (novel_data.get("title") or "İsimsiz Novel").strip()
        novel_id = sanitize_slug(novel_data.get("id") or title)
        novels_root = self._novels_root()
        ndir = os.path.join(novels_root, novel_id)

        # Çakışma Önleme: Eğer klasör zaten varsa ama farklı bir novel ise (farklı source_url veya farklı başlık)
        if os.path.isdir(ndir):
            meta_fp_check = os.path.join(ndir, "novel_meta.json")
            if os.path.isfile(meta_fp_check):
                try:
                    with open(meta_fp_check, "r", encoding="utf-8") as mf:
                        ex_m = json.load(mf)
                    ex_src = (ex_m.get("source_url") or "").rstrip("/")
                    new_src = (novel_data.get("source_url") or "").rstrip("/")
                    ex_t = sanitize_slug(ex_m.get("title") or "")
                    new_t = sanitize_slug(title)
                    if (ex_src and new_src and ex_src != new_src) or (ex_t and new_t and ex_t != new_t):
                        counter = 2
                        candidate_id = f"{novel_id}-{counter}"
                        while os.path.isdir(os.path.join(novels_root, candidate_id)):
                            c_fp = os.path.join(novels_root, candidate_id, "novel_meta.json")
                            if os.path.isfile(c_fp):
                                try:
                                    with open(c_fp, "r", encoding="utf-8") as cmf:
                                        cm = json.load(cmf)
                                    if (cm.get("source_url") or "").rstrip("/") == new_src:
                                        break
                                except Exception:
                                    pass
                            counter += 1
                            candidate_id = f"{novel_id}-{counter}"
                        novel_id = candidate_id
                        novel_data["id"] = novel_id
                        ndir = os.path.join(novels_root, novel_id)
                except Exception:
                    pass

        ch_dir = os.path.join(ndir, "chapters")
        os.makedirs(ch_dir, exist_ok=True)

        meta_fp = os.path.join(ndir, "novel_meta.json")
        idx_fp = os.path.join(ndir, "chapters_index.json")

        existing_meta = {}
        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as f:
                    existing_meta = json.load(f)
            except Exception:
                pass

        existing_index = []
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    existing_index = json.load(f)
            except Exception:
                pass

        all_remote_chapters = novel_data.get("chapters") or selected_chapters or []
        by_num = {str(c.get("num")): c for c in existing_index if c.get("num") is not None}

        for rc in all_remote_chapters:
            k = str(rc.get("num"))
            if k not in by_num:
                by_num[k] = {
                    "num": rc.get("num"),
                    "title": rc.get("title") or f"Bölüm {rc.get('num')}",
                    "url": rc.get("url") or "",
                    "downloaded": False,
                    "is_read": False,
                    "word_count": 0,
                    "reading_time_min": 0,
                    "file_name": ""
                }
            else:
                if rc.get("url"):
                    by_num[k]["url"] = rc["url"]
                if rc.get("title"):
                    by_num[k]["title"] = rc["title"]

        merged_index = sorted(by_num.values(), key=lambda x: float(x.get("num") or 0))
        with open(idx_fp, "w", encoding="utf-8") as f:
            json.dump(merged_index, f, indent=2, ensure_ascii=False)

        cover_url = novel_data.get("cover_url") or existing_meta.get("cover_url") or ""
        local_cover = existing_meta.get("local_cover") or ""
        if cover_url and (not local_cover or not os.path.isfile(local_cover)):
            cov_dst = os.path.join(ndir, "cover.jpg")
            if cover_url.startswith("data:image/"):
                try:
                    b64_part = cover_url.split(",", 1)[-1]
                    raw_bytes = base64.b64decode(b64_part)
                    ext = ".png" if "data:image/png" in cover_url else ".webp" if "data:image/webp" in cover_url else ".jpg"
                    cov_dst = os.path.join(ndir, f"cover{ext}")
                    with open(cov_dst, "wb") as cf:
                        cf.write(raw_bytes)
                    local_cover = cov_dst
                except Exception:
                    pass
            elif not cover_url.startswith(("http://", "https://")):
                # explore_covers veya yerel web katalog yolu
                fname = os.path.basename(cover_url.replace("\\", "/"))
                cand_dirs = [
                    os.path.join(WEB_DIR, "explore_covers"),
                    os.path.join(BASE_DIR, "web", "explore_covers"),
                    os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "explore_covers"),
                    os.path.join(os.getcwd(), "web", "explore_covers"),
                    os.path.join(getattr(sys, "_MEIPASS", ""), "web", "explore_covers") if getattr(sys, "_MEIPASS", "") else "",
                ]
                for cdir in cand_dirs:
                    if not cdir or not os.path.isdir(cdir):
                        continue
                    cf = os.path.join(cdir, fname)
                    if os.path.isfile(cf) and os.path.getsize(cf) > 0:
                        cov_ext = os.path.splitext(cf)[1].lower() or ".jpg"
                        cov_dst = os.path.join(ndir, f"cover{cov_ext}")
                        try:
                            shutil.copy2(cf, cov_dst)
                            local_cover = cov_dst
                            break
                        except Exception:
                            pass
            else:
                ext = os.path.splitext(urllib.parse.urlparse(cover_url).path)[1].lower()
                if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                    ext = ".jpg"
                cov_dst = os.path.join(ndir, f"cover{ext}")
                if safe_download_file(cover_url, cov_dst, timeout=20):
                    local_cover = cov_dst

        dl_cnt = sum(1 for c in merged_index if c.get("downloaded"))
        rd_cnt = sum(1 for c in merged_index if c.get("is_read"))

        meta = {
            "id": novel_id,
            "title": title,
            "author": novel_data.get("author") or existing_meta.get("author") or "Bilinmeyen Yazar",
            "status": novel_data.get("status") or existing_meta.get("status") or "Devam Ediyor",
            "genres": novel_data.get("genres") or existing_meta.get("genres") or ["Novel"],
            "synopsis": novel_data.get("synopsis") or existing_meta.get("synopsis") or "",
            "cover_url": cover_url,
            "local_cover": local_cover,
            "source_url": novel_data.get("source_url") or existing_meta.get("source_url") or "",
            "source_domain": novel_data.get("source_domain") or existing_meta.get("source_domain") or "",
            "category": novel_data.get("category") or existing_meta.get("category") or "Okunuyor",
            "is_favorite": existing_meta.get("is_favorite", False),
            "total_chapters": len(merged_index),
            "downloaded_count": dl_cnt,
            "read_count": rd_cnt,
            "last_read_chapter": existing_meta.get("last_read_chapter", merged_index[0]["num"] if merged_index else 1),
            "last_read_scroll_pct": existing_meta.get("last_read_scroll_pct", 0),
            "last_read_ts": existing_meta.get("last_read_ts", time.time()),
            "created_ts": existing_meta.get("created_ts", time.time()),
            "updated_ts": time.time()
        }
        with open(meta_fp, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        invalidate_library_cache()

        target_list = selected_chapters if selected_chapters is not None else all_remote_chapters
        if not target_list:
            return {"success": True, "novel_id": novel_id, "queued": False, "message": "Novel kütüphaneye eklendi."}

        task_id = str(uuid.uuid4())[:8]
        task = {
            "id": task_id,
            "novel_id": novel_id,
            "novel_title": title,
            "cover_url": f"http://127.0.0.1:{SERVER_PORT}/cover?path={urllib.parse.quote(local_cover)}" if local_cover and os.path.isfile(local_cover) else cover_url,
            "chapters": list(target_list),
            "chain_count": int(chain_count or 0),
            "total": max(len(target_list), int(chain_count or 0)),
            "completed": 0,
            "failed": 0,
            "progress": 0,
            "current_chapter_title": "Kuyrukta bekliyor...",
            "status": "Bekliyor" if start_now else "Duraklatıldı",
            "created_ts": time.time(),
            "_cancel": False,
            "_running": False
        }
        with self._queue_lock:
            self._download_queue.append(task)
            if start_now:
                self._is_queue_running = True

        return {"success": True, "task_id": task_id, "novel_id": novel_id, "total": task["total"]}

    def check_novel_updates(self, novel_id):
        details = self.get_novel_details(novel_id)
        if not details.get("success"):
            return details
        novel = details["novel"]
        src_url = novel.get("source_url") or ""
        if not src_url:
            return {"success": False, "error": "Bu novelin kaynak site bağlantısı kayıtlı değil."}

        probed = self.probe_novel_url(src_url)
        if not probed.get("success"):
            return probed

        existing_dl_nums = {str(c.get("num")) for c in novel.get("chapters", []) if c.get("downloaded")}
        missing_chapters = [c for c in probed.get("chapters", []) if str(c.get("num")) not in existing_dl_nums]

        self.download_novel_chapters(
            {"id": novel_id, "title": novel["title"], "chapters": probed.get("chapters", [])},
            selected_chapters=[],
            start_now=False
        )
        return {
            "success": True,
            "novel_id": novel_id,
            "total_remote": len(probed.get("chapters", [])),
            "new_or_missing_count": len(missing_chapters),
            "missing_chapters": missing_chapters
        }

    def _queue_worker_loop(self):
        while True:
            time.sleep(0.3)
            if not self._is_queue_running:
                continue
            max_conc = max(1, min(5, int(self._settings.get("max_concurrent", 2))))
            if self._active_downloads >= max_conc:
                continue
            next_task = None
            with self._queue_lock:
                for t in self._download_queue:
                    if t["status"] == "Bekliyor" and not t.get("_running") and not t.get("_cancel"):
                        t["status"] = "İndiriliyor"
                        t["_running"] = True
                        self._active_downloads += 1
                        next_task = t
                        break
            if next_task:
                threading.Thread(target=self._execute_novel_download_task, args=(next_task,), daemon=True).start()

    def _execute_novel_download_task(self, task):
        try:
            novel_id = task["novel_id"]
            ndir = os.path.join(self._novels_root(), novel_id)
            ch_dir = os.path.join(ndir, "chapters")
            os.makedirs(ch_dir, exist_ok=True)
            idx_fp = os.path.join(ndir, "chapters_index.json")
            meta_fp = os.path.join(ndir, "novel_meta.json")

            chapters_to_dl = list(task.get("chapters") or [])
            chain_count = int(task.get("chain_count") or 0)
            i = 0

            # AO3 gibi tek istekte tüm eseri döndürebilen adaptörler için toplu önbellek (429 riskini sıfırlar)
            batch_map = None
            if _scrapers_pkg is not None and len(chapters_to_dl) >= 2:
                first_u = (chapters_to_dl[0].get("url") or "").strip()
                if first_u.startswith(("http://", "https://")):
                    try:
                        b_adapter = _scrapers_pkg.resolve_adapter(first_u)
                        if hasattr(b_adapter, "fetch_chapters_batch"):
                            task["current_chapter_title"] = "Tüm bölümler tek istekte indiriliyor..."
                            batch_map = b_adapter.fetch_chapters_batch(
                                chapters_to_dl,
                                on_status=lambda msg: task.__setitem__("current_chapter_title", msg),
                            )
                    except Exception:
                        batch_map = None

            while i < len(chapters_to_dl):
                if task.get("_cancel"):
                    task["status"] = "İptal Edildi"
                    break
                while task["status"] == "Duraklatıldı" and not task.get("_cancel"):
                    time.sleep(0.4)
                if task.get("_cancel"):
                    task["status"] = "İptal Edildi"
                    break

                ch_item = chapters_to_dl[i]
                i += 1
                c_num = ch_item.get("num", i)
                c_title = ch_item.get("title") or f"Bölüm {c_num}"
                c_url = ch_item.get("url") or ""
                task["current_chapter_title"] = f"{c_title} indiriliyor..."

                try:
                    c_batch_hit = None
                    if batch_map:
                        c_batch_hit = batch_map.get(c_url) or batch_map.get(str(c_num))
                    if c_batch_hit is not None:
                        c_data = NovelScraperEngine._finalize_chapter_payload(dict(c_batch_hit))
                    else:
                        c_data = NovelScraperEngine.fetch_and_clean_chapter(c_url, fallback_title=c_title, chapter_num=c_num)
                    c_data["downloaded_at"] = time.time()
                    try:
                        fname_num = f"{int(float(c_num)):04d}"
                    except Exception:
                        fname_num = sanitize_slug(str(c_num))
                    fname = f"ch_{fname_num}.json"
                    ch_dst_fp = os.path.join(ch_dir, fname)
                    # Mevcut gömülü çevirileri koru (bölüm yeniden indirilse bile çeviri kaybolmasın)
                    if os.path.isfile(ch_dst_fp):
                        try:
                            with open(ch_dst_fp, "r", encoding="utf-8") as ex_cf:
                                ex_data = json.load(ex_cf)
                            if isinstance(ex_data, dict) and isinstance(ex_data.get("translations"), dict) and ex_data["translations"]:
                                c_data["translations"] = ex_data["translations"]
                        except Exception:
                            pass
                    atomic_write_json(ch_dst_fp, c_data)

                    # Eğer tek bölümden zincirleme indirme (Sonraki Bölüm takibi) istenmişse:
                    if chain_count > 1 and len(chapters_to_dl) < chain_count and c_data.get("next_url"):
                        nxt_u = c_data["next_url"]
                        if not any(x.get("url") == nxt_u for x in chapters_to_dl):
                            nxt_num = (int(float(c_num)) + 1) if str(c_num).replace(".", "").isdigit() else (i + 1)
                            chapters_to_dl.append({
                                "num": nxt_num,
                                "title": f"Bölüm {nxt_num}",
                                "url": nxt_u
                            })
                            task["total"] = max(task["total"], len(chapters_to_dl))

                    idx_entry_ref = None
                    with self._queue_lock:
                        idx_list = []
                        if os.path.isfile(idx_fp):
                            try:
                                with open(idx_fp, "r", encoding="utf-8") as f:
                                    idx_list = json.load(f)
                            except Exception:
                                idx_list = []
                        found = False
                        for entry in idx_list:
                            if self._same_chapter_num(entry.get("num"), c_num):
                                entry["downloaded"] = True
                                entry["title"] = c_data.get("title") or c_title
                                entry["word_count"] = c_data.get("word_count", 0)
                                entry["reading_time_min"] = c_data.get("reading_time_min", 1)
                                entry["file_name"] = fname
                                idx_entry_ref = dict(entry)
                                found = True
                                break
                        if not found:
                            new_entry = {
                                "num": c_num,
                                "title": c_data.get("title") or c_title,
                                "url": c_url,
                                "downloaded": True,
                                "is_read": False,
                                "word_count": c_data.get("word_count", 0),
                                "reading_time_min": c_data.get("reading_time_min", 1),
                                "file_name": fname
                            }
                            idx_list.append(new_entry)
                            idx_entry_ref = dict(new_entry)
                        idx_list.sort(key=lambda x: float(x.get("num") or 0))
                        atomic_write_json(idx_fp, idx_list)

                        if os.path.isfile(meta_fp):
                            try:
                                with open(meta_fp, "r", encoding="utf-8") as f:
                                    m_obj = json.load(f)
                                m_obj["total_chapters"] = len(idx_list)
                                m_obj["downloaded_count"] = sum(1 for x in idx_list if x.get("downloaded"))
                                m_obj["read_count"] = sum(1 for x in idx_list if x.get("is_read"))
                                m_obj["updated_ts"] = time.time()
                                atomic_write_json(meta_fp, m_obj)
                            except Exception:
                                pass

                    # İndirme sırasında otomatik çeviri açıksa, yalnızca geçerli kayıtlı çeviri YOKSA çevir
                    auto_tr = str(self._settings.get("auto_translate_on_download", "none") or "none").strip().lower()
                    if auto_tr in ("tr", "en") and c_data.get("detected_lang") != auto_tr:
                        has_valid_tr, _, _ = self._has_valid_saved_translation(
                            ndir, idx_entry_ref or {"num": c_num, "file_name": fname},
                            target_lang=auto_tr, sync_if_needed=True
                        )
                        if not has_valid_tr:
                            try:
                                task["current_chapter_title"] = f"{c_title} otomatik [{auto_tr.upper()}] çevriliyor..."
                                self.translate_chapter(novel_id, c_num, target_lang=auto_tr, force_retranslate=False)
                            except Exception:
                                pass

                    task["completed"] += 1
                    invalidate_library_cache()
                except Exception as e:
                    task["failed"] += 1
                    task["current_chapter_title"] = f"Hata ({c_title}): {str(e)[:120]}"

                done_count = task["completed"] + task["failed"]
                tot = max(1, len(chapters_to_dl))
                task["total"] = tot
                task["progress"] = min(100, int((done_count / tot) * 100))

            if not task.get("_cancel") and task["status"] != "İptal Edildi":
                if task["completed"] > 0:
                    task["status"] = "Tamamlandı"
                    task["progress"] = 100
                    task["current_chapter_title"] = f"{task['completed']} bölüm reklamsız indirildi!"
                else:
                    task["status"] = "Hata"
        finally:
            with self._queue_lock:
                task["_running"] = False
                self._active_downloads = max(0, self._active_downloads - 1)
            invalidate_library_cache()

    def get_queue(self):
        with self._queue_lock:
            clean_tasks = []
            for t in self._download_queue:
                clean_tasks.append({
                    "id": t["id"],
                    "novel_id": t["novel_id"],
                    "novel_title": t["novel_title"],
                    "cover_url": t.get("cover_url", ""),
                    "total": t["total"],
                    "completed": t["completed"],
                    "failed": t["failed"],
                    "progress": t["progress"],
                    "current_chapter_title": t.get("current_chapter_title", ""),
                    "status": t["status"]
                })
            return {
                "is_running": self._is_queue_running,
                "active_downloads": self._active_downloads,
                "tasks": clean_tasks
            }

    def control_task(self, task_id, action):
        with self._queue_lock:
            for t in self._download_queue:
                if t["id"] == task_id:
                    if action == "pause" and t["status"] in ("İndiriliyor", "Bekliyor"):
                        t["status"] = "Duraklatıldı"
                    elif action == "resume" and t["status"] == "Duraklatıldı":
                        t["status"] = "Bekliyor"
                        self._is_queue_running = True
                    elif action == "start_now":
                        if not t.get("_running"):
                            t["status"] = "Bekliyor"
                            self._is_queue_running = True
                    elif action in ("cancel", "remove"):
                        t["_cancel"] = True
                        t["status"] = "İptal Edildi"
                        if not t.get("_running"):
                            self._download_queue.remove(t)
                    return {"success": True}
        return {"success": False, "error": "Görev bulunamadı"}

    def toggle_queue(self):
        with self._queue_lock:
            self._is_queue_running = not self._is_queue_running
            return {"is_running": self._is_queue_running}

    def clear_completed(self):
        with self._queue_lock:
            self._download_queue = [
                t for t in self._download_queue
                if t["status"] not in ("Tamamlandı", "İptal Edildi", "Hata")
            ]
        return {"success": True}

    # ---------------- KÜTÜPHANE & BÖLÜM YÖNETİMİ API ----------------
    def _load_or_rebuild_novel_meta_and_index(self, ndir, folder_name):
        """
        novel_meta.json ve chapters_index.json dosyalarını bağımsız ve dayanıklı şekilde yükler.
        Dosyalardan biri veya ikisi manuel bozulmuşsa (JSONDecodeError), silinmişse veya eksikse:
        1. chapters/ klasöründeki tüm ch_*.json ve ch_*_TR.json dosyalarını tarayarak idx_list'i otomatik onarır/oluşturur.
           Bozuk bölüm dosyalarını (örn. ch_0001.json veya ch_0001_TR.json) atlamaz, 'Bölüm X (Bozuk Dosya)' olarak ekler.
        2. Sağlam chapters_index.json dosyasını diske yazar.
        3. novel_meta.json bozuksa veya yoksa klasör adından ve idx_list'ten varsayılan meta sözlüğünü oluşturup diske kaydeder.
        Asla except Exception: continue ile noveli gizlemez; her zaman geçerli (meta, idx_list) döndürür.
        """
        meta_fp = os.path.join(ndir, "novel_meta.json")
        idx_fp = os.path.join(ndir, "chapters_index.json")
        ch_dir = os.path.join(ndir, "chapters")

        # ---------------- 1. CHAPTERS_INDEX.JSON YÜKLEME VEYA YENİDEN OLUŞTURMA ----------------
        idx_list = []
        idx_loaded = False
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_data = json.load(f)
                if isinstance(idx_data, list) and idx_data:
                    idx_list = idx_data
                    idx_loaded = True
            except Exception:
                idx_loaded = False

        # chapters klasöründeki gerçek dosya sayısını kontrol et
        disk_ch_files = []
        if os.path.isdir(ch_dir):
            try:
                all_ch_files = os.listdir(ch_dir)
                disk_ch_files = [
                    f for f in all_ch_files
                    if (f.startswith("ch_") or f.startswith("chapter_"))
                    and not f.endswith("_TR.json")
                    and not f.endswith("_EN.json")
                    and f.endswith(".json")
                ]
            except Exception:
                disk_ch_files = []

        # Eğer index dosyası yüklenemediyse, boşsa veya diskte indirilmiş bölüm sayısı indexten fazlaysa yeniden derle
        needs_rebuild = (not idx_loaded) or (not idx_list) or (len(disk_ch_files) > len(idx_list))
        if needs_rebuild and disk_ch_files:
            existing_idx_map = {}
            for item in idx_list:
                if isinstance(item, dict) and item.get("num") is not None:
                    existing_idx_map[str(item.get("num"))] = item

            def _extract_cnum(fn):
                nums = re.findall(r"\d+", fn)
                return int(nums[0]) if nums else 999999

            disk_ch_files.sort(key=_extract_cnum)

            rebuilt_idx = []
            for fn in disk_ch_files:
                c_num = _extract_cnum(fn)
                c_fp = os.path.join(ch_dir, fn)
                base_no_ext = os.path.splitext(fn)[0]
                tr_cand_fp = os.path.join(ch_dir, f"{base_no_ext}_TR.json")

                prev_item = existing_idx_map.get(str(c_num)) or {}
                ch_title = prev_item.get("title") or f"Bölüm {c_num}"
                ch_url = prev_item.get("url") or ""
                word_count = prev_item.get("word_count", 0)
                reading_time_min = prev_item.get("reading_time_min", 1)
                is_read = prev_item.get("is_read", False)
                saved_langs = list(prev_item.get("saved_langs") or [])

                # ch_XXXX.json dosyasını oku
                ch_data = None
                try:
                    with open(c_fp, "r", encoding="utf-8") as f:
                        ch_data = json.load(f)
                    if ch_data and isinstance(ch_data, dict):
                        ch_title = ch_data.get("title") or ch_title
                        ch_url = ch_data.get("url") or ch_url
                        word_count = ch_data.get("word_count") or word_count
                        reading_time_min = ch_data.get("reading_time_min") or reading_time_min
                        tr_map = ch_data.get("translations") or {}
                        for lcode in tr_map.keys():
                            if lcode not in saved_langs:
                                saved_langs.append(lcode)
                except Exception:
                    # ch_XXXX.json dosyası bozulmuşsa (JSONDecodeError), asla atlama!
                    if not ch_title or ch_title == f"Bölüm {c_num}":
                        ch_title = f"Bölüm {c_num} (Bozuk Dosya)"

                # ch_XXXX_TR.json dosyasını kontrol et
                if os.path.isfile(tr_cand_fp):
                    if "tr" not in saved_langs:
                        saved_langs.append("tr")
                    try:
                        with open(tr_cand_fp, "r", encoding="utf-8") as tf:
                            tr_disk_obj = json.load(tf)
                        if tr_disk_obj and isinstance(tr_disk_obj, dict):
                            if tr_disk_obj.get("title") and ("Bozuk" not in ch_title):
                                ch_title = tr_disk_obj.get("title")
                    except Exception:
                        # ch_XXXX_TR.json bozuksa da "tr" çevirisi olarak kabul et (QA Scanner yakalayabilsin diye)
                        pass

                rebuilt_idx.append({
                    "num": c_num,
                    "title": ch_title,
                    "url": ch_url,
                    "downloaded": True,
                    "file_name": fn,
                    "word_count": word_count,
                    "reading_time_min": reading_time_min,
                    "is_read": is_read,
                    "saved_langs": [sl for sl in saved_langs if str(sl).strip().lower() in ("tr", "en")]
                })

            idx_list = rebuilt_idx
            try:
                with open(idx_fp, "w", encoding="utf-8") as f:
                    json.dump(idx_list, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        # ---------------- 2. NOVEL_META.JSON YÜKLEME VEYA YENİDEN OLUŞTURMA ----------------
        meta = None
        meta_loaded = False
        meta_changed = False

        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                if isinstance(meta, dict):
                    meta_loaded = True
            except Exception:
                meta_loaded = False
                try:
                    with open(meta_fp, "r", encoding="utf-8") as f:
                        raw_txt = f.read().strip()
                    dec = json.JSONDecoder()
                    obj, _ = dec.raw_decode(raw_txt)
                    if isinstance(obj, dict):
                        meta = obj
                        meta_loaded = True
                        meta_changed = True
                except Exception:
                    meta_loaded = False

        if not meta_loaded or not meta:
            clean_title = folder_name.replace("-", " ").replace("_", " ").title()
            meta = {
                "id": folder_name,
                "title": clean_title,
                "author": "Bilinmeyen Yazar",
                "status": "Devam Ediyor",
                "genres": ["Web Novel"],
                "synopsis": "Bu novel için özet bilgisi bulunmuyor.",
                "category": "Okunuyor",
                "is_favorite": False,
                "total_chapters": len(idx_list),
                "downloaded_count": sum(1 for c in idx_list if c.get("downloaded")),
                "read_count": sum(1 for c in idx_list if c.get("is_read")),
                "last_read_chapter": idx_list[0]["num"] if idx_list else 1,
                "last_read_scroll_pct": 0,
                "last_read_ts": time.time(),
                "created_ts": time.time(),
                "updated_ts": time.time(),
                "saved_languages": []
            }
            meta_changed = True

        # ---------------- 3. METADATA SENKRONİZASYONU & SELF-HEALING ----------------
        if meta.get("id") != folder_name:
            old_meta_id = meta.get("id")
            prev_ids = set(meta.get("previous_ids") or [])
            if old_meta_id:
                prev_ids.add(str(old_meta_id).strip())
            meta["previous_ids"] = list(prev_ids)
            meta["id"] = folder_name
            meta_changed = True

        meta["total_chapters"] = len(idx_list)
        meta["downloaded_count"] = sum(1 for x in idx_list if x.get("downloaded"))
        meta["read_count"] = sum(1 for x in idx_list if x.get("is_read"))

        tr_file_nums = set()
        saved_langs_set = set()
        if os.path.isdir(ch_dir):
            try:
                for fn_chk in os.listdir(ch_dir):
                    fn_up = fn_chk.upper()
                    if fn_up.endswith("_TR.JSON"):
                        saved_langs_set.add("tr")
                        m_tr = re.match(r"^(?:CH_|CHAPTER_)?0*(\d+)_TR\.JSON$", fn_up)
                        if m_tr:
                            tr_file_nums.add(int(m_tr.group(1)))
                    elif fn_up.endswith("_EN.JSON"):
                        saved_langs_set.add("en")
            except Exception:
                pass
        translated_tr_count = 0
        for x in idx_list:
            ch_langs = [str(sl or "").strip().lower() for sl in (x.get("saved_langs") or [])]
            for sl_low in ch_langs:
                if sl_low in ("tr", "en"):
                    saved_langs_set.add(sl_low)
            ch_num_int = None
            try:
                ch_num_int = int(float(x.get("num")))
            except Exception:
                ch_num_int = None
            has_tr = ("tr" in ch_langs) or bool(x.get("is_translated")) or (ch_num_int in tr_file_nums)
            if has_tr:
                translated_tr_count += 1
        meta["translated_count"] = translated_tr_count
        real_saved_langs = sorted(list(saved_langs_set))
        if meta.get("saved_languages") != real_saved_langs:
            meta["saved_languages"] = real_saved_langs
            meta_changed = True
        tot = max(1, meta["total_chapters"])
        meta["progress_pct"] = min(100, round((meta["read_count"] / tot) * 100))

        local_cov = meta.get("local_cover") or ""
        if not (local_cov and os.path.isfile(local_cov)):
            try:
                for c_fn in os.listdir(ndir):
                    if c_fn.lower().startswith("cover.") and os.path.splitext(c_fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp"):
                        local_cov = os.path.join(ndir, c_fn)
                        meta["local_cover"] = local_cov
                        meta_changed = True
                        break
            except Exception:
                pass

        if local_cov and os.path.isfile(local_cov):
            meta["cover_display_url"] = f"http://127.0.0.1:{SERVER_PORT}/cover?path={urllib.parse.quote(local_cov)}"
        else:
            meta["cover_display_url"] = meta.get("cover_url") or ""

        if meta_changed:
            try:
                with open(meta_fp, "w", encoding="utf-8") as wf:
                    json.dump(meta, wf, indent=2, ensure_ascii=False)
            except Exception:
                pass

        return meta, idx_list

    def get_library(self, force_refresh=False):
        novels_dir = self._novels_root()
        if not force_refresh and _LIB_CACHE["data"] is not None and _LIB_CACHE["dir"] == novels_dir and (time.time() - _LIB_CACHE["ts"] < 30.0):
            return _LIB_CACHE["data"]

        novels = []
        if os.path.isdir(novels_dir):
            for entry in sorted(os.listdir(novels_dir)):
                ndir = os.path.join(novels_dir, entry)
                if not os.path.isdir(ndir):
                    continue
                meta_fp = os.path.join(ndir, "novel_meta.json")
                ch_dir = os.path.join(ndir, "chapters")
                if not os.path.isfile(meta_fp) and not os.path.isdir(ch_dir):
                    continue

                try:
                    meta, _ = self._load_or_rebuild_novel_meta_and_index(ndir, entry)
                    if meta:
                        novels.append(meta)
                except Exception:
                    continue

        novels.sort(key=lambda x: (x.get("last_read_ts") or 0, x.get("updated_ts") or 0), reverse=True)
        res = {"success": True, "novels": novels, "library_dir": self._settings.get("library_dir")}
        _LIB_CACHE["ts"] = time.time()
        _LIB_CACHE["dir"] = novels_dir
        _LIB_CACHE["data"] = res
        return res

    def get_novel_details(self, novel_id, force_refresh=False):
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        cache_key = str(novel_id)
        if not force_refresh and cache_key in _DETAILS_CACHE:
            entry = _DETAILS_CACHE[cache_key]
            if time.time() - entry["ts"] < 30.0:
                return entry["data"]

        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not os.path.isdir(ndir):
            return {"success": False, "error": "Novel bulunamadı."}

        try:
            folder_name = os.path.basename(ndir)
            meta, chapters = self._load_or_rebuild_novel_meta_and_index(ndir, folder_name)
            if not meta:
                return {"success": False, "error": "Novel verileri okunamadı."}
            meta["id"] = actual_id or folder_name
            meta["chapters"] = chapters
            res = {"success": True, "novel": meta}
            _DETAILS_CACHE[cache_key] = {"ts": time.time(), "data": res}
            return res
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_chapter_content(self, novel_id, chapter_num=1, view_lang="orig", silent_background=False):
        details = self.get_novel_details(novel_id)
        if not details.get("success"):
            return details
        novel = details["novel"]
        ndir = os.path.join(self._novels_root(), novel["id"])
        ch_dir = os.path.join(ndir, "chapters")
        os.makedirs(ch_dir, exist_ok=True)

        chapters = novel.get("chapters") or []
        target_ch = None
        target_idx = -1
        for i, c in enumerate(chapters):
            if str(c.get("num")) == str(chapter_num):
                target_ch = c
                target_idx = i
                break

        if target_ch is None and chapters:
            target_ch = chapters[0]
            target_idx = 0

        if target_ch is None:
            return {"success": False, "error": "Bu novelde henüz bölüm bulunmuyor."}

        c_num = target_ch.get("num", 1)
        try:
            fname_num = f"{int(float(c_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(c_num))

        fname = target_ch.get("file_name") or ""
        cand_files = []
        if fname:
            cand_files.append(fname)
        cand_files.extend([
            f"ch_{fname_num}.json",
            f"chapter_{c_num}.json",
            f"ch_{c_num}.json",
            f"chapter_{fname_num}.json"
        ])

        chapter_data = None
        ch_fp = ""
        for cand in cand_files:
            cfp = os.path.join(ch_dir, cand)
            if os.path.isfile(cfp):
                try:
                    with open(cfp, "r", encoding="utf-8") as f:
                        chapter_data = json.load(f)
                    if chapter_data:
                        ch_fp = cfp
                        target_ch["file_name"] = cand
                        break
                except Exception:
                    chapter_data = None

        if chapter_data is None:
            # Check for existing translation files (e.g. ch_0001_TR.json) to salvage chapter
            for tr_cand in [f"ch_{fname_num}_TR.json", f"ch_{fname_num}_tr.json", f"chapter_{c_num}_TR.json"]:
                tr_cand_fp = os.path.join(ch_dir, tr_cand)
                if os.path.isfile(tr_cand_fp):
                    try:
                        with open(tr_cand_fp, "r", encoding="utf-8") as f:
                            salvaged = json.load(f)
                        if salvaged:
                            chapter_data = {
                                "num": c_num,
                                "title": salvaged.get("title") or target_ch.get("title", f"Bölüm {c_num}"),
                                "paragraphs": salvaged.get("paragraphs") or [],
                                "translations": {"tr": salvaged},
                                "url": target_ch.get("url", "")
                            }
                            ch_fp = tr_cand_fp
                            break
                    except Exception:
                        pass

        if chapter_data is None:
            c_url = target_ch.get("url") or ""
            if not c_url:
                return {"success": False, "error": f"Bölüm {c_num} henüz indirilmemiş veya yerel dosya bulunamadı."}
            try:
                chapter_data = NovelScraperEngine.fetch_and_clean_chapter(
                    c_url, fallback_title=target_ch.get("title", ""), chapter_num=c_num
                )
                fname = f"ch_{fname_num}.json"
                with open(os.path.join(ch_dir, fname), "w", encoding="utf-8") as f:
                    json.dump(chapter_data, f, indent=2, ensure_ascii=False)
                target_ch["downloaded"] = True
                target_ch["file_name"] = fname
                target_ch["word_count"] = chapter_data.get("word_count", 0)
                target_ch["reading_time_min"] = chapter_data.get("reading_time_min", 1)
                with open(os.path.join(ndir, "chapters_index.json"), "w", encoding="utf-8") as f:
                    json.dump(chapters, f, indent=2, ensure_ascii=False)
                invalidate_library_cache()
            except Exception as e:
                return {"success": False, "error": f"Bölüm {c_num} indirilemedi: {str(e)}"}

        prev_num = chapters[target_idx - 1]["num"] if target_idx > 0 else None
        next_num = chapters[target_idx + 1]["num"] if target_idx + 1 < len(chapters) else None

        if not silent_background:
            self.save_reading_progress(novel["id"], target_ch["num"], 0, mark_read=False)
            if self._settings.get("discord_enabled", True):
                self._discord.update_presence(
                    f"📖 {novel['title']}",
                    f"Bölüm {target_ch['num']} / {len(chapters)} Okuyor"
                )

        # Dil algılama (henüz kaydedilmemişse hesapla)
        if not chapter_data.get("detected_lang"):
            l_info = NovelTranslationEngine.detect_language(" ".join(chapter_data.get("paragraphs", [])[:10]))
            chapter_data["detected_lang"] = l_info["code"]
            chapter_data["detected_lang_name"] = l_info["name"]
        else:
            code = chapter_data["detected_lang"]
            chapter_data["detected_lang_name"] = NovelTranslationEngine.LANG_NAMES.get(code, code.upper())

        translations_map = dict(chapter_data.get("translations") or {})

        # Disk üzerinde ayrı dil çeviri dosyaları (_TR.json, _EN.json, _DEUTSCH.json vb.) var mı kontrol et
        c_num = target_ch.get("num")
        try:
            fname_num = f"{int(float(c_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(c_num))

        ch_mtime = 0.0
        if ch_fp and os.path.isfile(ch_fp):
            try:
                ch_mtime = os.path.getmtime(ch_fp)
            except Exception:
                pass

        # Mevcut gömülü çevirilerde eksik translated_lang alanını geriye uyumlu olarak doldur
        for _ek, _ev in list(translations_map.items()):
            if isinstance(_ev, dict) and not _ev.get("translated_lang"):
                _ev["translated_lang"] = "Türkçe" if str(_ek).lower() == "tr" else resolve_target_lang_info(_ek)["label"]

        discovered_lang_codes = ["tr", "en"]
        if view_lang and str(view_lang).strip().lower() not in ("orig", "original"):
            req_view_key = resolve_target_lang_info(view_lang)["key"]
            if req_view_key not in discovered_lang_codes and req_view_key != "orig":
                discovered_lang_codes.append(req_view_key)
        try:
            pat_prefix = re.compile(rf"^(?:ch_{re.escape(fname_num)}|chapter_{re.escape(str(c_num))}|ch_{re.escape(str(c_num))})_([a-zA-Z0-9_\-]+)\.json$", re.I)
            if os.path.isdir(ch_dir):
                for _fn in os.listdir(ch_dir):
                    _m_fn = pat_prefix.match(_fn)
                    if _m_fn:
                        _lc = _m_fn.group(1).lower()
                        if _lc not in discovered_lang_codes:
                            discovered_lang_codes.append(_lc)
        except Exception:
            pass

        for lang_code in discovered_lang_codes:
            candidates = [
                f"ch_{fname_num}_{lang_code.upper()}.json",
                f"ch_{fname_num}_{lang_code}.json",
                f"chapter_{c_num}_{lang_code.upper()}.json",
                f"chapter_{c_num}_{lang_code}.json"
            ]
            disk_tr_loaded = None
            cand_mtime = 0.0
            for cand in candidates:
                cand_fp = os.path.join(ch_dir, cand)
                if os.path.isfile(cand_fp):
                    try:
                        with open(cand_fp, "r", encoding="utf-8") as tf:
                            t_data = json.load(tf)
                        cand_mtime = os.path.getmtime(cand_fp)
                        raw_t_list = t_data.get("paragraphs") or []
                        if isinstance(raw_t_list, list):
                            t_paras = []
                            for p in raw_t_list:
                                sp = str(p).strip()
                                if (sp.startswith("['") or sp.startswith('["')) and (sp.endswith("']") or sp.endswith('"]')):
                                    try:
                                        import ast
                                        parsed = ast.literal_eval(sp)
                                        if isinstance(parsed, (list, tuple)):
                                            for sub in parsed:
                                                sub_c = re.sub(r"\s*\n+\s*", " ", str(sub)).strip()
                                                if sub_c:
                                                    t_paras.append(sub_c)
                                            continue
                                    except Exception:
                                        pass
                                c = re.sub(r"\s*\n+\s*", " ", sp).strip()
                                if c:
                                    t_paras.append(c)
                        else:
                            t_paras = clean_and_flow_paragraphs(str(raw_t_list))
                        clean_engine = t_data.get("engine") or "Kayıtlı Çeviri"
                        if "Gemini Uyarısı" in clean_engine or "HTTP 503" in clean_engine:
                            clean_engine = "Kayıtlı Çeviri (Sözlük Korumalı)"
                        disk_tlang = t_data.get("translated_lang") or ("Türkçe" if lang_code == "tr" else resolve_target_lang_info(lang_code)["label"])
                        disk_tr_loaded = {
                            "title": t_data.get("title") or target_ch.get("title"),
                            "paragraphs": t_paras or t_data.get("paragraphs", []),
                            "content_html": t_data.get("content_html") or "\n".join(f"<p>{html.escape(p)}</p>" for p in (t_paras or t_data.get("paragraphs", []))),
                            "engine": clean_engine,
                            "translated_lang": disk_tlang,
                            "pass_through": bool(t_data.get("pass_through", False)),
                            "mtime": cand_mtime
                        }
                        break
                    except Exception:
                        pass

            if disk_tr_loaded:
                if lang_code not in translations_map or cand_mtime >= ch_mtime:
                    translations_map[lang_code] = disk_tr_loaded

        active_view = dict(chapter_data)
        active_lang_mode = "orig"
        active_engine = "Orijinal Metin"

        # Orijinal metindeki navigasyon / çöp satırları da temizle
        if active_view.get("paragraphs"):
            raw_orig = active_view["paragraphs"]
            if isinstance(raw_orig, str):
                raw_orig = [raw_orig]
            fixed_orig = []
            for item in raw_orig:
                s_item = str(item).strip()
                if (s_item.startswith("['") or s_item.startswith('["')) and (s_item.endswith("']") or s_item.endswith('"]')):
                    try:
                        import ast
                        parsed = ast.literal_eval(s_item)
                        if isinstance(parsed, (list, tuple)):
                            for sub in parsed:
                                sub_c = re.sub(r"\s*\n+\s*", " ", str(sub)).strip()
                                if sub_c:
                                    fixed_orig.append(sub_c)
                            continue
                    except Exception:
                        pass
                c_item = re.sub(r"\s*\n+\s*", " ", s_item).strip()
                if c_item:
                    fixed_orig.append(c_item)
            clean_orig_p = [p for p in fixed_orig if not any(re.search(pat, p) for pat in NovelScraperEngine.JUNK_LINE_PATTERNS)]
            active_view["paragraphs"] = clean_orig_p
            active_view["orig_paragraphs"] = list(clean_orig_p)
            active_view["orig_title"] = chapter_data.get("title") or target_ch.get("title") or f"Chapter {c_num}"
            active_view["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in clean_orig_p)

        req_view_key = "orig"
        if view_lang and str(view_lang).strip().lower() not in ("orig", "original"):
            req_view_key = resolve_target_lang_info(view_lang)["key"]

        if req_view_key != "orig" and req_view_key in translations_map:
            tr_obj = translations_map[req_view_key]
            cached_tlang = tr_obj.get("translated_lang") or ("Türkçe" if req_view_key == "tr" else resolve_target_lang_info(req_view_key)["label"])
            cached_key = resolve_target_lang_info(cached_tlang)["key"]
            if cached_key == req_view_key:
                active_view["title"] = tr_obj.get("title") or chapter_data.get("title")
                raw_paras = tr_obj.get("paragraphs") or chapter_data.get("paragraphs") or []
                if isinstance(raw_paras, str):
                    raw_paras = [raw_paras]
                fixed_raw_paras = []
                for item in raw_paras:
                    s_item = str(item).strip()
                    if (s_item.startswith("['") or s_item.startswith('["')) and (s_item.endswith("']") or s_item.endswith('"]')):
                        try:
                            import ast
                            parsed = ast.literal_eval(s_item)
                            if isinstance(parsed, (list, tuple)):
                                for sub in parsed:
                                    sub_c = re.sub(r"\s*\n+\s*", " ", str(sub)).strip()
                                    if sub_c:
                                        fixed_raw_paras.append(sub_c)
                                continue
                        except Exception:
                            pass
                    c_item = re.sub(r"\s*\n+\s*", " ", s_item).strip()
                    if c_item:
                        fixed_raw_paras.append(c_item)
                raw_paras = fixed_raw_paras

                if req_view_key == "tr" and raw_paras:
                    # Dinamik olarak Aurore’un -> Aurore'nin vb. morfoloji ve çöp navigasyon temizliği
                    clean_p = [p for p in raw_paras if not any(re.search(pat, p) for pat in NovelScraperEngine.JUNK_LINE_PATTERNS)]
                    clean_p = [NovelTranslationEngine.refine_turkish_prose_and_suffixes(p) for p in clean_p]
                    raw_paras = clean_p
                active_view["paragraphs"] = raw_paras
                active_view["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in raw_paras) if raw_paras else ""
                active_view["translated_lang"] = cached_tlang
                active_lang_mode = req_view_key
                active_engine = tr_obj.get("engine", "Çeviri")
                if "Gemini Uyarısı" in str(active_engine) or "HTTP 503" in str(active_engine):
                    active_engine = "Kayıtlı Çeviri (Sözlük Korumalı)"

        gloss_res = self.get_novel_glossary(novel["id"])

        return {
            "success": True,
            "novel": {
                "id": novel["id"],
                "title": novel["title"],
                "author": novel.get("author", ""),
                "cover_display_url": novel.get("cover_display_url", ""),
                "total_chapters": len(chapters),
                "glossary_count": len(gloss_res.get("glossary", {})),
                "last_read_scroll_pct": novel.get("last_read_scroll_pct", 0) if str(novel.get("last_read_chapter")) == str(target_ch["num"]) else 0
            },
            "chapter": active_view,
            "active_lang_mode": active_lang_mode,
            "active_engine": active_engine,
            "detected_lang": chapter_data.get("detected_lang", "tr"),
            "detected_lang_name": chapter_data.get("detected_lang_name", "Türkçe (TR)"),
            "available_translations": list(translations_map.keys()),
            "prev_chapter_num": prev_num,
            "next_chapter_num": next_num,
            "chapters_brief": [{"num": c["num"], "title": c["title"], "is_read": c.get("is_read", False), "downloaded": c.get("downloaded", False)} for c in chapters]
        }

    def save_reading_progress(self, novel_id, chapter_num, scroll_pct=0, mark_read=False):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False}
        novel_id = actual_id
        meta_fp = os.path.join(ndir, "novel_meta.json")
        idx_fp = os.path.join(ndir, "chapters_index.json")
        if not os.path.isfile(meta_fp):
            return {"success": False}
        try:
            with open(meta_fp, "r", encoding="utf-8") as f:
                meta = json.load(f)
            meta["last_read_chapter"] = chapter_num
            meta["last_read_scroll_pct"] = max(0, min(100, int(float(scroll_pct or 0))))
            meta["last_read_ts"] = time.time()

            ch_title = f"Bölüm {chapter_num}"
            if os.path.isfile(idx_fp):
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_list = json.load(f)
                for c in idx_list:
                    if str(c.get("num")) == str(chapter_num):
                        ch_title = c.get("title") or ch_title
                        if mark_read or meta["last_read_scroll_pct"] >= 85:
                            c["is_read"] = True
                        break
                meta["read_count"] = sum(1 for c in idx_list if c.get("is_read"))
                meta["total_chapters"] = len(idx_list)
                with open(idx_fp, "w", encoding="utf-8") as f:
                    json.dump(idx_list, f, indent=2, ensure_ascii=False)

            with open(meta_fp, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)

            self._reading_history = [
                h for h in self._reading_history
                if not (h.get("novel_id") == novel_id and str(h.get("chapter_num")) == str(chapter_num))
            ]
            self._reading_history.insert(0, {
                "novel_id": novel_id,
                "novel_title": meta.get("title", ""),
                "chapter_num": chapter_num,
                "chapter_title": ch_title,
                "scroll_pct": meta["last_read_scroll_pct"],
                "ts": time.time()
            })
            self._save_reading_history()
            invalidate_library_cache()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def mark_chapter_read_state(self, novel_id, chapter_num, is_read=True):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False}
        idx_fp = os.path.join(ndir, "chapters_index.json")
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(idx_fp):
            return {"success": False}
        try:
            with open(idx_fp, "r", encoding="utf-8") as f:
                idx_list = json.load(f)
            for c in idx_list:
                if str(c.get("num")) == str(chapter_num):
                    c["is_read"] = bool(is_read)
                    break
            with open(idx_fp, "w", encoding="utf-8") as f:
                json.dump(idx_list, f, indent=2, ensure_ascii=False)
            if os.path.isfile(meta_fp):
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                meta["read_count"] = sum(1 for c in idx_list if c.get("is_read"))
                with open(meta_fp, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2, ensure_ascii=False)
            invalidate_library_cache()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def mark_chapters_up_to(self, novel_id, chapter_num, is_read=True):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False}
        idx_fp = os.path.join(ndir, "chapters_index.json")
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(idx_fp):
            return {"success": False}
        try:
            limit_val = float(chapter_num)
            with open(idx_fp, "r", encoding="utf-8") as f:
                idx_list = json.load(f)
            for c in idx_list:
                if float(c.get("num") or 0) <= limit_val:
                    c["is_read"] = bool(is_read)
            with open(idx_fp, "w", encoding="utf-8") as f:
                json.dump(idx_list, f, indent=2, ensure_ascii=False)
            if os.path.isfile(meta_fp):
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                meta["read_count"] = sum(1 for c in idx_list if c.get("is_read"))
                meta["last_read_chapter"] = chapter_num
                with open(meta_fp, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2, ensure_ascii=False)
            invalidate_library_cache()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def toggle_favorite_novel(self, novel_id):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False}
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(meta_fp):
            return {"success": False}
        try:
            with open(meta_fp, "r", encoding="utf-8") as f:
                meta = json.load(f)
            meta["is_favorite"] = not bool(meta.get("is_favorite", False))
            with open(meta_fp, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
            invalidate_library_cache()
            return {"success": True, "is_favorite": meta["is_favorite"]}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def update_novel_metadata(self, novel_id, updates):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not isinstance(updates, dict):
            return {"success": False, "error": "Novel bulunamadı."}
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(meta_fp):
            return {"success": False, "error": "Novel bulunamadı."}
        try:
            with open(meta_fp, "r", encoding="utf-8") as f:
                meta = json.load(f)
            meta["id"] = actual_id
            for k in ("title", "author", "status", "category", "synopsis", "is_favorite", "source_url"):
                if k in updates:
                    meta[k] = updates[k]
            meta["updated_ts"] = time.time()
            with open(meta_fp, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
            invalidate_library_cache()
            return {"success": True, "novel": meta}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def create_custom_novel(self, title, author="", synopsis="", category="Okunuyor", cover_url=""):
        title = (title or "").strip()
        if not title:
            return {"success": False, "error": "Novel başlığı boş olamaz."}
        return self.download_novel_chapters({
            "title": title,
            "author": (author or "Bilinmeyen Yazar").strip(),
            "synopsis": (synopsis or "").strip(),
            "category": category or "Okunuyor",
            "cover_url": (cover_url or "").strip(),
            "chapters": []
        }, selected_chapters=[], start_now=False)

    def add_custom_chapter(self, novel_id, chapter_num, title, content_text):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        ch_dir = os.path.join(ndir, "chapters")
        idx_fp = os.path.join(ndir, "chapters_index.json")
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(meta_fp):
            return {"success": False, "error": "Novel bulunamadı."}
        os.makedirs(ch_dir, exist_ok=True)
        try:
            c_num = float(chapter_num)
            c_num = int(c_num) if c_num.is_integer() else c_num
        except Exception:
            c_num = 1

        c_title = (title or f"Bölüm {c_num}").strip()
        if not re.search(r"(?i)(?:bölüm|bolum|chapter)", c_title):
            c_title = f"Bölüm {c_num}: {c_title}"

        paras = clean_and_flow_paragraphs(content_text)
        if not paras:
            paras = [ln.strip() for ln in str(content_text or "").splitlines() if ln.strip()]
        if not paras:
            return {"success": False, "error": "Bölüm metni boş olamaz."}
        html_body = "\n".join(f"<p>{html.escape(p)}</p>" for p in paras)
        words = sum(len(p.split()) for p in paras)
        r_min = max(1, round(words / 180))

        try:
            fname_num = f"{int(float(c_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(c_num))
        fname = f"ch_{fname_num}.json"

        ch_data = {
            "num": c_num,
            "title": c_title,
            "paragraphs": paras,
            "content_html": html_body,
            "word_count": words,
            "reading_time_min": r_min,
            "source_url": "local://manual",
            "downloaded_at": time.time()
        }
        with open(os.path.join(ch_dir, fname), "w", encoding="utf-8") as f:
            json.dump(ch_data, f, indent=2, ensure_ascii=False)

        idx_list = []
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_list = json.load(f)
            except Exception:
                idx_list = []

        idx_list = [x for x in idx_list if str(x.get("num")) != str(c_num)]
        idx_list.append({
            "num": c_num,
            "title": c_title,
            "url": "local://manual",
            "downloaded": True,
            "is_read": False,
            "word_count": words,
            "reading_time_min": r_min,
            "file_name": fname
        })
        idx_list.sort(key=lambda x: float(x.get("num") or 0))
        with open(idx_fp, "w", encoding="utf-8") as f:
            json.dump(idx_list, f, indent=2, ensure_ascii=False)

        with open(meta_fp, "r", encoding="utf-8") as f:
            meta = json.load(f)
        meta["total_chapters"] = len(idx_list)
        meta["downloaded_count"] = sum(1 for x in idx_list if x.get("downloaded"))
        meta["updated_ts"] = time.time()
        with open(meta_fp, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)

        invalidate_library_cache()
        return {"success": True, "chapter_num": c_num, "total_chapters": len(idx_list)}

    def delete_novel(self, novel_id):
        if not novel_id:
            return {"success": False, "error": "Novel ID boş."}
        resolved_dir, actual_id = self._resolve_novel_dir(novel_id)
        if resolved_dir and os.path.isdir(resolved_dir):
            ndir = os.path.abspath(resolved_dir)
        else:
            ndir = os.path.abspath(os.path.join(self._novels_root(), str(novel_id)))
        root_abs = os.path.abspath(self._novels_root())
        if not ndir.startswith(root_abs + os.sep) or ndir == root_abs:
            return {"success": False, "error": "Geçersiz novel dizini."}
        if os.path.isdir(ndir):
            shutil.rmtree(ndir, ignore_errors=True)
            invalidate_library_cache()
            return {"success": True}
        return {"success": False, "error": "Klasör bulunamadı."}


    def delete_chapter(self, novel_id, chapter_num):
        """Belirtilen bölümü (ve varsa çeviri versiyonlarını) siler."""
        if not novel_id:
            return {"success": False, "error": "Novel ID boş."}
        resolved_dir, actual_id = self._resolve_novel_dir(novel_id)
        ndir = resolved_dir or os.path.join(self._novels_root(), str(novel_id))
        ch_dir = os.path.join(ndir, "chapters")
        idx_fp = os.path.join(ndir, "chapters_index.json")
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isfile(idx_fp):
            return {"success": False, "error": "Bölüm indeksi bulunamadı."}
        try:
            with open(idx_fp, "r", encoding="utf-8") as f:
                idx_list = json.load(f)
            new_list = []
            for c in idx_list:
                if str(c.get("num")) == str(chapter_num):
                    fn = c.get("file_name") or ""
                    if fn:
                        fp = os.path.join(ch_dir, fn)
                        base_no_ext = os.path.splitext(fp)[0]
                        for cand in (fp, f"{base_no_ext}_TR.json", f"{base_no_ext}_EN.json"):
                            if os.path.isfile(cand):
                                try: os.remove(cand)
                                except Exception: pass
                else:
                    new_list.append(c)
            with open(idx_fp, "w", encoding="utf-8") as f:
                json.dump(new_list, f, indent=2, ensure_ascii=False)
            if os.path.isfile(meta_fp):
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                meta["total_chapters"] = len(new_list)
                meta["downloaded_count"] = sum(1 for x in new_list if x.get("downloaded"))
                meta["read_count"] = sum(1 for x in new_list if x.get("is_read"))
                with open(meta_fp, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2, ensure_ascii=False)
            invalidate_library_cache()
            return {"success": True, "remaining": len(new_list)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def _resolve_chapter_export_data(c_meta, ch_dir, lang_mode="tr"):
        cfp = os.path.join(ch_dir, c_meta["file_name"])
        cdata = {}
        if os.path.isfile(cfp):
            try:
                with open(cfp, "r", encoding="utf-8") as f:
                    cdata = json.load(f)
            except Exception:
                pass
        orig_title = cdata.get("title") or c_meta.get("title") or f"Bölüm {c_meta.get('num', 1)}"
        orig_paras = cdata.get("paragraphs") or []
        if lang_mode == "orig":
            return orig_title, orig_paras
        target_lang = "en" if lang_mode == "en" else "tr"
        tr_map = cdata.get("translations") or {}
        tr_obj = tr_map.get(target_lang) or {}
        if not tr_obj.get("paragraphs"):
            base_no_ext = os.path.splitext(cfp)[0]
            for cand_fp in (f"{base_no_ext}_{target_lang.upper()}.json", f"{base_no_ext}_{target_lang}.json"):
                if os.path.isfile(cand_fp):
                    try:
                        with open(cand_fp, "r", encoding="utf-8") as tf:
                            tr_obj = json.load(tf)
                        break
                    except Exception:
                        pass
        tr_title = tr_obj.get("title") or orig_title
        tr_paras = tr_obj.get("paragraphs") or []
        if lang_mode == "dual" and tr_paras and orig_paras:
            dual_paras = []
            for i in range(max(len(orig_paras), len(tr_paras))):
                if i < len(orig_paras):
                    dual_paras.append(f"[ORİJİNAL] {orig_paras[i]}")
                if i < len(tr_paras):
                    dual_paras.append(tr_paras[i])
            return tr_title, dual_paras
        if tr_paras:
            return tr_title, tr_paras
        return orig_title, orig_paras

    @staticmethod
    def _generate_epub(novel, downloaded_chs, ch_dir, out_fp, lang_mode="tr"):
        title = (novel.get("title") or "Novel").strip()
        author = (novel.get("author") or "Bilinmeyen Yazar").strip()
        synopsis = (novel.get("synopsis") or "").strip()
        book_id = sanitize_slug(novel.get("id") or title) or str(uuid.uuid4())
        local_cover = novel.get("local_cover") or ""

        with zipfile.ZipFile(out_fp, "w") as zf:
            # 1. 'mimetype' MUST be uncompressed (ZIP_STORED) and the very first entry
            zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)

            # 2. META-INF/container.xml
            container_xml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
                '  <rootfiles>\n'
                '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
                '  </rootfiles>\n'
                '</container>'
            )
            zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)

            # 3. OEBPS/style.css
            style_css = (
                "body { font-family: Georgia, serif; margin: 4% 6%; line-height: 1.85; font-size: 1.05em; color: #1e1b2e; background-color: #faf9f6; }\n"
                "h1 { text-align: center; color: #6b21a8; margin: 1.6em 0 0.6em; font-size: 1.8em; }\n"
                "h2 { text-align: center; color: #7e22ce; margin: 2em 0 1em; font-size: 1.35em; border-bottom: 1px solid #e2e8f0; padding-bottom: 0.5em; }\n"
                "p { text-indent: 1.5em; margin: 0 0 0.85em 0; text-align: justify; }\n"
                ".synopsis { font-style: italic; color: #475569; background: #f1f5f9; padding: 1em 1.4em; border-left: 4px solid #a855f7; border-radius: 4px; margin: 2em 0; }\n"
                ".cover-wrap { text-align: center; margin: 2em auto; }\n"
                ".cover-wrap img { max-width: 90%; max-height: 85vh; object-fit: contain; }\n"
            )
            zf.writestr("OEBPS/style.css", style_css, compress_type=zipfile.ZIP_DEFLATED)

            # 4. Cover image handling
            has_cover = False
            cover_ext = "jpg"
            cover_mime = "image/jpeg"
            if local_cover and os.path.isfile(local_cover):
                ext = os.path.splitext(local_cover)[1].lower()
                if ext in (".jpg", ".jpeg", ".png", ".webp"):
                    cover_ext = "png" if ext == ".png" else "webp" if ext == ".webp" else "jpg"
                    cover_mime = f"image/{cover_ext}"
                    try:
                        with open(local_cover, "rb") as cf:
                            zf.writestr(f"OEBPS/cover.{cover_ext}", cf.read(), compress_type=zipfile.ZIP_DEFLATED)
                        has_cover = True
                    except Exception:
                        has_cover = False

            if has_cover:
                cover_xhtml = (
                    '<?xml version="1.0" encoding="utf-8"?>\n'
                    '<!DOCTYPE html>\n'
                    '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">\n'
                    '<head><title>Kapak</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
                    '<body style="margin:0;padding:0;text-align:center;">\n'
                    f'<div class="cover-wrap"><img src="cover.{cover_ext}" alt="Kapak"/></div>\n'
                    '</body></html>'
                )
                zf.writestr("OEBPS/cover.xhtml", cover_xhtml, compress_type=zipfile.ZIP_DEFLATED)

            # Info page
            syn_html = f'<div class="synopsis"><strong>Özet:</strong><br/>{html.escape(synopsis)}</div>' if synopsis else ''
            info_xhtml = (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<!DOCTYPE html>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml">\n'
                '<head><title>Kitap Bilgisi</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
                '<body>\n'
                f'<h1>{html.escape(title)}</h1>\n'
                f'<p style="text-align:center;color:#64748b;"><strong>Yazar:</strong> {html.escape(author)}</p>\n'
                f'<p style="text-align:center;color:#64748b;"><strong>Toplam Bölüm:</strong> {len(downloaded_chs)}</p>\n'
                f'{syn_html}\n'
                '</body></html>'
            )
            zf.writestr("OEBPS/info.xhtml", info_xhtml, compress_type=zipfile.ZIP_DEFLATED)

            # Chapters & Navigation
            manifest_items = [
                '<item id="style" href="style.css" media-type="text/css"/>',
                '<item id="info" href="info.xhtml" media-type="application/xhtml+xml"/>',
                '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
            ]
            spine_items = [
                '<itemref idref="info"/>'
            ]
            navpoints = []

            if has_cover:
                manifest_items.insert(0, f'<item id="cover-img" href="cover.{cover_ext}" media-type="{cover_mime}" properties="cover-image"/>')
                manifest_items.insert(1, '<item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>')
                spine_items.insert(0, '<itemref idref="cover-page"/>')

            for idx, c in enumerate(downloaded_chs, 1):
                ch_title, paragraphs = AppApi._resolve_chapter_export_data(c, ch_dir, lang_mode=lang_mode)
                paras_xml = "\n".join(f"<p>{html.escape(p)}</p>" for p in paragraphs) if paragraphs else "<p></p>"
                ch_file = f"chapter_{idx:04d}.xhtml"
                ch_xhtml = (
                    '<?xml version="1.0" encoding="utf-8"?>\n'
                    '<!DOCTYPE html>\n'
                    '<html xmlns="http://www.w3.org/1999/xhtml">\n'
                    f'<head><title>{html.escape(ch_title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
                    '<body>\n'
                    f'<h2>{html.escape(ch_title)}</h2>\n'
                    f'{paras_xml}\n'
                    '</body></html>'
                )
                zf.writestr(f"OEBPS/{ch_file}", ch_xhtml, compress_type=zipfile.ZIP_DEFLATED)

                item_id = f"ch_{idx:04d}"
                manifest_items.append(f'<item id="{item_id}" href="{ch_file}" media-type="application/xhtml+xml"/>')
                spine_items.append(f'<itemref idref="{item_id}"/>')
                navpoints.append(
                    f'  <navPoint id="nav_{idx}" playOrder="{idx}">\n'
                    f'    <navLabel><text>{html.escape(ch_title)}</text></navLabel>\n'
                    f'    <content src="{ch_file}"/>\n'
                    f'  </navPoint>'
                )

            # content.opf
            cover_meta = f'    <meta name="cover" content="cover-img"/>\n' if has_cover else ''
            content_opf = (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id">\n'
                '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
                f'    <dc:identifier id="pub-id">urn:uuid:{book_id}</dc:identifier>\n'
                f'    <dc:title>{html.escape(title)}</dc:title>\n'
                f'    <dc:creator>{html.escape(author)}</dc:creator>\n'
                '    <dc:language>tr</dc:language>\n'
                f'    <dc:description>{html.escape(synopsis)}</dc:description>\n'
                f'{cover_meta}'
                '  </metadata>\n'
                '  <manifest>\n'
                + "\n    ".join(manifest_items) + "\n"
                '  </manifest>\n'
                '  <spine toc="ncx">\n'
                + "\n    ".join(spine_items) + "\n"
                '  </spine>\n'
                '</package>'
            )
            zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)

            # toc.ncx
            toc_ncx = (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
                '  <head>\n'
                f'    <meta name="dtb:uid" content="urn:uuid:{book_id}"/>\n'
                '    <meta name="dtb:depth" content="1"/>\n'
                '    <meta name="dtb:totalPageCount" content="0"/>\n'
                '    <meta name="dtb:maxPageNumber" content="0"/>\n'
                '  </head>\n'
                f'  <docTitle><text>{html.escape(title)}</text></docTitle>\n'
                f'  <docAuthor><text>{html.escape(author)}</text></docAuthor>\n'
                '  <navMap>\n'
                + "\n".join(navpoints) + "\n"
                '  </navMap>\n'
                '</ncx>'
            )
            zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)

    @staticmethod
    def _generate_pdf(novel, downloaded_chs, ch_dir, out_fp, lang_mode="tr"):
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib import colors

        font_name = "Helvetica"
        for f in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
            if os.path.isfile(f):
                try:
                    pdfmetrics.registerFont(TTFont("TurkishBookFont", f))
                    font_name = "TurkishBookFont"
                    break
                except Exception:
                    pass

        doc = SimpleDocTemplate(out_fp, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        title_style = ParagraphStyle("TStyle", fontName=font_name, fontSize=24, leading=28, spaceAfter=15, alignment=1, textColor=colors.HexColor("#6b21a8"))
        sub_style = ParagraphStyle("SubStyle", fontName=font_name, fontSize=12, leading=16, spaceAfter=25, alignment=1, textColor=colors.HexColor("#475569"))
        h2_style = ParagraphStyle("H2Style", fontName=font_name, fontSize=15, leading=19, spaceBefore=14, spaceAfter=10, textColor=colors.HexColor("#7e22ce"))
        p_style = ParagraphStyle("PStyle", fontName=font_name, fontSize=10.5, leading=15.5, spaceAfter=7)
        orig_p_style = ParagraphStyle("OrigStyle", fontName=font_name, fontSize=9.5, leading=14, spaceAfter=3, textColor=colors.HexColor("#64748b"))

        mode_names = {"tr": "Türkçe Çeviri", "orig": "Orijinal İngilizce", "dual": "İki Dilli (Bilingual)"}
        mode_label = mode_names.get(lang_mode, "Standart")

        story = [
            Spacer(1, 40),
            Paragraph(html.escape(novel.get("title", "İsimsiz Novel")), title_style),
            Paragraph(f"Yazar: {html.escape(novel.get('author', 'Bilinmeyen Yazar'))} • {len(downloaded_chs)} Bölüm • Versiyon: {mode_label}", sub_style),
            PageBreak()
        ]

        for c in downloaded_chs:
            cfp = os.path.join(ch_dir, c["file_name"])
            if not os.path.isfile(cfp):
                continue
            try:
                with open(cfp, "r", encoding="utf-8") as cf:
                    cdata = json.load(cf)
            except Exception:
                continue

            tr_map = cdata.get("translations") or {}
            tr_data = tr_map.get("tr") or {}
            orig_paras = cdata.get("paragraphs") or []
            tr_paras = tr_data.get("paragraphs") or []

            ch_title = cdata.get("title", c.get("title", f"Bölüm {c.get('num', 1)}"))
            if lang_mode == "tr" and tr_data.get("title"):
                ch_title = tr_data.get("title")

            story.append(Paragraph(html.escape(ch_title), h2_style))

            if lang_mode == "dual" and tr_paras and orig_paras:
                for i in range(max(len(orig_paras), len(tr_paras))):
                    if i < len(orig_paras):
                        story.append(Paragraph(html.escape(orig_paras[i]), orig_p_style))
                    if i < len(tr_paras):
                        story.append(Paragraph(html.escape(tr_paras[i]), p_style))
            elif lang_mode == "tr" and tr_paras:
                for p in tr_paras:
                    story.append(Paragraph(html.escape(p), p_style))
            else:
                for p in orig_paras:
                    story.append(Paragraph(html.escape(p), p_style))

            story.append(PageBreak())

        doc.build(story)

    def export_novel_book(self, novel_id, fmt="epub", lang_mode="tr"):
        details = self.get_novel_details(novel_id)
        if not details.get("success"):
            return details
        novel = details["novel"]
        ndir = os.path.join(self._novels_root(), novel["id"])
        ch_dir = os.path.join(ndir, "chapters")
        exports_dir = os.path.join(ensure_library_directories(self._settings.get("library_dir")), "Exports")
        os.makedirs(exports_dir, exist_ok=True)

        downloaded_chs = [c for c in novel.get("chapters", []) if c.get("downloaded") and c.get("file_name")]
        if not downloaded_chs:
            return {"success": False, "error": "Dışa aktarılacak indirilen bölüm bulunamadı."}

        safe_name = sanitize_slug(novel["title"])
        if fmt == "txt":
            out_fp = os.path.join(exports_dir, f"{safe_name}_Tam_Kitap.txt")
            with open(out_fp, "w", encoding="utf-8") as out:
                out.write(f"======================================================================\n")
                out.write(f"  {novel['title'].upper()}\n")
                out.write(f"  Yazar: {novel.get('author', '')} | Bölüm Sayısı: {len(downloaded_chs)}\n")
                out.write(f"======================================================================\n\n")
                for c in downloaded_chs:
                    ch_title, paras = self._resolve_chapter_export_data(c, ch_dir, lang_mode=lang_mode)
                    out.write(f"\n----------------------------------------------------------------------\n")
                    out.write(f"  {ch_title}\n")
                    out.write(f"----------------------------------------------------------------------\n\n")
                    for p in paras:
                        out.write(p + "\n\n")
        elif fmt == "epub":
            out_fp = os.path.join(exports_dir, f"{safe_name}_Tam_Kitap.epub")
            try:
                self._generate_epub(novel, downloaded_chs, ch_dir, out_fp, lang_mode=lang_mode)
            except Exception as e:
                return {"success": False, "error": f"EPUB oluşturulamadı: {str(e)}"}
        elif fmt == "pdf":
            out_fp = os.path.join(exports_dir, f"{safe_name}_{lang_mode}.pdf")
            try:
                self._generate_pdf(novel, downloaded_chs, ch_dir, out_fp, lang_mode=lang_mode)
            except Exception as e:
                return {"success": False, "error": f"PDF oluşturulamadı: {str(e)}"}
        else:
            out_fp = os.path.join(exports_dir, f"{safe_name}_Tam_Kitap.html")
            with open(out_fp, "w", encoding="utf-8") as out:
                out.write(
                    f"<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'>"
                    f"<title>{html.escape(novel['title'])}</title>"
                    f"<style>body{{background:#0d0b14;color:#e2e8f0;font-family:Georgia,serif;max-width:780px;margin:40px auto;padding:0 24px;line-height:1.85;font-size:19px}}"
                    f"h1{{color:#a855f7;text-align:center}}h2{{color:#c084fc;border-bottom:1px solid rgba(255,255,255,0.1);padding-bottom:10px;margin-top:48px}}"
                    f"p{{margin-bottom:18px}}</style></head><body>"
                    f"<h1>{html.escape(novel['title'])}</h1>"
                    f"<p style='text-align:center;color:#94a3b8'>Yazar: {html.escape(novel.get('author',''))} • {len(downloaded_chs)} Bölüm</p>"
                )
                for c in downloaded_chs:
                    ch_title, paras = self._resolve_chapter_export_data(c, ch_dir, lang_mode=lang_mode)
                    out.write(f"<h2>{html.escape(ch_title)}</h2>\n")
                    out.write("\n".join(f"<p>{html.escape(p)}</p>" for p in paras))
                out.write("</body></html>")

        return {"success": True, "path": out_fp, "format": fmt}

    def import_novel_from_txt(self, file_path_or_content, novel_title="", author="Bilinmeyen Yazar", category="Okunuyor"):
        """TXT dosyasını veya metni akıllı bölüm tespitiyle kütüphaneye yeni bir novel olarak aktarır."""
        if os.path.isfile(file_path_or_content):
            try:
                with open(file_path_or_content, "rb") as f:
                    raw = f.read()
                content = _decode_http_bytes(raw)
                if not novel_title:
                    base_name = os.path.splitext(os.path.basename(file_path_or_content))[0]
                    novel_title = base_name.replace("_", " ").strip()
            except Exception as e:
                return {"success": False, "error": f"Dosya okunamadı: {str(e)}"}
        else:
            content = str(file_path_or_content or "")

        if not content.strip():
            return {"success": False, "error": "İçe aktarılacak metin bulunamadı."}

        novel_title = (novel_title or "İçe Aktarılan Novel").strip()

        pattern = re.compile(
            r"(?im)^\s*(?:(?:bölüm|bolum|bö\s*lüm|chapter|part|kısım)\s*(\d+(?:\.\d+)?)|(?:(\d+(?:\.\d+)?)\.\s*(?:bölüm|bolum|bö\s*lüm|chapter|kısım))|(?:(?:BİRiNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ|ALTINCI|YEDİNCİ|SEKİZİNCİ|DOKUZUNCU|ONUNCU|[IVXLCDM]+)\s+(?:KISIM|BÖLÜM|Kısım|Bölüm)))\s*[:\-–—]?\s*(.*)$"
        )
        matches = list(pattern.finditer(content))
        chapters_data = []

        if matches:
            for idx, m in enumerate(matches):
                c_num_str = m.group(1) or m.group(2) or str(idx + 1)
                sub_title = (m.group(3) or "").strip()
                try:
                    c_num = float(c_num_str)
                    c_num = int(c_num) if c_num.is_integer() else c_num
                except Exception:
                    c_num = idx + 1
                start_pos = m.end()
                end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
                ch_body = content[start_pos:end_pos].strip()
                ch_title = f"Bölüm {c_num}: {sub_title}" if sub_title else f"Bölüm {c_num}"
                chapters_data.append((c_num, ch_title, ch_body))
        else:
            chapters_data.append((1, f"Bölüm 1: {novel_title}", content.strip()))

        create_res = self.create_custom_novel(novel_title, author=author, category=category)
        if not create_res.get("success"):
            return create_res
        n_id = create_res.get("novel_id")

        added_cnt = 0
        for c_num, c_title, c_body in chapters_data:
            if c_body:
                self.add_custom_chapter(n_id, c_num, c_title, c_body)
                added_cnt += 1

        invalidate_library_cache()
        return {"success": True, "novel_id": n_id, "novel_title": novel_title, "chapter_count": added_cnt}

    def select_and_import_txt_novel(self):
        """Kullanıcıya dosya seçtirip TXT dosyasını novel olarak kütüphaneye aktarır."""
        if _MAIN_WIN is None or webview is None:
            return {"success": False, "error": "Pencere hazır değil."}
        try:
            file_types = ("Metin Dosyaları (*.txt)", "Tüm Dosyalar (*.*)")
            res = _MAIN_WIN.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
            if res and len(res) > 0:
                chosen = res[0]
                return self.import_novel_from_txt(chosen)
        except Exception as e:
            return {"success": False, "error": str(e)}
        return {"success": False, "error": "Dosya seçilmedi."}

    def import_novel_from_pdf(self, file_path_or_content, novel_title="", author="Bilinmeyen Yazar", category="Okunuyor"):
        """PDF dosyasından sayfa ve bölümleri çıkarıp kütüphaneye yeni bir novel olarak ekler."""
        from pypdf import PdfReader
        if not os.path.isfile(file_path_or_content):
            return {"success": False, "error": "PDF dosyası bulunamadı."}

        try:
            reader = PdfReader(file_path_or_content)
        except Exception as e:
            return {"success": False, "error": f"PDF dosyası açılamadı: {str(e)}"}

        if not novel_title:
            novel_title = os.path.splitext(os.path.basename(file_path_or_content))[0].replace("_", " ").strip()

        meta = reader.metadata or {}
        if meta and getattr(meta, "title", None) and novel_title == "İçe Aktarılan Novel":
            novel_title = str(meta.title).strip()
        if meta and getattr(meta, "author", None) and author == "Bilinmeyen Yazar":
            author = str(meta.author).strip()

        total_pages = len(reader.pages)
        # 1. Başlık ve Yazar tespitine destek
        top_lines_sample = []
        for i in range(min(5, total_pages), min(45, total_pages)):
            try:
                t_sample = reader.pages[i].extract_text() or ""
                lines_sample = [l.strip() for l in t_sample.splitlines() if l.strip()]
                if lines_sample:
                    top_lines_sample.append(lines_sample[0])
            except Exception:
                pass

        def _norm_header(s):
            return re.sub(r"[^a-zA-ZçğıöşüÇĞİÖŞÜ]", "", str(s).lower())

        header_counts = {}
        for l in top_lines_sample:
            nh = _norm_header(l)
            if len(nh) >= 4:
                header_counts[nh] = header_counts.get(nh, 0) + 1
        common_headers = {k for k, v in header_counts.items() if v >= 3}

        footer_pat = re.compile(
            r"^(?:(?:\d+\s*(?:F\s*:\s*\d+)?)|(?:[-–—]?\s*\d+\s*[-–—]?)|(?:sayfa\s*\d+)|(?:[0-9\s]{1,5}))\s*$",
            re.I
        )

        cleaned_pages = []
        for i in range(total_pages):
            try:
                p_txt = reader.pages[i].extract_text() or ""
            except Exception:
                p_txt = ""
            lines = [l.strip() for l in p_txt.splitlines() if l.strip()]
            if not lines:
                continue
            # Sayfa üstü yazar / kitap adı tekrarı temizliği
            if len(lines) > 1 and _norm_header(lines[0]) in common_headers:
                lines = lines[1:]
            # Sayfa altı numara ve baskı damgası temizliği
            if lines and footer_pat.match(lines[-1]):
                lines = lines[:-1]
            if lines:
                cleaned_pages.append("\n".join(lines))

        full_text = "\n\n".join(cleaned_pages)
        if not full_text.strip():
            return {"success": False, "error": "PDF içinde okunabilir metin bulunamadı (Taranmış resim olabilir)."}

        pattern = re.compile(
            r"(?im)^\s*(?:(?P<part>(?:BiRiNCi|BİRİNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ|ALTINCI|YEDİNCİ|SEKİZİNCİ|DOKUZUNCU|ONUNCU|[IVXLCDM]+)\s+(?:KISIM|Kısım|BÖLÜM|Bölüm))|(?P<chap>(?:bölüm|bolum|bö\s*lüm|chapter)\s*(\d+(?:\.\d+)?))|(?P<chap_dot>(\d+(?:\.\d+)?)\.\s*(?:bölüm|bolum|bö\s*lüm|chapter)))\s*[:\-–—]?\s*(?P<subtitle>.*)$"
        )
        matches = list(pattern.finditer(full_text))
        chapters_data = []

        if matches:
            # 1. Kısım / 1. Bölümden önceki ön söz veya karakter listesi varsa "Giriş ve Karakterler" olarak ekle
            first_m = matches[0]
            preamble = full_text[:first_m.start()].strip()
            preamble_paras = clean_and_flow_paragraphs(preamble)
            if preamble_paras and len(preamble_paras) >= 2:
                chapters_data.append((1, "Giriş ve Karakterler", "\n\n".join(preamble_paras)))

            cur_part_prefix = ""
            ch_counter = len(chapters_data) + 1

            for idx, m in enumerate(matches):
                part_txt = m.group("part")
                chap_num = m.group(3) or m.group(4)
                sub_title = (m.group("subtitle") or "").strip()

                if part_txt and not chap_num:
                    cur_part_prefix = part_txt.title().strip()

                start_pos = m.end()
                end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
                raw_body = full_text[start_pos:end_pos].strip()

                # Bölüm gövdesini akıcı paragraflara dönüştür
                flowed_paras = clean_and_flow_paragraphs(raw_body)
                if not flowed_paras:
                    continue

                ch_body = "\n\n".join(flowed_paras)

                if chap_num:
                    try:
                        c_val = float(chap_num)
                        c_val = int(c_val) if c_val.is_integer() else c_val
                    except Exception:
                        c_val = ch_counter
                else:
                    c_val = ch_counter

                if cur_part_prefix:
                    title_name = f"{cur_part_prefix} - Bölüm {c_val}"
                else:
                    title_name = f"Bölüm {c_val}"

                if sub_title and len(sub_title) < 80:
                    title_name = f"{title_name}: {sub_title}"

                chapters_data.append((ch_counter, title_name, ch_body))
                ch_counter += 1
        else:
            pages = [p.extract_text().strip() for p in reader.pages if p.extract_text() and p.extract_text().strip()]
            chunk_size = 5
            for i in range(0, len(pages), chunk_size):
                c_num = (i // chunk_size) + 1
                chunk_body = "\n\n".join(clean_and_flow_paragraphs("\n\n".join(pages[i:i + chunk_size])))
                c_title = f"Kısım {c_num} (Sayfa {i+1}-{min(i+chunk_size, len(pages))})"
                chapters_data.append((c_num, c_title, chunk_body))

        create_res = self.create_custom_novel(novel_title, author=author, category=category)
        if not create_res.get("success"):
            return create_res
        n_id = create_res.get("novel_id")

        added_cnt = 0
        for c_num, c_title, c_body in chapters_data:
            if c_body:
                self.add_custom_chapter(n_id, c_num, c_title, c_body)
                added_cnt += 1

        invalidate_library_cache()
        return {"success": True, "novel_id": n_id, "novel_title": novel_title, "chapter_count": added_cnt}

    def select_and_import_pdf_novel(self):
        """Kullanıcıya dosya seçtirip PDF dosyasını novel olarak kütüphaneye aktarır."""
        if _MAIN_WIN is None or webview is None:
            return {"success": False, "error": "Pencere hazır değil."}
        try:
            file_types = ("PDF Kitap Dosyaları (*.pdf)", "Tüm Dosyalar (*.*)")
            res = _MAIN_WIN.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
            if res and len(res) > 0 and os.path.isfile(res[0]):
                return self.import_novel_from_pdf(res[0])
            return {"success": False, "error": "Dosya seçilmedi."}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def export_novel_package(self, novel_id):
        """Tüm novel verilerini (İngilizce + Türkçe çeviriler, sözlük, kapak) tek bir .revspack (ZIP) dosyası olarak dışa aktarır."""
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel klasörü bulunamadı."}
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if not os.path.isdir(ndir) or not os.path.isfile(meta_fp):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        try:
            with open(meta_fp, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception as e:
            return {"success": False, "error": f"Meta okunamadı: {str(e)}"}

        # Kapak dosyasının ndir içine dahil olduğundan ve pakete gireceğinden emin ol
        local_cov = meta.get("local_cover") or ""
        cover_found_in_ndir = False
        for c_fn in os.listdir(ndir):
            if c_fn.lower().startswith("cover.") and os.path.splitext(c_fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp"):
                cover_found_in_ndir = True
                meta["local_cover"] = os.path.join(ndir, c_fn)
                break

        if not cover_found_in_ndir and local_cov and os.path.isfile(local_cov):
            try:
                cov_ext = os.path.splitext(local_cov)[1].lower() or ".jpg"
                cov_dst = os.path.join(ndir, f"cover{cov_ext}")
                shutil.copy2(local_cov, cov_dst)
                meta["local_cover"] = cov_dst
                cover_found_in_ndir = True
            except Exception:
                pass

        if not cover_found_in_ndir and meta.get("cover_url"):
            c_url = meta["cover_url"].strip()
            if c_url.startswith("data:image/"):
                try:
                    b64_part = c_url.split(",", 1)[-1]
                    raw_bytes = base64.b64decode(b64_part)
                    cov_ext = ".png" if "data:image/png" in c_url else ".webp" if "data:image/webp" in c_url else ".jpg"
                    cov_dst = os.path.join(ndir, f"cover{cov_ext}")
                    with open(cov_dst, "wb") as cf:
                        cf.write(raw_bytes)
                    meta["local_cover"] = cov_dst
                    cover_found_in_ndir = True
                except Exception:
                    pass
            elif c_url.startswith("http"):
                try:
                    cov_ext = os.path.splitext(urllib.parse.urlparse(c_url).path)[1].lower()
                    if cov_ext not in (".jpg", ".jpeg", ".png", ".webp"):
                        cov_ext = ".jpg"
                    cov_dst = os.path.join(ndir, f"cover{cov_ext}")
                    if safe_download_file(c_url, cov_dst, timeout=15):
                        meta["local_cover"] = cov_dst
                        cover_found_in_ndir = True
                except Exception:
                    pass
            else:
                rel_clean = c_url.replace("web/", "").lstrip("/\\")
                fname = os.path.basename(rel_clean)
                cand_dirs = [
                    os.path.join(WEB_DIR, "explore_covers"),
                    os.path.join(BASE_DIR, "web", "explore_covers"),
                    os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "explore_covers"),
                    os.path.join(os.getcwd(), "web", "explore_covers"),
                    os.path.join(getattr(sys, "_MEIPASS", ""), "web", "explore_covers") if getattr(sys, "_MEIPASS", "") else "",
                ]
                for cdir in cand_dirs:
                    if not cdir or not os.path.isdir(cdir):
                        continue
                    cf = os.path.join(cdir, fname)
                    if os.path.isfile(cf) and os.path.getsize(cf) > 0:
                        cov_ext = os.path.splitext(cf)[1].lower() or ".jpg"
                        cov_dst = os.path.join(ndir, f"cover{cov_ext}")
                        try:
                            shutil.copy2(cf, cov_dst)
                            meta["local_cover"] = cov_dst
                            cover_found_in_ndir = True
                            break
                        except Exception:
                            pass

        try:
            with open(meta_fp, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

        exports_dir = os.path.join(ensure_library_directories(self._settings.get("library_dir")), "Exports")
        os.makedirs(exports_dir, exist_ok=True)
        safe_name = sanitize_slug(meta.get("title", str(novel_id)))
        out_fp = os.path.join(exports_dir, f"{safe_name}.revspack")
        out_fp_zip = os.path.join(exports_dir, f"{safe_name}.zip")

        try:
            with zipfile.ZipFile(out_fp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(ndir):
                    for fn in files:
                        fp = os.path.join(root, fn)
                        rel_path = os.path.relpath(fp, ndir)
                        zf.write(fp, rel_path)
            # Mobil dosya yöneticileri bazı Android sürümlerinde özel uzantıları gizleyebildiği için aynı anda .zip eşleniğini de hazır tut
            try:
                shutil.copy2(out_fp, out_fp_zip)
            except Exception:
                pass
            return {"success": True, "path": out_fp, "zip_path": out_fp_zip, "file_name": os.path.basename(out_fp), "novel_title": meta.get("title", "")}
        except Exception as e:
            return {"success": False, "error": f"Paket oluşturulamadı: {str(e)}"}

    def import_novel_package(self, file_path):
        """Başka bir cihazdan alınan .revspack (veya .zip) dosyasını tüm dilleri ve bölümleriyle kütüphaneye aktarır."""
        if not os.path.isfile(file_path):
            return {"success": False, "error": "Paket dosyası bulunamadı."}

        try:
            with zipfile.ZipFile(file_path, "r") as zf:
                names = zf.namelist()
                if "novel_meta.json" not in names:
                    return {"success": False, "error": "Geçersiz kitap paketi: novel_meta.json bulunamadı."}
                meta_raw = zf.read("novel_meta.json").decode("utf-8")
                meta = json.loads(meta_raw)
                novel_id = meta.get("id") or sanitize_slug(meta.get("title", "kitap"))
                
                target_dir = os.path.join(self._novels_root(), novel_id)
                os.makedirs(target_dir, exist_ok=True)
                zf.extractall(target_dir)

                # Yeni makinedeki / hedef klasördeki yerel kapağı bul ve novel_meta.json'a bağla
                found_cov = None
                for c_fn in os.listdir(target_dir):
                    if c_fn.lower().startswith("cover.") and os.path.splitext(c_fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp"):
                        found_cov = os.path.join(target_dir, c_fn)
                        break

                target_meta_fp = os.path.join(target_dir, "novel_meta.json")
                if os.path.isfile(target_meta_fp):
                    try:
                        with open(target_meta_fp, "r", encoding="utf-8") as mf:
                            imported_meta = json.load(mf)
                        if found_cov:
                            imported_meta["local_cover"] = found_cov
                        elif imported_meta.get("cover_url"):
                            c_url = imported_meta["cover_url"].strip()
                            if c_url.startswith("http"):
                                cov_ext = os.path.splitext(urllib.parse.urlparse(c_url).path)[1].lower()
                                if cov_ext not in (".jpg", ".jpeg", ".png", ".webp"):
                                    cov_ext = ".jpg"
                                dl_cov = os.path.join(target_dir, f"cover{cov_ext}")
                                if safe_download_file(c_url, dl_cov, timeout=15):
                                    imported_meta["local_cover"] = dl_cov
                            else:
                                rel_clean = c_url.replace("web/", "").lstrip("/\\")
                                local_cand = os.path.join(WEB_DIR, rel_clean)
                                if os.path.isfile(local_cand):
                                    cov_ext = os.path.splitext(local_cand)[1].lower() or ".jpg"
                                    dl_cov = os.path.join(target_dir, f"cover{cov_ext}")
                                    try:
                                        shutil.copy2(local_cand, dl_cov)
                                        imported_meta["local_cover"] = dl_cov
                                    except Exception:
                                        pass
                        with open(target_meta_fp, "w", encoding="utf-8") as mf:
                            json.dump(imported_meta, mf, indent=2, ensure_ascii=False)
                    except Exception:
                        pass

            invalidate_library_cache()
            return {"success": True, "novel_id": novel_id, "title": meta.get("title", ""), "chapters_count": meta.get("total_chapters", 0)}
        except Exception as e:
            return {"success": False, "error": f"Paket içe aktarılamadı: {str(e)}"}

    def reset_novel_translations(self, novel_id, target_lang="tr"):
        """
        Kullanıcının isteğiyle çevrilen romanın çevrilmiş bölümlerini siler,
        orijinal roman bölümlerini ve kütüphane kaydını aynen muhafaza eder.
        target_lang: 'tr' (varsayılan), 'en' veya 'all'
        """
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        ndir = os.path.join(self._novels_root(), sanitize_slug(str(novel_id)))
        if not os.path.isdir(ndir):
            ndir = os.path.join(self._novels_root(), str(novel_id))
        if not os.path.isdir(ndir):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        ch_dir = os.path.join(ndir, "chapters")
        t_lang = (target_lang or "tr").lower()
        deleted_count = 0

        # 1. chapters/ altındaki çeviri dosyalarını sil (örn: ch_0001_TR.json)
        if os.path.isdir(ch_dir):
            for fn in os.listdir(ch_dir):
                fp = os.path.join(ch_dir, fn)
                if not os.path.isfile(fp):
                    continue
                fn_lower = fn.lower()
                is_target_tr = False
                if t_lang in ("tr", "all") and ("_tr.json" in fn_lower or fn_lower.endswith("_tr.json")):
                    is_target_tr = True
                elif t_lang in ("en", "all") and ("_en.json" in fn_lower or fn_lower.endswith("_en.json")):
                    is_target_tr = True

                if is_target_tr:
                    try:
                        os.remove(fp)
                        deleted_count += 1
                    except Exception:
                        pass
                elif fn_lower.startswith("ch_") and fn_lower.endswith(".json"):
                    # Orijinal bölüm JSON dosyası: içindeki translations sözlüğünü temizle
                    try:
                        with open(fp, "r", encoding="utf-8") as f:
                            cdata = json.load(f)
                        c_trans = cdata.get("translations")
                        if isinstance(c_trans, dict):
                            changed = False
                            if t_lang == "all":
                                cdata["translations"] = {}
                                changed = True
                            elif t_lang in c_trans:
                                del c_trans[t_lang]
                                cdata["translations"] = c_trans
                                changed = True
                            if changed:
                                with open(fp, "w", encoding="utf-8") as f:
                                    json.dump(cdata, f, indent=2, ensure_ascii=False)
                    except Exception:
                        pass

        # 2. chapters_index.json içinden saved_langs ve title_tr güncelle
        idx_fp = os.path.join(ndir, "chapters_index.json")
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_list = json.load(f)
                if isinstance(idx_list, list):
                    for item in idx_list:
                        s_langs = list(item.get("saved_langs") or [])
                        if t_lang == "all":
                            s_langs = []
                            item.pop("title_tr", None)
                            item.pop("title_en", None)
                        else:
                            if t_lang in s_langs:
                                s_langs.remove(t_lang)
                            item.pop(f"title_{t_lang}", None)
                        item["saved_langs"] = s_langs
                    with open(idx_fp, "w", encoding="utf-8") as f:
                        json.dump(idx_list, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        # 3. novel_meta.json içinden saved_languages güncelle
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                s_langs = list(meta.get("saved_languages") or [])
                if t_lang == "all":
                    s_langs = []
                else:
                    if t_lang in s_langs:
                        s_langs.remove(t_lang)
                meta["saved_languages"] = s_langs
                with open(meta_fp, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        invalidate_library_cache()
        return {
            "success": True,
            "novel_id": novel_id,
            "deleted_count": deleted_count,
            "message": "Çevrilmiş bölümler başarıyla silindi. Orijinal İngilizce bölümler kütüphanede korundu."
        }

    def delete_chapter_translation(self, novel_id, chapter_num, target_lang="tr"):
        """
        Yalnızca belirtilen bölümün çeviri versiyonunu siler; orijinal metne,
        kütüphane kaydına ve diğer bölümlere kesinlikle dokunmaz.
        """
        if not novel_id:
            return {"success": False, "error": "Novel ID boş."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not os.path.isdir(ndir):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        ch_dir = os.path.join(ndir, "chapters")
        t_lang = (target_lang or "tr").lower().strip()
        try:
            fname_num = f"{int(float(chapter_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(chapter_num))

        # 1. ch_XXXX_TR.json veya chapter_X_TR.json disk dosyalarını sil
        cand_files = [
            f"ch_{fname_num}_{t_lang.upper()}.json",
            f"ch_{fname_num}_{t_lang}.json",
            f"chapter_{chapter_num}_{t_lang.upper()}.json",
            f"chapter_{chapter_num}_{t_lang}.json",
            f"chapter_{fname_num}_{t_lang.upper()}.json",
            f"chapter_{fname_num}_{t_lang}.json"
        ]
        for cand in cand_files:
            cand_path = os.path.join(ch_dir, cand)
            if os.path.isfile(cand_path):
                try:
                    os.remove(cand_path)
                except Exception:
                    pass

        # 2. Orijinal ch_XXXX.json dosyasının paragraphs alanına dokunmadan sadece translations[target_lang] sil
        orig_fp = os.path.join(ch_dir, f"ch_{fname_num}.json")
        if not os.path.isfile(orig_fp):
            # chapters_index üzerinden dosya adını bul
            idx_fp_lookup = os.path.join(ndir, "chapters_index.json")
            if os.path.isfile(idx_fp_lookup):
                try:
                    with open(idx_fp_lookup, "r", encoding="utf-8") as f:
                        c_idx = json.load(f)
                    for item in c_idx:
                        if str(item.get("num")) == str(chapter_num) and item.get("file_name"):
                            orig_fp = os.path.join(ch_dir, item["file_name"])
                            break
                except Exception:
                    pass

        if os.path.isfile(orig_fp):
            try:
                with open(orig_fp, "r", encoding="utf-8") as f:
                    cdata = json.load(f)
                c_trans = cdata.get("translations")
                if isinstance(c_trans, dict) and t_lang in c_trans:
                    del c_trans[t_lang]
                    cdata["translations"] = c_trans
                    with open(orig_fp, "w", encoding="utf-8") as f:
                        json.dump(cdata, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        # 3. chapters_index.json içinde sadece bu bölümün saved_langs ve title_tr alanını kaldır
        idx_fp = os.path.join(ndir, "chapters_index.json")
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_list = json.load(f)
                if isinstance(idx_list, list):
                    for item in idx_list:
                        if str(item.get("num")) == str(chapter_num):
                            s_langs = list(item.get("saved_langs") or [])
                            if t_lang in s_langs:
                                s_langs.remove(t_lang)
                            item["saved_langs"] = s_langs
                            item.pop(f"title_{t_lang}", None)
                            break
                    with open(idx_fp, "w", encoding="utf-8") as f:
                        json.dump(idx_list, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        # 4. novel_meta.json saved_languages kontrolü
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if os.path.isfile(meta_fp) and os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    cur_idx = json.load(f)
                has_any_tr = any(t_lang in (x.get("saved_langs") or []) for x in cur_idx)
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                s_langs = list(meta.get("saved_languages") or [])
                if not has_any_tr and t_lang in s_langs:
                    s_langs.remove(t_lang)
                    meta["saved_languages"] = s_langs
                    with open(meta_fp, "w", encoding="utf-8") as f:
                        json.dump(meta, f, indent=2, ensure_ascii=False)
            except Exception:
                pass

        invalidate_library_cache()
        return {"success": True, "novel_id": novel_id, "chapter_num": chapter_num}

    def delete_fallback_translations(self, novel_id, target_lang="tr"):
        """
        Sadece Fallback (Google Translate vb.) tarafından çevrilmiş bölümleri temizler;
        Gemini AI edebi çevirilerine ve orijinal İngilizce bölümlere kesinlikle dokunmaz.
        """
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        ndir = os.path.join(self._novels_root(), sanitize_slug(str(novel_id)))
        if not os.path.isdir(ndir):
            ndir = os.path.join(self._novels_root(), str(novel_id))
        if not os.path.isdir(ndir):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        ch_dir = os.path.join(ndir, "chapters")
        idx_fp = os.path.join(ndir, "chapters_index.json")
        if not os.path.isfile(idx_fp):
            return {"success": False, "error": "Bölüm indeksi bulunamadı."}

        try:
            with open(idx_fp, "r", encoding="utf-8") as f:
                idx_list = json.load(f)
        except Exception as e:
            return {"success": False, "error": f"İndeks okunamadı: {str(e)}"}

        t_lang = (target_lang or "tr").lower().strip()
        deleted_count = 0

        for item in idx_list:
            c_num = item.get("num")
            saved_langs = item.get("saved_langs") or []
            if t_lang not in saved_langs:
                continue

            try:
                fname_num = f"{int(float(c_num)):04d}"
            except Exception:
                fname_num = sanitize_slug(str(c_num))

            # Çeviri verisini ve motorunu kontrol et
            is_fallback = False
            orig_fp = os.path.join(ch_dir, f"ch_{fname_num}.json")
            if not os.path.isfile(orig_fp) and item.get("file_name"):
                orig_fp = os.path.join(ch_dir, item["file_name"])

            ch_tr_fp = os.path.join(ch_dir, f"ch_{fname_num}_{t_lang.upper()}.json")
            engine_str = ""
            paras_to_check = []

            if os.path.isfile(ch_tr_fp):
                try:
                    with open(ch_tr_fp, "r", encoding="utf-8") as tr_f:
                        tr_obj = json.load(tr_f)
                    engine_str = str(tr_obj.get("engine") or "")
                    paras_to_check = tr_obj.get("paragraphs") or []
                except Exception:
                    pass

            if not engine_str and os.path.isfile(orig_fp):
                try:
                    with open(orig_fp, "r", encoding="utf-8") as o_f:
                        o_obj = json.load(o_f)
                    tr_entry = (o_obj.get("translations") or {}).get(t_lang) or {}
                    engine_str = str(tr_entry.get("engine") or "")
                    if not paras_to_check:
                        paras_to_check = tr_entry.get("paragraphs") or []
                except Exception:
                    pass

            # Eğer çevirinin engine alanında 'Gemini AI' YAZMIYORSA veya ZXGLOSS kalıntısı varsa
            combined_sample = " ".join(str(p) for p in paras_to_check[:10])
            has_gloss_artifacts = "ZXGLOSS" in combined_sample

            if "Gemini AI" not in engine_str or has_gloss_artifacts:
                is_fallback = True

            if is_fallback:
                del_res = self.delete_chapter_translation(novel_id, c_num, target_lang=t_lang)
                if del_res.get("success"):
                    deleted_count += 1

        invalidate_library_cache()
        return {"success": True, "novel_id": novel_id, "deleted_count": deleted_count}

    NVIDIA_ENGINE_KEYWORDS = (
        "nvidia", "nim", "nemotron", "gemma", "mistral",
        "deepseek", "llama", "qwen", "auto-failover"
    )

    def count_nvidia_translations(self, novel_id, target_lang="tr"):
        """Seçili novelde NVIDIA modelleriyle çevrilmiş kaç bölüm olduğunu silmeden sayar."""
        return self.delete_nvidia_translations(novel_id, target_lang=target_lang, dry_run=True)

    def delete_nvidia_translations(self, novel_id, target_lang="tr", dry_run=False):
        """
        Seçili novelin tüm çevrilmiş bölümlerini kontrol eder; engine alanında
        (nvidia, nim, nemotron, gemma, mistral, deepseek, llama, qwen, auto-failover)
        geçen NVIDIA / OpenAI-uyumlu çevirileri temizler, Gemini ve orijinallere dokunmaz.
        dry_run=True verildiğinde silme yapmadan etkilenecek bölüm sayısını döndürür.
        """
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not os.path.isdir(ndir):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        ch_dir = os.path.join(ndir, "chapters")
        if not os.path.isdir(ch_dir):
            return {
                "success": True,
                "novel_id": actual_id or novel_id,
                "dry_run": bool(dry_run),
                "count": 0,
                "deleted_count": 0,
                "chapters": [],
                "deleted_chapters": []
            }

        t_lang = (target_lang or "tr").lower().strip()
        idx_fp = os.path.join(ndir, "chapters_index.json")
        idx_entries = {}
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    raw_idx = json.load(f)
                if isinstance(raw_idx, list):
                    for ch in raw_idx:
                        if isinstance(ch, dict) and "num" in ch:
                            idx_entries[str(ch["num"]).strip()] = ch
            except Exception:
                pass

        # Diskteki bölüm dosyalarını da tara (indeksten bağımsız güvence)
        chapter_sources = {}
        def _norm_num_key(val):
            s = str(val).strip()
            try:
                fv = float(s)
                return str(int(fv)) if fv.is_integer() else str(fv)
            except Exception:
                return s

        for c_k, item in idx_entries.items():
            nk = _norm_num_key(c_k)
            chapter_sources[nk] = {"num": item.get("num"), "file_name": item.get("file_name") or ""}

        try:
            all_files = os.listdir(ch_dir)
        except Exception:
            all_files = []

        for fn in all_files:
            if not fn.endswith(".json"):
                continue
            nums = re.findall(r"\d+", fn)
            if not nums:
                continue
            c_num_int = int(nums[0])
            nk = _norm_num_key(c_num_int)
            is_lang_file = fn.endswith(f"_{t_lang.upper()}.json") or fn.endswith(f"_{t_lang}.json")
            if nk not in chapter_sources:
                chapter_sources[nk] = {
                    "num": c_num_int,
                    "file_name": "" if is_lang_file else fn
                }
            elif not is_lang_file and not chapter_sources[nk].get("file_name"):
                chapter_sources[nk]["file_name"] = fn

        def _sort_key(nk_str):
            try:
                return float(nk_str)
            except Exception:
                return 999999.0

        matched_chapters = []
        for nk in sorted(chapter_sources.keys(), key=_sort_key):
            info = chapter_sources[nk]
            c_num = info["num"]
            try:
                fname_num = f"{int(float(c_num)):04d}"
            except Exception:
                fname_num = sanitize_slug(str(c_num))

            orig_cands = []
            if info.get("file_name"):
                orig_cands.append(os.path.join(ch_dir, info["file_name"]))
            orig_cands.extend([
                os.path.join(ch_dir, f"ch_{fname_num}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}.json"),
            ])
            orig_fp = next((p for p in orig_cands if os.path.isfile(p)), "")

            tr_cands = [
                os.path.join(ch_dir, f"ch_{fname_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"ch_{fname_num}_{t_lang}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}_{t_lang}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}_{t_lang}.json"),
            ]
            if orig_fp:
                orig_base = os.path.splitext(orig_fp)[0]
                tr_cands.insert(0, f"{orig_base}_{t_lang.upper()}.json")
                tr_cands.insert(1, f"{orig_base}_{t_lang}.json")
            ch_tr_fp = next((p for p in tr_cands if os.path.isfile(p)), "")

            disk_eng = ""
            disk_mtime = 0.0
            if ch_tr_fp:
                try:
                    disk_mtime = os.path.getmtime(ch_tr_fp)
                    with open(ch_tr_fp, "r", encoding="utf-8") as tr_f:
                        tr_obj = json.load(tr_f)
                    if isinstance(tr_obj, dict):
                        disk_eng = str(tr_obj.get("engine") or "").strip()
                except Exception:
                    pass

            emb_eng = ""
            orig_mtime = 0.0
            if orig_fp:
                try:
                    orig_mtime = os.path.getmtime(orig_fp)
                    with open(orig_fp, "r", encoding="utf-8") as o_f:
                        o_obj = json.load(o_f)
                    if isinstance(o_obj, dict):
                        tr_entry = (o_obj.get("translations") or {}).get(t_lang) or {}
                        if isinstance(tr_entry, dict):
                            emb_eng = str(tr_entry.get("engine") or "").strip()
                except Exception:
                    pass

            if ch_tr_fp and emb_eng:
                engine_str = (disk_eng or emb_eng) if disk_mtime >= orig_mtime else (emb_eng or disk_eng)
            else:
                engine_str = disk_eng or emb_eng

            if not engine_str:
                continue

            eng_lower = engine_str.lower()
            if any(kw in eng_lower for kw in self.NVIDIA_ENGINE_KEYWORDS):
                matched_chapters.append(c_num)

        if dry_run:
            return {
                "success": True,
                "novel_id": actual_id or novel_id,
                "dry_run": True,
                "count": len(matched_chapters),
                "deleted_count": 0,
                "chapters": matched_chapters,
                "deleted_chapters": []
            }

        deleted_chapters = []
        for c_num in matched_chapters:
            del_res = self.delete_chapter_translation(actual_id or novel_id, c_num, target_lang=t_lang)
            if del_res.get("success"):
                deleted_chapters.append(c_num)

        invalidate_library_cache()
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "dry_run": False,
            "count": len(deleted_chapters),
            "deleted_count": len(deleted_chapters),
            "deleted_chapters": deleted_chapters
        }

    def _scan_novel_chapter_models(self, ndir, target_lang="tr"):
        """
        Bir novel klasöründeki tüm bölümleri ve çevirisi bulunanların model ('engine') bilgisini toplar.
        Dönüş: (total_chapters, [{"chapter_num", "title", "model_name"}, ...])
        """
        t_lang = (target_lang or "tr").lower().strip()
        ch_dir = os.path.join(ndir, "chapters")
        idx_fp = os.path.join(ndir, "chapters_index.json")

        def _norm_num_key(val):
            s = str(val).strip()
            try:
                fv = float(s)
                return str(int(fv)) if fv.is_integer() else str(fv)
            except Exception:
                return s

        idx_entries = {}
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    raw_idx = json.load(f)
                if isinstance(raw_idx, list):
                    for ch in raw_idx:
                        if isinstance(ch, dict) and "num" in ch:
                            nk = _norm_num_key(ch["num"])
                            idx_entries[nk] = ch
            except Exception:
                pass

        chapter_sources = {}
        for nk, item in idx_entries.items():
            chapter_sources[nk] = {
                "num": item.get("num"),
                "file_name": item.get("file_name") or "",
                "idx_title_tr": item.get(f"title_{t_lang}") or item.get("title_tr") or "",
                "idx_title": item.get("title") or ""
            }

        if os.path.isdir(ch_dir):
            try:
                all_files = os.listdir(ch_dir)
            except Exception:
                all_files = []
            for fn in all_files:
                if not fn.endswith(".json"):
                    continue
                nums = re.findall(r"\d+", fn)
                if not nums:
                    continue
                c_num_int = int(nums[0])
                nk = _norm_num_key(c_num_int)
                is_lang_file = fn.endswith(f"_{t_lang.upper()}.json") or fn.endswith(f"_{t_lang}.json")
                if nk not in chapter_sources:
                    chapter_sources[nk] = {
                        "num": c_num_int,
                        "file_name": "" if is_lang_file else fn,
                        "idx_title_tr": "",
                        "idx_title": ""
                    }
                elif not is_lang_file and not chapter_sources[nk].get("file_name"):
                    chapter_sources[nk]["file_name"] = fn

        def _sort_key(nk_str):
            try:
                return float(nk_str)
            except Exception:
                return 999999.0

        total_chapters = len(chapter_sources)
        translated_entries = []

        if not os.path.isdir(ch_dir):
            return total_chapters, translated_entries

        for nk in sorted(chapter_sources.keys(), key=_sort_key):
            info = chapter_sources[nk]
            c_num = info["num"]
            try:
                fname_num = f"{int(float(c_num)):04d}"
            except Exception:
                fname_num = sanitize_slug(str(c_num))

            orig_cands = []
            if info.get("file_name"):
                orig_cands.append(os.path.join(ch_dir, info["file_name"]))
            orig_cands.extend([
                os.path.join(ch_dir, f"ch_{fname_num}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}.json"),
            ])
            orig_fp = next((p for p in orig_cands if os.path.isfile(p)), "")

            tr_cands = [
                os.path.join(ch_dir, f"ch_{fname_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"ch_{fname_num}_{t_lang}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"chapter_{c_num}_{t_lang}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}_{t_lang.upper()}.json"),
                os.path.join(ch_dir, f"chapter_{fname_num}_{t_lang}.json"),
            ]
            if orig_fp:
                orig_base = os.path.splitext(orig_fp)[0]
                tr_cands.insert(0, f"{orig_base}_{t_lang.upper()}.json")
                tr_cands.insert(1, f"{orig_base}_{t_lang}.json")
            ch_tr_fp = next((p for p in tr_cands if os.path.isfile(p)), "")

            disk_tr = None
            disk_mtime = 0.0
            if ch_tr_fp:
                try:
                    disk_mtime = os.path.getmtime(ch_tr_fp)
                    with open(ch_tr_fp, "r", encoding="utf-8") as tr_f:
                        d_obj = json.load(tr_f)
                    if isinstance(d_obj, dict) and (d_obj.get("paragraphs") or d_obj.get("content_html")):
                        disk_tr = d_obj
                except Exception:
                    pass

            emb_tr = None
            orig_mtime = 0.0
            orig_title = ""
            if orig_fp:
                try:
                    orig_mtime = os.path.getmtime(orig_fp)
                    with open(orig_fp, "r", encoding="utf-8") as o_f:
                        o_obj = json.load(o_f)
                    if isinstance(o_obj, dict):
                        orig_title = str(o_obj.get("title") or "").strip()
                        tr_entry = (o_obj.get("translations") or {}).get(t_lang) or {}
                        if isinstance(tr_entry, dict) and (tr_entry.get("paragraphs") or tr_entry.get("content_html")):
                            emb_tr = tr_entry
                except Exception:
                    pass

            if not disk_tr and not emb_tr:
                continue

            if disk_tr and emb_tr:
                active_tr = disk_tr if disk_mtime >= orig_mtime else emb_tr
                other_tr = emb_tr if active_tr is disk_tr else disk_tr
            else:
                active_tr = disk_tr or emb_tr
                other_tr = None

            eng_str = str(active_tr.get("engine") or "").strip()
            if not eng_str and other_tr:
                eng_str = str(other_tr.get("engine") or "").strip()
            model_name = eng_str or "Bilinmeyen Model"

            ch_title = str(
                active_tr.get("title")
                or info.get("idx_title_tr")
                or info.get("idx_title")
                or orig_title
                or f"Bölüm {c_num}"
            ).strip()

            translated_entries.append({
                "chapter_num": c_num,
                "title": ch_title,
                "model_name": model_name
            })

        return total_chapters, translated_entries

    def get_novel_model_stats(self, novel_id=None, target_lang="tr"):
        """
        Seçili kitabın (veya novel_id=None ise tüm kütüphanenin) çevrilmiş bölümlerini
        kullanılan yapay zekâ modeline göre gruplar ve yüzde/bölüm listesi döndürür.
        """
        t_lang = (target_lang or "tr").lower().strip()

        if novel_id:
            ndir, actual_id = self._resolve_novel_dir(novel_id)
            if not ndir or not os.path.isdir(ndir):
                return {"success": False, "error": "Novel klasörü bulunamadı."}

            novel_title = actual_id or str(novel_id)
            meta_fp = os.path.join(ndir, "novel_meta.json")
            if os.path.isfile(meta_fp):
                try:
                    with open(meta_fp, "r", encoding="utf-8") as mf:
                        m_obj = json.load(mf)
                    if isinstance(m_obj, dict) and m_obj.get("title"):
                        novel_title = str(m_obj["title"]).strip()
                except Exception:
                    pass

            total_chapters, translated_entries = self._scan_novel_chapter_models(ndir, target_lang=t_lang)
            total_translated = len(translated_entries)
            grouped = collections.defaultdict(list)
            for item in translated_entries:
                grouped[item["model_name"]].append({
                    "chapter_num": item["chapter_num"],
                    "title": item["title"]
                })

            models_list = []
            for m_name, chs in grouped.items():
                cnt = len(chs)
                pct = round((cnt / total_translated) * 100.0, 1) if total_translated > 0 else 0.0
                models_list.append({
                    "model_name": m_name,
                    "count": cnt,
                    "percentage": pct,
                    "chapters": chs
                })
            models_list.sort(key=lambda x: (-x["count"], x["model_name"].lower()))

            return {
                "success": True,
                "novel_id": actual_id or novel_id,
                "novel_title": novel_title,
                "target_lang": t_lang,
                "total_chapters": total_chapters,
                "total_translated": total_translated,
                "models": models_list
            }

        # Tüm kütüphane özeti
        root = self._novels_root()
        if not os.path.isdir(root):
            return {
                "success": True,
                "novel_id": None,
                "novel_title": "Tüm Kütüphane",
                "target_lang": t_lang,
                "total_chapters": 0,
                "total_translated": 0,
                "models": []
            }

        total_chapters = 0
        total_translated = 0
        grouped_all = collections.defaultdict(list)

        for folder in sorted(os.listdir(root)):
            ndir = os.path.join(root, folder)
            if not os.path.isdir(ndir):
                continue
            meta_fp = os.path.join(ndir, "novel_meta.json")
            if not os.path.isfile(meta_fp):
                continue
            n_id = folder
            n_title = folder
            try:
                with open(meta_fp, "r", encoding="utf-8") as mf:
                    m_obj = json.load(mf)
                if isinstance(m_obj, dict):
                    n_id = m_obj.get("id") or folder
                    n_title = m_obj.get("title") or folder
            except Exception:
                pass

            ch_cnt, tr_entries = self._scan_novel_chapter_models(ndir, target_lang=t_lang)
            total_chapters += ch_cnt
            total_translated += len(tr_entries)
            for item in tr_entries:
                grouped_all[item["model_name"]].append({
                    "novel_id": n_id,
                    "novel_title": n_title,
                    "chapter_num": item["chapter_num"],
                    "title": item["title"]
                })

        models_list = []
        for m_name, chs in grouped_all.items():
            cnt = len(chs)
            pct = round((cnt / total_translated) * 100.0, 1) if total_translated > 0 else 0.0
            models_list.append({
                "model_name": m_name,
                "count": cnt,
                "percentage": pct,
                "chapters": chs
            })
        models_list.sort(key=lambda x: (-x["count"], x["model_name"].lower()))

        return {
            "success": True,
            "novel_id": None,
            "novel_title": "Tüm Kütüphane",
            "target_lang": t_lang,
            "total_chapters": total_chapters,
            "total_translated": total_translated,
            "models": models_list
        }

    def delete_chapters_by_model(self, novel_id, model_name, target_lang="tr"):
        """Seçili kitapta yalnızca belirtilen model adıyla çevrilmiş bölümlerin çevirilerini siler."""
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        target_model = str(model_name or "").strip()
        if not target_model:
            return {"success": False, "error": "Model adı belirtilmedi."}

        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not os.path.isdir(ndir):
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        t_lang = (target_lang or "tr").lower().strip()
        target_norm = target_model.lower()

        _, translated_entries = self._scan_novel_chapter_models(ndir, target_lang=t_lang)
        matched_nums = [
            item["chapter_num"]
            for item in translated_entries
            if str(item.get("model_name") or "").strip().lower() == target_norm
        ]

        deleted_chapters = []
        for c_num in matched_nums:
            del_res = self.delete_chapter_translation(actual_id or novel_id, c_num, target_lang=t_lang)
            if del_res.get("success"):
                deleted_chapters.append(c_num)

        invalidate_library_cache()
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "model_name": target_model,
            "deleted_count": len(deleted_chapters),
            "deleted_chapters": deleted_chapters
        }

    def reset_novel_glossary(self, novel_id):
        """Bu novel için kaydedilmiş kavram ve terim sözlüğünü sıfırlar."""
        if not novel_id:
            return {"success": False, "error": "Novel ID belirtilmedi."}
        ndir = os.path.join(self._novels_root(), sanitize_slug(str(novel_id)))
        if not os.path.isdir(ndir):
            ndir = os.path.join(self._novels_root(), str(novel_id))
        os.makedirs(ndir, exist_ok=True)
        gloss_fp = os.path.join(ndir, "glossary.json")
        try:
            with open(gloss_fp, "w", encoding="utf-8") as f:
                json.dump({}, f, indent=2, ensure_ascii=False)
            return {"success": True, "novel_id": novel_id, "glossary": {}, "message": "Terim sözlüğü sıfırlandı."}
        except Exception as e:
            return {"success": False, "error": f"Sözlük sıfırlanamadı: {str(e)}"}

    _EXPLORE_NOVELS_CACHE = {"ts": 0.0, "novels": []}

    @classmethod
    def fetch_novelcodex_trending_novels(cls):
        now = time.time()
        if cls._EXPLORE_NOVELS_CACHE["novels"] and (now - cls._EXPLORE_NOVELS_CACHE["ts"]) < 3600:
            return cls._EXPLORE_NOVELS_CACHE["novels"]

        url = "https://www.novelcodex.com/"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        })
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        novels = []
        try:
            with urllib.request.urlopen(req, timeout=6, context=ctx) as r:
                html = r.read().decode("utf-8", errors="ignore")

            chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html)
            full_pushed = "".join(chunks).encode("utf-8").decode("unicode_escape", errors="ignore")

            matches = list(re.finditer(r'"aria-label":\s*"([^"]+)\s+card"', full_pushed))
            for idx, m in enumerate(matches):
                title = m.group(1).strip()
                start_pos = m.start()
                end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else start_pos + 3500
                block = full_pushed[start_pos:end_pos]

                m_href = re.search(r'"href":\s*"(/novel/[^"]+)"', block)
                href = ("https://www.novelcodex.com" + m_href.group(1)) if m_href else ""

                m_img = re.search(r'"src":\s*"(https://static\.novelcodex\.com/bookcover/[^"]+)"', block)
                img = m_img.group(1) if m_img else ""

                m_rat = re.search(r'Average rating\s*([\d\.]+)\s*out of 5', block)
                rating = m_rat.group(1) if m_rat else "4.8"

                slug = m_href.group(1).split("/")[-1] if m_href else re.sub(r'[^a-zA-Z0-9]+', '-', title).strip('-').lower()

                # Bilinen popüler romanların doğrudan indirilebilir URL eşleştirmesi
                known_sources = {
                    "shadow-slave": "https://novgo.net/shadow-slave.html",
                    "lord-of-the-mysteries": "https://novgo.net/lord-of-the-mysteries.html",
                    "circle-of-inevitability": "https://novgo.net/circle-of-inevitability.html",
                    "reverend-insanity": "https://novgo.net/reverend-insanity.html",
                    "the-beginning-after-the-end": "https://novgo.net/the-beginning-after-the-end.html",
                    "the-authors-pov": "https://novgo.net/the-authors-pov.html",
                    "trash-of-the-counts-family": "https://novgo.net/trash-of-the-counts-family.html",
                    "cultivation-online": "https://novgo.net/cultivation-online.html",
                    "supreme-magus": "https://novgo.net/supreme-magus.html"
                }
                download_url = known_sources.get(slug, href or f"https://www.novelcodex.com/novel/{slug}")

                novels.append({
                    "id": slug,
                    "title": title,
                    "author": "NovelCodex",
                    "genres": ["Web Novel", "Popüler"],
                    "rating": rating,
                    "status": "Popüler",
                    "chapters_estimate": "Çevrimiçi / Güncel",
                    "source_url": download_url,
                    "cover_url": img,
                    "tag": "🔥 NovelCodex Trend",
                    "synopsis": f"NovelCodex platformunda öne çıkan popüler web novel: {title}. Tek tıkla anında bölümlerini getirebilir ve indirebilirsiniz."
                })

            if novels:
                cls._EXPLORE_NOVELS_CACHE["ts"] = now
                cls._EXPLORE_NOVELS_CACHE["novels"] = novels
        except Exception:
            pass

        return novels

    def get_explore_novels(self):
        """İndirme ve keşfetme ekranı için yüksek kaliteli, eksiksiz ve sorunsuz indirilebilen popüler İngilizce web noveller kataloğu."""
        live_novels = self.fetch_novelcodex_trending_novels()
        if live_novels and len(live_novels) >= 6:
            return {"success": True, "novels": live_novels}
        curated = [
            {
                "id": "shadow-slave",
                "title": "Shadow Slave",
                "author": "Guiltythree",
                "genres": ["Dark Fantasy", "Action", "Supernatural", "Mystery"],
                "rating": "4.9",
                "status": "Devam Ediyor",
                "chapters_estimate": "3,200+ Bölüm",
                "source_url": "https://novgo.net/shadow-slave.html",
                "cover_url": get_explore_cover_data_uri("shadow-slave.jpg") or "explore_covers/shadow-slave.jpg",
                "tag": "🔥 En Popüler",
                "synopsis": "Growing up in poverty, Sunny never expected anything good from life. However, even he did not anticipate being chosen by the Nightmare Spell and becoming one of the Awakened... Modern webnovel dünyasının en popüler ve sürükleyici karanlık fantezi başyapıtı."
            },
            {
                "id": "lord-of-the-mysteries",
                "title": "Lord of the Mysteries",
                "author": "Cuttlefish That Loves Diving",
                "genres": ["Victorian", "Steampunk", "Eldritch", "Mystery"],
                "rating": "4.9",
                "status": "Tamamlandı",
                "chapters_estimate": "1,432 Bölüm (Tamamlandı)",
                "source_url": "https://novgo.net/lord-of-the-mysteries.html",
                "cover_url": get_explore_cover_data_uri("lord-of-the-mysteries.jpg") or "explore_covers/lord-of-the-mysteries.jpg",
                "tag": "👑 Efsane Başyapıt",
                "synopsis": "With the rising tide of steam power and machinery, who can come close to being a Beyonder? Klein Moretti awakens in an alternate Victorian-era world filled with airships, potions, and eldritch secrets. Tüm zamanların en iyi gizem ve okült fantezi romanı."
            },
            {
                "id": "reverend-insanity",
                "title": "Reverend Insanity",
                "author": "Gu Zhen Ren",
                "genres": ["Xianxia", "Dark Fantasy", "Strategy", "Cultivation"],
                "rating": "4.8",
                "status": "Devam Ediyor",
                "chapters_estimate": "2,334 Bölüm",
                "source_url": "https://novgo.net/reverend-insanity.html",
                "cover_url": get_explore_cover_data_uri("reverend-insanity.jpg") or "explore_covers/reverend-insanity.jpg",
                "tag": "💀 Kült Klasik",
                "synopsis": "Fang Yuan awakens 500 years in the past with the Spring Autumn Cicada he painstakingly refined. With his profound wisdom, past battle experiences, and iron will, he begins his ruthless journey to immortality."
            },
            {
                "id": "mother-of-learning",
                "title": "Mother of Learning",
                "author": "nobody103",
                "genres": ["Time Loop", "Magic Academy", "Mystery", "Fantasy"],
                "rating": "4.9",
                "status": "Tamamlandı",
                "chapters_estimate": "113 Bölüm (Tamamlandı)",
                "source_url": "https://novgo.net/mother-of-learning.html",
                "cover_url": get_explore_cover_data_uri("mother-of-learning.jpg") or "explore_covers/mother-of-learning.jpg",
                "tag": "⏳ Zaman Döngüsü",
                "synopsis": "Zorian Kazinski is a normal teenage mage studying at the Cyoria Academy. Just as the month begins to wind down, an invasion strikes and Zorian finds himself waking up in his bed a month earlier... Webfiction tarihinin en kusursuz zaman döngüsü macerası."
            },
            {
                "id": "the-beginning-after-the-end",
                "title": "The Beginning After The End",
                "author": "TurtleMe",
                "genres": ["Isekai", "Reincarnation", "Magic", "Action"],
                "rating": "4.8",
                "status": "Devam Ediyor",
                "chapters_estimate": "532 Bölüm",
                "source_url": "https://novgo.net/the-beginning-after-the-end.html",
                "cover_url": get_explore_cover_data_uri("the-beginning-after-the-end.jpg") or "explore_covers/the-beginning-after-the-end.jpg",
                "tag": "⚔️ Popüler Seri",
                "synopsis": "King Grey has unrivaled strength, wealth, and prestige in a world governed by martial ability. Reborn into a new world filled with magic and monsters, the king has a second chance to relive his life and correct past mistakes."
            },
            {
                "id": "omniscient-readers-viewpoint",
                "title": "Omniscient Reader's Viewpoint",
                "author": "Sing-Shong",
                "genres": ["System", "Apocalypse", "Action", "Supernatural"],
                "rating": "4.9",
                "status": "Tamamlandı",
                "chapters_estimate": "551 Bölüm (Tamamlandı)",
                "source_url": "https://novgo.net/omniscient-readers-viewpoint.html",
                "cover_url": get_explore_cover_data_uri("omniscient-readers-viewpoint.jpg") or "explore_covers/omniscient-readers-viewpoint.jpg",
                "tag": "📖 Meta Kurgu",
                "synopsis": "Dokja was an average office worker whose sole interest was reading his favorite web novel 'Three Ways to Survive the Apocalypse'. But when the novel suddenly becomes reality, he is the only person who knows how the world will end."
            },
            {
                "id": "only-i-level-up",
                "title": "Solo Leveling (Only I Level Up)",
                "author": "Chugong",
                "genres": ["Dungeons", "System", "Urban Fantasy", "Action"],
                "rating": "4.8",
                "status": "Tamamlandı",
                "chapters_estimate": "270 Bölüm (Tamamlandı)",
                "source_url": "https://novgo.net/only-i-level-up.html",
                "cover_url": get_explore_cover_data_uri("only-i-level-up.jpg") or "explore_covers/only-i-level-up.jpg",
                "tag": "⚡ Aksiyon Efsanesi",
                "synopsis": "Sung Jinwoo, known as the 'Weakest Hunter of All Mankind', finds himself trapped in a deadly double dungeon. On the brink of death, he receives a mysterious quest window that turns him into a Player who can level up endlessly."
            },
            {
                "id": "coiling-dragon",
                "title": "Coiling Dragon",
                "author": "I Eat Tomatoes",
                "genres": ["Xianxia", "Dragons", "Cultivation", "Adventure"],
                "rating": "4.8",
                "status": "Tamamlandı",
                "chapters_estimate": "808 Bölüm (Tamamlandı)",
                "source_url": "https://novgo.net/coiling-dragon.html",
                "cover_url": get_explore_cover_data_uri("coiling-dragon.jpg") or "explore_covers/coiling-dragon.jpg",
                "tag": "🐉 Kült Klasik",
                "synopsis": "Linley is a young noble of a once-legendary clan that once ruled the world. With his family's dragonblood lineage awakening and an ancient ring in hand, his epic journey across magical planes begins."
            }
        ]
        return {"success": True, "novels": curated}

    def select_and_import_novel_package(self):
        """Kullanıcıya .revspack veya .zip paketi seçtirip içe aktarır."""
        if _MAIN_WIN is None or webview is None:
            return {"success": False, "error": "Pencere hazır değil."}
        try:
            file_types = ("Revs Kitap Paketleri (*.revspack;*.zip)", "Tüm Dosyalar (*.*)")
            res = _MAIN_WIN.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
            if res and len(res) > 0 and os.path.isfile(res[0]):
                return self.import_novel_package(res[0])
            return {"success": False, "error": "Dosya seçilmedi."}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def rename_novel(self, novel_id, new_title, new_author=None, new_synopsis=None, category=None):
        """Kütüphanedeki bir novelin başlığını, yazarını, özetini günceller ve disk klasör adını başlıkla senkronize eder."""
        new_title = str(new_title or "").strip()
        if not new_title:
            return {"success": False, "error": "Novel başlığı boş olamaz."}

        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir or not os.path.isdir(ndir):
            return {"success": False, "error": "Novel bulunamadı."}

        new_slug = sanitize_slug(new_title)
        if not new_slug:
            new_slug = "novel"

        novels_root = self._novels_root()
        final_id = actual_id
        final_ndir = ndir

        # Eğer yeni başlığa göre slug değiştiyse, disk üzerindeki klasör adını da güncelle
        if actual_id != new_slug:
            target_ndir = os.path.join(novels_root, new_slug)
            if os.path.abspath(target_ndir) != os.path.abspath(ndir):
                if os.path.exists(target_ndir):
                    c = 2
                    while os.path.exists(os.path.join(novels_root, f"{new_slug}-{c}")):
                        c += 1
                    new_slug = f"{new_slug}-{c}"
                    target_ndir = os.path.join(novels_root, new_slug)
                renamed_ok = False
                for attempt in range(5):
                    try:
                        gc.collect()
                        time.sleep(0.05 * attempt)
                        os.rename(ndir, target_ndir)
                        final_ndir = target_ndir
                        final_id = new_slug
                        renamed_ok = True
                        break
                    except Exception:
                        pass

                if not renamed_ok:
                    for attempt in range(5):
                        try:
                            import shutil
                            gc.collect()
                            time.sleep(0.08 * attempt)
                            shutil.move(ndir, target_ndir)
                            final_ndir = target_ndir
                            final_id = new_slug
                            renamed_ok = True
                            break
                        except Exception:
                            pass

                if not renamed_ok:
                    final_ndir = ndir
                    final_id = actual_id

        meta_fp = os.path.join(final_ndir, "novel_meta.json")
        try:
            meta = {}
            if os.path.isfile(meta_fp):
                with open(meta_fp, "r", encoding="utf-8") as f:
                    meta = json.load(f)
            meta["id"] = final_id
            meta["title"] = new_title
            prev_ids = set(meta.get("previous_ids") or [])
            if actual_id:
                prev_ids.add(actual_id)
            if novel_id:
                prev_ids.add(str(novel_id).strip())
            meta["previous_ids"] = list(prev_ids)

            if new_author is not None:
                meta["author"] = str(new_author).strip()
            if new_synopsis is not None:
                meta["synopsis"] = str(new_synopsis).strip()
            if category is not None:
                meta["category"] = str(category).strip()
            meta["updated_ts"] = time.time()

            old_cov = meta.get("local_cover") or ""
            if old_cov and os.path.dirname(old_cov) != final_ndir:
                cand_cov = os.path.join(final_ndir, os.path.basename(old_cov))
                if os.path.isfile(cand_cov):
                    meta["local_cover"] = cand_cov

            with open(meta_fp, "w", encoding="utf-8") as wf:
                json.dump(meta, wf, indent=2, ensure_ascii=False)

            try:
                for hist in self._reading_history:
                    if hist.get("novel_id") in (actual_id, novel_id):
                        hist["novel_id"] = final_id
                        hist["novel_title"] = new_title
                self._save_reading_history()
            except Exception:
                pass

            invalidate_library_cache()
            return {"success": True, "novel": meta, "new_id": final_id, "old_id": novel_id}
        except Exception as e:
            return {"success": False, "error": str(e)}


    # ---------------- OTOMATİK DİL ALGILAMA, SÖZLÜK & GEMINI ÇEVİRİ API (v0.3) ----------------
    @staticmethod
    def _glossary_path_for_lang(ndir, target_lang=None):
        """Türkçe için glossary.json, diğer diller için glossary_<lang_slug>.json yolunu döndürür."""
        if not target_lang or is_turkish_target(target_lang):
            return os.path.join(ndir, "glossary.json")
        t_info = resolve_target_lang_info(target_lang)
        return os.path.join(ndir, t_info["glossary_file"])

    def get_novel_glossary(self, novel_id, target_lang=None):
        if not novel_id:
            return {"success": False, "glossary": {}}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": True, "novel_id": novel_id, "glossary": {}}
        is_tr = (not target_lang) or is_turkish_target(target_lang)
        gloss_fp = self._glossary_path_for_lang(ndir, target_lang=target_lang)
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        cleaned = (
                            NovelTranslationEngine.clean_glossary_dict(data, is_ai_new=False)
                            if is_tr
                            else NovelTranslationEngine._clean_universal_glossary_dict(data)
                        )
                        if cleaned != data:
                            try:
                                with open(gloss_fp, "w", encoding="utf-8") as wf:
                                    json.dump(cleaned, wf, indent=2, ensure_ascii=False)
                            except Exception:
                                pass
                        return {"success": True, "novel_id": actual_id or novel_id, "glossary": cleaned, "glossary_file": os.path.basename(gloss_fp)}
            except Exception:
                pass
        return {"success": True, "novel_id": actual_id or novel_id, "glossary": {}, "glossary_file": os.path.basename(gloss_fp)}

    def save_novel_glossary(self, novel_id, glossary_dict, target_lang=None):
        if not novel_id or not isinstance(glossary_dict, dict):
            return {"success": False, "error": "Geçersiz sözlük verisi."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            ndir = os.path.join(self._novels_root(), str(novel_id))
        os.makedirs(ndir, exist_ok=True)
        is_tr = (not target_lang) or is_turkish_target(target_lang)
        gloss_fp = self._glossary_path_for_lang(ndir, target_lang=target_lang)

        old_gloss = {}
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as f:
                    raw_old = json.load(f)
                    if isinstance(raw_old, dict):
                        old_gloss = raw_old
            except Exception:
                old_gloss = {}

        cleaned = (
            NovelTranslationEngine.clean_glossary_dict(glossary_dict, is_ai_new=False)
            if is_tr
            else NovelTranslationEngine._clean_universal_glossary_dict(glossary_dict)
        )
        # Alfabetik sıralı kaydet (diskte de düzenli kalsın)
        sorted_cleaned = dict(sorted(cleaned.items(), key=lambda kv: kv[0].casefold()))

        # Değişen terimleri tespit et (eski karşılık -> yeni karşılık)
        changed_terms = []
        old_by_lower = {k.casefold(): (k, v) for k, v in old_gloss.items()}
        for k, new_v in sorted_cleaned.items():
            prev_pair = old_by_lower.get(k.casefold())
            if prev_pair:
                old_v = str(prev_pair[1] or "").strip()
                if old_v and new_v and old_v != new_v:
                    changed_terms.append({"term": k, "old": old_v, "new": new_v})

        try:
            with open(gloss_fp, "w", encoding="utf-8") as f:
                json.dump(sorted_cleaned, f, indent=2, ensure_ascii=False)
            return {
                "success": True,
                "glossary": sorted_cleaned,
                "count": len(sorted_cleaned),
                "changed_terms": changed_terms,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def _compile_glossary_sync_rules(replacements, case_sensitive=False):
        rules = []
        flags = 0 if case_sensitive else re.IGNORECASE
        # Uzun ifadeler önce gelsin ki kısmi örtüşmeler bozulmasın
        norm_items = []
        for item in (replacements or []):
            if not isinstance(item, dict):
                continue
            old_t = str(item.get("old") or "").strip()
            new_t = str(item.get("new") or "").strip()
            if old_t and new_t and old_t != new_t:
                norm_items.append((old_t, new_t))
        norm_items.sort(key=lambda x: len(x[0]), reverse=True)
        for old_t, new_t in norm_items:
            pat = re.compile(
                rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü0-9]){re.escape(old_t)}(?![A-Za-zÇĞİÖŞÜçğıöşü0-9])",
                flags,
            )
            rules.append((old_t, new_t, pat))
        return rules

    def _run_glossary_sync(self, novel_id, replacements, target_lang="tr", case_sensitive=False, dry_run=True):
        if not novel_id:
            return {"success": False, "error": "Geçersiz novel kimliği."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel klasörü bulunamadı."}
        ch_dir = os.path.join(ndir, "chapters")
        if not os.path.isdir(ch_dir):
            return {
                "success": True,
                "affected_chapters": 0,
                "total_matches": 0,
                "samples": [],
            }

        rules = self._compile_glossary_sync_rules(replacements, case_sensitive=case_sensitive)
        if not rules:
            return {"success": False, "error": "Geçerli bir değişiklik kuralı (Eski -> Yeni) girilmedi."}

        t_lang = str(target_lang or "tr").lower()
        lang_suffix = f"_{t_lang.upper()}.json"
        lang_suffix_low = lang_suffix.lower()

        # Her bölümü bir kez saymak için önce ana ch_*.json dosyalarını, sonra yalnız *_TR.json olanları tara
        all_files = sorted(os.listdir(ch_dir))
        main_files = [fn for fn in all_files if fn.lower().endswith(".json") and not fn.lower().endswith(lang_suffix_low) and "_en.json" not in fn.lower() and "_tr.json" not in fn.lower()]
        tr_only_files = []
        main_bases = {os.path.splitext(fn)[0].lower() for fn in main_files}
        for fn in all_files:
            if fn.lower().endswith(lang_suffix_low):
                base = fn[:-len(lang_suffix)].lower()
                if base not in main_bases:
                    tr_only_files.append(fn)

        affected_chapters = 0
        total_matches = 0
        samples = []
        updated_titles_by_num = {}

        def _apply_rules_to_text(txt, ch_num, ch_title):
            nonlocal total_matches
            cur = str(txt or "")
            changed = False
            for old_t, new_t, pat in rules:
                matches = list(pat.finditer(cur))
                if not matches:
                    continue
                total_matches += len(matches)
                changed = True
                if dry_run and len(samples) < 12:
                    m0 = matches[0]
                    s_i = max(0, m0.start() - 45)
                    e_i = min(len(cur), m0.end() + 45)
                    before_snip = cur[s_i:e_i].strip()
                    after_snip = pat.sub(lambda _: new_t, before_snip)
                    samples.append({
                        "chapter_num": ch_num,
                        "title": ch_title,
                        "old": old_t,
                        "new": new_t,
                        "before": before_snip,
                        "after": after_snip,
                    })
                cur = pat.sub(lambda _: new_t, cur)
            return cur, changed

        def _process_tr_obj(tr_obj, fallback_num):
            ch_num = tr_obj.get("num", fallback_num)
            ch_title = str(tr_obj.get("title") or f"Bölüm {ch_num}")
            obj_changed = False

            new_title, t_chg = _apply_rules_to_text(ch_title, ch_num, ch_title)
            if t_chg:
                tr_obj["title"] = new_title
                obj_changed = True
                updated_titles_by_num[str(ch_num)] = new_title

            paras = tr_obj.get("paragraphs")
            if isinstance(paras, list):
                new_paras = []
                for p in paras:
                    np, p_chg = _apply_rules_to_text(p, ch_num, ch_title)
                    if p_chg:
                        obj_changed = True
                    new_paras.append(np)
                if obj_changed:
                    tr_obj["paragraphs"] = new_paras
                    tr_obj["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in new_paras)
            return obj_changed

        for fn in main_files:
            fp = os.path.join(ch_dir, fn)
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    ch_data = json.load(f)
            except Exception:
                continue
            translations = ch_data.get("translations") if isinstance(ch_data, dict) else None
            if not isinstance(translations, dict) or t_lang not in translations:
                continue
            tr_obj = translations[t_lang]
            if not isinstance(tr_obj, dict):
                continue
            m_num = re.search(r"(\d+)", fn)
            fallback_num = int(m_num.group(1)) if m_num else 0
            if _process_tr_obj(tr_obj, fallback_num):
                affected_chapters += 1
                if not dry_run:
                    try:
                        atomic_write_json(fp, ch_data)
                        base_no_ext = os.path.splitext(fp)[0]
                        lang_fp = f"{base_no_ext}{lang_suffix}"
                        if os.path.isfile(lang_fp):
                            atomic_write_json(lang_fp, tr_obj)
                    except Exception:
                        pass

        for fn in tr_only_files:
            fp = os.path.join(ch_dir, fn)
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    tr_obj = json.load(f)
            except Exception:
                continue
            if not isinstance(tr_obj, dict):
                continue
            m_num = re.search(r"(\d+)", fn)
            fallback_num = int(m_num.group(1)) if m_num else 0
            if _process_tr_obj(tr_obj, fallback_num):
                affected_chapters += 1
                if not dry_run:
                    try:
                        atomic_write_json(fp, tr_obj)
                    except Exception:
                        pass

        if not dry_run and updated_titles_by_num:
            idx_fp = os.path.join(ndir, "chapters_index.json")
            if os.path.isfile(idx_fp):
                try:
                    with open(idx_fp, "r", encoding="utf-8") as f:
                        idx_list = json.load(f)
                    if isinstance(idx_list, list):
                        for item in idx_list:
                            c_key = str(item.get("num"))
                            if c_key in updated_titles_by_num:
                                item[f"title_{t_lang}"] = updated_titles_by_num[c_key]
                        atomic_write_json(idx_fp, idx_list)
                except Exception:
                    pass

        if not dry_run and affected_chapters > 0:
            invalidate_library_cache()

        return {
            "success": True,
            "affected_chapters": affected_chapters,
            "total_matches": total_matches,
            "samples": samples,
        }

    def preview_glossary_sync(self, novel_id, replacements, target_lang="tr", case_sensitive=False):
        """Sözlük/terim değişikliklerinin çevrilmiş bölümlerde kaç eşleşmeyi etkileyeceğini önizler."""
        return self._run_glossary_sync(
            novel_id, replacements, target_lang=target_lang, case_sensitive=case_sensitive, dry_run=True
        )

    def apply_glossary_sync(self, novel_id, replacements, target_lang="tr", case_sensitive=False):
        """Sözlük/terim değişikliklerini daha önce çevrilmiş tüm bölümlere geriye dönük uygular."""
        return self._run_glossary_sync(
            novel_id, replacements, target_lang=target_lang, case_sensitive=case_sensitive, dry_run=False
        )

    # ---------------- ARAÇLAR SEKMESİ API'LERİ (SÖZLÜK TEMİZLEYİCİ, BUL & GÜNCELLE, LABORATUVAR) ----------------
    _BLOAT_CATEGORY_LABELS = {
        "food_drink": "Yiyecek / İçecek",
        "profession": "Meslek / Unvan",
        "ordinary_phrase": "Sıradan Tamlama",
        "descriptive_phrase": "Renk / Sıfat Tamlaması",
        "academic_subject": "Ders / Alan Adı",
        "reversed_or_turkish_key": "Ters / Türkçe Ekli Kayıt",
        "honorific_variant": "Hitap Varyantı",
        "disallowed_single": "Genel Tek Kelime",
        "lowercase_start": "Küçük Harfli / Bozuk",
        "sentence_fragment": "Cümle Parçası",
        "punctuation_or_range": "Bozuk Noktalama",
        "stopword_boundary": "Bağlaç / Edat Parçası",
        "contraction_fragment": "Kısaltma Parçası",
    }

    @staticmethod
    def _pick_canonical_display_key(root, entries):
        """Bir kök grubundaki anahtarlar arasından en temiz (öneksiz, kısa) kök anahtarı seçer."""
        if not entries:
            return root.title() if root else ""
        # 1. Başında The/Mr./Madam vb. olmayan anahtarları tercih et
        no_prefix = [
            k for k, _ in entries
            if not NovelTranslationEngine.GLOSSARY_CANON_PREFIX_RE.match(str(k).strip())
        ]
        if no_prefix:
            no_prefix.sort(key=lambda s: (len(s), s.casefold()))
            return no_prefix[0]
        # 2. Hepsi önekli ise (ör. 'The Fool', 'Mr. Fool', 'Madam Hermit'), önek soyulmuş temiz hâlini üret
        stripped = []
        for k, _ in entries:
            sk = NovelTranslationEngine.GLOSSARY_CANON_PREFIX_RE.sub("", str(k).strip()).strip()
            if sk:
                stripped.append(sk)
        if stripped:
            stripped.sort(key=lambda s: (len(s), s.casefold()))
            return stripped[0]
        return entries[0][0]

    @staticmethod
    def _list_glossary_backups(ndir):
        bdir = os.path.join(ndir, "glossary_backups")
        if not os.path.isdir(bdir):
            return []
        items = []
        for fn in os.listdir(bdir):
            if not fn.lower().endswith(".json"):
                continue
            fp = os.path.join(bdir, fn)
            if not os.path.isfile(fp):
                continue
            try:
                st = os.stat(fp)
                entry_cnt = None
                try:
                    with open(fp, "r", encoding="utf-8") as bf:
                        bd = json.load(bf)
                        if isinstance(bd, dict):
                            entry_cnt = len(bd)
                except Exception:
                    entry_cnt = None
                items.append({
                    "name": fn,
                    "size_kb": round(st.st_size / 1024.0, 2),
                    "mtime": st.st_mtime,
                    "created_at": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "entry_count": entry_cnt,
                    "is_safety_copy": fn.startswith("pre_restore_"),
                })
            except Exception:
                continue
        items.sort(key=lambda x: (x["mtime"], x["name"]), reverse=True)
        return items

    @staticmethod
    def _create_glossary_backup(ndir, data_dict, prefix="glossary"):
        bdir = os.path.join(ndir, "glossary_backups")
        os.makedirs(bdir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"{prefix}_{ts}.json"
        fp = os.path.join(bdir, name)
        counter = 1
        while os.path.exists(fp):
            name = f"{prefix}_{ts}_{counter:02d}.json"
            fp = os.path.join(bdir, name)
            counter += 1
        atomic_write_json(fp, data_dict if isinstance(data_dict, dict) else {})
        return name

    def analyze_novel_glossary(self, novel_id):
        """
        Seçili novelin glossary.json dosyasını SALT OKUNUR analiz eder;
        şişkinlik/gürültü, kök kopyaları, çelişkili kökler ve mevcut yedekleri döndürür.
        """
        if not novel_id:
            return {"success": False, "error": "Geçersiz novel kimliği."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        gloss_fp = os.path.join(ndir, "glossary.json")
        raw_data = {}
        file_size_kb = 0.0
        if os.path.isfile(gloss_fp):
            try:
                file_size_kb = round(os.path.getsize(gloss_fp) / 1024.0, 2)
                with open(gloss_fp, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        raw_data = loaded
            except Exception as e:
                return {"success": False, "error": f"Sözlük dosyası okunamadı: {e}"}

        bloat_candidates = []
        canon_groups = {}
        for k, v in raw_data.items():
            ks = str(k or "").strip()
            vs = str(v or "").strip()
            if not ks:
                continue
            ck = NovelTranslationEngine.canonicalize_glossary_key(ks)
            if ck:
                canon_groups.setdefault(ck, []).append((ks, vs))

            is_bloat, reason = NovelTranslationEngine.classify_glossary_bloat(ks, vs, existing_canon=None)
            # Kullanıcının kasıtlı yalın tek kelimelik / k==v kök kayıtlarını (ör. 'Hermit': 'Hermit', 'Fool': 'Aptal')
            # yanlışlıkla şişkinlik diye işaretleme; yalnızca gerçek şişkinlik/bozuk kategorileri listele.
            if is_bloat and reason in self._BLOAT_CATEGORY_LABELS:
                bloat_candidates.append({
                    "key": ks,
                    "value": vs,
                    "reason": reason,
                    "category": self._BLOAT_CATEGORY_LABELS.get(reason, reason),
                })

        duplicate_groups = []
        conflict_groups = []
        grouped_keys = set()
        for root, entries in sorted(canon_groups.items(), key=lambda kv: kv[0]):
            if len(entries) < 2:
                continue
            best_key = self._pick_canonical_display_key(root, entries)
            norm_vals = {}
            for ek, ev in entries:
                nv = NovelTranslationEngine._norm_gloss_key(ev)
                norm_vals.setdefault(nv, []).append((ek, ev))
                grouped_keys.add(ek)
            if len(norm_vals) == 1:
                canonical_val = entries[0][1]
                duplicate_groups.append({
                    "root": root,
                    "canonical_key": best_key,
                    "value": canonical_val,
                    "keys": [ek for ek, _ in entries],
                })
            else:
                # Önerilen değer: en sık geçen veya öneksiz anahtarın değeri
                val_counts = {}
                for _, ev in entries:
                    val_counts[ev] = val_counts.get(ev, 0) + 1
                best_val = max(
                    entries,
                    key=lambda pair: (
                        val_counts.get(pair[1], 0),
                        0 if NovelTranslationEngine.GLOSSARY_CANON_PREFIX_RE.match(pair[0]) else 1,
                        1 if re.search(r"[çğıöşüÇĞİÖŞÜ]", pair[1]) else 0,
                    ),
                )[1]
                conflict_groups.append({
                    "root": root,
                    "entries": [{"key": ek, "value": ev} for ek, ev in entries],
                    "suggested_key": best_key,
                    "suggested_value": best_val,
                })

        # Çelişki veya kök kopyası grubunda yer alan anahtarlar (ör. 'Mr. Fool' vs 'The Fool')
        # ilgili özel bölümde çözülmelidir; şişkinlik temizleyici onları sessizce silmemelidir.
        bloat_items = [
            it for it in bloat_candidates
            if it["key"] not in grouped_keys or it["reason"] == "reversed_or_turkish_key"
        ]
        bloat_items.sort(key=lambda x: (x["category"], x["key"].casefold()))

        backups = self._list_glossary_backups(ndir)
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "total_count": len(raw_data),
            "file_size_kb": file_size_kb,
            "bloat_items": bloat_items,
            "duplicate_groups": duplicate_groups,
            "conflict_groups": conflict_groups,
            "backups": backups,
        }

    def clean_novel_glossary(self, novel_id, options=None):
        """
        Mevcut glossary.json dosyasını otomatik yedekledikten sonra seçili şişkinlikleri siler,
        kök kopyalarını tek köke indirger, çelişkileri çözer ve istenirse eski çevrilmiş bölümlerde
        de terimleri atomik günceller.
        """
        if not novel_id:
            return {"success": False, "error": "Geçersiz novel kimliği."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        opts = options if isinstance(options, dict) else {}
        remove_keys = set(str(k) for k in (opts.get("remove_keys") or []) if k)
        dedupe_roots_raw = opts.get("dedupe_roots") or []
        resolve_conflicts = opts.get("resolve_conflicts") or []

        gloss_fp = os.path.join(ndir, "glossary.json")
        current_data = {}
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        current_data = loaded
            except Exception as e:
                return {"success": False, "error": f"Sözlük dosyası okunamadı: {e}"}

        # 1. Her yazma öncesi otomatik atomik yedek
        backup_name = self._create_glossary_backup(ndir, current_data, prefix="glossary")

        working = dict(current_data)
        removed_count = 0
        deduped_roots_count = 0
        resolved_conflicts_count = 0
        chapter_replacements = []
        seen_repl_pairs = set()

        # 2. Şişkinlik silme
        for rk in remove_keys:
            if rk in working:
                del working[rk]
                removed_count += 1

        # 3. Kök kopyalarını tek köke indirgeme
        for dr in dedupe_roots_raw:
            if isinstance(dr, dict):
                target_root = str(dr.get("root") or "").strip().lower()
                explicit_key = str(dr.get("canonical_key") or "").strip()
            else:
                target_root = str(dr or "").strip().lower()
                explicit_key = ""
            if not target_root:
                continue
            matching = [
                (k, v) for k, v in list(working.items())
                if NovelTranslationEngine.canonicalize_glossary_key(k) == target_root
            ]
            if len(matching) < 2:
                continue
            keep_key = explicit_key or self._pick_canonical_display_key(target_root, matching)
            keep_val = matching[0][1]
            for mk, _ in matching:
                working.pop(mk, None)
            working[keep_key] = keep_val
            deduped_roots_count += 1

        # 4. Çelişkili kökleri çözme (+ isteğe bağlı eski bölümlerde güncelleme)
        for rc in resolve_conflicts:
            if not isinstance(rc, dict):
                continue
            target_root = str(rc.get("root") or "").strip().lower()
            keep_key = str(rc.get("keep_key") or "").strip()
            keep_value = str(rc.get("keep_value") or "").strip()
            sync_chapters = bool(rc.get("sync_chapters", False))
            if not target_root or not keep_key or not keep_value:
                continue

            orig_matching = [
                (k, v) for k, v in current_data.items()
                if NovelTranslationEngine.canonicalize_glossary_key(k) == target_root
            ]
            work_matching = [
                (k, v) for k, v in list(working.items())
                if NovelTranslationEngine.canonicalize_glossary_key(k) == target_root
            ]
            if not orig_matching and not work_matching:
                continue

            for mk, _ in work_matching:
                working.pop(mk, None)
            working[keep_key] = keep_value
            resolved_conflicts_count += 1

            if sync_chapters:
                all_old_vals = []
                for _, ov in orig_matching + work_matching:
                    ovs = str(ov or "").strip()
                    if ovs and ovs != keep_value and ovs not in all_old_vals:
                        all_old_vals.append(ovs)
                for ovs in all_old_vals:
                    pair_key = (ovs.casefold(), keep_value.casefold())
                    if pair_key not in seen_repl_pairs:
                        seen_repl_pairs.add(pair_key)
                        chapter_replacements.append({"old": ovs, "new": keep_value})

        sorted_working = dict(sorted(working.items(), key=lambda kv: kv[0].casefold()))
        atomic_write_json(gloss_fp, sorted_working)

        chapters_updated = 0
        matches_updated = 0
        if chapter_replacements:
            sync_res = self._run_glossary_sync(
                actual_id or novel_id,
                chapter_replacements,
                target_lang="tr",
                case_sensitive=False,
                dry_run=False,
            )
            if sync_res.get("success"):
                chapters_updated = int(sync_res.get("affected_chapters") or 0)
                matches_updated = int(sync_res.get("total_matches") or 0)

        analysis = self.analyze_novel_glossary(actual_id or novel_id)
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "backup_name": backup_name,
            "removed_count": removed_count,
            "deduped_roots_count": deduped_roots_count,
            "resolved_conflicts_count": resolved_conflicts_count,
            "chapters_updated": chapters_updated,
            "matches_updated": matches_updated,
            "total_count": len(sorted_working),
            "analysis": analysis,
        }

    def restore_glossary_backup(self, novel_id, backup_name=None):
        """
        Belirtilen (veya en son) sözlük yedeğini glossary.json üzerine geri yükler.
        Geri yüklemeden önce mevcut hâli de güvenlik kopyası (pre_restore_*) olarak saklar.
        """
        if not novel_id:
            return {"success": False, "error": "Geçersiz novel kimliği."}
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel klasörü bulunamadı."}

        backups = self._list_glossary_backups(ndir)
        if not backups:
            return {"success": False, "error": "Geri yüklenecek sözlük yedeği bulunamadı."}

        chosen_name = None
        if backup_name:
            safe_name = os.path.basename(str(backup_name).strip())
            if any(b["name"] == safe_name for b in backups):
                chosen_name = safe_name
            else:
                return {"success": False, "error": f"Yedek dosyası bulunamadı: {safe_name}"}
        else:
            # En son normal yedeği (glossary_*.json) önceliklendir; yoksa en son yedeği al
            normal_backups = [b for b in backups if not b.get("is_safety_copy")]
            chosen_name = (normal_backups[0] if normal_backups else backups[0])["name"]

        bdir = os.path.join(ndir, "glossary_backups")
        backup_fp = os.path.join(bdir, chosen_name)
        try:
            with open(backup_fp, "r", encoding="utf-8") as bf:
                restored_data = json.load(bf)
            if not isinstance(restored_data, dict):
                return {"success": False, "error": "Yedek dosyası geçerli bir JSON sözlüğü değil."}
        except Exception as e:
            return {"success": False, "error": f"Yedek okunamadı: {e}"}

        gloss_fp = os.path.join(ndir, "glossary.json")
        current_data = {}
        if os.path.isfile(gloss_fp):
            try:
                with open(gloss_fp, "r", encoding="utf-8") as cf:
                    loaded = json.load(cf)
                    if isinstance(loaded, dict):
                        current_data = loaded
            except Exception:
                current_data = {}

        safety_backup = self._create_glossary_backup(ndir, current_data, prefix="pre_restore")
        atomic_write_json(gloss_fp, restored_data)

        analysis = self.analyze_novel_glossary(actual_id or novel_id)
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "restored_backup": chosen_name,
            "safety_backup": safety_backup,
            "total_count": len(restored_data),
            "analysis": analysis,
        }

    def preview_global_term_replace(self, novel_id, find_text, replace_text, case_sensitive=False, target_lang="tr"):
        """
        Dosyalara dokunmadan tüm çevrilmiş bölümlerde kaç bölümün ve kaç eşleşmenin etkileneceğini,
        ilk 5 örnek bağlam kesitiyle birlikte döndürür.
        """
        f_txt = str(find_text or "").strip()
        r_txt = str(replace_text or "").strip()
        if not f_txt or not r_txt:
            return {"success": False, "error": "Eski metin ve yeni metin alanları boş bırakılamaz."}
        if f_txt == r_txt:
            return {"success": False, "error": "Eski metin ile yeni metin aynı olamaz."}
        res = self._run_glossary_sync(
            novel_id,
            [{"old": f_txt, "new": r_txt}],
            target_lang=target_lang,
            case_sensitive=bool(case_sensitive),
            dry_run=True,
        )
        if res.get("success"):
            res["samples"] = (res.get("samples") or [])[:5]
        return res

    def apply_global_term_replace(self, novel_id, find_text, replace_text, case_sensitive=False, target_lang="tr"):
        """Tüm çevrilmiş bölümlerdeki eşleşen terimi atomik olarak yeni metinle değiştirir."""
        f_txt = str(find_text or "").strip()
        r_txt = str(replace_text or "").strip()
        if not f_txt or not r_txt:
            return {"success": False, "error": "Eski metin ve yeni metin alanları boş bırakılamaz."}
        if f_txt == r_txt:
            return {"success": False, "error": "Eski metin ile yeni metin aynı olamaz."}
        return self._run_glossary_sync(
            novel_id,
            [{"old": f_txt, "new": r_txt}],
            target_lang=target_lang,
            case_sensitive=bool(case_sensitive),
            dry_run=False,
        )

    def run_translation_lab_check(self, mode="offline"):
        """
        Çeviri Laboratuvarı kontrollerini çalıştırır:
        - mode='offline': 0 kota harcayarak kök eşleştirme ve şişkinlik filtresi testlerini çalıştırır.
        - mode='live': 12 cümlelik Altın Testi aktif Gemini ayarlarıyla çalıştırır (gerçek kütüphaneye dokunmaz).
        """
        t0 = time.time()
        try:
            import importlib
            if BASE_DIR not in sys.path:
                sys.path.insert(0, BASE_DIR)
            tl = importlib.import_module("translation_lab")
        except Exception as e:
            return {"success": False, "error": f"translation_lab modülü yüklenemedi: {e}"}

        m = str(mode or "offline").strip().lower()
        if m == "offline":
            try:
                raw_results = []
                raw_results.extend(tl.run_offline_root_matching_tests())
                raw_results.extend(tl.run_offline_bloat_filter_tests())
                checks = [
                    {"rule": name, "passed": bool(ok), "evidence": str(detail or "")}
                    for name, ok, detail in raw_results
                ]
                passed_cnt = sum(1 for c in checks if c["passed"])
                return {
                    "success": True,
                    "mode": "offline",
                    "passed": passed_cnt,
                    "total": len(checks),
                    "duration_sec": round(time.time() - t0, 2),
                    "checks": checks,
                }
            except Exception as e:
                return {"success": False, "mode": "offline", "error": str(e)}

        if m == "live":
            api_key = str(self._settings.get("gemini_api_key") or "").strip()
            if not api_key:
                api_key = str(os.environ.get("GEMINI_API_KEY") or "").strip()
            use_cli = bool(self._settings.get("use_gemini_cli", False))
            NovelTranslationEngine.USE_GEMINI_CLI = use_cli
            cli_avail = bool(use_cli and NovelTranslationEngine._find_gemini_cli_executable())
            if not api_key and not cli_avail:
                return {
                    "success": False,
                    "mode": "live",
                    "error": "Canlı test için Ayarlar'da aktif bir Gemini API anahtarı veya Gemini CLI oturumu gereklidir.",
                }
            model_name = str(self._settings.get("gemini_model") or "gemini-3.5-flash-lite").strip()
            try:
                res = NovelTranslationEngine.translate_chapter_with_gemini(
                    api_key=api_key,
                    model_name=model_name,
                    novel_title="Translation Lab Golden Benchmark",
                    chapter_title="Chapter 1: Fog Over Backlund",
                    paragraphs=list(tl.GOLDEN_SENTENCES),
                    target_lang="tr",
                    glossary_dict=dict(tl.GOLDEN_INITIAL_GLOSSARY),
                    mode="turbo",
                    allow_fallback=False,
                )
                if res.get("success") is False:
                    return {
                        "success": False,
                        "mode": "live",
                        "error": res.get("error") or "Canlı AI çevirisi başarısız oldu.",
                    }
                tr_paras = res.get("paragraphs") or []
                raw_ng = res.get("raw_new_glossary") or {}
                filtered_ng = res.get("new_glossary") or {}
                injected_gl = res.get("injected_glossary") or {}
                checks = tl.evaluate_live_scorecard(tr_paras, raw_ng, filtered_ng, injected_gl)
                passed_cnt = sum(1 for c in checks if c["passed"])
                pairs = [
                    {"num": idx + 1, "en": en, "tr": tr_paras[idx] if idx < len(tr_paras) else ""}
                    for idx, en in enumerate(tl.GOLDEN_SENTENCES)
                ]
                return {
                    "success": True,
                    "mode": "live",
                    "engine": res.get("engine") or "Gemini AI",
                    "title": res.get("title") or "",
                    "passed": passed_cnt,
                    "total": len(checks),
                    "duration_sec": round(time.time() - t0, 2),
                    "checks": checks,
                    "pairs": pairs,
                    "initial_glossary": dict(tl.GOLDEN_INITIAL_GLOSSARY),
                    "injected_glossary": injected_gl,
                    "raw_new_glossary": raw_ng,
                    "filtered_new_glossary": filtered_ng,
                }
            except Exception as e:
                return {"success": False, "mode": "live", "error": str(e)}

        return {"success": False, "error": f"Bilinmeyen laboratuvar modu: {mode}"}

    def reset_model_quota_cache(self):
        """Kullanıcının tek tıkla kaydedilen tüm model limit ve soğuma kayıtlarını temizlemesini sağlar."""
        NovelTranslationEngine.clear_all_quota_cooldowns()
        return {
            "success": True,
            "message": "Kaydedilen tüm model limit ve soğuma verileri temizlendi. Tüm modeller yeniden aktif!"
        }

    def check_gemini_quota_status(self, api_key=None):
        """Gemini modellerinin limit durumunu kontrol eder; tüm modeller soğumadaysa all_exhausted=True döner."""
        key = (api_key if api_key is not None else self._settings.get("gemini_api_key", "")).strip()
        if not key:
            return {"success": True, "has_key": False, "all_exhausted": False, "message": "API anahtarı girilmedi."}
        NovelTranslationEngine._clean_expired_cooldowns()
        candidate_models = NovelTranslationEngine._build_cascade_candidates(key, self._settings.get("gemini_model"))
        now = time.time()
        keys = NovelTranslationEngine._parse_api_keys(key)
        def _is_cooled(m_name):
            if not keys:
                return False
            return all(NovelTranslationEngine._KEY_MODEL_COOLDOWN.get((k, m_name), 0.0) > now for k in keys)

        ready = [m for m in candidate_models if not _is_cooled(m)]
        cooled = [m for m in candidate_models if _is_cooled(m)]
        all_exhausted = len(ready) == 0 and len(candidate_models) > 0

        cli_used = TranslationTelemetryLogger.get_today_model_usage("gemini-cli-oauth")
        real_cli_q = NovelTranslationEngine.probe_real_antigravity_quota(force=False)
        cli_pct, is_cli_cd, _, _ = TranslationTelemetryLogger.estimate_cli_remaining_pct(
            cli_used, real_cli_quota=real_cli_q, now=now
        )
        cli_available = bool(NovelTranslationEngine._find_gemini_cli_executable())
        cli_enabled = getattr(NovelTranslationEngine, "USE_GEMINI_CLI", False)

        msg = "Limitler tükendi!" if all_exhausted else f"API kullanılıyor ({len(ready)} model hazır)"
        if cli_available and cli_enabled:
            if is_cli_cd:
                cli_txt = f"Gemini CLI: %0 — Soğumada (Oturum: {cli_used} istek)"
            else:
                cli_txt = f"Gemini CLI: %{cli_pct:g} Kaldı (Oturum: {cli_used} istek)"
            msg += f" ({cli_txt})"

        return {
            "success": True,
            "has_key": True,
            "all_exhausted": all_exhausted,
            "ready_count": len(ready),
            "cooled_count": len(cooled),
            "ready_models": ready[:3],
            "cli_remaining_pct": cli_pct,
            "message": msg
        }

    def get_translation_telemetry(self, force_probe=False):
        try:
            keys = self._settings.get("gemini_api_key") or ""
            data = TranslationTelemetryLogger.get_telemetry_data(keys=keys, force_probe=bool(force_probe))
            return {"success": True, "data": data}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def clear_translation_telemetry(self):
        try:
            TranslationTelemetryLogger.clear_telemetry()
            return {"success": True, "message": "Çeviri telemetri logları temizlendi."}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def open_translation_log_file(self):
        try:
            fpath = TranslationTelemetryLogger.get_log_file_path()
            if not os.path.exists(fpath):
                TranslationTelemetryLogger._ensure_init()
            if sys.platform == "win32":
                os.startfile(fpath)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", fpath])
            else:
                subprocess.Popen(["xdg-open", fpath])
            return {"success": True, "path": fpath}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def reset_model_limits(self):
        NovelTranslationEngine.clear_all_quota_cooldowns()
        return {
            "success": True,
            "message": "Tüm Gemini model kota sayaçları ve soğuma süreleri sıfırlandı."
        }

    def list_cli_models(self, force_refresh=False):
        """PowerShell Antigravity / Gemini CLI üzerinden kullanılabilir modelleri döndürür."""
        res = NovelTranslationEngine.list_cli_models(force_refresh=bool(force_refresh))
        models = list(res.get("models") or [])
        if models:
            self._settings["cached_cli_models"] = models
            self._save_settings()
        elif self._settings.get("cached_cli_models"):
            models = list(self._settings.get("cached_cli_models") or [])
            res["models"] = models
        res["current_model"] = self._settings.get("cli_model") or "auto"
        res["current_effort"] = self._settings.get("cli_effort") or ""
        return res

    def fetch_available_gemini_models(self, api_key=None, force_refresh=True):
        """
        Kayıtlı (veya verilen) Google AI Studio API anahtarıyla /v1beta/models
        uç noktasından generateContent destekleyen aktif modelleri canlı çeker.
        Anahtar yoksa veya çevrimdışıysa güvenli hareketli alias listesine düşer.
        """
        key = (api_key if api_key is not None else self._settings.get("gemini_api_key", "")).strip()
        if not key:
            safe_list = list(NovelTranslationEngine.SAFE_API_ALIAS_MODELS)
            cached = [m for m in (self._settings.get("cached_gemini_models") or []) if m and m not in safe_list]
            return {
                "success": True,
                "source": "fallback_alias",
                "models": safe_list + cached,
                "count": len(safe_list + cached),
                "message": "API anahtarı girilmedi; güvenli hareketli alias listesi gösteriliyor.",
            }
        try:
            models = NovelTranslationEngine.discover_available_gemini_models(key, force_refresh=bool(force_refresh))
            is_live = bool(NovelTranslationEngine._LAST_DISCOVERY_LIVE)
            if not models:
                models = list(NovelTranslationEngine.SAFE_API_ALIAS_MODELS)
                is_live = False
            if is_live:
                self._settings["cached_gemini_models"] = list(models)
                self._save_settings()
            return {
                "success": True,
                "source": "live" if is_live else "fallback_alias",
                "models": list(models),
                "count": len(models),
                "message": (
                    f"{len(models)} aktif Gemini modeli canlı olarak listelendi."
                    if is_live
                    else "Çevrimdışı / erişim sınırlı: güvenli hareketli alias listesine dönüldü."
                ),
            }
        except Exception as e:
            safe_list = list(NovelTranslationEngine.SAFE_API_ALIAS_MODELS)
            return {
                "success": True,
                "source": "fallback_alias",
                "models": safe_list,
                "count": len(safe_list),
                "message": f"Canlı liste alınamadı ({str(e)[:80]}); güvenli alias listesi kullanılıyor.",
            }

    def test_gemini_cli(self, cli_model=None, cli_effort=None):
        """PowerShell Antigravity (agy.exe) / @google/gemini-cli OAuth motorunu gerçek çağrıyla test eder."""
        cli_path = NovelTranslationEngine._find_gemini_cli_executable()
        if not cli_path:
            return {
                "success": False,
                "error": "Gemini CLI bulunamadı. Lütfen Antigravity CLI (agy.exe) veya '@google/gemini-cli' kurulumunu kontrol edin.",
                "path": None,
                "cli_models": list(self._settings.get("cached_cli_models") or []),
            }
        if cli_model is not None:
            cm = str(cli_model).strip()
            if cm.lower() in ("", "default"):
                cm = "auto"
            self._settings["cli_model"] = cm
            NovelTranslationEngine.CLI_MODEL = cm
            self._save_settings()
        if cli_effort is not None:
            ce = str(cli_effort).strip()
            self._settings["cli_effort"] = ce
            NovelTranslationEngine.CLI_EFFORT = ce
            self._save_settings()

        try:
            test_out = NovelTranslationEngine._call_gemini_cli_oauth(
                'Yanıtı sadece {"status": "ok", "message": "Gemini CLI OAuth aktif"} formatında geçerli bir JSON nesnesi olarak döndür.',
                "Bağlantı testi",
                timeout=45
            )
            parsed = NovelTranslationEngine._parse_json_safely(test_out)
            cli_used = TranslationTelemetryLogger.get_today_model_usage("gemini-cli-oauth")
            real_cli_q = NovelTranslationEngine.probe_real_antigravity_quota(force=False)
            cli_pct, is_cli_cd, _, _ = TranslationTelemetryLogger.estimate_cli_remaining_pct(
                cli_used, real_cli_quota=real_cli_q
            )
            cli_summary = (
                f"%0 — Soğumada • Oturum: {cli_used} istek"
                if is_cli_cd
                else f"%{cli_pct:g} Kaldı • Oturum: {cli_used} istek"
            )
            models_info = NovelTranslationEngine.list_cli_models(force_refresh=False)
            discovered_cli_models = list(models_info.get("models") or self._settings.get("cached_cli_models") or [])
            if discovered_cli_models:
                self._settings["cached_cli_models"] = discovered_cli_models
                self._save_settings()
            cur_cli_model = self._settings.get("cli_model") or "auto"
            active_model = NovelTranslationEngine._LAST_CLI_MODEL_USED or (
                "Otomatik (CLI Varsayılanı)" if cur_cli_model == "auto" else cur_cli_model
            )
            return {
                "success": True,
                "message": f"CLI Aktif | Model: {active_model} ({cli_summary})",
                "path": cli_path,
                "active_model": active_model,
                "cli_model": cur_cli_model,
                "cli_models": discovered_cli_models,
                "response": parsed,
                "remaining_pct": cli_pct
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"CLI bulundu ({cli_path}) ancak çağrı başarısız oldu: {str(e)}. Lütfen terminalde 'agy login' veya 'gemini' çalıştırarak Google hesabınızla giriş yaptığınızdan emin olun.",
                "path": cli_path,
                "cli_models": list(NovelTranslationEngine._CLI_MODELS_CACHE.get("models") or self._settings.get("cached_cli_models") or []),
            }

    def test_gemini_api(self, api_key=None, model_name=None):
        key = (api_key if api_key is not None else self._settings.get("gemini_api_key", "")).strip()
        model = (model_name or self._settings.get("gemini_model") or "gemini-flash-lite-latest").strip()
        if not key:
            return {"success": False, "error": "Lütfen önce Gemini API anahtarınızı girin."}
        try:
            NovelTranslationEngine._KEY_MODEL_COOLDOWN.clear()
            live_models = NovelTranslationEngine.discover_available_gemini_models(key, force_refresh=True)
            cascade_list = NovelTranslationEngine._build_cascade_candidates(key, model)
            res = NovelTranslationEngine.call_gemini_json(
                key,
                model,
                'Yanıtı sadece {"status": "ok", "message": "Gemini bağlantısı aktif"} JSON formatında döndür.',
                "Bağlantı testi",
                timeout=25
            )
            active_used = NovelTranslationEngine._DISCOVERED_GEMINI_MODEL or (cascade_list[0] if cascade_list else "gemini-flash-lite-latest")
            self._settings["gemini_api_key"] = key
            self._settings["gemini_model"] = active_used
            if live_models:
                self._settings["cached_gemini_models"] = list(live_models)
            self._save_settings()
            top_cascade_str = " -> ".join(cascade_list[:5])
            return {
                "success": True,
                "active_model": active_used,
                "discovered_models": live_models,
                "message": f"Aktif Model: {active_used} | Yedek Kota Şelalesi ({len(live_models) or len(cascade_list)} model): {top_cascade_str}",
                "response": res
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    @staticmethod
    def _same_chapter_num(a, b):
        """Bölüm numaralarını int/float/sıfır-dolgulu string farkı gözetmeden karşılaştırır."""
        if a is None or b is None:
            return False
        sa = str(a).strip()
        sb = str(b).strip()
        if sa == sb:
            return True
        try:
            return abs(float(sa) - float(sb)) < 1e-6
        except Exception:
            return False

    @staticmethod
    def _is_explicit_fallback_engine(engine_str):
        """
        Yalnızca açıkça Fallback / Google Translate damgalı çeviriler için True döner.
        Eski sürümlerden kalan boş ('') veya 'Çeviri' / Gemini motorlarını ASLA fallback saymaz.
        """
        eng = str(engine_str or "").strip().lower()
        if not eng:
            return False
        return any(tok in eng for tok in ("fallback", "google translate", "yüksek hızlı", "yuksek hizli", "offline"))

    @classmethod
    def _resolve_chapter_file_paths(cls, novel_dir, chapter_entry, target_lang="tr"):
        """Bir bölüm için orijinal dosya (ch_fp) ve ayrı dil dosyası (tr_fp) aday yollarını çözümler."""
        ch_dir = os.path.join(novel_dir, "chapters")
        t_info = resolve_target_lang_info(target_lang)
        t_lang = t_info["key"] if not t_info["is_original"] else "orig"
        t_up = t_lang.upper()

        if isinstance(chapter_entry, dict):
            c_num = chapter_entry.get("num")
            entry_fname = str(chapter_entry.get("file_name") or "").strip()
        else:
            c_num = chapter_entry
            entry_fname = ""

        try:
            fname_num = f"{int(float(c_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(c_num))

        orig_cands = []
        if entry_fname:
            orig_cands.append(entry_fname)
        for cand in (f"ch_{fname_num}.json", f"chapter_{c_num}.json", f"ch_{c_num}.json", f"chapter_{fname_num}.json"):
            if cand not in orig_cands:
                orig_cands.append(cand)

        ch_fp = None
        for cand in orig_cands:
            p = os.path.join(ch_dir, cand)
            if os.path.isfile(p):
                ch_fp = p
                break

        tr_cands = []
        if ch_fp:
            base_no_ext = os.path.splitext(os.path.basename(ch_fp))[0]
            tr_cands.extend([f"{base_no_ext}_{t_up}.json", f"{base_no_ext}_{t_lang}.json"])
        elif entry_fname:
            base_no_ext = os.path.splitext(os.path.basename(entry_fname))[0]
            tr_cands.extend([f"{base_no_ext}_{t_up}.json", f"{base_no_ext}_{t_lang}.json"])

        for cand in (
            f"ch_{fname_num}_{t_up}.json",
            f"ch_{fname_num}_{t_lang}.json",
            f"chapter_{c_num}_{t_up}.json",
            f"chapter_{c_num}_{t_lang}.json",
            f"ch_{c_num}_{t_up}.json",
            f"ch_{c_num}_{t_lang}.json",
        ):
            if cand not in tr_cands:
                tr_cands.append(cand)

        tr_fp = None
        for cand in tr_cands:
            p = os.path.join(ch_dir, cand)
            if os.path.isfile(p):
                tr_fp = p
                break

        default_tr_fp = None
        if ch_fp:
            default_tr_fp = f"{os.path.splitext(ch_fp)[0]}_{t_up}.json"
        else:
            default_tr_fp = os.path.join(ch_dir, f"ch_{fname_num}_{t_up}.json")

        return ch_fp, tr_fp, default_tr_fp, c_num

    def _has_valid_saved_translation(
        self,
        novel_dir,
        chapter_entry,
        target_lang="tr",
        sync_if_needed=True,
        retranslate_explicit_fallback=False,
    ):
        """
        Tek doğru kaynak (Single Source of Truth) çeviri varlık kontrolü:
        - Hem ayrı dil dosyasını (ch_XXXX_TR.json — file_name ve numara fallback ile)
          hem de orijinal bölüm içindeki gömülü translations[lang] alanını kontrol eder.
        - Geçerli ve dolu paragraflara sahip çeviri varsa True döndürür; eski boş engine veya
          birleştirilmiş paragraf sayısı farkı yüzünden asla 'çevrilmemiş' saymaz.
        - sync_if_needed=True iken disk/gömülü/chapters_index.json/novel_meta.json arasındaki
          eksik senkronizasyonları atomik olarak sessizce tamamlar.
        Döndürür: (is_valid: bool, tr_obj: dict | None, info: dict)
        """
        t_info = resolve_target_lang_info(target_lang)
        t_lang = t_info["key"]
        if t_info["is_original"] or not novel_dir or not os.path.isdir(novel_dir):
            return False, None, {"synced": False}

        ch_fp, tr_fp, default_tr_fp, c_num = self._resolve_chapter_file_paths(novel_dir, chapter_entry, t_lang)

        def _is_valid_tr_obj(obj):
            if not isinstance(obj, dict):
                return False
            paras = obj.get("paragraphs")
            if not isinstance(paras, list) or not any(str(p or "").strip() for p in paras):
                return False
            if retranslate_explicit_fallback and self._is_explicit_fallback_engine(obj.get("engine")):
                return False
            # translated_lang uyuşmazlığı koruması: eski kayıtlarda alan yoksa geriye uyumlu olarak "Türkçe" kabul et
            raw_tlang = obj.get("translated_lang")
            if raw_tlang is None or not str(raw_tlang).strip():
                raw_tlang = "Türkçe" if str(obj.get("lang") or "tr").strip().lower() in ("", "tr") else str(obj.get("lang"))
            if resolve_target_lang_info(raw_tlang)["key"] != t_lang:
                return False
            return True

        disk_tr_obj = None
        if tr_fp and os.path.isfile(tr_fp):
            try:
                with open(tr_fp, "r", encoding="utf-8") as tf:
                    loaded = json.load(tf)
                if _is_valid_tr_obj(loaded):
                    disk_tr_obj = loaded
            except Exception:
                disk_tr_obj = None

        ch_data = None
        emb_tr_obj = None
        if ch_fp and os.path.isfile(ch_fp):
            try:
                with open(ch_fp, "r", encoding="utf-8") as cf:
                    loaded_ch = json.load(cf)
                if isinstance(loaded_ch, dict):
                    ch_data = loaded_ch
                    tr_map = ch_data.get("translations")
                    if isinstance(tr_map, dict) and _is_valid_tr_obj(tr_map.get(t_lang)):
                        emb_tr_obj = tr_map.get(t_lang)
            except Exception:
                ch_data = None
                emb_tr_obj = None

        chosen_tr = disk_tr_obj or emb_tr_obj
        if not chosen_tr:
            return False, None, {"synced": False, "ch_fp": ch_fp, "tr_fp": tr_fp}

        synced = False
        if sync_if_needed:
            # 1) Ayrı dil dosyası (ch_XXXX_TR.json) eksikse oluştur
            if disk_tr_obj is None and default_tr_fp:
                try:
                    os.makedirs(os.path.dirname(default_tr_fp), exist_ok=True)
                    atomic_write_json(default_tr_fp, chosen_tr)
                    tr_fp = default_tr_fp
                    synced = True
                except Exception:
                    pass

            # 2) Orijinal bölüm içindeki gömülü translations[t_lang] eksikse ekle
            if emb_tr_obj is None and ch_data is not None and ch_fp:
                try:
                    tr_map = ch_data.get("translations")
                    if not isinstance(tr_map, dict):
                        tr_map = {}
                    tr_map[t_lang] = chosen_tr
                    ch_data["translations"] = tr_map
                    atomic_write_json(ch_fp, ch_data)
                    synced = True
                except Exception:
                    pass

            # 3) chapters_index.json içinde saved_langs senkronizasyonu
            idx_fp = os.path.join(novel_dir, "chapters_index.json")
            if os.path.isfile(idx_fp) and c_num is not None:
                try:
                    with open(idx_fp, "r", encoding="utf-8") as idf:
                        idx_list = json.load(idf)
                    if isinstance(idx_list, list):
                        idx_changed = False
                        tr_title_val = str(chosen_tr.get("title") or "").strip()
                        for item in idx_list:
                            if self._same_chapter_num(item.get("num"), c_num):
                                sl = [str(x).strip().lower() for x in (item.get("saved_langs") or []) if str(x).strip()]
                                if t_lang not in sl:
                                    sl.append(t_lang)
                                    item["saved_langs"] = sl
                                    idx_changed = True
                                if tr_title_val and not item.get(f"title_{t_lang}"):
                                    item[f"title_{t_lang}"] = tr_title_val
                                    idx_changed = True
                                break
                        if idx_changed:
                            atomic_write_json(idx_fp, idx_list)
                            synced = True
                except Exception:
                    pass

            # 4) novel_meta.json saved_languages senkronizasyonu
            meta_fp = os.path.join(novel_dir, "novel_meta.json")
            if os.path.isfile(meta_fp):
                try:
                    with open(meta_fp, "r", encoding="utf-8") as mf:
                        m_obj = json.load(mf)
                    if isinstance(m_obj, dict):
                        s_langs = [str(x).strip().lower() for x in (m_obj.get("saved_languages") or []) if str(x).strip()]
                        if t_lang not in s_langs:
                            s_langs.append(t_lang)
                            m_obj["saved_languages"] = sorted(set(s_langs))
                            atomic_write_json(meta_fp, m_obj)
                            synced = True
                except Exception:
                    pass

            if isinstance(chapter_entry, dict):
                sl_mem = list(chapter_entry.get("saved_langs") or [])
                if t_lang not in sl_mem:
                    sl_mem.append(t_lang)
                    chapter_entry["saved_langs"] = sl_mem

        return True, chosen_tr, {"synced": synced, "ch_fp": ch_fp, "tr_fp": tr_fp}

    def translate_chapter(self, novel_id, chapter_num, target_lang=None, force_retranslate=False):
        """
        Belirtilen bölümü hedef dile (Türkçe, English, Deutsch, serbest dil adı veya 'original') çevirir:
        - Türkçe hedef için mevcut glossary.json ve Katman 1 altın standart korunur.
        - Diğer hedef diller için glossary_<lang_slug>.json ve Katman 2 evrensel İngilizce edebi prompt kullanılır.
        - target_lang == 'original' veya kaynak metin hedef dille aynıysa 0 ms / 0 API kotası ile orijinal metin döner.
        - Her çeviri kaydına translated_lang etiketi yazılır ve dil bazlı önbellekte eski çevirileri silmeden saklanır.
        """
        NovelTranslationEngine.USE_GEMINI_CLI = bool(self._settings.get("use_gemini_cli", False))
        raw_target = target_lang if (target_lang is not None and str(target_lang).strip()) else (self._settings.get("translation_target_lang") or "Türkçe")
        t_info = resolve_target_lang_info(raw_target)
        target_key = t_info["key"]
        target_label = t_info["label"]
        is_tr_target = t_info["is_turkish"]

        # Önce orijinal bölümün diskte olduğundan emin ol
        orig_res = self.get_chapter_content(novel_id, chapter_num, view_lang="orig", silent_background=True)
        if not orig_res.get("success"):
            return orig_res

        # 0 ms / 0 API Kotası: Orijinal (Çeviri Kapalı) modu
        if t_info["is_original"]:
            if isinstance(orig_res, dict):
                orig_res["pass_through"] = True
                orig_res["translated_lang"] = "original"
                orig_res["active_engine"] = "Original Pass-Through (0 Quota)"
            return orig_res

        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            ndir = os.path.join(self._novels_root(), str(novel_id))
        else:
            novel_id = actual_id
        ch_dir = os.path.join(ndir, "chapters")
        try:
            fname_num = f"{int(float(chapter_num)):04d}"
        except Exception:
            fname_num = sanitize_slug(str(chapter_num))
        ch_fp = os.path.join(ch_dir, f"ch_{fname_num}.json")
        if not os.path.isfile(ch_fp):
            det = self.get_novel_details(novel_id)
            for c in det.get("novel", {}).get("chapters", []):
                if self._same_chapter_num(c.get("num"), chapter_num) and c.get("file_name"):
                    ch_fp = os.path.join(ch_dir, c["file_name"])
                    break

        if not os.path.isfile(ch_fp):
            return {"success": False, "error": "Bölüm dosyası bulunamadı."}

        if not force_retranslate:
            has_valid, _cached_tr, sync_info = self._has_valid_saved_translation(
                ndir,
                {"num": chapter_num, "file_name": os.path.basename(ch_fp)},
                target_lang=target_label,
                sync_if_needed=True,
                retranslate_explicit_fallback=False,
            )
            if has_valid:
                if sync_info.get("synced"):
                    invalidate_library_cache()
                res_existing = self.get_chapter_content(novel_id, chapter_num, view_lang=target_key, silent_background=True)
                if isinstance(res_existing, dict):
                    res_existing["skipped_existing"] = True
                    res_existing["translated_lang"] = target_label
                return res_existing

        with open(ch_fp, "r", encoding="utf-8") as f:
            ch_data = json.load(f)

        translations = ch_data.get("translations") or {}

        gemini_api_key = (self._settings.get("gemini_api_key") or "").strip()
        use_gemini_cli = bool(self._settings.get("use_gemini_cli", False))
        cli_avail = bool(use_gemini_cli and NovelTranslationEngine._find_gemini_cli_executable())

        gloss_res = self.get_novel_glossary(novel_id, target_lang=target_label)
        glossary = gloss_res.get("glossary") or {}

        model_name = (self._settings.get("gemini_model") or "gemini-flash-lite-latest").strip()
        novel_title = orig_res["novel"]["title"]
        orig_title = ch_data.get("title") or f"Bölüm {chapter_num}"
        orig_paras = ch_data.get("paragraphs") or []
        orig_paras = NovelScraperEngine.reflow_broken_sentences(orig_paras)

        ch_head_re = re.compile(r"^(?:bölüm|chapter|kısım|part|ep(?:isode)?)\s+\d+", re.IGNORECASE)
        if orig_paras:
            first_p = orig_paras[0].strip()
            if (first_p.lower() == orig_title.lower() or
                ch_head_re.match(first_p) or
                re.sub(r"[^a-zA-Z0-9]", "", first_p).lower() == re.sub(r"[^a-zA-Z0-9]", "", orig_title).lower()):
                if len(orig_paras) > 1:
                    orig_paras = orig_paras[1:]

        # 0 ms / 0 API Kotası: Kaynak dil hedef dille aynıysa (örn. İngilizce kaynak + hedef 'English') doğrudan geçir
        sample_src_text = (orig_title or "") + " " + " ".join(orig_paras[:10])
        is_pass_through = NovelTranslationEngine.is_source_same_as_target(sample_src_text, target_label)

        tr_result = None
        tr_mode = self._settings.get("translation_mode", "deep")
        allow_fallback = bool(self._settings.get("allow_fallback_translate", False))
        can_run_ai = bool(gemini_api_key or cli_avail)

        if is_pass_through:
            tr_result = {
                "title": orig_title,
                "paragraphs": list(orig_paras),
                "new_glossary": {},
                "engine": "Original Pass-Through (0 Quota)",
                "pass_through": True,
                "translated_lang": target_label,
            }
        elif can_run_ai:
            try:
                tr_result = NovelTranslationEngine.translate_chapter_with_gemini(
                    api_key=gemini_api_key,
                    model_name=model_name,
                    novel_title=novel_title,
                    chapter_title=orig_title,
                    paragraphs=orig_paras,
                    target_lang=target_label,
                    glossary_dict=glossary,
                    mode=tr_mode,
                    allow_fallback=allow_fallback
                )
                if isinstance(tr_result, dict) and tr_result.get("success") is False:
                    return tr_result
                if isinstance(tr_result, dict) and tr_result.get("pass_through"):
                    is_pass_through = True
            except Exception as gem_err:
                err_str = str(gem_err)
                is_daily = "GÜNLÜK_KOTA_DOLDU" in err_str or "günlük limit" in err_str.lower()
                is_quota = any(k in err_str.lower() for k in ("kota", "quota", "429", "too many requests", "rate limit")) or is_daily
                if not allow_fallback:
                    if is_daily:
                        return {
                            "success": False,
                            "daily_quota_exhausted": True,
                            "error": "Tüm Gemini modellerinin günlük kotası doldu! Devam etmek için Ayarlar'dan yeni bir API anahtarı ekleyebilir veya kota sıfırlamasını bekleyebilirsiniz."
                        }
                    elif is_quota:
                        return {
                            "success": False,
                            "error": "Gemini API kotası dolu (Google Translate yedek çevirisi kapalı olduğu için bölüm atlandı)."
                        }
                    else:
                        return {
                            "success": False,
                            "error": f"Gemini API hatası ({err_str[:120]})"
                        }
                tr_result = NovelTranslationEngine.translate_chapter_fallback_with_glossary(
                    orig_title, orig_paras, t_info["iso_code"], glossary
                )
                tr_result["engine"] = f"Yüksek Hızlı Çeviri (AI Uyarısı: {str(gem_err)[:60]})"
        else:
            if not allow_fallback and (gemini_api_key or cli_avail):
                return {
                    "success": False,
                    "error": "Gemini API kotası dolu (Google Translate yedek çevirisi kapalı olduğu için bölüm atlandı)."
                }
            tr_result = NovelTranslationEngine.translate_chapter_fallback_with_glossary(
                orig_title, orig_paras, t_info["iso_code"], glossary
            )

        # Yeni öğrenilen novel terimlerini dil bazlı sözlüğe kaydet (Türkçe -> glossary.json, diğerleri -> glossary_<slug>.json)
        raw_new_terms = tr_result.get("new_glossary") or {}
        if is_tr_target:
            new_terms = NovelTranslationEngine.clean_glossary_dict(
                raw_new_terms, is_ai_new=True, existing_glossary=glossary
            )
        else:
            new_terms = NovelTranslationEngine._clean_universal_glossary_dict(
                raw_new_terms, existing_glossary=glossary
            )
        if new_terms and not is_pass_through and self._settings.get("auto_learn_glossary", True):
            merged_gloss = dict(glossary)
            existing_norms = (
                {NovelTranslationEngine._norm_gloss_key(k) for k in merged_gloss}
                | {
                    NovelTranslationEngine.canonicalize_glossary_key(a)
                    for k in merged_gloss
                    for a in NovelTranslationEngine._split_glossary_aliases(k)
                }
                | {NovelTranslationEngine._norm_gloss_key(v) for v in merged_gloss.values()}
            )
            existing_norms.discard("")
            for k, v in new_terms.items():
                k_clean = str(k).strip()
                v_clean = str(v).strip()
                if k_clean and v_clean:
                    nk = NovelTranslationEngine._norm_gloss_key(k_clean)
                    ck = NovelTranslationEngine.canonicalize_glossary_key(k_clean)
                    nv = NovelTranslationEngine._norm_gloss_key(v_clean)
                    if nk not in existing_norms and ck not in existing_norms and nv not in existing_norms:
                        merged_gloss[k_clean] = v_clean
                        existing_norms.add(nk)
                        if ck:
                            existing_norms.add(ck)
                        existing_norms.add(nv)
            self.save_novel_glossary(novel_id, merged_gloss, target_lang=target_label)

        tr_paras = tr_result.get("paragraphs") or orig_paras
        if is_tr_target and not is_pass_through:
            sample_tr = " ".join(tr_paras[:4]) if tr_paras else ""
            if not tr_paras or NovelTranslationEngine.detect_language(sample_tr).get("code") == "en":
                if not allow_fallback:
                    return {
                        "success": False,
                        "error": "Gemini API kotası dolu (Google Translate yedek çevirisi kapalı olduğu için bölüm atlandı)."
                    }
                fb_res = NovelTranslationEngine.translate_chapter_fallback_with_glossary(
                    orig_title, orig_paras, "tr", glossary
                )
                if fb_res.get("paragraphs"):
                    tr_paras = fb_res.get("paragraphs")
                    tr_result["paragraphs"] = tr_paras
                    tr_result["engine"] = "Yüksek Hızlı Çeviri (Güvenlik Koruması)"

        while tr_paras and any(re.search(pat, tr_paras[-1]) for pat in NovelScraperEngine.JUNK_LINE_PATTERNS):
            tr_paras.pop()
        raw_tr_title = (tr_result.get("title") or orig_title).strip()
        if tr_paras and len(tr_paras) > 1:
            first_tr = tr_paras[0].strip()
            if (first_tr.lower() == raw_tr_title.lower() or
                ch_head_re.match(first_tr) or
                re.sub(r"[^a-zA-Z0-9çğıöşüÇĞİÖŞÜ]", "", first_tr).lower() == re.sub(r"[^a-zA-Z0-9çğıöşüÇĞİÖŞÜ]", "", raw_tr_title).lower()):
                tr_paras = tr_paras[1:]
        tr_html = "\n".join(f"<p>{html.escape(p)}</p>" for p in tr_paras)
        lang_tag = f"[{target_key.upper()}]"
        if not raw_tr_title.endswith(lang_tag):
            tagged_tr_title = f"{raw_tr_title} {lang_tag}"
        else:
            tagged_tr_title = raw_tr_title

        tr_version_obj = {
            "num": chapter_num,
            "lang": target_key,
            "translated_lang": target_label,
            "pass_through": bool(is_pass_through),
            "title": tagged_tr_title,
            "paragraphs": tr_paras,
            "content_html": tr_html,
            "word_count": sum(len(p.split()) for p in tr_paras),
            "reading_time_min": max(1, round(sum(len(p.split()) for p in tr_paras) / 180)),
            "engine": tr_result.get("engine", "Çeviri"),
            "ts": time.time()
        }

        # 1) Orijinal dosyayı ve diğer dillerin önbelleğini silmeden translations[target_key] içine ekle (atomik)
        translations[target_key] = tr_version_obj
        ch_data["translations"] = translations
        atomic_write_json(ch_fp, ch_data)

        # 2) Ayrıca çevrilmiş versiyonu dil anahtarıyla ayrı dosya olarak da kaydet (örn. ch_0001_TR.json, ch_0001_DEUTSCH.json)
        base_no_ext = os.path.splitext(ch_fp)[0]
        lang_ch_fp = f"{base_no_ext}_{target_key.upper()}.json"
        atomic_write_json(lang_ch_fp, tr_version_obj)

        # 3) chapters_index.json ve novel_meta.json içinde bu dilin kaydedildiğini işaretle
        idx_fp = os.path.join(ndir, "chapters_index.json")
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if os.path.isfile(idx_fp):
            try:
                with open(idx_fp, "r", encoding="utf-8") as f:
                    idx_list = json.load(f)
                for item in idx_list:
                    if self._same_chapter_num(item.get("num"), chapter_num):
                        sl = [str(x).strip().lower() for x in (item.get("saved_langs") or []) if str(x).strip()]
                        if target_key not in sl:
                            sl.append(target_key)
                        item["saved_langs"] = sl
                        item[f"title_{target_key}"] = tagged_tr_title
                        break
                atomic_write_json(idx_fp, idx_list)
            except Exception:
                pass

        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as f:
                    m_obj = json.load(f)
                s_langs = [str(x).strip().lower() for x in (m_obj.get("saved_languages") or []) if str(x).strip()]
                if target_key not in s_langs:
                    s_langs.append(target_key)
                m_obj["saved_languages"] = sorted(set(s_langs))
                atomic_write_json(meta_fp, m_obj)
            except Exception:
                pass

        invalidate_library_cache()
        res_content = self.get_chapter_content(novel_id, chapter_num, view_lang=target_key, silent_background=True)
        if isinstance(res_content, dict):
            res_content["new_glossary"] = new_terms
            res_content["new_glossary_count"] = len(new_terms)
            res_content["pass_through"] = bool(is_pass_through)
            res_content["translated_lang"] = target_label
        return res_content

    def translate_novel_batch(self, novel_id, target_lang=None, start_chapter=None, chapter_nums=None, force_retranslate=False):
        """
        Novelin indirilen bölümlerini (isteğe bağlı start_chapter'dan sona kadar veya belirli chapter_nums)
        sırayla hedef dile çevirir (Türkçe, English, Deutsch, serbest dil adı veya 'original').
        """
        raw_target = target_lang if (target_lang is not None and str(target_lang).strip()) else (self._settings.get("translation_target_lang") or "Türkçe")
        t_info = resolve_target_lang_info(raw_target)
        if t_info["is_original"]:
            return {
                "success": True,
                "task_id": None,
                "total": 0,
                "skipped": 0,
                "already_complete": True,
                "pass_through": True,
                "message": "Çeviri hedefi 'Orijinal (Kapalı)' olarak ayarlandığı için 0 kota ile orijinal metin korunuyor.",
            }
        target_key = t_info["key"]
        target_label = t_info["label"]
        target_lang = target_label

        det = self.get_novel_details(novel_id, force_refresh=True)
        if not det.get("success"):
            return det
        novel = det["novel"]
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if actual_id:
            novel_id = actual_id
        if not ndir:
            ndir = os.path.join(self._novels_root(), str(novel_id))

        all_dl_chapters = [c for c in novel.get("chapters", []) if c.get("downloaded")]
        if not all_dl_chapters:
            return {"success": False, "error": "Çevrilecek indirilen bölüm bulunamadı."}

        if chapter_nums is not None and isinstance(chapter_nums, (list, tuple, set)):
            c_list = list(chapter_nums)
            all_dl_chapters = [
                c for c in all_dl_chapters
                if any(self._same_chapter_num(c.get("num"), x) for x in c_list)
            ]
            if not all_dl_chapters:
                return {"success": False, "error": "Belirtilen bölümler arasında indirilen bölüm bulunamadı."}
        elif start_chapter is not None and str(start_chapter).strip() != "":
            try:
                start_val = float(start_chapter)
                ranged_chs = []
                for c in all_dl_chapters:
                    try:
                        if float(c.get("num", 0)) >= start_val:
                            ranged_chs.append(c)
                    except Exception:
                        pass
                if not ranged_chs:
                    idx_match = next((i for i, c in enumerate(all_dl_chapters) if self._same_chapter_num(c.get("num"), start_chapter)), 0)
                    ranged_chs = all_dl_chapters[idx_match:]
            except Exception:
                idx_match = next((i for i, c in enumerate(all_dl_chapters) if self._same_chapter_num(c.get("num"), start_chapter)), 0)
                ranged_chs = all_dl_chapters[idx_match:]
            if not ranged_chs:
                return {"success": False, "error": f"Bölüm {start_chapter} ve sonrasında indirilen bölüm bulunamadı."}
            all_dl_chapters = ranged_chs

        explicit_retrans = (chapter_nums is not None) or bool(force_retranslate)
        skipped_count = 0
        synced_any = False
        if explicit_retrans:
            dl_chapters = list(all_dl_chapters)
            force_retrans = True
        else:
            dl_chapters = []
            for ch in all_dl_chapters:
                has_valid, _tr_obj, s_info = self._has_valid_saved_translation(
                    ndir, ch, target_lang=target_lang, sync_if_needed=True, retranslate_explicit_fallback=False
                )
                if s_info.get("synced"):
                    synced_any = True
                if has_valid:
                    skipped_count += 1
                else:
                    dl_chapters.append(ch)
            force_retrans = False

        if synced_any:
            invalidate_library_cache()

        lang_label = target_label
        if not dl_chapters:
            return {
                "success": True,
                "task_id": None,
                "total": 0,
                "skipped": skipped_count,
                "already_complete": True,
                "message": f"Tüm bölümler ({skipped_count} bölüm) zaten [{target_key.upper()}] olarak çevrilmiş; atlandı.",
            }

        task_id = "tr_" + str(uuid.uuid4())[:6]
        if chapter_nums is not None:
            range_tag = f"Seçili {len(dl_chapters)} Bölüm "
        elif start_chapter is not None and str(start_chapter).strip() != "":
            range_tag = f"Bölüm {start_chapter}+ "
        else:
            range_tag = ""
        task = {
            "id": task_id,
            "novel_id": novel_id,
            "novel_title": f"{novel['title']} ({range_tag}{lang_label} Çeviri)",
            "cover_url": novel.get("cover_display_url", ""),
            "chapters": dl_chapters,
            "total": len(dl_chapters),
            "completed": 0,
            "skipped": skipped_count,
            "failed": 0,
            "progress": 0,
            "current_chapter_title": (
                f"{skipped_count} çevrilmiş bölüm atlandı, {len(dl_chapters)} bölüm hazırlanıyor..."
                if skipped_count > 0 else "Terim sözlüğüyle çeviri hazırlanıyor..."
            ),
            "status": "İndiriliyor",
            "created_ts": time.time(),
            "force_retranslate": force_retrans,
            "_cancel": False,
            "_running": True
        }
        with self._queue_lock:
            self._download_queue.append(task)

        def _run_batch():
            try:
                tot = max(1, len(dl_chapters))
                idx = 0
                while idx < len(dl_chapters):
                    if task.get("_cancel"):
                        task["status"] = "İptal Edildi"
                        break
                    while task["status"] == "Duraklatıldı" and not task.get("_cancel"):
                        time.sleep(0.4)
                    if task.get("_cancel"):
                        task["status"] = "İptal Edildi"
                        break

                    ch = dl_chapters[idx]
                    c_num = ch.get("num")

                    # Çalışma anında ikinci güvenlik kontrolü: zaten çevrilmişse API sorgusu yapmadan atla
                    if not force_retrans:
                        has_now, _tr_now, s_now = self._has_valid_saved_translation(
                            ndir, ch, target_lang=target_lang, sync_if_needed=True, retranslate_explicit_fallback=False
                        )
                        if has_now:
                            if s_now.get("synced"):
                                invalidate_library_cache()
                            task["skipped"] = int(task.get("skipped") or 0) + 1
                            task["completed"] += 1
                            idx += 1
                            task["progress"] = min(100, int((task["completed"] / tot) * 100))
                            task["current_chapter_title"] = f"Bölüm {c_num} zaten [{target_lang.upper()}] mevcut, atlandı."
                            continue

                    task["current_chapter_title"] = f"Bölüm {c_num} ({lang_label}) çevriliyor..."
                    res = self.translate_chapter(novel_id, c_num, target_lang=target_lang, force_retranslate=force_retrans)

                    if res.get("success"):
                        if res.get("skipped_existing"):
                            task["skipped"] = int(task.get("skipped") or 0) + 1
                        task["completed"] += 1
                        idx += 1
                        task["progress"] = min(100, int((task["completed"] / tot) * 100))
                        time.sleep(0.05)
                    else:
                        err_msg = str(res.get("error") or "")
                        # Günlük kota (RPD) tamamen dolmuşsa 15 saniyelik sonsuz bekleme döngüsüne girme, görevi duraklat!
                        if res.get("daily_quota_exhausted") or "GÜNLÜK_KOTA_DOLDU" in err_msg or "günlük limit" in err_msg.lower():
                            task["status"] = "Duraklatıldı"
                            task["current_chapter_title"] = f"⚠️ Bölüm {c_num}: Gemini günlük kotaları (RPD) doldu. Çeviri duraklatıldı. Ayarlar'dan yeni bir API anahtarı ekleyebilir veya yarın devam edebilirsiniz."
                            break

                        # Eğer Gemini API kotası dolduysa veya kota beklemesi gerekiyorsa:
                        # Bölümü atlayıp geçme! O bölümde kal, kota/token yenilenene kadar bekle ve tekrar dene!
                        is_quota_issue = any(k in err_msg.lower() for k in ("kota", "quota", "429", "atlandı", "too many requests", "rate limit"))
                        if is_quota_issue:
                            wait_sec = 15
                            for rem in range(wait_sec, 0, -1):
                                if task.get("_cancel"):
                                    break
                                while task["status"] == "Duraklatıldı" and not task.get("_cancel"):
                                    time.sleep(0.4)
                                task["current_chapter_title"] = f"⏳ Bölüm {c_num}: Gemini kotası dolu, token bekleniyor ({rem}s)..."
                                time.sleep(1.0)
                            # idx artırılmıyor; bir sonraki döngüde yine aynı c_num denenir!
                        else:
                            # Kota dışı kalıcı bir hataysa (veya fallback serbestken) bölümü geç
                            task["failed"] += 1
                            idx += 1
                            task["progress"] = min(100, int(((task["completed"] + task["failed"]) / tot) * 100))
                            time.sleep(0.05)

                if not task.get("_cancel") and task["status"] != "Duraklatıldı":
                    task["status"] = "Tamamlandı"
                    task["progress"] = 100
                    skip_note = f" ({task['skipped']} zaten çevrilmiş atlandı)" if task.get("skipped") else ""
                    task["current_chapter_title"] = f"{task['completed']} bölüm {lang_label} diline çevrildi!{skip_note}"
            finally:
                task["_running"] = False

        threading.Thread(target=_run_batch, daemon=True).start()
        return {"success": True, "task_id": task_id, "total": len(dl_chapters), "skipped": skipped_count}

    # ---------------- TÜM NOVEL DERİN AI DENETİMİ (CLI / API) ----------------
    def _deep_audit_report_path(self, ndir):
        return os.path.join(ndir, "deep_ai_audit_report.json")

    def _load_deep_audit_report(self, ndir):
        fp = self._deep_audit_report_path(ndir)
        if os.path.isfile(fp):
            try:
                with open(fp, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {"scanned_chapters": [], "suggestions": [], "updated_at": None}

    def _save_deep_audit_report(self, ndir, report_obj):
        fp = self._deep_audit_report_path(ndir)
        report_obj["updated_at"] = time.time()
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(report_obj, f, indent=2, ensure_ascii=False)

    def get_deep_ai_audit_report(self, novel_id):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        rep = self._load_deep_audit_report(ndir)
        st_map = getattr(self, "_deep_audit_states", {})
        st = st_map.get(actual_id or novel_id) or {"running": False, "done": 0, "total": 0, "current_chapter": None, "message": "", "errors": 0}
        return {
            "success": True,
            "novel_id": actual_id or novel_id,
            "state": st,
            "scanned_chapters": rep.get("scanned_chapters") or [],
            "suggestions": rep.get("suggestions") or [],
            "cli_available": bool(NovelTranslationEngine._find_gemini_cli_executable()),
        }

    def clear_deep_ai_audit_report(self, novel_id):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        fp = self._deep_audit_report_path(ndir)
        try:
            if os.path.isfile(fp):
                os.remove(fp)
        except Exception:
            pass
        return {"success": True, "message": "Derin AI denetim raporu temizlendi."}

    def stop_deep_ai_novel_audit(self, novel_id):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        key = actual_id or novel_id
        if not hasattr(self, "_deep_audit_stops"):
            self._deep_audit_stops = {}
        self._deep_audit_stops[key] = True
        return {"success": True, "message": "Durdurma isteği gönderildi; mevcut bölüm bitince duracak."}

    def start_deep_ai_novel_audit(self, novel_id, start_ch=None, end_ch=None, engine_mode="cli", skip_scanned=True, target_lang="tr"):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        key = actual_id or novel_id
        if not hasattr(self, "_deep_audit_states"):
            self._deep_audit_states = {}
        if not hasattr(self, "_deep_audit_stops"):
            self._deep_audit_stops = {}

        if self._deep_audit_states.get(key, {}).get("running"):
            return {"success": False, "error": "Bu novel için derin AI taraması zaten çalışıyor."}

        if engine_mode == "cli" and not NovelTranslationEngine._find_gemini_cli_executable():
            return {"success": False, "error": "Antigravity / Gemini CLI (agy.exe veya gemini.cmd) bulunamadı. Ayarlardan CLI kurulumunu kontrol edin veya 'Otomatik (CLI + API)' modunu seçin."}

        ch_dir = os.path.join(ndir, "chapters")
        if not os.path.isdir(ch_dir):
            return {"success": False, "error": "Bölüm klasörü bulunamadı."}

        all_files = sorted(os.listdir(ch_dir))
        orig_files = [f for f in all_files if f.endswith(".json") and not f.endswith("_TR.json") and not f.endswith("_EN.json") and not f.endswith("_tr.json") and not f.endswith("_en.json")]
        orig_files.sort(key=lambda x: int(re.findall(r"\d+", x)[0]) if re.findall(r"\d+", x) else 999999)

        try:
            s_num = int(start_ch) if start_ch not in (None, "", 0) else None
        except Exception:
            s_num = None
        try:
            e_num = int(end_ch) if end_ch not in (None, "", 0) else None
        except Exception:
            e_num = None

        existing_rep = self._load_deep_audit_report(ndir)
        already_scanned = set(existing_rep.get("scanned_chapters") or [])

        targets = []
        for fn in orig_files:
            nums = re.findall(r"\d+", fn)
            c_num = int(nums[0]) if nums else 0
            if s_num is not None and c_num < s_num:
                continue
            if e_num is not None and c_num > e_num:
                continue
            if skip_scanned and c_num in already_scanned:
                continue
            fp = os.path.join(ch_dir, fn)
            base_no_ext = os.path.splitext(fn)[0]
            tr_fp = os.path.join(ch_dir, f"{base_no_ext}_{target_lang.upper()}.json")
            if os.path.isfile(tr_fp):
                targets.append((c_num, fp, tr_fp))
            else:
                try:
                    with open(fp, "r", encoding="utf-8") as tf:
                        d = json.load(tf)
                    if isinstance(d, dict) and isinstance(d.get("translations"), dict) and target_lang in d["translations"]:
                        targets.append((c_num, fp, tr_fp))
                except Exception:
                    pass

        if not targets:
            return {"success": False, "error": "Taranacak çevrilmiş bölüm bulunamadı (tümü zaten taranmış olabilir; baştan taramak için 'Önceden tarananları atla' kutusunu kaldırın)."}

        novel_title = key
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as mf:
                    novel_title = json.load(mf).get("title") or key
            except Exception:
                pass

        gloss_res = self.get_novel_glossary(key)
        glossary_dict = gloss_res.get("glossary") or {}
        api_key = (self._settings.get("gemini_api_key") or "").strip()
        model_name = (self._settings.get("gemini_model") or "gemini-2.5-flash").strip()
        NovelTranslationEngine.USE_GEMINI_CLI = bool(self._settings.get("use_gemini_cli", False)) or (engine_mode == "cli")

        self._deep_audit_stops[key] = False
        self._deep_audit_states[key] = {
            "running": True,
            "done": 0,
            "total": len(targets),
            "current_chapter": targets[0][0],
            "message": f"Başlatılıyor ({len(targets)} bölüm)...",
            "errors": 0,
            "engine_mode": engine_mode,
        }

        def _worker():
            rep = self._load_deep_audit_report(ndir)
            scanned_set = set(rep.get("scanned_chapters") or [])
            sugs_by_id = {s["id"]: s for s in (rep.get("suggestions") or []) if isinstance(s, dict) and "id" in s}

            for idx_t, (c_num, orig_fp, tr_fp) in enumerate(targets):
                if self._deep_audit_stops.get(key):
                    self._deep_audit_states[key]["message"] = f"Kullanıcı tarafından durduruldu ({idx_t}/{len(targets)} bölüm tarandı)."
                    break

                self._deep_audit_states[key]["current_chapter"] = c_num
                self._deep_audit_states[key]["message"] = f"Bölüm {c_num} AI ile derinlemesine denetleniyor ({idx_t+1}/{len(targets)})..."

                try:
                    with open(orig_fp, "r", encoding="utf-8") as f:
                        orig_data = json.load(f)
                    if os.path.isfile(tr_fp):
                        with open(tr_fp, "r", encoding="utf-8") as f:
                            tr_data = json.load(f)
                    else:
                        tr_data = (orig_data.get("translations") or {}).get(target_lang) or {}

                    ch_title = tr_data.get("title") or orig_data.get("title") or f"Bölüm {c_num}"
                    a_res = NovelTranslationEngine.audit_chapter_deep_with_ai(
                        api_key=api_key,
                        model_name=model_name,
                        novel_title=novel_title,
                        chapter_num=c_num,
                        chapter_title=ch_title,
                        orig_paras=orig_data.get("paragraphs") or [],
                        tr_paras=tr_data.get("paragraphs") or [],
                        glossary_dict=glossary_dict,
                        engine_mode=engine_mode,
                        target_lang=target_lang,
                    )
                    for s in (a_res.get("suggestions") or []):
                        sugs_by_id[s["id"]] = s
                    scanned_set.add(c_num)
                    rep["scanned_chapters"] = sorted(scanned_set)
                    rep["suggestions"] = sorted(sugs_by_id.values(), key=lambda x: (int(x.get("chapter_num", 0)), int(x.get("para_idx", 0))))
                    self._save_deep_audit_report(ndir, rep)
                except Exception as ex:
                    self._deep_audit_states[key]["errors"] += 1
                    self._deep_audit_states[key]["message"] = f"Bölüm {c_num} hatası: {str(ex)[:120]}"

                self._deep_audit_states[key]["done"] = idx_t + 1

            self._deep_audit_states[key]["running"] = False
            if not self._deep_audit_stops.get(key):
                self._deep_audit_states[key]["message"] = f"Tamamlandı! {self._deep_audit_states[key]['done']} bölüm tarandı, {len(sugs_by_id)} öneri kaydedildi."

        threading.Thread(target=_worker, daemon=True).start()
        return {"success": True, "total": len(targets), "message": f"{len(targets)} bölüm için derin AI denetimi başlatıldı."}

    def apply_deep_ai_audit_suggestions(self, novel_id, actions, target_lang="tr"):
        """
        Derin AI denetim önerilerini kullanıcı onayına göre uygular veya reddeder.
        actions: [{"id": "ch42_p12", "action": "accept"|"reject", "custom_tr": "opsiyonel düzenlenmiş metin"}]
        """
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        if not isinstance(actions, list) or not actions:
            return {"success": False, "error": "Uygulanacak öneri seçilmedi."}

        rep = self._load_deep_audit_report(ndir)
        sugs_by_id = {s["id"]: s for s in (rep.get("suggestions") or []) if isinstance(s, dict) and "id" in s}
        ch_dir = os.path.join(ndir, "chapters")

        # Bölüm bazlı kabul edilen değişiklikleri grupla
        by_chapter = {}
        rejected_count = 0
        for act in actions:
            if not isinstance(act, dict):
                continue
            sid = act.get("id")
            mode = act.get("action")
            s_obj = sugs_by_id.get(sid)
            if not s_obj:
                continue
            if mode == "reject":
                s_obj["status"] = "rejected"
                rejected_count += 1
            elif mode == "accept":
                new_text = str(act.get("custom_tr") or s_obj.get("suggested_tr") or "").strip()
                if not new_text:
                    continue
                c_num = int(s_obj["chapter_num"])
                p_idx = int(s_obj["para_idx"])
                by_chapter.setdefault(c_num, []).append((s_obj, p_idx, new_text))

        applied_count = 0
        updated_chapters = 0

        for c_num, ch_edits in by_chapter.items():
            fname_num = f"{c_num:04d}"
            orig_fp = None
            for cand in [f"ch_{fname_num}.json", f"chapter_{c_num}.json", f"ch_{c_num}.json"]:
                cfp = os.path.join(ch_dir, cand)
                if os.path.isfile(cfp):
                    orig_fp = cfp
                    break
            tr_fp = None
            if orig_fp:
                tr_fp = f"{os.path.splitext(orig_fp)[0]}_{target_lang.upper()}.json"
            else:
                for cand in [f"ch_{fname_num}_{target_lang.upper()}.json", f"chapter_{c_num}_{target_lang.upper()}.json"]:
                    cfp = os.path.join(ch_dir, cand)
                    if os.path.isfile(cfp):
                        tr_fp = cfp
                        break

            ch_changed = False
            tr_obj = None
            orig_data = None
            if orig_fp and os.path.isfile(orig_fp):
                try:
                    with open(orig_fp, "r", encoding="utf-8") as f:
                        orig_data = json.load(f)
                except Exception:
                    orig_data = None
            if tr_fp and os.path.isfile(tr_fp):
                try:
                    with open(tr_fp, "r", encoding="utf-8") as f:
                        tr_obj = json.load(f)
                except Exception:
                    tr_obj = None
            if tr_obj is None and isinstance(orig_data, dict):
                tr_obj = (orig_data.get("translations") or {}).get(target_lang)

            if isinstance(tr_obj, dict) and isinstance(tr_obj.get("paragraphs"), list):
                paras = tr_obj["paragraphs"]
                for s_obj, p_idx, new_text in ch_edits:
                    if 0 <= p_idx < len(paras):
                        paras[p_idx] = new_text
                        s_obj["suggested_tr"] = new_text
                        s_obj["status"] = "applied"
                        applied_count += 1
                        ch_changed = True
                if ch_changed:
                    tr_obj["content_html"] = "\n".join(f"<p>{html.escape(str(p))}</p>" for p in paras)
                    tr_obj["word_count"] = sum(len(str(p).split()) for p in paras)
                    tr_obj["ts"] = time.time()
                    if tr_fp:
                        with open(tr_fp, "w", encoding="utf-8") as f:
                            json.dump(tr_obj, f, indent=2, ensure_ascii=False)
                    if isinstance(orig_data, dict) and orig_fp:
                        orig_data.setdefault("translations", {})[target_lang] = tr_obj
                        with open(orig_fp, "w", encoding="utf-8") as f:
                            json.dump(orig_data, f, indent=2, ensure_ascii=False)
                    updated_chapters += 1

        self._save_deep_audit_report(ndir, rep)
        if applied_count > 0:
            invalidate_library_cache()

        return {
            "success": True,
            "applied_count": applied_count,
            "rejected_count": rejected_count,
            "updated_chapters": updated_chapters,
        }

    def scan_novel_translation_quality(self, novel_id, target_lang="tr"):
        """Bir novelin tüm çevrilmiş bölümlerini 5 katmanlı denetimden geçirerek kalite raporu üretir."""
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        res = TranslationQAScanner.scan_novel(ndir, target_lang=target_lang)
        res["novel_id"] = actual_id or novel_id
        return res

    def auto_heal_novel_translations(self, novel_id, target_lang="tr"):
        """Kitaptaki tüm çevrilmiş bölümlerdeki Seviye 1 (ek/terim/kırık satır) hatalarını 0 kotayla anında onarır."""
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        res = TranslationQAScanner.auto_heal_novel(ndir, target_lang=target_lang)
        res["novel_id"] = actual_id or novel_id
        invalidate_library_cache()
        return res

    def retranslate_qa_flagged_chapters(self, novel_id, chapter_nums=None, target_lang="tr"):
        """Yalnızca Seviye 2 ağır hatalı bölümlerin çevirilerini siler ve onları çeviri kuyruğuna sokar."""
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}
        if chapter_nums is None:
            scan_res = TranslationQAScanner.scan_novel(ndir, target_lang=target_lang)
            chapter_nums = [c["num"] for c in scan_res.get("level2_chapters", [])]
        if not chapter_nums:
            return {"success": False, "error": "Yeniden çevrilecek ağır hatalı bölüm bulunamadı."}
        for c_num in chapter_nums:
            self.delete_chapter_translation(actual_id, c_num, target_lang=target_lang)
        batch_res = self.translate_novel_batch(actual_id, target_lang=target_lang, chapter_nums=chapter_nums)
        return {
            "success": True,
            "novel_id": actual_id,
            "retranslated_count": len(chapter_nums),
            "chapter_nums": chapter_nums,
            "batch_res": batch_res
        }

    def repair_qa_paragraphs(self, novel_id, chapter_nums=None, target_lang="tr", include_level1=False):
        """
        TRUNCATED_CHAPTER ve bozuk JSON dışındaki QA hatalı bölümlerde tüm bölümü baştan çevirmek yerine
        yalnızca hatalı paragrafları (öncesi/sonrası 1'er bağlam paragrafı + varsa orijinal metin ile)
        mevcut AI motoru üzerinden cerrahi olarak onarır ve yalnızca ilgili paragraphs[idx] alanlarına işler.
        """
        NovelTranslationEngine.USE_GEMINI_CLI = bool(self._settings.get("use_gemini_cli", False))
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        if not ndir:
            return {"success": False, "error": "Novel bulunamadı."}

        target_lang = (target_lang or "tr").lower().strip()
        if target_lang not in ("tr", "en"):
            target_lang = "tr"

        gemini_api_key = (self._settings.get("gemini_api_key") or "").strip()
        gemini_model = (self._settings.get("gemini_model") or "gemini-3.5-flash-lite").strip()
        use_gemini_cli = bool(self._settings.get("use_gemini_cli", False))
        cli_avail = bool(use_gemini_cli and NovelTranslationEngine._find_gemini_cli_executable())

        can_run_ai = bool(gemini_api_key or cli_avail)

        if not can_run_ai:
            return {
                "success": False,
                "error": "Cerrahi AI paragraf onarımı için geçerli bir Gemini API anahtarı (veya Gemini CLI OAuth) yapılandırılmalıdır."
            }

        novel_title = actual_id or novel_id
        meta_fp = os.path.join(ndir, "novel_meta.json")
        if os.path.isfile(meta_fp):
            try:
                with open(meta_fp, "r", encoding="utf-8") as mf:
                    meta_obj = json.load(mf)
                    if meta_obj.get("title"):
                        novel_title = str(meta_obj["title"])
            except Exception:
                pass

        gloss_res = self.get_novel_glossary(actual_id or novel_id)
        glossary = gloss_res.get("glossary") or {}

        scan_res = TranslationQAScanner.scan_novel(ndir, target_lang=target_lang)
        if not scan_res.get("success"):
            return scan_res

        def _norm_ch_num(x):
            s = str(x).strip()
            try:
                f = float(s)
                if f.is_integer():
                    return str(int(f))
                return str(f)
            except Exception:
                return s

        all_reports = scan_res.get("all_reports") or []
        if chapter_nums is not None:
            if not isinstance(chapter_nums, (list, tuple, set)):
                chapter_nums = [chapter_nums]
            req_norms = {_norm_ch_num(c) for c in chapter_nums}
            candidates = [r for r in all_reports if _norm_ch_num(r.get("num")) in req_norms]
        else:
            candidates = [
                r for r in all_reports
                if r.get("severity") == 2 or (include_level1 and r.get("severity", 0) >= 1)
            ]

        NON_REPAIRABLE = {
            "TRUNCATED_CHAPTER",
            "CORRUPTED_JSON",
            "CORRUPTED_TR_JSON",
            "EMPTY_OR_MISSING_TRANSLATION"
        }

        repair_targets = []
        skipped_truncated = []
        skipped_unrepairable = []

        for rep in candidates:
            codes = set(rep.get("issue_codes") or [])
            if "TRUNCATED_CHAPTER" in codes:
                skipped_truncated.append(rep.get("num"))
                continue
            bad_items = rep.get("bad_paragraphs") or []
            if (codes & NON_REPAIRABLE) or not bad_items:
                skipped_unrepairable.append(rep.get("num"))
                continue
            repair_targets.append(rep)

        if not repair_targets:
            if skipped_truncated:
                err_msg = f"Seçilen bölümler yarıda kesilmiş (TRUNCATED_CHAPTER: {', '.join(str(x) for x in skipped_truncated)}). Bu bölümler için tam 'Yeniden Çevir' kullanılmalıdır."
            else:
                err_msg = "Cerrahi olarak onarılabilecek hatalı paragraf içeren uygun bölüm bulunamadı."
            return {
                "success": False,
                "error": err_msg,
                "novel_id": actual_id,
                "repaired_chapters_count": 0,
                "repaired_paragraphs_count": 0,
                "repaired_chapters": [],
                "skipped_truncated": skipped_truncated,
                "skipped_unrepairable": skipped_unrepairable,
                "errors": []
            }

        ch_dir = os.path.join(ndir, "chapters")
        repaired_chapters_count = 0
        repaired_paragraphs_count = 0
        repaired_chapters = []
        errors = []

        for rep in repair_targets:
            c_num = rep.get("num")
            fn = rep.get("file_name")
            if not fn:
                continue
            fp = os.path.join(ch_dir, fn)
            base_no_ext = os.path.splitext(fn)[0]
            tr_cand_fp = os.path.join(ch_dir, f"{base_no_ext}_{target_lang.upper()}.json")

            try:
                with open(fp, "r", encoding="utf-8") as f:
                    orig_data = json.load(f)

                disk_tr = None
                if os.path.isfile(tr_cand_fp):
                    try:
                        with open(tr_cand_fp, "r", encoding="utf-8") as tf:
                            disk_tr = json.load(tf)
                    except Exception:
                        disk_tr = None

                translations = orig_data.get("translations") or {}
                embedded_tr = translations.get(target_lang)

                target_tr_data = None
                if disk_tr and embedded_tr:
                    try:
                        d_mtime = os.path.getmtime(tr_cand_fp)
                        o_mtime = os.path.getmtime(fp)
                        target_tr_data = disk_tr if d_mtime >= o_mtime else embedded_tr
                    except Exception:
                        target_tr_data = disk_tr
                else:
                    target_tr_data = disk_tr or embedded_tr

                if not target_tr_data or not target_tr_data.get("paragraphs"):
                    errors.append(f"Bölüm {c_num}: Çeviri paragrafları bulunamadı.")
                    continue

                fresh_rep = TranslationQAScanner.scan_chapter(orig_data, target_tr_data)
                bad_items = fresh_rep.get("bad_paragraphs") or rep.get("bad_paragraphs") or []
                tr_paras = list(target_tr_data.get("paragraphs") or [])
                valid_bad = [b for b in bad_items if isinstance(b.get("idx"), int) and 0 <= b["idx"] < len(tr_paras)]
                if not valid_bad:
                    continue

                ch_title = str(target_tr_data.get("title") or orig_data.get("title") or f"Bölüm {c_num}")
                ai_res = NovelTranslationEngine.repair_paragraphs_with_ai(
                    api_key=gemini_api_key,
                    model_name=gemini_model,
                    novel_title=novel_title,
                    chapter_title=ch_title,
                    all_tr_paras=tr_paras,
                    bad_items=valid_bad,
                    target_lang=target_lang,
                    glossary_dict=glossary
                )

                repaired_map = (ai_res or {}).get("repaired_map") or {}
                patched_in_ch = 0
                for p_idx, new_txt in repaired_map.items():
                    if isinstance(p_idx, int) and 0 <= p_idx < len(tr_paras) and str(new_txt or "").strip():
                        tr_paras[p_idx] = str(new_txt).strip()
                        patched_in_ch += 1

                if patched_in_ch > 0:
                    updated_tr_data = dict(target_tr_data)
                    updated_tr_data["paragraphs"] = tr_paras
                    updated_tr_data["content_html"] = "\n".join(f"<p>{html.escape(p)}</p>" for p in tr_paras)
                    updated_tr_data["word_count"] = sum(len(p.split()) for p in tr_paras)
                    updated_tr_data["reading_time_min"] = max(1, round(updated_tr_data["word_count"] / 180))
                    updated_tr_data["ts"] = time.time()

                    translations[target_lang] = updated_tr_data
                    orig_data["translations"] = translations
                    with open(fp, "w", encoding="utf-8") as f:
                        json.dump(orig_data, f, indent=2, ensure_ascii=False)

                    with open(tr_cand_fp, "w", encoding="utf-8") as tf:
                        json.dump(updated_tr_data, tf, indent=2, ensure_ascii=False)

                    repaired_chapters_count += 1
                    repaired_paragraphs_count += patched_in_ch
                    repaired_chapters.append({"num": c_num, "patched": patched_in_ch})
            except Exception as ex:
                errors.append(f"Bölüm {c_num}: {str(ex)[:150]}")

        invalidate_library_cache()

        return {
            "success": repaired_paragraphs_count > 0,
            "novel_id": actual_id,
            "repaired_chapters_count": repaired_chapters_count,
            "repaired_paragraphs_count": repaired_paragraphs_count,
            "repaired_chapters": repaired_chapters,
            "skipped_truncated": skipped_truncated,
            "skipped_unrepairable": skipped_unrepairable,
            "errors": errors,
            "error": (errors[0] if errors and repaired_paragraphs_count == 0 else "")
        }

    def get_bookmarks(self):
        return {"success": True, "bookmarks": self._bookmarks}

    def add_bookmark(self, novel_id, chapter_num, scroll_pct=0, note="", quote_text=""):
        details = self.get_novel_details(novel_id)
        novel_title = details["novel"]["title"] if details.get("success") else str(novel_id)
        ch_title = f"Bölüm {chapter_num}"
        if details.get("success"):
            for c in details["novel"].get("chapters", []):
                if str(c.get("num")) == str(chapter_num):
                    ch_title = c.get("title") or ch_title
                    break
        bm = {
            "id": str(uuid.uuid4())[:8],
            "novel_id": novel_id,
            "novel_title": novel_title,
            "chapter_num": chapter_num,
            "chapter_title": ch_title,
            "scroll_pct": int(float(scroll_pct or 0)),
            "note": (note or "").strip(),
            "quote_text": (quote_text or "").strip(),
            "created_ts": time.time()
        }
        self._bookmarks.insert(0, bm)
        self._save_bookmarks()
        return {"success": True, "bookmark": bm}

    def delete_bookmark(self, bookmark_id):
        self._bookmarks = [b for b in self._bookmarks if b.get("id") != bookmark_id]
        self._save_bookmarks()
        return {"success": True}

    def get_reading_stats(self):
        lib = self.get_library()
        novels = lib.get("novels", [])
        return {
            "success": True,
            "total_novels": len(novels),
            "total_downloaded_chapters": sum(n.get("downloaded_count", 0) for n in novels),
            "total_read_chapters": sum(n.get("read_count", 0) for n in novels),
            "favorite_novels": sum(1 for n in novels if n.get("is_favorite")),
            "bookmarks_count": len(self._bookmarks),
            "history": self._reading_history[:30]
        }

    def open_library_folder(self):
        target = ensure_library_directories(self._settings.get("library_dir"))
        if sys.platform == "win32":
            os.startfile(target)
        return {"success": True, "path": target}

    def open_novel_folder(self, novel_id):
        ndir, actual_id = self._resolve_novel_dir(novel_id)
        target = ndir if (ndir and os.path.isdir(ndir)) else os.path.join(self._novels_root(), str(novel_id))
        if not os.path.isdir(target):
            target = self._novels_root()
        if sys.platform == "win32":
            os.startfile(target)
        return {"success": True, "path": target}

    def sync_to_desktop_drive(self):
        drive_dir = self._settings.get("desktop_drive_dir") or find_desktop_drive_folder()
        try:
            target_novel_studio_dir = os.path.join(drive_dir, "Revs Novel Studio")
            os.makedirs(target_novel_studio_dir, exist_ok=True)
            backup_zip = os.path.join(target_novel_studio_dir, f"Revs_Novel_Library_Backup_v{APP_VERSION}.zip")
            novels_dir = self._novels_root()
            with zipfile.ZipFile(backup_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                if os.path.isdir(novels_dir):
                    for root, _, files in os.walk(novels_dir):
                        for fn in files:
                            fp = os.path.join(root, fn)
                            rel = os.path.relpath(fp, novels_dir)
                            zf.write(fp, os.path.join("Novels", rel))
            return {"success": True, "drive_dir": target_novel_studio_dir, "backup_zip": backup_zip}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_settings(self):
        if self._settings.get("bg_custom_path") and os.path.isfile(self._settings["bg_custom_path"]) and SERVER_PORT > 0:
            self._settings["bg_custom_url"] = f"http://127.0.0.1:{SERVER_PORT}/cover?path={urllib.parse.quote(self._settings['bg_custom_path'])}"
        lang_pref = str(self._settings.get("language") or "auto").strip().lower()
        if lang_pref not in ("auto", "tr", "en"):
            lang_pref = "auto"
        self._settings["language"] = lang_pref
        self._settings["effective_language"] = resolve_effective_language(lang_pref)
        if not str(self._settings.get("translation_target_lang") or "").strip():
            self._settings["translation_target_lang"] = "Türkçe"
        self._settings["lan_ip"] = get_lan_ip()
        self._settings["lan_port"] = SERVER_PORT
        self._settings["lan_server_url"] = f"http://{get_lan_ip()}:{SERVER_PORT}"
        return self._settings

    def save_settings(self, new_settings):
        global _APP_API_REF
        _APP_API_REF = self
        if isinstance(new_settings, dict):
            if "library_dir" in new_settings and new_settings["library_dir"]:
                new_settings["library_dir"] = ensure_library_directories(new_settings["library_dir"])
                invalidate_library_cache()
            if "language" in new_settings:
                lp = str(new_settings.get("language") or "auto").strip().lower()
                new_settings["language"] = lp if lp in ("auto", "tr", "en") else "auto"
            if "translation_target_lang" in new_settings:
                tl = str(new_settings.get("translation_target_lang") or "").strip()
                new_settings["translation_target_lang"] = tl if tl else "Türkçe"
            if "cli_model" in new_settings:
                cm = str(new_settings.get("cli_model") or "").strip()
                if cm.lower() in ("", "default"):
                    cm = "auto"
                new_settings["cli_model"] = cm
            if "cli_effort" in new_settings:
                new_settings["cli_effort"] = str(new_settings.get("cli_effort") or "").strip()
            self._settings.update(new_settings)
            NovelTranslationEngine.USE_GEMINI_CLI = bool(self._settings.get("use_gemini_cli", False))
            NovelTranslationEngine.CLI_MODEL = str(self._settings.get("cli_model") or "auto").strip() or "auto"
            NovelTranslationEngine.CLI_EFFORT = str(self._settings.get("cli_effort") or "").strip()
            self._save_settings()
        return {"success": True, "settings": self.get_settings()}

    def select_folder(self, target_key="library_dir"):
        if _MAIN_WIN is None or webview is None:
            return {"success": False}
        try:
            res = _MAIN_WIN.create_file_dialog(webview.FOLDER_DIALOG)
            if res and len(res) > 0:
                chosen = res[0]
                if target_key == "desktop_drive_dir":
                    self._settings["desktop_drive_dir"] = chosen
                else:
                    self._settings["library_dir"] = ensure_library_directories(chosen)
                    invalidate_library_cache()
                self._save_settings()
                return {"success": True, "path": chosen}
        except Exception as e:
            return {"success": False, "error": str(e)}
        return {"success": False}

    def select_background_image(self):
        if _MAIN_WIN is None or webview is None:
            return {"success": False}
        try:
            file_types = ("Görsel Dosyaları (*.png;*.jpg;*.jpeg;*.webp)", "Tüm Dosyalar (*.*)")
            res = _MAIN_WIN.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=file_types)
            if res and len(res) > 0:
                chosen = res[0]
                cov_url = f"http://127.0.0.1:{SERVER_PORT}/cover?path={urllib.parse.quote(chosen)}"
                self._settings["bg_custom_path"] = chosen
                self._settings["bg_custom_url"] = cov_url
                self._settings["bg_style"] = "custom"
                self._save_settings()
                return {"success": True, "path": chosen, "url": cov_url}
        except Exception as e:
            return {"success": False, "error": str(e)}
        return {"success": False}

    def clear_background_image(self):
        self._settings["bg_custom_path"] = ""
        self._settings["bg_custom_url"] = ""
        self._settings["bg_style"] = "aurora"
        self._save_settings()
        return {"success": True, "bg_style": "aurora"}

    def update_discord(self, details, state_text=None):
        if self._settings.get("discord_enabled", True):
            self._discord.update_presence(details, state_text)
        return {"success": True}

    def test_discord(self, client_id=None):
        ok, msg = self._discord.test_connection(client_id)
        return {"success": ok, "message": msg}

    def reset_discord_client_id(self):
        self._settings["discord_client_id"] = DiscordRPCManager.DEFAULT_CLIENT_ID
        self._save_settings()
        return {"success": True, "client_id": DiscordRPCManager.DEFAULT_CLIENT_ID}

    def toggle_pin_top(self):
        self._is_pinned = not bool(self._is_pinned)
        if _MAIN_WIN is not None:
            try:
                _MAIN_WIN.on_top = self._is_pinned
            except Exception:
                pass
        return {"success": True, "pinned": self._is_pinned}

    def toggle_fullscreen(self):
        if _MAIN_WIN is not None:
            try:
                _MAIN_WIN.toggle_fullscreen()
                return {"success": True}
            except Exception:
                pass
        return {"success": False}

    def minimize_window(self):
        if _MAIN_WIN is not None:
            try: _MAIN_WIN.minimize()
            except Exception: pass
        return {"success": True}

    def maximize_window(self):
        if _MAIN_WIN is not None:
            try: _MAIN_WIN.toggle_fullscreen()
            except Exception: pass
        return {"success": True}

    def close_window(self):
        force_app_shutdown()
        return {"success": True}

    def resize_and_move_main_window(self, x, y, width, height):
        if _MAIN_WIN is not None:
            try:
                w = max(960, int(width))
                h = max(640, int(height))
                _MAIN_WIN.resize(w, h)
                _MAIN_WIN.move(int(x), int(y))
                return {"success": True}
            except Exception:
                pass
        return {"success": False}


_SHUTTING_DOWN = False

def force_app_shutdown(*args):
    global _SHUTTING_DOWN, _MAIN_WIN, _LOCAL_HTTP_SERVER
    if _SHUTTING_DOWN:
        return
    _SHUTTING_DOWN = True

    # 1. Pencereyi native tarafta derhal yok et (kullanıcı için anında 0 ms kapanış)
    if _MAIN_WIN is not None:
        try:
            _MAIN_WIN.destroy()
        except Exception:
            pass

    # 2. Arka plan kuyruğunu ve Discord RPC'yi durdur
    try:
        if _APP_API_REF is not None:
            _APP_API_REF._is_queue_running = False
            if hasattr(_APP_API_REF, "_discord") and _APP_API_REF._discord:
                _APP_API_REF._discord.running = False
    except Exception:
        pass

    # 3. Kilit dosyasını temizle (sonraki açılış mikrosaniyeler içinde açılsın)
    try:
        if os.path.isfile(INSTANCE_LOCK_FILE):
            os.remove(INSTANCE_LOCK_FILE)
    except Exception:
        pass

    # 4. Açık alt süreçleri sonlandır
    try:
        for proc in list(_ACTIVE_SUBPROCESSES):
            try:
                if proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
    except Exception:
        pass

    # 5. Deadlock olmadan işletim sistemi seviyesinde anında temiz çıkış
    os._exit(0)


def _cleanup_previous_zombie_instance():
    try:
        my_pid = os.getpid()
        my_ppid = os.getppid()
        if os.path.isfile(INSTANCE_LOCK_FILE):
            try:
                with open(INSTANCE_LOCK_FILE, "r", encoding="utf-8") as f:
                    old_data = json.load(f)
                old_pid = int(old_data.get("pid") or 0)
                if old_pid > 0 and old_pid not in (my_pid, my_ppid):
                    is_alive = False
                    if sys.platform == "win32":
                        import ctypes
                        k32 = ctypes.windll.kernel32
                        # 0x1000 = PROCESS_QUERY_LIMITED_INFORMATION
                        h = k32.OpenProcess(0x1000, False, old_pid)
                        if h:
                            code = ctypes.c_ulong(0)
                            if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                                is_alive = (code.value == 259) # STILL_ACTIVE
                            k32.CloseHandle(h)
                        if is_alive:
                            hk = k32.OpenProcess(0x0001, False, old_pid) # PROCESS_TERMINATE
                            if hk:
                                k32.TerminateProcess(hk, 1)
                                k32.CloseHandle(hk)
                    else:
                        try:
                            os.kill(old_pid, 0)
                            os.kill(old_pid, 9)
                        except OSError:
                            pass
            except Exception:
                pass
        with open(INSTANCE_LOCK_FILE, "w", encoding="utf-8") as f:
            json.dump({"pid": my_pid, "ppid": my_ppid, "ts": time.time()}, f)
    except Exception:
        pass


def main():
    if webview is None:
        print("[HATA] pywebview bulunamadi. Lutfen 'pip install pywebview' calistirin.")
        sys.exit(1)

    _cleanup_previous_zombie_instance()
    port = start_local_server()
    api = AppApi()
    app_url = f"http://127.0.0.1:{port}/web/index.html"
    saved_theme = (api._settings or {}).get("theme") or _read_saved_settings_fast().get("theme") or "purple"
    window_bg_color = get_theme_bg_color(saved_theme)

    global _MAIN_WIN
    _MAIN_WIN = webview.create_window(
        title=APP_TITLE,
        url=app_url,
        js_api=api,
        width=1320,
        height=850,
        min_size=(960, 640),
        frameless=True,
        easy_drag=False,
        resizable=True,
        background_color=window_bg_color
    )

    try:
        _MAIN_WIN.events.closed += force_app_shutdown
        _MAIN_WIN.events.closing += force_app_shutdown
    except Exception:
        pass

    def _webview_startup_watchdog():
        # Edge WebView2'nin doğal akışında kesintisiz yüklenmesini sağla (sayfayı sürekli baştan yükleme döngüsü kaldırıldı)
        for _ in range(20):
            if _SHUTTING_DOWN or _MAIN_WIN is None:
                return
            time.sleep(0.4)
            try:
                ok = _MAIN_WIN.evaluate_js("Boolean(document && document.getElementById('app-root-ready'))")
                if ok:
                    break
            except Exception:
                pass

        if sys.platform == "win32":
            try:
                import ctypes
                my_pid = os.getpid()
                found_hwnd = None
                for _ in range(15):
                    if _SHUTTING_DOWN:
                        return
                    hwnd = ctypes.windll.user32.FindWindowW(None, APP_TITLE)
                    if hwnd:
                        win_pid = ctypes.c_ulong(0)
                        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
                        if win_pid.value == my_pid:
                            found_hwnd = hwnd
                            break
                    time.sleep(0.2)
                while found_hwnd and not _SHUTTING_DOWN:
                    time.sleep(0.3)
                    if not ctypes.windll.user32.IsWindow(found_hwnd):
                        force_app_shutdown()
                        break
            except Exception:
                pass

    try:
        try:
            webview.start(_webview_startup_watchdog, debug=False, private_mode=False, storage_path=WEBVIEW_DATA_DIR)
        except TypeError:
            webview.start(_webview_startup_watchdog, debug=False)
    finally:
        force_app_shutdown()
        os._exit(0)


def is_webview2_installed():
    """Windows Registry üzerinden Microsoft Edge WebView2 Runtime kurulumunu hızlıca (<1ms) doğrular."""
    if sys.platform != "win32":
        return True
    try:
        import winreg
        guid = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
        reg_paths = [
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
            (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
        ]
        for hive, subkey in reg_paths:
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    pv, _ = winreg.QueryValueEx(k, "pv")
                    if pv and str(pv).strip() not in ("", "0.0.0.0"):
                        return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def _check_gemini_cli_fast():
    """Alt süreç (PowerShell) başlatmadan (<5ms) Gemini / Antigravity CLI varlığını kontrol eder."""
    try:
        localappdata = os.path.expandvars(r"%LOCALAPPDATA%")
        userprofile = os.path.expandvars(r"%USERPROFILE%")
        appdata = os.path.expandvars(r"%APPDATA%")
        candidates = [
            os.path.join(localappdata, "agy", "bin", "agy.exe"),
            os.path.join(localappdata, "Antigravity", "agy.exe"),
            os.path.join(localappdata, "Programs", "Antigravity", "bin", "agy.exe"),
            os.path.join(localappdata, "Programs", "Antigravity", "bin", "antigravity.cmd"),
            os.path.join(userprofile, ".local", "bin", "agy.exe"),
            shutil.which("agy.exe"),
            shutil.which("agy"),
            shutil.which("gemini.cmd"),
            shutil.which("gemini.exe"),
            shutil.which("gemini.ps1"),
            shutil.which("gemini"),
            os.path.join(appdata, "npm", "gemini.cmd"),
            os.path.join(appdata, "npm", "gemini.ps1"),
            os.path.join(appdata, "npm", "gemini"),
            os.path.join(localappdata, "npm", "gemini.cmd"),
            os.path.join(PROGRAM_FILES_ROOT, "nodejs", "gemini.cmd"),
            os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "nodejs", "gemini.cmd"),
        ]
        for p in candidates:
            if p and os.path.isfile(p):
                return True
    except Exception:
        pass
    return False


def run_health_check():
    """Revs Hub ve otomasyonlar için GUI açmadan hızlı (<1.5 sn) JSON sağlık raporu üretir."""
    issues = []
    data_dir = os.path.abspath(CONFIG_DIR)
    data_dir_writable = False
    try:
        os.makedirs(data_dir, exist_ok=True)
        probe_f = os.path.join(data_dir, f".hc_{os.getpid()}.tmp")
        with open(probe_f, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe_f)
        data_dir_writable = True
    except Exception as e:
        issues.append(f"data_dir_not_writable: {e}")

    library_dir = DEFAULT_LIBRARY_DIR
    try:
        if os.path.isfile(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if isinstance(cfg, dict) and str(cfg.get("library_dir") or "").strip():
                    library_dir = str(cfg["library_dir"]).strip()
    except Exception:
        pass

    library_dir_abs = os.path.abspath(library_dir)
    library_dir_exists = os.path.isdir(library_dir_abs)
    webview2_ok = bool(is_webview2_installed() and webview is not None)
    web_assets_ok = os.path.isfile(os.path.join(WEB_DIR, "index.html"))
    gemini_cli_ok = _check_gemini_cli_fast()

    if not web_assets_ok:
        issues.append("web_assets_missing")
    if not webview2_ok:
        issues.append("webview2_or_pywebview_missing")
    if not library_dir_exists:
        issues.append("library_dir_missing")

    critical_fail = (not data_dir_writable) or (not webview2_ok) or (not web_assets_ok)
    if critical_fail:
        status = "broken"
    elif issues:
        status = "degraded"
    else:
        status = "healthy"

    exe_path = os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
    payload = {
        "app_id": APP_ID,
        "name": APP_NAME,
        "version": APP_VERSION,
        "exe_path": exe_path,
        "data_dir": data_dir,
        "data_dir_writable": data_dir_writable,
        "library_dir": library_dir_abs,
        "library_dir_exists": library_dir_exists,
        "webview2_ok": webview2_ok,
        "gemini_cli_ok": gemini_cli_ok,
        "status": status,
        "issues": issues,
    }
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
    return 1 if status == "broken" else 0


if __name__ == "__main__":
    if "--health-check" in sys.argv:
        sys.exit(run_health_check())
    main()
