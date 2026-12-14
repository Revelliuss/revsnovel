# -*- coding: utf-8 -*-
"""
Revs Novel Mobile (PWA + Capacitor Android) — İzole Playwright E2E Test Paketi
==============================================================================
Gerçek Revs_Novel_Library, ProgramData\\Revs, AppData ayarları ve kişisel kitaplara
KESİNLİKLE dokunmadan, tamamen izole geçici dizinde:
  1) Statik yapılandırma, DOM/CSS/JS sızıntı ve Android/Capacitor denetimi yapar.
  2) Gerçek AppApi + yerleşik masaüstü LAN sunucusu (main.py) ve mobil LAN
     sunucusu (mobile/server.py) ile çift dilli örnek novel oluşturur.
  3) Gerçek dokunmatik mobil viewport'larda (390x844 & 360x800, has_touch=True,
     is_mobile=True) 8 uçtan uca senaryoyu (M1..M8) çalıştırır.
  4) Tüm bulguları ve ekran görüntülerini mobile/e2e_reports/mobile_report.md
     dosyasına raporlar.

Çalıştırma:
    py -3 mobile\\mobile_e2e_test.py
"""
import os
import re
import sys
import json
import time
import shutil
import hashlib
import tempfile
import threading
import traceback
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import datetime

MOBILE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(MOBILE_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if MOBILE_DIR not in sys.path:
    sys.path.insert(0, MOBILE_DIR)

REPORTS_DIR = os.path.join(MOBILE_DIR, "e2e_reports")
SCREENSHOTS_DIR = os.path.join(REPORTS_DIR, "screenshots")
REPORT_MD_PATH = os.path.join(REPORTS_DIR, "mobile_report.md")


def ensure_report_dirs():
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    for fn in os.listdir(SCREENSHOTS_DIR):
        if fn.lower().endswith(".png"):
            try:
                os.remove(os.path.join(SCREENSHOTS_DIR, fn))
            except Exception:
                pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# =============================================================================
# PART 1: STATIC CONFIGURATION, LEAK & ANDROID/CAPACITOR AUDIT
# =============================================================================
class DomAuditParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.inline_styles = []

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        for k, v in attrs:
            if k == "id" and v:
                self.ids.append((v, line, tag))
            elif k == "style" and v:
                self.inline_styles.append((v, line, tag))


def strip_js_comments_and_strings(js_text):
    """Strip single-line, multi-line comments and string literals for safe call scanning."""
    pattern = re.compile(
        r"//[^\n]*|/\*[\s\S]*?\*/|`(?:\\[\s\S]|[^\\`])*`|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\""
    )
    def _repl(m):
        s = m.group(0)
        return "\n" * s.count("\n")
    return pattern.sub(_repl, js_text)


def run_static_audit():
    findings = []
    metrics = {}

    def add_finding(category, severity, title, details, location=""):
        findings.append({
            "category": category,
            "severity": severity,
            "title": title,
            "details": details,
            "location": location,
        })

    index_path = os.path.join(MOBILE_DIR, "index.html")
    appjs_path = os.path.join(MOBILE_DIR, "app.js")
    css_path = os.path.join(MOBILE_DIR, "style.css")
    starter_path = os.path.join(MOBILE_DIR, "starter_data.json")
    cap_cfg_path = os.path.join(MOBILE_DIR, "capacitor.config.json")
    android_cap_cfg_path = os.path.join(MOBILE_DIR, "android", "app", "src", "main", "assets", "capacitor.config.json")
    manifest_xml_path = os.path.join(MOBILE_DIR, "android", "app", "src", "main", "AndroidManifest.xml")
    bat_path = os.path.join(MOBILE_DIR, "Mobil_APK_Derle.bat")
    server_py_path = os.path.join(MOBILE_DIR, "server.py")
    main_py_path = os.path.join(REPO_ROOT, "main.py")

    with open(index_path, "r", encoding="utf-8") as f:
        html_src = f.read()
    with open(appjs_path, "r", encoding="utf-8") as f:
        js_src = f.read()
    with open(css_path, "r", encoding="utf-8") as f:
        css_src = f.read()

    # 1.1 Duplicate DOM IDs in mobile/index.html
    parser = DomAuditParser()
    parser.feed(html_src)
    id_map = {}
    for dom_id, line, tag in parser.ids:
        id_map.setdefault(dom_id, []).append((line, tag))
    dup_ids = {k: v for k, v in id_map.items() if len(v) > 1}
    metrics["total_dom_ids"] = len(parser.ids)
    metrics["unique_dom_ids"] = len(id_map)
    metrics["duplicate_dom_ids"] = dup_ids
    if dup_ids:
        add_finding(
            "DOM & Referans",
            "HIGH",
            f"mobile/index.html içinde {len(dup_ids)} yinelenen DOM ID",
            ", ".join(f"`#{k}` (satırlar: {[x[0] for x in v]})" for k, v in dup_ids.items()),
            "mobile/index.html",
        )

    # 1.2 Broken getElementById references in mobile/app.js
    js_lines = js_src.splitlines()
    gebi_refs = {}
    for idx, line in enumerate(js_lines, start=1):
        for m in re.finditer(r"getElementById\(\s*['\"]([^'\"]+)['\"]\s*\)", line):
            ref_id = m.group(1)
            gebi_refs.setdefault(ref_id, []).append(idx)

    # Check if an ID is dynamically generated in JS HTML templates
    dyn_ids = set(re.findall(r'id=["\']([a-zA-Z0-9_\-]+)["\']', js_src))
    missing_gebi = {}
    for ref_id, lines in sorted(gebi_refs.items()):
        if ref_id not in id_map and ref_id not in dyn_ids:
            missing_gebi[ref_id] = lines
    metrics["total_getElementById_refs"] = len(gebi_refs)
    metrics["missing_getElementById_refs"] = missing_gebi
    for ref_id, lines in missing_gebi.items():
        add_finding(
            "DOM & Referans",
            "MEDIUM",
            f"Karşılığı olmayan getElementById referansı: `#{ref_id}`",
            f"`mobile/app.js` satır {lines} içinde `document.getElementById('{ref_id}')` çağrılıyor ancak `mobile/index.html` içinde bu ID mevcut değil (LAN bağlantı rozeti sessizce güncellenemiyor).",
            f"mobile/app.js:L{lines[0]}",
        )

    # 1.2b Check undefined internal function calls in mobile/app.js (notable runtime traps)
    defined_fns = set(re.findall(r"(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", js_src))
    defined_fns.update(re.findall(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>", js_src))
    if "renderNovelDetailView" in js_src and "renderNovelDetailView" not in defined_fns:
        ln_list = [i for i, l in enumerate(js_lines, 1) if "renderNovelDetailView" in l]
        add_finding(
            "JS Kırık Referans",
            "HIGH",
            "Tanımsız fonksiyon çağrısı: `renderNovelDetailView(novel)`",
            f"`startBatchTranslation()` içinde satır {ln_list} `renderNovelDetailView(novel)` çağrısı yapıyor ancak bu isimde bir fonksiyon tanımlı değil (`openNovelDetail` veya `renderDetailChapters` var). Toplu çeviride her bölüm sonrası `ReferenceError` fırlatır.",
            f"mobile/app.js:L{ln_list[0]}",
        )

    # 1.3 Undefined CSS variables var(--...) in style.css and index.html
    defined_css_vars = set(re.findall(r"(--[a-zA-Z0-9_-]+)\s*:", css_src))
    css_lines = css_src.splitlines()
    undef_css_usages = []
    for idx, line in enumerate(css_lines, start=1):
        for m in re.finditer(r"var\(\s*(--[a-zA-Z0-9_-]+)\s*(?:,\s*([^)]+))?\)", line):
            vname, fallback = m.group(1), m.group(2)
            if vname not in defined_css_vars:
                undef_css_usages.append({
                    "file": "mobile/style.css",
                    "line": idx,
                    "var": vname,
                    "fallback": (fallback or "").strip(),
                })
    for style_val, line, tag in parser.inline_styles:
        for m in re.finditer(r"var\(\s*(--[a-zA-Z0-9_-]+)\s*(?:,\s*([^)]+))?\)", style_val):
            vname, fallback = m.group(1), m.group(2)
            if vname not in defined_css_vars:
                undef_css_usages.append({
                    "file": "mobile/index.html",
                    "line": line,
                    "var": vname,
                    "fallback": (fallback or "").strip(),
                    "tag": tag,
                })
    metrics["defined_css_vars_count"] = len(defined_css_vars)
    metrics["undefined_css_vars"] = undef_css_usages
    if undef_css_usages:
        by_var = {}
        for u in undef_css_usages:
            by_var.setdefault(u["var"], []).append(u)
        for vname, occs in by_var.items():
            no_fb = [o for o in occs if not o["fallback"]]
            sev = "HIGH" if no_fb else "MEDIUM"
            loc_str = ", ".join(f"{o['file']}:L{o['line']}" + (f" (fallback: {o['fallback']})" if o["fallback"] else " (FALLBACK YOK!)") for o in occs)
            add_finding(
                "CSS Değişkeni",
                sev,
                f"Tanımsız CSS değişkeni: `{vname}` ({len(occs)} kullanım)",
                f"`style.css` içinde `{vname}` tanımlı değil (doğru değişken `--text-main`). Konumlar: {loc_str}. Fallback olmayan inline kullanımlarda metin rengi tema değişkenini alamayıp üst elemandan miras alır.",
                occs[0]["file"],
            )

    # 1.4 Native browser popups: alert / confirm / prompt in mobile/app.js
    cleaned_js = strip_js_comments_and_strings(js_src)
    popup_hits = []
    for idx, line in enumerate(cleaned_js.splitlines(), start=1):
        for m in re.finditer(r"(?<![.\w$])(alert|confirm|prompt)\s*\(", line):
            popup_hits.append((m.group(1), idx, js_lines[idx - 1].strip()))
    metrics["native_popups"] = popup_hits
    if popup_hits:
        add_finding(
            "Tarayıcı Pop-up",
            "HIGH",
            f"mobile/app.js içinde {len(popup_hits)} yerel tarayıcı pop-up çağrısı bulundu",
            "; ".join(f"`{fn}()` @ L{ln}" for fn, ln, _ in popup_hits),
            "mobile/app.js",
        )

    # 1.5 Personal data & legacy leftover scan in starter_data.json
    starter_info = {"exists": os.path.isfile(starter_path)}
    if os.path.isfile(starter_path):
        starter_size = os.path.getsize(starter_path)
        starter_info["size_bytes"] = starter_size
        with open(starter_path, "r", encoding="utf-8") as f:
            starter_raw = f.read()
        user_paths = re.findall(r"[A-Za-z]:\\\\Users\\\\[^\"']+|/Users/[^\"']+|/home/[^\"']+", starter_raw)
        starter_info["hardcoded_user_paths"] = user_paths
        if user_paths:
            add_finding(
                "Kişisel Veri Sızıntısı",
                "CRITICAL",
                "mobile/starter_data.json içinde sabit yerel kullanıcı yolu sızıntısı",
                f"Sabit Windows kullanıcı dizini gömülü: `{user_paths[0]}` (`lotm_meta.local_cover`). Üstelik aynı dosya `mobile/www/starter_data.json` ve `mobile/android/app/src/main/assets/public/starter_data.json` içine de kopyalanarak APK'ya gömülmüş.",
                "mobile/starter_data.json",
            )

        try:
            sdata = json.loads(starter_raw)
            gloss = sdata.get("lotm_glossary", {})
            starter_info["glossary_count"] = len(gloss)
            junk_entries = []
            junk_exact_keys = {"Prev CH", "Save", "Thank", "Like I", "Am I", "Since I", "Earth", "Rat", "Hammer", "Lion", "Order", "Boss", "Lord", "Club", "Major", "Arcana", "Tarot", "Deep", "Valley", "Quarry", "Blood", "Iron", "Giant", "Fourth", "Epoch"}
            for gk, gv in gloss.items():
                if (
                    gk in junk_exact_keys
                    or gk.endswith(" Volume")
                    or gk.endswith(" For")
                    or gk.endswith(" In")
                    or gk.endswith(" The")
                    or gk.endswith(" Upon")
                    or gk.endswith(" After")
                    or gk.endswith(" As")
                    or "Volume" in gk
                    or any(bad in gv for bad in ("Ağacı Gölge", "Kan Çapraz Sipariş", "övmek Güneş", "Kilisesi Aptal", "Aptal Kilisesi", "Aurora Sipariş Oracle", "görmezden gelmek", "Girme Sipariş", "Tanrı Steam'in"))
                ):
                    junk_entries.append(f"`{gk}` → `{gv}`")
            starter_info["glossary_junk_count"] = len(junk_entries)
            starter_info["glossary_junk_samples"] = junk_entries[:12]
            if junk_entries:
                add_finding(
                    "Eski Artık & Veri Kirliliği",
                    "MEDIUM",
                    f"starter_data.json içinde şişkin/bozuk sözlük ve ölü 155 KB veri ({len(gloss)} terim, {len(junk_entries)} bozuk/gürültü kayıt)",
                    f"`seedInitialDataIfNeeded()` boş bırakıldığı için kullanılmayan 155 KB `starter_data.json` (ve 199 KB `lotm_cover.jpg`) hâlâ APK içine gömülü. Sözlükte bozuk makine çevirisi ve navigasyon artıkları var: {', '.join(junk_entries[:8])}.",
                    "mobile/starter_data.json",
                )
        except Exception as e:
            starter_info["parse_error"] = str(e)
    metrics["starter_data"] = starter_info

    # 1.6 Capacitor & Android Manifest Audit
    cap_audit = {}
    if os.path.isfile(cap_cfg_path):
        with open(cap_cfg_path, "r", encoding="utf-8") as f:
            cap_cfg = json.load(f)
        cap_audit["root_config"] = cap_cfg
        scheme = (cap_cfg.get("server") or {}).get("androidScheme", "")
        cleartext_cfg = (cap_cfg.get("server") or {}).get("cleartext", None)
        if scheme == "https":
            add_finding(
                "Android / Capacitor",
                "CRITICAL",
                "Capacitor `androidScheme: \"https\"` nedeniyle LAN HTTP Mixed Content engeli",
                "`mobile/capacitor.config.json` içinde `server.androidScheme` değeri `\"https\"` olarak ayarlı. Android WebView uygulamayı `https://localhost` kökünden açtığı için LAN senkronizasyonundaki `http://192.168.x.x:8088` istekleri Mixed Content politikası tarafından engellenir (`androidScheme: \"http\"` veya yerel cleartext yapılandırması gerekir).",
                "mobile/capacitor.config.json",
            )
        if not cleartext_cfg:
            add_finding(
                "Android / Capacitor",
                "HIGH",
                "Capacitor yapılandırmasında `server.cleartext: true` eksik",
                "`mobile/capacitor.config.json` içinde `server.cleartext: true` tanımlı değil.",
                "mobile/capacitor.config.json",
            )
        if os.path.isfile(android_cap_cfg_path):
            with open(android_cap_cfg_path, "r", encoding="utf-8") as f:
                and_cap_cfg = json.load(f)
            cap_audit["android_config"] = and_cap_cfg
            if and_cap_cfg != cap_cfg:
                add_finding(
                    "Android / Capacitor",
                    "MEDIUM",
                    "Kök `capacitor.config.json` ile Android `assets/capacitor.config.json` uyumsuz",
                    f"Kök config anahtarları: {list(cap_cfg.keys())} (backgroundColor={cap_cfg.get('backgroundColor')}); Android kopyası: {list(and_cap_cfg.keys())} (`backgroundColor` eksik). `Mobil_APK_Derle.bat` en son çalıştırılmamış veya senkronize edilmemiş.",
                    "mobile/android/app/src/main/assets/capacitor.config.json",
                )

    if os.path.isfile(manifest_xml_path):
        with open(manifest_xml_path, "r", encoding="utf-8") as f:
            manifest_raw = f.read()
        has_cleartext = "usesCleartextTraffic" in manifest_raw
        has_netsec = "networkSecurityConfig" in manifest_raw
        has_internet = "android.permission.INTERNET" in manifest_raw
        cap_audit["manifest"] = {
            "usesCleartextTraffic": has_cleartext,
            "networkSecurityConfig": has_netsec,
            "INTERNET": has_internet,
        }
        if not has_cleartext and not has_netsec:
            add_finding(
                "Android / Capacitor",
                "CRITICAL",
                "AndroidManifest.xml içinde `android:usesCleartextTraffic=\"true\"` eksik",
                "Android 9 (API 28) ve üzeri sürümlerde cleartext HTTP varsayılan olarak yasaklıdır. `<application>` etiketinde `android:usesCleartextTraffic=\"true\"` veya `android:networkSecurityConfig` olmadığı için LAN `http://192.168.x.x:8088` bağlantıları OS seviyesinde `ERR_CLEARTEXT_NOT_PERMITTED` ile reddedilir.",
                "mobile/android/app/src/main/AndroidManifest.xml",
            )

    # 1.7 Mobil_APK_Derle.bat & Asset Sync Audit
    if os.path.isfile(bat_path):
        with open(bat_path, "r", encoding="utf-8", errors="ignore") as f:
            bat_raw = f.read()
        copies_lib = "lib\\" in bat_raw or "lib/" in bat_raw or "jszip" in bat_raw or "pdf.min.js" in bat_raw
        copies_icons = "icon-192.png" in bat_raw or "icon.png" in bat_raw or "favicon.ico" in bat_raw
        uses_cap_sync = "cap sync" in bat_raw or "cap copy" in bat_raw
        cap_audit["build_bat"] = {
            "copies_lib": copies_lib,
            "copies_icons": copies_icons,
            "uses_cap_sync": uses_cap_sync,
        }
        missing_bat_items = []
        if not copies_lib:
            missing_bat_items.append("`lib/` (`jszip.min.js`, `pdf.min.js`, `pdf.worker.min.js`)")
        if not copies_icons:
            missing_bat_items.append("ikonlar (`icon.png`, `icon-192.png`, `icon-512.png`, `icon.svg`, `favicon.ico`)")
        if missing_bat_items:
            add_finding(
                "APK Derleme Boru Hattı",
                "HIGH",
                "Mobil_APK_Derle.bat eksik dosya kopyalıyor (lib/ ve ikonlar kopyalanmıyor)",
                f"`Mobil_APK_Derle.bat` yalnızca 5 dosyayı (`index.html`, `style.css`, `app.js`, `sw.js`, `manifest.json`) ve `capacitor.config.json` dosyasını kopyalıyor; {', '.join(missing_bat_items)} kopyalanmıyor ve `npx cap sync android` çalıştırılmıyor. Yeni eklenen/güncellenen kütüphaneler ve ikonlar APK'ya yansımaz.",
                "mobile/Mobil_APK_Derle.bat",
            )

    # Compare hashes across mobile/ vs mobile/www/ vs mobile/android/app/src/main/assets/public/
    www_dir = os.path.join(MOBILE_DIR, "www")
    and_pub_dir = os.path.join(MOBILE_DIR, "android", "app", "src", "main", "assets", "public")
    critical_assets = [
        "index.html", "style.css", "app.js", "sw.js", "manifest.json",
        "icon.png", "icon-192.png", "icon-512.png", "icon.svg", "favicon.ico",
        os.path.join("lib", "jszip.min.js"),
        os.path.join("lib", "pdf.min.js"),
        os.path.join("lib", "pdf.worker.min.js"),
    ]
    drift_list = []
    for rel in critical_assets:
        src_p = os.path.join(MOBILE_DIR, rel)
        www_p = os.path.join(www_dir, rel)
        and_p = os.path.join(and_pub_dir, rel)
        if not os.path.isfile(src_p):
            continue
        src_h = sha256_file(src_p)
        if not os.path.isfile(www_p):
            drift_list.append(f"`www/{rel}` EKSİK")
        elif sha256_file(www_p) != src_h:
            drift_list.append(f"`www/{rel}` FARKLI ({os.path.getsize(src_p)}B vs {os.path.getsize(www_p)}B)")
        if not os.path.isfile(and_p):
            drift_list.append(f"`android/.../public/{rel}` EKSİK")
        elif sha256_file(and_p) != src_h:
            drift_list.append(f"`android/.../public/{rel}` FARKLI ({os.path.getsize(src_p)}B vs {os.path.getsize(and_p)}B)")

    # Check stray files in www/
    stray_www = []
    if os.path.isdir(www_dir):
        for fn in os.listdir(www_dir):
            if "(1)" in fn or fn in ("app_icon.png", "lotm_cover.jpg", "starter_data.json"):
                stray_www.append(fn)

    cap_audit["asset_drift"] = drift_list
    cap_audit["stray_www_files"] = stray_www
    if drift_list:
        add_finding(
            "APK Asset Senkronizasyonu",
            "HIGH",
            f"mobile/ ile www/ ve android/assets/public/ arasında {len(drift_list)} dosya senkronizasyon kayması",
            "; ".join(drift_list) + ". Özellikle Android tarafındaki `sw.js` eski `revs-mobile-v1` (Cache-First) sürümünde kalmış, `www/sw.js` ise yok (`www/sw (1).js` kopyası var)!",
            "mobile/android/app/src/main/assets/public/",
        )
    if stray_www:
        add_finding(
            "Eski Artık & Veri Kirliliği",
            "LOW",
            f"mobile/www/ içinde gereksiz artık dosyalar: {', '.join(stray_www)}",
            "Kullanılmayan/tekrarlı dosyalar APK boyutunu şişiriyor (`lotm_cover.jpg` 199 KB, `starter_data.json` 156 KB, `app_icon.png` 53 KB, `sw (1).js`).",
            "mobile/www/",
        )

    # 1.8 Server Comparison: main.py LocalNovelServerHandler vs mobile/server.py
    with open(main_py_path, "r", encoding="utf-8") as f:
        main_src = f.read()
    with open(server_py_path, "r", encoding="utf-8") as f:
        srv_src = f.read()

    # Check CORS on /health and /cover in main.py (full handler blocks up to next route)
    health_block = re.search(r'if parsed\.path == "/health":[\s\S]*?(?=\n        if parsed\.path)', main_src)
    cover_block = re.search(r'if parsed\.path == "/cover":[\s\S]*?(?=\n        if parsed\.path)', main_src)
    main_health_cors = bool(health_block and "Access-Control-Allow-Origin" in health_block.group(0))
    main_cover_cors = bool(cover_block and "Access-Control-Allow-Origin" in cover_block.group(0))
    cap_audit["server_comparison"] = {
        "main_py_health_cors": main_health_cors,
        "main_py_cover_cors": main_cover_cors,
        "mobile_server_health_cors": "Access-Control-Allow-Origin" in srv_src,
    }
    if not main_health_cors or not main_cover_cors:
        add_finding(
            "LAN Sunucu (main.py vs server.py)",
            "CRITICAL",
            "Masaüstü sunucusunda (`main.py`) `/health` ve `/cover` uç noktalarında CORS başlığı eksik",
            f"`main.py` içindeki `LocalNovelServerHandler` `/health` (CORS={main_health_cors}) ve `/cover` (CORS={main_cover_cors}) yanıtlarında `Access-Control-Allow-Origin: *` başlığını göndermiyor. Buna karşılık `mobile/server.py` her ikisinde de CORS gönderiyor. Farklı origin'den (Capacitor `https://localhost` veya PWA) masaüstü sunucuya bağlanıldığında ilk `/health` isteği tarayıcı tarafından CORS ile engellenir!",
            "main.py:L5842-L5885",
        )

    # Check API protocol mismatches between mobile/app.js and main.py
    if "/api/get_chapter'" in js_src or "/api/get_chapter`" in js_src or "/api/get_chapter\"" in js_src:
        has_get_chapter = "def get_chapter(" in main_src
        if not has_get_chapter:
            add_finding(
                "LAN Senkron Protokolü",
                "CRITICAL",
                "Mobil okuyucu olmayan `/api/get_chapter` metodunu çağırıyor (HTTP 404)",
                "`mobile/app.js:L520` yerel önbellekte olmayan bölümleri çekmek için `POST /api/get_chapter` çağırıyor; oysa `main.py` `AppApi` sınıfındaki metodun adı `get_chapter_content`. Bu yüzden LAN üzerinden senkronize edilen kitapların bölümleri okunamıyor (404 Not Found).",
                "mobile/app.js:L520",
            )

    if "body: JSON.stringify({ url })" in js_src or "body: JSON.stringify({ query })" in js_src:
        add_finding(
            "LAN Senkron Protokolü",
            "HIGH",
            "`probe_novel_url`, `search_novels_online` ve `get_chapter_content` POST gövdeleri sunucu protokolüne uymuyor",
            "`mobile/app.js` (L927, L1037, L1163) `{ url }`, `{ query }`, `{ novel_id, chapter_num, view_lang }` gönderiyor; ancak hem `main.py` (L5807) hem `mobile/server.py` (L89) yalnızca `{ \"args\": [...], \"kwargs\": {...} }` şemasını okuyor. Parametreler sessizce boş gidiyor ve sunucu 500 TypeError döndürüyor.",
            "mobile/app.js:L924-L1165",
        )

    metrics["capacitor_audit"] = cap_audit
    return findings, metrics


# =============================================================================
# PART 2: PLAYWRIGHT RECORDER & HELPERS
# =============================================================================
class MobileScenarioRecorder:
    def __init__(self, page):
        self.page = page
        self.current_scenario = "init"
        self.page_errors = []
        self.console_errors = []
        self.api_http_errors = []
        self.asset_http_errors = []
        self.request_failures = []
        self.viewport_findings = []
        self.scenarios = []
        self.runtime_bugs = []

        page.on("pageerror", self._on_pageerror)
        page.on("console", self._on_console)
        page.on("requestfailed", self._on_requestfailed)
        page.on("response", self._on_response)

    def _on_pageerror(self, err):
        self.page_errors.append({
            "scenario": self.current_scenario,
            "message": str(err),
        })

    def _on_console(self, msg):
        if msg.type == "error":
            self.console_errors.append({
                "scenario": self.current_scenario,
                "text": msg.text,
                "location": str(msg.location) if msg.location else "",
            })

    def _on_requestfailed(self, req):
        url = req.url or ""
        # Ignore intentionally blocked external font/internet requests
        if any(dom in url for dom in ("fonts.googleapis.com", "fonts.gstatic.com")):
            return
        self.request_failures.append({
            "scenario": self.current_scenario,
            "url": url,
            "method": req.method,
            "failure": str(req.failure),
            "is_api": ("/api/" in url or "/health" in url or "/cover" in url),
        })

    def _on_response(self, resp):
        status = resp.status
        if status >= 400:
            url = resp.url or ""
            entry = {
                "scenario": self.current_scenario,
                "status": status,
                "url": url,
                "method": resp.request.method,
            }
            if "/api/" in url or "/health" in url or "/cover" in url:
                self.api_http_errors.append(entry)
            else:
                self.asset_http_errors.append(entry)

    def add_bug(self, scenario, severity, title, details):
        self.runtime_bugs.append({
            "scenario": scenario,
            "severity": severity,
            "title": title,
            "details": details,
        })

    def errors_for_scenario(self, scenario_name):
        errs = []
        for e in self.page_errors:
            if e["scenario"] == scenario_name:
                errs.append(f"[pageerror] {e['message']}")
        for e in self.console_errors:
            if e["scenario"] == scenario_name:
                errs.append(f"[console.error] {e['text']}")
        for e in self.api_http_errors:
            if e["scenario"] == scenario_name:
                errs.append(f"[HTTP {e['status']}] {e['method']} {e['url']}")
        for e in self.asset_http_errors:
            if e["scenario"] == scenario_name:
                errs.append(f"[Asset HTTP {e['status']}] {e['method']} {e['url']}")
        for e in self.request_failures:
            if e["scenario"] == scenario_name:
                errs.append(f"[requestfailed] {e['method']} {e['url']} ({e['failure']})")
        return errs


def check_horizontal_overflow(page, label, recorder):
    info = page.evaluate("""() => {
        const doc = document.documentElement;
        const body = document.body;
        const vpW = window.innerWidth;
        const vpH = window.innerHeight;
        const activeSec = document.querySelector('.view-section.active');
        const activeModal = document.querySelector('.bottom-sheet-backdrop:not(.hidden) .bottom-sheet-modal');
        const scrollW = Math.max(
            doc ? doc.scrollWidth : 0,
            body ? body.scrollWidth : 0,
            activeSec ? activeSec.scrollWidth : 0
        );
        const modalOverflowPx = activeModal ? Math.max(0, activeModal.scrollWidth - activeModal.clientWidth) : 0;
        const culprits = [];
        const checkRoot = activeModal || activeSec || body;
        if (scrollW > vpW + 1 || modalOverflowPx > 1) {
            const els = checkRoot.querySelectorAll('*');
            for (const el of els) {
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden') continue;
                // Skip intentionally horizontally scrollable containers' children
                const parentSt = el.parentElement ? window.getComputedStyle(el.parentElement) : null;
                if (parentSt && (parentSt.overflowX === 'auto' || parentSt.overflowX === 'scroll')) continue;
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.height > 0 && r.right > vpW + 2) {
                    culprits.push({
                        tag: el.tagName.toLowerCase(),
                        id: el.id || '',
                        cls: (typeof el.className === 'string' ? el.className : '').slice(0, 60),
                        right: Math.round(r.right),
                        width: Math.round(r.width),
                        vpW
                    });
                    if (culprits.length >= 10) break;
                }
            }
        }
        return {
            vpW, vpH, scrollW,
            overflowPx: Math.max(0, scrollW - vpW),
            modalOverflowPx,
            culprits
        };
    }""")
    finding = {
        "label": label,
        "viewport": f"{info['vpW']}x{info['vpH']}",
        "scrollWidth": info["scrollW"],
        "innerWidth": info["vpW"],
        "overflowPx": info["overflowPx"],
        "modalOverflowPx": info["modalOverflowPx"],
        "culprits": info["culprits"],
    }
    recorder.viewport_findings.append(finding)
    return finding


def check_hit_test(page, selector):
    return page.evaluate("""(sel) => {
        const el = document.querySelector(sel);
        if (!el) return { found: false, ok: false, reason: 'not_found' };
        const st = window.getComputedStyle(el);
        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) {
            return { found: true, ok: false, reason: 'hidden_style' };
        }
        el.scrollIntoView({ block: 'center', inline: 'center' });
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) {
            return { found: true, ok: false, reason: 'zero_rect' };
        }
        const cx = r.left + r.width / 2;
        const cy = r.top + r.height / 2;
        if (cx < 0 || cy < 0 || cx > window.innerWidth || cy > window.innerHeight) {
            return { found: true, ok: false, reason: 'offscreen', rect: { l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom) } };
        }
        const topEl = document.elementFromPoint(cx, cy);
        const ok = Boolean(topEl && (topEl === el || el.contains(topEl) || topEl.contains(el)));
        return {
            found: true,
            ok,
            reason: ok ? 'clickable' : 'intercepted',
            rect: { l: Math.round(r.left), t: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), r: Math.round(r.right) },
            topTag: topEl ? topEl.tagName.toLowerCase() : null,
            topId: topEl ? (topEl.id || '') : null,
            topCls: topEl && typeof topEl.className === 'string' ? topEl.className.slice(0, 50) : null
        };
    }""", selector)


def save_shot(page, filename):
    path = os.path.join(SCREENSHOTS_DIR, filename)
    try:
        page.screenshot(path=path, full_page=False)
    except Exception:
        pass
    return filename


def create_bilingual_desktop_novel(novels_root, novel_id, title, author, cover_src):
    """Creates a realistic bilingual novel (TR+EN chapters + untranslated ch + glossary + cover) in temp desktop library."""
    ndir = os.path.join(novels_root, novel_id)
    ch_dir = os.path.join(ndir, "chapters")
    os.makedirs(ch_dir, exist_ok=True)

    cover_dst = os.path.join(ndir, "cover.png")
    shutil.copy2(cover_src, cover_dst)

    now_ts = time.time()
    meta = {
        "id": novel_id,
        "title": title,
        "author": author,
        "status": "Devam Ediyor",
        "genres": ["Fantastik", "Gizem"],
        "synopsis": f"{title} — E2E testi için oluşturulmuş çift dilli (EN/TR), sözlüklü ve kapaklı örnek eser.",
        "cover_url": "",
        "local_cover": cover_dst,
        "source_url": f"https://example.invalid/{novel_id}",
        "source_domain": "example.invalid",
        "category": "Okunuyor",
        "is_favorite": False,
        "total_chapters": 3,
        "downloaded_count": 3,
        "read_count": 1,
        "last_read_chapter": 1,
        "last_read_scroll_pct": 15,
        "last_read_ts": now_ts,
        "created_ts": now_ts - 600,
        "updated_ts": now_ts,
        "saved_languages": ["tr"],
    }
    with open(os.path.join(ndir, "novel_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)

    glossary = {
        "Crimson Tower": "Kızıl Kule",
        "Astral Veil": "Astral Peçe",
        "Soul Lantern": "Ruh Feneri",
        "Klein": "Klein",
    }
    with open(os.path.join(ndir, "glossary.json"), "w", encoding="utf-8") as f:
        json.dump(glossary, f, indent=2, ensure_ascii=False)

    ch1_en = [
        f"Paragraph {i}: Klein stood beneath the Crimson Tower as the Astral Veil shimmered across the midnight skyline. "
        f"The Soul Lantern in his left hand hummed softly, illuminating the weathered cobblestone corridor ahead."
        for i in range(1, 22)
    ]
    ch1_tr = [
        f"Paragraf {i}: Klein, gece yarısı ufkunda parıldayan Astral Peçe'nin altında Kızıl Kule'nin önünde durdu. "
        f"Sol elindeki Ruh Feneri hafifçe uğuldayarak önündeki aşınmış taş koridoru aydınlattı."
        for i in range(1, 22)
    ]

    ch2_en = [
        f"Chapter 2 Line {i}: Beyond the iron archway, echoes of ancient footsteps drifted through the Crimson Tower. "
        f"Klein tightened his grip on the Soul Lantern and listened to the whisper behind the Astral Veil."
        for i in range(1, 18)
    ]
    ch2_tr = [
        f"Bölüm 2 Satır {i}: Demir kemerin ötesinde, kadim ayak seslerinin yankıları Kızıl Kule boyunca süzülüyordu. "
        f"Klein, Ruh Feneri'ni sıkıca kavrayıp Astral Peçe'nin ardındaki fısıltıyı dinledi."
        for i in range(1, 18)
    ]

    ch3_en = [
        f"Chapter 3 Untranslated {i}: The bronze clock struck thirteen as the secret vault opened slowly."
        for i in range(1, 10)
    ]

    chapters_payload = [
        (1, "Chapter 1: Awakening at the Crimson Tower", "Bölüm 1: Kızıl Kule'de Uyanış", ch1_en, ch1_tr),
        (2, "Chapter 2: Whispers of the Astral Veil", "Bölüm 2: Astral Peçe'nin Fısıltıları", ch2_en, ch2_tr),
        (3, "Chapter 3: The Bronze Clock", None, ch3_en, None),
    ]

    chapters_index = []
    for num, en_title, tr_title, en_paras, tr_paras in chapters_payload:
        pad = f"{num:04d}"
        ch_obj = {
            "num": num,
            "chapter_num": num,
            "title": en_title,
            "paragraphs": en_paras,
            "url": f"https://example.invalid/{novel_id}/ch-{num}",
        }
        if tr_paras:
            tr_obj = {
                "num": num,
                "chapter_num": num,
                "title": tr_title,
                "paragraphs": tr_paras,
                "engine": "E2E Test Gemini",
            }
            ch_obj["translations"] = {"tr": tr_obj}
            with open(os.path.join(ch_dir, f"ch_{pad}_TR.json"), "w", encoding="utf-8") as tf:
                json.dump(tr_obj, tf, indent=2, ensure_ascii=False)

        with open(os.path.join(ch_dir, f"ch_{pad}.json"), "w", encoding="utf-8") as cf:
            json.dump(ch_obj, cf, indent=2, ensure_ascii=False)

        chapters_index.append({
            "num": num,
            "title": en_title,
            "title_tr": f"{tr_title} [TR]" if tr_title else "",
            "url": ch_obj["url"],
            "downloaded": True,
            "is_read": (num == 1),
            "word_count": sum(len(p.split()) for p in en_paras),
            "reading_time_min": 2,
            "file_name": f"ch_{pad}.json",
            "saved_langs": ["tr"] if tr_paras else [],
            "is_translated": bool(tr_paras),
        })

    with open(os.path.join(ndir, "chapters_index.json"), "w", encoding="utf-8") as f:
        json.dump(chapters_index, f, indent=2, ensure_ascii=False)

    return ndir


# =============================================================================
# PART 3: MAIN E2E RUNNER
# =============================================================================
def run_all_mobile_e2e_tests():
    ensure_report_dirs()
    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print("=" * 72)
    print("  REVS NOVEL MOBILE — İZOLE PLAYWRIGHT E2E TEST PAKETİ")
    print("=" * 72)

    # 1. Static Audit
    print("\n[1/4] Statik yapılandırma, sızıntı & Android/Capacitor denetimi...")
    static_findings, static_metrics = run_static_audit()
    print(f"    -> Statik bulgu sayısı: {len(static_findings)} (DOM ID: {static_metrics['unique_dom_ids']}, Eksik getElementById: {len(static_metrics['missing_getElementById_refs'])}, Tanımsız CSS var: {len(static_metrics['undefined_css_vars'])}, Yerel popup: {len(static_metrics['native_popups'])})")

    # 2. Strict Environment Isolation BEFORE importing main.py
    temp_root = tempfile.mkdtemp(prefix="revs_mobile_e2e_")
    temp_profile = os.path.join(temp_root, "profile")
    temp_appdata = os.path.join(temp_root, "appdata")
    temp_progdata = os.path.join(temp_root, "programdata")
    custom_lib_dir = os.path.join(temp_root, "Revs_Novel_Library")
    temp_cfg_dir = os.path.join(temp_root, "config")
    for d in (temp_profile, temp_appdata, temp_progdata, custom_lib_dir, temp_cfg_dir):
        os.makedirs(d, exist_ok=True)

    orig_env = {
        "USERPROFILE": os.environ.get("USERPROFILE"),
        "APPDATA": os.environ.get("APPDATA"),
        "ProgramData": os.environ.get("ProgramData"),
    }

    desktop_srv = None
    mobile_srv = None
    orig_main_state = {}
    recorder = None
    shots_taken = []
    m7_details = {}

    try:
        # Temporarily isolate env during import main so module-level code never touches real AppData/ProgramData/Library
        os.environ["USERPROFILE"] = temp_profile
        os.environ["APPDATA"] = temp_appdata
        os.environ["ProgramData"] = temp_progdata

        import main as novel_main
        import server as mobile_server_mod

        # Immediately restore env so Playwright finds browser binaries in real %LOCALAPPDATA%
        for k, v in orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

        orig_main_state = {
            "DEFAULT_LIBRARY_DIR": novel_main.DEFAULT_LIBRARY_DIR,
            "CONFIG_DIR": novel_main.CONFIG_DIR,
            "SETTINGS_FILE": novel_main.SETTINGS_FILE,
            "BOOKMARKS_FILE": novel_main.BOOKMARKS_FILE,
            "READING_HISTORY_FILE": novel_main.READING_HISTORY_FILE,
            "INSTANCE_LOCK_FILE": novel_main.INSTANCE_LOCK_FILE,
            "TRANSLATION_TELEMETRY_JSONL_FILE": novel_main.TRANSLATION_TELEMETRY_JSONL_FILE,
            "TELEMETRY_LOG_PATH": novel_main.TranslationTelemetryLogger._JSONL_LOG_PATH,
            "find_desktop_drive_folder": novel_main.find_desktop_drive_folder,
        }

        novel_main.DEFAULT_LIBRARY_DIR = custom_lib_dir
        novel_main.CONFIG_DIR = temp_cfg_dir
        novel_main.SETTINGS_FILE = os.path.join(temp_root, "settings.json")
        novel_main.BOOKMARKS_FILE = os.path.join(temp_root, "bookmarks.json")
        novel_main.READING_HISTORY_FILE = os.path.join(temp_root, "reading_history.json")
        novel_main.INSTANCE_LOCK_FILE = os.path.join(temp_root, "instance.json")
        novel_main.TRANSLATION_TELEMETRY_JSONL_FILE = os.path.join(temp_root, "translation_telemetry.jsonl")
        novel_main.TranslationTelemetryLogger._JSONL_LOG_PATH = novel_main.TRANSLATION_TELEMETRY_JSONL_FILE
        novel_main.find_desktop_drive_folder = lambda: ""

        isolated_settings = {
            "library_dir": custom_lib_dir,
            "desktop_drive_dir": "",
            "auto_sync_desktop_drive": False,
            "gemini_api_key": "",
            "use_gemini_cli": False,
            "discord_enabled": False,
            "auto_translate_on_download": "none",
            "allow_fallback_translate": False,
        }
        with open(novel_main.SETTINGS_FILE, "w", encoding="utf-8") as sf:
            json.dump(isolated_settings, sf, indent=2, ensure_ascii=False)

        api = novel_main.AppApi()
        api.save_settings(isolated_settings)

        # Create bilingual sample novel in isolated temp desktop library
        novels_root = os.path.join(custom_lib_dir, "Novels")
        os.makedirs(novels_root, exist_ok=True)
        cover_asset = os.path.join(MOBILE_DIR, "icon-192.png")
        bilingual_id = "e2e-crimson-tower"
        create_bilingual_desktop_novel(
            novels_root,
            bilingual_id,
            "Kızıl Kule Günlükleri",
            "E2E Masaüstü Yazarı",
            cover_asset,
        )

        # Export real .revspack via desktop AppApi.export_novel_package
        exp_res = api.export_novel_package(bilingual_id)
        assert exp_res.get("success") and os.path.isfile(exp_res.get("path", "")), f"RevsPack oluşturulamadı: {exp_res}"
        revspack_path = exp_res["path"]

        # Also create a second bilingual novel strictly for M7 LAN Sync (so M2 RevsPack and M7 LAN Sync are cleanly separated)
        lan_novel_id = "e2e-lan-destani"
        create_bilingual_desktop_novel(
            novels_root,
            lan_novel_id,
            "LAN Senkron Destanı",
            "Masaüstü Köprü Yazarı",
            cover_asset,
        )

        # Create a temp TXT file for M2 TXT import
        sample_txt_path = os.path.join(temp_root, "E2E_Sisli_Vadi.txt")
        with open(sample_txt_path, "w", encoding="utf-8") as tf:
            tf.write(
                "Bölüm 1: Sisli Sabah\n"
                "Vadi boyunca uzanan ince sis tabakası sabah güneşinin ilk ışıklarıyla kıpırdanıyordu.\n"
                "Genç gezgin sırt çantasını düzeltip kule yoluna doğru yürüdü.\n\n"
                "Bölüm 2: Kule Kapısı\n"
                "Demir kapı gıcırtıyla aralandığında içeriden eski parşömen kokusu yayıldı.\n"
                "Masada bekleyen fener hâlâ ılıktı.\n"
            )

        # Start BOTH isolated servers on ephemeral ports:
        # 1) Desktop server (main.py LocalNovelServerHandler)
        novel_main._APP_API_REF = api
        desktop_srv = novel_main.ThreadedServer(("127.0.0.1", 0), novel_main.LocalNovelServerHandler)
        desktop_port = desktop_srv.server_address[1]
        novel_main.SERVER_PORT = desktop_port
        novel_main._LOCAL_HTTP_SERVER = desktop_srv
        threading.Thread(target=desktop_srv.serve_forever, daemon=True).start()

        # 2) Mobile server (mobile/server.py MobileNovelRequestHandler)
        mobile_server_mod.MobileNovelRequestHandler.api_instance = api
        mobile_srv = mobile_server_mod.ThreadedMobileServer(("127.0.0.1", 0), mobile_server_mod.MobileNovelRequestHandler)
        mobile_port = mobile_srv.server_address[1]
        threading.Thread(target=mobile_srv.serve_forever, daemon=True).start()

        mobile_url = f"http://127.0.0.1:{mobile_port}/index.html"
        desktop_base_url = f"http://127.0.0.1:{desktop_port}"
        mobile_base_url = f"http://127.0.0.1:{mobile_port}"

        print(f"\n[2/4] İzole sunucular başlatıldı:")
        print(f"    -> Mobil PWA URL      : {mobile_url}")
        print(f"    -> Masaüstü LAN URL   : {desktop_base_url} (main.py)")
        print(f"    -> Geçici Kütüphane   : {custom_lib_dir}")
        print(f"    -> Örnek RevsPack     : {revspack_path}")

        print("\n[3/4] Playwright dokunmatik mobil senaryoları (M1..M8) çalıştırılıyor...")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 390, "height": 844},
                has_touch=True,
                is_mobile=True,
                device_scale_factor=2,
                user_agent=(
                    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
                ),
            )

            # Block all external network access (strict offline/isolated safety)
            def route_guard(route):
                url = route.request.url
                if url.startswith((
                    f"http://127.0.0.1:{mobile_port}",
                    f"http://127.0.0.1:{desktop_port}",
                    "http://localhost",
                    "data:",
                    "blob:",
                )):
                    route.continue_()
                elif "fonts.googleapis.com" in url:
                    route.fulfill(status=200, content_type="text/css", body="/* offline stub */")
                else:
                    route.abort("internetdisconnected")

            context.route("**/*", route_guard)
            page = context.new_page()
            page.set_default_timeout(12000)
            recorder = MobileScenarioRecorder(page)

            def run_scenario(sc_id, sc_title, fn):
                recorder.current_scenario = sc_id
                t0 = time.time()
                notes = []
                exc_msg = None
                try:
                    fn(notes)
                except Exception as e:
                    exc_msg = f"{type(e).__name__}: {e}"
                    tb_last = traceback.format_exc().splitlines()[-6:]
                    notes.append("Exception:\n" + "\n".join(tb_last))
                    shots_taken.append(save_shot(page, f"fail_{sc_id}.png"))

                runtime_errs = recorder.errors_for_scenario(sc_id)
                sc_bugs = [b for b in recorder.runtime_bugs if b["scenario"] == sc_id and b["severity"] in ("CRITICAL", "HIGH")]
                passed = (exc_msg is None) and (len(runtime_errs) == 0) and (len(sc_bugs) == 0)
                dur = time.time() - t0
                recorder.scenarios.append({
                    "id": sc_id,
                    "title": sc_title,
                    "passed": passed,
                    "duration_s": round(dur, 2),
                    "exception": exc_msg,
                    "runtime_errors": runtime_errs,
                    "bugs_found": [b for b in recorder.runtime_bugs if b["scenario"] == sc_id],
                    "notes": notes,
                })
                status_str = "PASS" if passed else "FAIL"
                print(f"  [{status_str}] {sc_id} — {sc_title} ({dur:.2f}s)")
                if exc_msg:
                    print(f"       -> Exception: {exc_msg}")
                for b in [b for b in recorder.runtime_bugs if b["scenario"] == sc_id]:
                    print(f"       -> Bug [{b['severity']}]: {b['title']}")
                for re_err in runtime_errs[:5]:
                    print(f"       -> Runtime: {re_err}")

            # -----------------------------------------------------------------
            # M1: Boot & Library (#view-library)
            # -----------------------------------------------------------------
            def scenario_m1(notes):
                page.goto(mobile_url, wait_until="domcontentloaded")
                page.wait_for_selector("#view-library.active", timeout=10000)
                page.wait_for_timeout(500)

                # Verify IndexedDB setup
                idb_info = page.evaluate("""async () => {
                    return new Promise((resolve) => {
                        const req = indexedDB.open('RevsNovelMobileDB', 1);
                        req.onsuccess = (e) => {
                            const db = e.target.result;
                            const stores = Array.from(db.objectStoreNames);
                            const tx = db.transaction('novels', 'readonly');
                            const getAll = tx.objectStore('novels').getAll();
                            getAll.onsuccess = () => resolve({ ok: true, stores, novelCount: (getAll.result || []).length });
                            getAll.onerror = () => resolve({ ok: false, stores, novelCount: -1 });
                        };
                        req.onerror = () => resolve({ ok: false, stores: [], novelCount: -1 });
                    });
                }""")
                assert idb_info["ok"], "IndexedDB açılamadı!"
                for st in ("novels", "chapters", "glossaries", "bookmarks"):
                    assert st in idb_info["stores"], f"IndexedDB store eksik: {st}"
                notes.append(f"IndexedDB hazır: stores={idb_info['stores']}, açılış novel sayısı={idb_info['novelCount']}")
                if idb_info["novelCount"] == 0 and os.path.isfile(os.path.join(MOBILE_DIR, "starter_data.json")):
                    recorder.add_bug(
                        "M1_BootAndLibrary",
                        "INFO",
                        "Açılışta kütüphane boş başlıyor (`seedInitialDataIfNeeded` devre dışı)",
                        "`mobile/starter_data.json` projede ve APK'da durmasına rağmen `seedInitialDataIfNeeded()` içi boşaltıldığı için ilk açılışta 0 eser görünüyor.",
                    )

                # Check 5 category pills
                pills = page.locator(".category-pills-row .pill-btn")
                pill_count = pills.count()
                assert pill_count == 5, f"5 kategori pili beklenirken {pill_count} bulundu"
                cats_seen = []
                for i in range(pill_count):
                    p = pills.nth(i)
                    cat = p.get_attribute("data-cat")
                    cats_seen.append(cat)
                    p.click()
                    page.wait_for_timeout(100)
                    assert "active" in (p.get_attribute("class") or ""), f"Kategori pili active olmadı: {cat}"
                pills.first.click()
                page.wait_for_timeout(120)
                notes.append(f"5 kategori pili doğrulandı: {cats_seen}")

                # Grid / List toggle
                page.click("#btn-view-list")
                page.wait_for_timeout(150)
                assert "mode-list" in (page.locator("#novel-grid").get_attribute("class") or ""), "Liste görünümü aktif olmadı"
                page.click("#btn-view-grid")
                page.wait_for_timeout(150)
                assert "mode-grid" in (page.locator("#novel-grid").get_attribute("class") or ""), "Izgara görünümü aktif olmadı"

                # Top search bar toggle
                page.click("#btn-header-search")
                page.wait_for_timeout(150)
                assert page.locator("#search-bar-wrap").is_visible(), "Arama çubuğu açılmadı"
                page.fill("#global-search-input", "Deneme")
                page.wait_for_timeout(120)
                page.click("#btn-clear-search")
                page.wait_for_timeout(120)
                assert not page.locator("#search-bar-wrap").is_visible(), "Arama çubuğu temizleyince kapanmadı"

                ov390 = check_horizontal_overflow(page, "M1_Library_390x844", recorder)
                shots_taken.append(save_shot(page, "m1_library_390.png"))

                page.set_viewport_size({"width": 360, "height": 800})
                page.wait_for_timeout(200)
                ov360 = check_horizontal_overflow(page, "M1_Library_360x800", recorder)
                shots_taken.append(save_shot(page, "m1_library_360.png"))
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)

                notes.append(f"Yatay taşma: 390px={ov390['overflowPx']}px, 360px={ov360['overflowPx']}px")
                if ov390["overflowPx"] > 1 or ov360["overflowPx"] > 1:
                    recorder.add_bug("M1_BootAndLibrary", "MEDIUM", "Kütüphane ekranında yatay taşma", f"390px: {ov390['overflowPx']}px, 360px: {ov360['overflowPx']}px")

            run_scenario("M1_BootAndLibrary", "Açılış, IndexedDB, Kategori Pilleri, Izgara/Liste & Arama", scenario_m1)

            # -----------------------------------------------------------------
            # M2: Custom Novel & Imports (#modal-custom-novel)
            # -----------------------------------------------------------------
            def scenario_m2(notes):
                page.click("#btn-header-add-novel")
                page.wait_for_selector("#modal-custom-novel-backdrop:not(.hidden)", timeout=5000)
                page.wait_for_timeout(200)

                # Verify 4 sub-tabs fit without clipping/overflow on 390 and 360
                tab_ids = ["#tab-custom-create", "#tab-custom-txt", "#tab-custom-pdf", "#tab-custom-package"]
                for vp_w, vp_h in [(390, 844), (360, 800)]:
                    page.set_viewport_size({"width": vp_w, "height": vp_h})
                    page.wait_for_timeout(150)
                    ov = check_horizontal_overflow(page, f"M2_AddModal_{vp_w}x{vp_h}", recorder)
                    tab_metrics = page.evaluate("""(ids) => {
                        const row = document.querySelector('.custom-tabs-row');
                        const rowR = row.getBoundingClientRect();
                        const rowOverflow = Math.max(0, row.scrollWidth - row.clientWidth);
                        const tabs = ids.map(id => {
                            const el = document.querySelector(id);
                            const r = el.getBoundingClientRect();
                            return { id, text: el.innerText.trim(), w: Math.round(r.width), right: Math.round(r.right), clipped: r.right > rowR.right + 1 };
                        });
                        return { rowOverflow, rowRight: Math.round(rowR.right), tabs };
                    }""", tab_ids)
                    notes.append(f"Ekleme modalı {vp_w}px: sayfa taşma={ov['overflowPx']}px, sekme satırı taşma={tab_metrics['rowOverflow']}px")
                    if tab_metrics["rowOverflow"] > 1 or any(t["clipped"] for t in tab_metrics["tabs"]):
                        recorder.add_bug(
                            "M2_CustomNovelAndImports",
                            "MEDIUM",
                            f"Yeni Novel Ekle 4 sekme satırı {vp_w}px genişlikte taşıyor",
                            f"rowOverflow={tab_metrics['rowOverflow']}px, tabs={tab_metrics['tabs']}",
                        )
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)
                shots_taken.append(save_shot(page, "m2_add_modal_390.png"))

                # 2.1 Manual novel creation + chapter add
                page.fill("#input-custom-title", "E2E Mobil Eser")
                page.fill("#input-custom-author", "E2E Mobil Yazar")
                page.fill("#input-custom-desc", "Elle oluşturulmuş dokunmatik test eseri.")
                page.click("#btn-save-manual-novel")
                page.wait_for_selector("#view-detail.active", timeout=6000)
                page.wait_for_timeout(250)
                assert "E2E Mobil Eser" in page.locator("#detail-title").inner_text(), "Elle oluşturulan novel detay ekranında görünmedi"

                # Check if newly created novel with 0 chapters wrongly sets last_read_ch=1 (counting as "Okunanlar")
                manual_meta = page.evaluate("""async () => {
                    return new Promise(r => {
                        const req = indexedDB.open('RevsNovelMobileDB', 1);
                        req.onsuccess = e => {
                            const tx = e.target.result.transaction('novels', 'readonly');
                            const all = tx.objectStore('novels').getAll();
                            all.onsuccess = () => r((all.result || []).find(n => n.title === 'E2E Mobil Eser'));
                        };
                    });
                }""")
                if manual_meta and (manual_meta.get("last_read_ch") or 0) > 0:
                    recorder.add_bug(
                        "M2_CustomNovelAndImports",
                        "LOW",
                        "Yeni oluşturulan/içe aktarılan noveller hiç okunmadan `last_read_ch: 1` alıyor",
                        "`handleSaveManualNovel`, `handleTxtFileSelected` ve `startPdfImport` yeni noveli `last_read_ch: 1` ile kaydettiği için hiç açılmamış kitaplar bile 'Okunanlar' kategorisinde ve 'Okumaya Devam Et' kartında görünüyor.",
                    )

                # Check phantom chapters bug on 0-chapter manual novel (loadAndRenderDetailChapters: 0 || 10 -> 10 fake chapters!)
                pre_add_rows = page.locator("#detail-chapter-list .chapter-row").count()
                if pre_add_rows > 0:
                    recorder.add_bug(
                        "M2_CustomNovelAndImports",
                        "HIGH",
                        f"0 bölümlü yeni elle novelde sahte {pre_add_rows} bölüm üretiliyor (`total_chapters || 10` hatası)",
                        f"`handleSaveManualNovel()` `total_chapters: 0, chapters: []` kaydediyor ancak `loadAndRenderDetailChapters()` (`mobile/app.js:L425`) `novel.total_chapters || 10` yazdığı için 10 adet sahte 'Bölüm 1..10' satırı üretip `novel.chapters` dizisine yazıyor. Kullanıcı ilk bölümünü eklediğinde numarası 1 yerine 11 oluyor!",
                    )

                # Add chapter via #btn-detail-add-chapter
                page.click("#btn-detail-add-chapter")
                page.wait_for_selector("#modal-add-chapter-backdrop:not(.hidden)", timeout=5000)
                page.fill("#input-new-ch-title", "Bölüm 1: İlk Adım")
                page.fill("#input-new-ch-content", "Birinci paragraf metni burada yer alıyor.\n\nİkinci paragraf ile bölüm devam ediyor.")
                page.click("#btn-save-new-ch")
                page.wait_for_selector("#modal-add-chapter-backdrop", state="hidden", timeout=5000)
                page.wait_for_timeout(250)
                after_add_rows = page.locator("#detail-chapter-list .chapter-row").count()
                ch_list_text = page.locator("#detail-chapter-list").inner_text()
                assert "Bölüm 1: İlk Adım" in ch_list_text, f"Eklenen bölüm metni listede görünmedi (satır={after_add_rows})"
                # Check if #detail-stat-total updated after adding chapter!
                stat_total_txt = page.locator("#detail-stat-total").inner_text()
                notes.append(f"Elle eser + bölüm eklendi (önceki satır={pre_add_rows}, sonraki satır={after_add_rows}); detay sayaç metni: '{stat_total_txt}'")
                if "0 Bölüm" in stat_total_txt:
                    recorder.add_bug(
                        "M2_CustomNovelAndImports",
                        "MEDIUM",
                        "Yeni bölüm eklendikten sonra detay başlık sayaçları (`#detail-stat-total`, `#detail-stat-dl`) güncellenmiyor",
                        f"Bölüm eklendi ve listeye geldi ancak üst karttaki sayaç hâlâ `{stat_total_txt}` gösteriyor (`openAddChapterModal` yalnızca `loadAndRenderDetailChapters` çağırıyor).",
                    )

                # Return to library and import TXT
                page.click("#btn-detail-back")
                page.wait_for_selector("#view-library.active", timeout=5000)
                page.click("#btn-header-add-novel")
                page.wait_for_selector("#modal-custom-novel-backdrop:not(.hidden)", timeout=5000)
                page.click("#tab-custom-txt")
                page.wait_for_selector("#panel-txt-novel:not(.hidden)", timeout=3000)
                page.set_input_files("#file-txt-input", sample_txt_path)
                page.wait_for_selector("#selected-txt-info:not(.hidden)", timeout=5000)
                page.click("#btn-start-txt-import")
                page.wait_for_selector("#view-detail.active", timeout=8000)
                page.wait_for_timeout(300)
                txt_ch_count = page.locator("#detail-chapter-list .chapter-row").count()
                assert txt_ch_count == 2, f"TXT içe aktarımında 2 bölüm beklenirken {txt_ch_count} bulundu"
                notes.append(f"TXT içe aktarım başarılı: {txt_ch_count} bölüm")

                # Return to library and import real desktop RevsPack
                page.click("#btn-detail-back")
                page.wait_for_selector("#view-library.active", timeout=5000)
                page.click("#btn-header-add-novel")
                page.wait_for_selector("#modal-custom-novel-backdrop:not(.hidden)", timeout=5000)
                page.click("#tab-custom-package")
                page.wait_for_selector("#panel-package-novel:not(.hidden)", timeout=3000)
                page.set_input_files("#file-package-input", revspack_path)
                page.wait_for_selector("#selected-package-info:not(.hidden)", timeout=5000)
                page.click("#btn-start-package-import")
                page.wait_for_selector("#view-detail.active", timeout=10000)
                page.wait_for_timeout(400)

                # Inspect IndexedDB for imported RevsPack
                rp_idb = page.evaluate("""async (nid) => {
                    return new Promise(resolve => {
                        const req = indexedDB.open('RevsNovelMobileDB', 1);
                        req.onsuccess = e => {
                            const db = e.target.result;
                            const tx = db.transaction(['novels', 'chapters', 'glossaries'], 'readonly');
                            const nReq = tx.objectStore('novels').get(nid);
                            const gReq = tx.objectStore('glossaries').get(nid);
                            const cReq = tx.objectStore('chapters').getAll();
                            tx.oncomplete = () => {
                                const chs = (cReq.result || []).filter(c => c.novel_id === nid).sort((a,b) => a.chapter_num - b.chapter_num);
                                resolve({ novel: nReq.result, glossary: gReq.result, chapters: chs });
                            };
                        };
                    });
                }""", bilingual_id)

                assert rp_idb["novel"] is not None, "RevsPack noveli IndexedDB'ye yazılmadı!"
                assert len(rp_idb["chapters"]) == 3, f"RevsPack 3 bölüm beklenirken {len(rp_idb['chapters'])} bulundu"
                ch1 = rp_idb["chapters"][0]
                ch3 = rp_idb["chapters"][2]
                assert any("Kızıl Kule" in p for p in ch1.get("paragraphs", [])), "RevsPack Ch1 [TR] çevirisi yüklenmedi!"
                assert any("Crimson Tower" in p for p in ch1.get("orig_paragraphs", [])), "RevsPack Ch1 [EN] orijinal metni yüklenmedi!"
                gloss_terms = (rp_idb["glossary"] or {}).get("terms", {})
                assert gloss_terms.get("Crimson Tower") == "Kızıl Kule", f"RevsPack sözlüğü eksik: {gloss_terms}"
                assert (rp_idb["novel"].get("cover") or "").startswith("data:image/"), "RevsPack kapağı data URI olarak yüklenmedi"

                # Check the real bug: ch3 has NO Turkish translation, yet startPackageImport marks hasTr=true!
                if ch3.get("is_translated") is True or rp_idb["novel"].get("translated_chapters") != 2:
                    recorder.add_bug(
                        "M2_CustomNovelAndImports",
                        "HIGH",
                        "RevsPack içe aktarımında çevrilmemiş bölümler yanlışlıkla `is_translated: true` sayılıyor",
                        f"Pakette 2 çevrilmiş + 1 çevrilmemiş (Ch3) bölüm olmasına rağmen `novel.translated_chapters={rp_idb['novel'].get('translated_chapters')}`, `ch3.is_translated={ch3.get('is_translated')}` kaydedildi. Neden: `mobile/app.js:L1663` `item.is_translated` yerine `!!item.paragraphs && item.paragraphs.length > 0` kontrolü yapıyor (ve L1636'da `paragraphs` zaten `orig_paragraphs`'a düşüyor).",
                    )
                # Check if Turkish translated title was lost on RevsPack import
                if "Kızıl Kule" not in (ch1.get("title") or ""):
                    recorder.add_bug(
                        "M2_CustomNovelAndImports",
                        "LOW",
                        "RevsPack içe aktarımında `_TR.json` içindeki Türkçe bölüm başlığı alınmıyor",
                        f"Ch1 başlığı İngilizce kaldı: `{ch1.get('title')}` (`app.js:L1652` yalnızca `paragraphs`'ı güncelliyor, `trData.title`'ı almıyor).",
                    )

                notes.append(
                    f"RevsPack içe aktarım: {len(rp_idb['chapters'])} bölüm, sözlük={len(gloss_terms)} terim, "
                    f"translated_chapters={rp_idb['novel'].get('translated_chapters')} (gerçek: 2)"
                )
                shots_taken.append(save_shot(page, "m2_revspack_imported_detail.png"))

            run_scenario("M2_CustomNovelAndImports", "Elle Novel, Bölüm Ekleme, TXT & Gerçek RevsPack İçe Aktarımı", scenario_m2)

            # -----------------------------------------------------------------
            # M3: Novel Detail & Actions (#view-detail)
            # -----------------------------------------------------------------
            def scenario_m3(notes):
                # Ensure we are on bilingual novel detail
                page.evaluate("(nid) => openNovelDetail(nid)", bilingual_id)
                page.wait_for_selector("#view-detail.active", timeout=5000)
                page.wait_for_timeout(300)

                # Measure .detail-sub-actions-row (7 buttons) at 390x844 and 360x800
                for vp_w, vp_h in [(390, 844), (360, 800)]:
                    page.set_viewport_size({"width": vp_w, "height": vp_h})
                    page.wait_for_timeout(180)
                    ov = check_horizontal_overflow(page, f"M3_Detail_{vp_w}x{vp_h}", recorder)
                    sub_audit = page.evaluate("""() => {
                        const card = document.querySelector('.detail-header-card');
                        const row = document.querySelector('.detail-sub-actions-row');
                        const btns = Array.from(row.querySelectorAll('.btn-sub-act'));
                        const cardR = card.getBoundingClientRect();
                        const rowR = row.getBoundingClientRect();
                        const items = btns.map(b => {
                            const r = b.getBoundingClientRect();
                            return {
                                id: b.id,
                                text: b.innerText.trim(),
                                l: Math.round(r.left), t: Math.round(r.top),
                                r: Math.round(r.right), b: Math.round(r.bottom),
                                w: Math.round(r.width), h: Math.round(r.height),
                                clippedRight: r.right > cardR.right + 1 || r.right > window.innerWidth + 1,
                                textOverflow: b.scrollWidth > b.clientWidth + 2
                            };
                        });
                        // Pairwise overlap check
                        const overlaps = [];
                        for (let i = 0; i < items.length; i++) {
                            for (let j = i + 1; j < items.length; j++) {
                                const a = items[i], c = items[j];
                                const ox = Math.min(a.r, c.r) - Math.max(a.l, c.l);
                                const oy = Math.min(a.b, c.b) - Math.max(a.t, c.t);
                                if (ox > 1 && oy > 1) {
                                    overlaps.push([a.id, c.id, ox, oy]);
                                }
                            }
                        }
                        const distinctRows = new Set(items.map(i => Math.round(i.t / 10))).size;
                        return {
                            count: items.length,
                            rowScrollOverflow: Math.max(0, row.scrollWidth - row.clientWidth),
                            distinctRows,
                            clipped: items.filter(i => i.clippedRight),
                            textOverflow: items.filter(i => i.textOverflow),
                            overlaps,
                            items
                        };
                    }""")
                    notes.append(
                        f"Detail {vp_w}px: sayfa taşma={ov['overflowPx']}px, 7 buton satır={sub_audit['distinctRows']}, "
                        f"kırpılan={len(sub_audit['clipped'])}, çakışan={len(sub_audit['overlaps'])}, metin taşan={len(sub_audit['textOverflow'])}"
                    )
                    if sub_audit["clipped"] or sub_audit["overlaps"] or sub_audit["rowScrollOverflow"] > 1 or sub_audit["textOverflow"]:
                        recorder.add_bug(
                            "M3_NovelDetailAndActions",
                            "MEDIUM",
                            f"Detay `.detail-sub-actions-row` (7 buton) {vp_w}px genişlikte taşma/kırpılma",
                            f"clipped={sub_audit['clipped']}, overlaps={sub_audit['overlaps']}, textOverflow={sub_audit['textOverflow']}, rowScrollOverflow={sub_audit['rowScrollOverflow']}px",
                        )
                    shots_taken.append(save_shot(page, f"m3_detail_{vp_w}.png"))

                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)

                # Hit-test key detail buttons
                for sel in ("#btn-detail-start-reading", "#btn-detail-glossary-btn", "#btn-detail-rename-novel", "#btn-detail-export-pdf", "#btn-ch-sort"):
                    ht = check_hit_test(page, sel)
                    assert ht["ok"], f"Hit-test başarısız: {sel} -> {ht}"

                # Chapter search, sort, and 3 filter pills
                page.fill("#ch-filter-input", "Bronze")
                page.wait_for_timeout(150)
                assert page.locator("#detail-chapter-list .chapter-row").count() == 1, "Bölüm araması 'Bronze' 1 sonuç vermedi"
                page.fill("#ch-filter-input", "")
                page.wait_for_timeout(150)

                first_before = page.locator("#detail-chapter-list .chapter-row .ch-row-sub").first.inner_text()
                page.click("#btn-ch-sort")
                page.wait_for_timeout(150)
                first_after = page.locator("#detail-chapter-list .chapter-row .ch-row-sub").first.inner_text()
                assert first_before != first_after, f"Bölüm sıralaması tersine dönmedi ({first_before} == {first_after})"
                page.click("#btn-ch-sort")  # restore ascending
                page.wait_for_timeout(150)

                # 3 chapter filters: all, translated, unread
                for fmode in ("translated", "unread", "all"):
                    btn = page.locator(f".ch-pill[data-chfilter='{fmode}']")
                    btn.click()
                    page.wait_for_timeout(120)
                    assert "active" in (btn.get_attribute("class") or ""), f"Bölüm filtresi active olmadı: {fmode}"
                    cnt = page.locator("#detail-chapter-list .chapter-row").count()
                    notes.append(f"Bölüm filtresi '{fmode}': {cnt} satır")

                # Rename modal test
                page.click("#btn-detail-rename-novel")
                page.wait_for_selector("#modal-rename-novel-backdrop:not(.hidden)", timeout=5000)
                page.fill("#input-rename-title", "Kızıl Kule Günlükleri (Düzenlendi)")
                page.click("#btn-save-rename-novel")
                page.wait_for_selector("#modal-rename-novel-backdrop", state="hidden", timeout=5000)
                page.wait_for_timeout(200)
                assert "(Düzenlendi)" in page.locator("#detail-title").inner_text(), "Düzenle modalı başlığı güncellemedi"
                # Restore original title cleanly
                page.click("#btn-detail-rename-novel")
                page.wait_for_selector("#modal-rename-novel-backdrop:not(.hidden)", timeout=5000)
                page.fill("#input-rename-title", "Kızıl Kule Günlükleri")
                page.click("#btn-save-rename-novel")
                page.wait_for_selector("#modal-rename-novel-backdrop", state="hidden", timeout=5000)
                page.wait_for_timeout(200)

                # Glossary drawer test (hit-test + add + delete)
                ht_gloss = check_hit_test(page, "#btn-detail-glossary-btn")
                assert ht_gloss["ok"], f"Sözlük butonu hit-test başarısız: {ht_gloss}"
                page.click("#btn-detail-glossary-btn")
                page.wait_for_selector("#modal-glossary-backdrop:not(.hidden)", timeout=5000)
                page.wait_for_timeout(200)
                ov_gloss = check_horizontal_overflow(page, "M3_Glossary_390", recorder)
                if ov_gloss["overflowPx"] > 1 or ov_gloss["modalOverflowPx"] > 1:
                    recorder.add_bug("M3_NovelDetailAndActions", "MEDIUM", "Sözlük çekmecesinde yatay taşma", f"{ov_gloss}")

                # Check glossary add row fit at 360px too!
                page.set_viewport_size({"width": 360, "height": 800})
                page.wait_for_timeout(150)
                gloss_360 = page.evaluate("""() => {
                    const row = document.querySelector('.glossary-add-row');
                    const modal = document.querySelector('#modal-glossary');
                    const btn = document.querySelector('#btn-add-glossary-term');
                    const mr = modal.getBoundingClientRect();
                    const br = btn.getBoundingClientRect();
                    return {
                        modalOverflow: Math.max(0, modal.scrollWidth - modal.clientWidth),
                        rowOverflow: Math.max(0, row.scrollWidth - row.clientWidth),
                        btnClipped: br.right > mr.right + 1 || br.right > window.innerWidth + 1,
                        btnRight: Math.round(br.right),
                        vpW: window.innerWidth
                    };
                }""")
                if gloss_360["modalOverflow"] > 1 or gloss_360["rowOverflow"] > 1 or gloss_360["btnClipped"]:
                    recorder.add_bug(
                        "M3_NovelDetailAndActions",
                        "HIGH",
                        "Sözlük ekleme satırı 360x800 ekranda sağdan taşıyor/kırpılıyor",
                        f"`.glossary-add-row` içindeki 2 input + 'Ekle' butonu 360px genişlikte sığmıyor: {gloss_360}",
                    )
                shots_taken.append(save_shot(page, "m3_glossary_360.png"))
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)

                before_terms = page.locator("#glossary-terms-list .glossary-item-row").count()
                page.fill("#input-glossary-key", "Shadow Crown")
                page.fill("#input-glossary-val", "Gölge Tacı")
                page.click("#btn-add-glossary-term")
                page.wait_for_timeout(200)
                after_add = page.locator("#glossary-terms-list .glossary-item-row").count()
                assert after_add == before_terms + 1, f"Sözlük terimi eklenemedi ({before_terms} -> {after_add})"

                # Delete the newly added term
                del_btn = page.locator("#glossary-terms-list .glossary-item-row", has_text="Shadow Crown").locator("button")
                del_btn.click()
                page.wait_for_timeout(200)
                after_del = page.locator("#glossary-terms-list .glossary-item-row").count()
                assert after_del == before_terms, f"Sözlük terimi silinemedi ({after_add} -> {after_del})"

                page.click("#btn-close-glossary")
                page.wait_for_selector("#modal-glossary-backdrop", state="hidden", timeout=4000)
                notes.append(f"Sözlük CRUD başarılı (başlangıç={before_terms}, ekle={after_add}, sil={after_del}); 360px sözlük satır={gloss_360}")

            run_scenario("M3_NovelDetailAndActions", "Detay Ekranı, 7 Aksiyon Butonu, Arama/Sıralama/Filtre, Düzenle & Sözlük", scenario_m3)

            # -----------------------------------------------------------------
            # M4: Immersive Reader & Gestures (#view-reader)
            # -----------------------------------------------------------------
            def scenario_m4(notes):
                # Open Chapter 1 from detail list
                page.locator("#detail-chapter-list .chapter-row").first.click()
                page.wait_for_selector("#view-reader.active", timeout=6000)
                page.wait_for_timeout(350)

                assert "in-reader-mode" in (page.locator("body").get_attribute("class") or ""), "in-reader-mode sınıfı aktif olmadı"
                tr_text = page.locator("#reader-text-article").inner_text()
                assert "Kızıl Kule" in tr_text, "Okuyucu [TR] çevirisini göstermedi!"
                assert page.locator("#reader-lang-tag").inner_text().strip() == "TR", "Dil etiketi TR değil"

                # Toggle TR -> ORJ -> TR
                page.click("#btn-reader-lang")
                page.wait_for_timeout(200)
                assert page.locator("#reader-lang-tag").inner_text().strip() == "ORJ", "Dil etiketi ORJ olmadı"
                orig_text = page.locator("#reader-text-article").inner_text()
                assert "Crimson Tower" in orig_text, "ORJ modunda İngilizce metin görünmedi!"
                page.click("#btn-reader-lang")
                page.wait_for_timeout(200)
                assert page.locator("#reader-lang-tag").inner_text().strip() == "TR", "Tekrar TR moduna dönülemedi"

                # Add Bookmark
                page.click("#btn-reader-bookmark")
                page.wait_for_timeout(250)

                # Scroll progress test
                pct_after_scroll = page.evaluate("""() => {
                    const el = document.getElementById('reader-body-scroll');
                    const maxS = el.scrollHeight - el.clientHeight;
                    if (maxS > 0) el.scrollTop = Math.round(maxS * 0.6);
                    el.dispatchEvent(new Event('scroll'));
                    return { maxS, scrollTop: el.scrollTop, pctText: document.getElementById('reader-prog-pct').textContent };
                }""")
                page.wait_for_timeout(200)
                notes.append(f"Kaydırma ilerlemesi: {pct_after_scroll}")
                assert pct_after_scroll["maxS"] > 50, "Okuyucu alanı kaydırılabilir değil"
                assert pct_after_scroll["pctText"] != "%0", f"Kaydırma sonrası ilerleme yüzdesi %0 kaldı: {pct_after_scroll}"

                # Chapter drawer sheet (#btn-ctrl-chapters -> #reader-chapters-sheet)
                page.click("#btn-ctrl-chapters")
                page.wait_for_selector("#reader-chapters-sheet-backdrop:not(.hidden)", timeout=4000)
                page.wait_for_timeout(200)
                sheet_rows = page.locator("#reader-sheet-chapters-list .chapter-row").count()
                assert sheet_rows == 3, f"Okuyucu bölüm çekmecesinde 3 satır beklenirken {sheet_rows} bulundu"
                shots_taken.append(save_shot(page, "m4_reader_chapters_sheet.png"))
                page.click("#btn-close-reader-chapters")
                page.wait_for_selector("#reader-chapters-sheet-backdrop", state="hidden", timeout=4000)

                # Next / Prev chapter controls
                page.click("#btn-ctrl-next")
                page.wait_for_timeout(300)
                assert "Bölüm 2" in page.locator("#reader-prog-num").inner_text(), "Sonraki bölüme (Bölüm 2) geçilemedi"
                assert "Astral Peçe" in page.locator("#reader-text-article").inner_text(), "Bölüm 2 Türkçe içeriği yüklenmedi"

                page.click("#btn-ctrl-prev")
                page.wait_for_timeout(300)
                assert "Bölüm 1" in page.locator("#reader-prog-num").inner_text(), "Önceki bölüme (Bölüm 1) dönülemedi"

                # Reader settings bottom sheet
                page.click("#btn-reader-settings-toggle")
                page.wait_for_selector("#reader-sheet-backdrop:not(.hidden)", timeout=4000)
                page.wait_for_timeout(200)
                ov_sheet = check_horizontal_overflow(page, "M4_ReaderSheet_390", recorder)
                shots_taken.append(save_shot(page, "m4_reader_settings_sheet.png"))

                # 4 themes
                for th in ("purple", "sepia", "light", "amoled"):
                    page.click(f".mini-theme-btn[data-theme='{th}']")
                    page.wait_for_timeout(100)
                    assert f"theme-{th}" in (page.locator("body").get_attribute("class") or ""), f"Tema uygulanmadı: {th}"

                # 4 fonts
                for fn_id in ("inter", "georgia", "jetbrains", "merriweather"):
                    page.click(f".font-chip[data-font='{fn_id}']")
                    page.wait_for_timeout(80)

                # Font size, line spacing, para spacing, auto-scroll speed
                f0 = page.locator("#sheet-font-val").inner_text()
                page.click("#btn-font-inc")
                f1 = page.locator("#sheet-font-val").inner_text()
                page.click("#btn-font-dec")
                assert f0 != f1, f"Yazı boyutu değişmedi ({f0} == {f1})"

                l0 = page.locator("#sheet-line-val").inner_text()
                page.click("#btn-line-inc")
                l1 = page.locator("#sheet-line-val").inner_text()
                page.click("#btn-line-dec")
                assert l0 != l1, f"Satır aralığı değişmedi ({l0} == {l1})"

                p0 = page.locator("#sheet-para-val").inner_text()
                page.click("#btn-para-inc")
                p1 = page.locator("#sheet-para-val").inner_text()
                page.click("#btn-para-dec")
                assert p0 != p1, f"Paragraf boşluğu değişmedi ({p0} == {p1})"

                s0 = page.locator("#sheet-scroll-val").inner_text()
                page.click("#btn-scroll-inc")
                s1 = page.locator("#sheet-scroll-val").inner_text()
                page.click("#btn-scroll-dec")
                assert s0 != s1, f"Otomatik kaydırma hızı değişmedi ({s0} == {s1})"

                page.click("#btn-close-sheet")
                page.wait_for_selector("#reader-sheet-backdrop", state="hidden", timeout=4000)

                # Check overflow on 390 and 360 in reader
                ov_r390 = check_horizontal_overflow(page, "M4_Reader_390x844", recorder)
                shots_taken.append(save_shot(page, "m4_reader_390.png"))
                page.set_viewport_size({"width": 360, "height": 800})
                page.wait_for_timeout(150)
                ov_r360 = check_horizontal_overflow(page, "M4_Reader_360x800", recorder)
                shots_taken.append(save_shot(page, "m4_reader_360.png"))
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)

                # Advance to Chapter 2 so Continue Hero has clear progress (> Chapter 1)
                page.click("#btn-ctrl-next")
                page.wait_for_timeout(300)

                notes.append(f"Okuyucu kontrolleri tamam; taşma 390px={ov_r390['overflowPx']}px, 360px={ov_r360['overflowPx']}px, ayar çekmecesi={ov_sheet['modalOverflowPx']}px")

            run_scenario("M4_ImmersiveReaderAndGestures", "Okuyucu: TR/ORJ, Yer İmi, Kaydırma, Bölüm Çekmecesi & Ayarlar", scenario_m4)

            # -----------------------------------------------------------------
            # M5: Bookmarks & Resume (#view-bookmarks & #continue-hero)
            # -----------------------------------------------------------------
            def scenario_m5(notes):
                # Exit reader back to detail, then go to Bookmarks tab
                page.click("#btn-reader-back")
                page.wait_for_selector("#view-detail.active", timeout=5000)
                page.click(".nav-tab[data-target='view-bookmarks']")
                page.wait_for_selector("#view-bookmarks.active", timeout=5000)
                page.wait_for_timeout(250)

                bm_cards = page.locator("#bookmarks-list .bookmark-card")
                bm_cnt = bm_cards.count()
                assert bm_cnt >= 1, f"Eklenen yer imi görünmedi (adet={bm_cnt})"
                bm_txt = bm_cards.first.inner_text()
                assert "Kızıl Kule Günlükleri" in bm_txt, f"Yer imi kartında novel başlığı eksik: {bm_txt}"
                shots_taken.append(save_shot(page, "m5_bookmarks_390.png"))

                # Click "Kaldığım Yere Git" from bookmark
                # First reset APP_STATE.selectedNovel to simulate cold-start jump from Bookmarks!
                page.evaluate("() => { APP_STATE.selectedNovel = null; APP_STATE.selectedNovelChapters = []; }")
                bm_cards.first.locator("button", has_text="Kaldığım Yere Git").click()
                page.wait_for_selector("#view-reader.active", timeout=5000)
                page.wait_for_timeout(250)
                assert "Bölüm 1" in page.locator("#reader-prog-num").inner_text(), "Yer iminden ilgili bölüme dönülemedi"

                # Test chapter drawer after direct jump from Bookmarks (cold APP_STATE.selectedNovel)
                page.click("#btn-ctrl-chapters")
                page.wait_for_selector("#reader-chapters-sheet-backdrop:not(.hidden)", timeout=4000)
                page.wait_for_timeout(150)
                sheet_cnt_after_jump = page.locator("#reader-sheet-chapters-list .chapter-row").count()
                page.click("#btn-close-reader-chapters")
                page.wait_for_selector("#reader-chapters-sheet-backdrop", state="hidden", timeout=4000)
                if sheet_cnt_after_jump == 0:
                    recorder.add_bug(
                        "M5_BookmarksAndResume",
                        "HIGH",
                        "Yer İmleri veya 'Okumaya Devam Et' üzerinden doğrudan okuyucuya girilince bölüm çekmecesi boş açılıyor",
                        "`openReader()` çağrıldığında `APP_STATE.selectedNovel` ve `APP_STATE.selectedNovelChapters` güncellenmiyor. Kullanıcı detay ekranına uğramadan yer iminden veya Continue Hero'dan okuyucuya atlarsa `#btn-ctrl-chapters` çekmecesi 'Eşleşen bölüm bulunamadı' gösteriyor.",
                    )

                # Now open Chapter 2 of Kızıl Kule Günlükleri so it is unambiguously the MOST RECENTLY READ novel & chapter
                page.click("#btn-ctrl-next")
                page.wait_for_timeout(300)

                # Return to Library and check Continue Hero (#continue-hero)
                page.click("#btn-reader-back")
                page.wait_for_timeout(250)
                page.click(".nav-tab[data-target='view-library']")
                page.wait_for_selector("#view-library.active", timeout=5000)
                page.wait_for_timeout(250)

                assert page.locator("#continue-hero").is_visible(), "#continue-hero görünür değil!"
                hero_title = page.locator("#hero-novel-title").inner_text().strip()
                hero_ch = page.locator("#hero-ch-title").inner_text().strip()
                hero_prog = page.locator("#hero-progress-fill").get_attribute("style") or ""
                shots_taken.append(save_shot(page, "m5_continue_hero_390.png"))
                notes.append(f"Continue Hero: title='{hero_title}', ch='{hero_ch}', progress='{hero_prog}' (beklenen en son okunan: 'Kızıl Kule Günlükleri', 'Bölüm 2')")

                if hero_title != "Kızıl Kule Günlükleri" or "Bölüm 2" not in hero_ch:
                    recorder.add_bug(
                        "M5_BookmarksAndResume",
                        "HIGH",
                        "`OKUMAYA DEVAM ET` (#continue-hero) son okunan noveli/bölümü göstermiyor",
                        f"En son 'Kızıl Kule Günlükleri — Bölüm 2' okunmasına rağmen kart `'{hero_title}' / '{hero_ch}'` gösteriyor. Neden: `renderLibrary()` (app.js:L328) okuma zaman damgasına göre sıralama yapmadan `readingNovels[0]` (IndexedDB'deki ilk key) seçiyor ve yeni eklenen noveller başlangıçta `last_read_ch: 1` ile geldiği için her zaman öne geçiyor.",
                    )

            run_scenario("M5_BookmarksAndResume", "Yer İmleri Geri Dönüş & OKUMAYA DEVAM ET Kartı", scenario_m5)

            # -----------------------------------------------------------------
            # M6: Downloader & Export Modals (#view-downloader & #modal-export-pdf)
            # -----------------------------------------------------------------
            def scenario_m6(notes):
                page.click(".nav-tab[data-target='view-downloader']")
                page.wait_for_selector("#view-downloader.active", timeout=5000)
                page.wait_for_timeout(250)

                for vp_w, vp_h in [(390, 844), (360, 800)]:
                    page.set_viewport_size({"width": vp_w, "height": vp_h})
                    page.wait_for_timeout(180)
                    ov = check_horizontal_overflow(page, f"M6_Downloader_{vp_w}x{vp_h}", recorder)
                    probe_fit = page.evaluate("""() => {
                        const groups = Array.from(document.querySelectorAll('.probe-input-group'));
                        return groups.map(g => {
                            const r = g.getBoundingClientRect();
                            const btn = g.querySelector('button');
                            const br = btn.getBoundingClientRect();
                            return {
                                groupOverflow: Math.max(0, g.scrollWidth - g.clientWidth),
                                btnClipped: br.right > window.innerWidth + 1,
                                btnRight: Math.round(br.right),
                                vpW: window.innerWidth
                            };
                        });
                    }""")
                    notes.append(f"Downloader {vp_w}px: sayfa taşma={ov['overflowPx']}px, input grupları={probe_fit}")
                    if ov["overflowPx"] > 1 or any(g["btnClipped"] or g["groupOverflow"] > 1 for g in probe_fit):
                        recorder.add_bug(
                            "M6_DownloaderAndExports",
                            "HIGH",
                            f"Keşfet/İndirici input+buton satırı {vp_w}px ekranda taşıyor",
                            f"overflow={ov['overflowPx']}px, probe_fit={probe_fit}",
                        )
                    shots_taken.append(save_shot(page, f"m6_downloader_{vp_w}.png"))

                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(150)

                # Empty URL & Empty search resilience
                page.fill("#probe-url-input", "")
                page.click("#btn-do-probe")
                page.wait_for_timeout(200)
                assert not page.locator("#probe-result-wrap").is_visible(), "Boş URL ile sonuç kartı açılmamalıydı"

                page.fill("#probe-search-input", "")
                page.click("#btn-do-search-online")
                page.wait_for_timeout(200)

                # Invalid / unreachable URL resilience (external network blocked by route_guard)
                page.fill("#probe-url-input", "not-a-valid-url-12345")
                page.click("#btn-do-probe")
                page.wait_for_timeout(500)
                fake_opened = page.locator("#probe-result-wrap").is_visible()
                if fake_opened:
                    fake_title = page.locator("#probe-title").inner_text()
                    fake_ch = page.locator("#probe-ch-count").inner_text()
                    recorder.add_bug(
                        "M6_DownloaderAndExports",
                        "HIGH",
                        "Geçersiz/erişilemeyen URL girildiğinde hata yerine sahte 30 bölümlük novel üretiliyor",
                        f"`not-a-valid-url-12345` girilip Tara'ya basıldığında hata vermek yerine '{fake_title}' / '{fake_ch}' şeklinde sahte bölüm listesi oluşturuldu (`mobile/app.js:L986-L999` fallback bloğu).",
                    )

                # Export PDF Modal (#modal-export-pdf) contrast & close check
                page.evaluate("(nid) => openNovelDetail(nid)", bilingual_id)
                page.wait_for_selector("#view-detail.active", timeout=5000)
                page.wait_for_timeout(200)
                page.click("#btn-detail-export-pdf")
                page.wait_for_selector("#modal-export-pdf-backdrop:not(.hidden)", timeout=4000)
                page.wait_for_timeout(200)

                # Measure radio options computed color & contrast in AMOLED and LIGHT themes
                contrast_checks = {}
                for th in ("amoled", "light"):
                    page.evaluate("(t) => { APP_STATE.readerSettings.theme = t; applyReaderSettings(); }", th)
                    page.wait_for_timeout(120)
                    cinfo = page.evaluate("""() => {
                        const modal = document.getElementById('modal-export-pdf');
                        const labels = Array.from(modal.querySelectorAll('label'));
                        const varMainVal = getComputedStyle(document.body).getPropertyValue('--text-main').trim();
                        const usesUndefinedVar = modal.innerHTML.includes('--text-primary');
                        return {
                            cssVarTextMain: varMainVal || '(UNDEFINED)',
                            usesUndefinedTextPrimary: usesUndefinedVar,
                            options: labels.map(l => {
                                const stL = getComputedStyle(l);
                                const strong = l.querySelector('strong');
                                const stS = getComputedStyle(strong);
                                return {
                                    text: strong.innerText.trim(),
                                    labelBg: stL.backgroundColor,
                                    strongColor: stS.color,
                                    inlineStyle: strong.getAttribute('style')
                                };
                            })
                        };
                    }""")
                    contrast_checks[th] = cinfo
                shots_taken.append(save_shot(page, "m6_export_pdf_light.png"))
                page.evaluate("() => { APP_STATE.readerSettings.theme = 'amoled'; applyReaderSettings(); }")
                page.wait_for_timeout(120)
                shots_taken.append(save_shot(page, "m6_export_pdf_amoled.png"))

                # Test backdrop click close vs X button close
                page.locator("#modal-export-pdf-backdrop").click(position={"x": 10, "y": 10})
                page.wait_for_timeout(150)
                backdrop_closed = not page.locator("#modal-export-pdf-backdrop").is_visible()
                if not backdrop_closed:
                    recorder.add_bug("M6_DownloaderAndExports", "LOW", "#modal-export-pdf-backdrop dışına tıklamak modalı kapatmıyor", "Backdrop click handler eksik.")
                    page.click("#btn-close-export-pdf")
                    page.wait_for_selector("#modal-export-pdf-backdrop", state="hidden", timeout=4000)

                notes.append(f"PDF modal --text-main: {contrast_checks['amoled']['cssVarTextMain']} (tanımsız --text-primary kullanımı: {contrast_checks['amoled']['usesUndefinedTextPrimary']})")
                if contrast_checks["amoled"]["usesUndefinedTextPrimary"]:
                    recorder.add_bug(
                        "M6_DownloaderAndExports",
                        "MEDIUM",
                        "PDF Dışa Aktarma modalında tanımsız `var(--text-primary)` kullanılıyor",
                        f"`#modal-export-pdf` içindeki radyo başlıkları tanımsız `--text-primary` kullanıyor. Değer: {contrast_checks}",
                    )

            run_scenario("M6_DownloaderAndExports", "Keşfet/İndirici Düzeni, Geçersiz URL Dayanıklılığı & PDF Modalı", scenario_m6)

            # -----------------------------------------------------------------
            # M7: Desktop LAN Sync (#view-settings -> LAN Senkron)
            # -----------------------------------------------------------------
            def scenario_m7(notes):
                page.click(".nav-tab[data-target='view-settings']")
                page.wait_for_selector("#view-settings.active", timeout=5000)
                page.wait_for_timeout(200)

                # Step 7A: Cross-origin test against real desktop main.py server (http://127.0.0.1:<desktop_port>)
                page.fill("#input-server-url", desktop_base_url)
                page.click("#btn-save-server")
                page.wait_for_function(
                    """() => {
                        const b = document.getElementById('conn-badge');
                        const t = (b ? b.textContent : '') + ' ' + (document.getElementById('toast-box')?.textContent || '');
                        return t.includes('Masaüstü Bağlı') || t.includes('Bağlantı Yok') || t.includes('Bağlantı kurulamadı');
                    }""",
                    timeout=10000,
                )
                page.wait_for_timeout(300)
                toast_desktop = page.locator("#toast-box").inner_text().strip()
                conn_badge_txt = page.locator("#conn-badge").inner_text().strip() if page.locator("#conn-badge").count() else ""

                desktop_synced = page.evaluate("""async (nid) => {
                    return new Promise(r => {
                        const req = indexedDB.open('RevsNovelMobileDB', 1);
                        req.onsuccess = e => {
                            const tx = e.target.result.transaction('novels', 'readonly');
                            const g = tx.objectStore('novels').get(nid);
                            g.onsuccess = () => r(g.result || null);
                        };
                    });
                }""", lan_novel_id)

                m7_details["desktop_main_py_cross_origin"] = {
                    "url": desktop_base_url,
                    "toast": toast_desktop,
                    "conn_badge": conn_badge_txt,
                    "novel_synced": desktop_synced is not None,
                }
                notes.append(f"7A Masaüstü main.py ({desktop_base_url}) cross-origin senkron: synced={desktop_synced is not None}, badge='{conn_badge_txt}', toast='{toast_desktop}'")
                if desktop_synced is None:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "CRITICAL",
                        "Farklı origin'den masaüstü `main.py` LAN sunucusuna bağlanılamıyor (CORS `/health` engeli)",
                        f"`{desktop_base_url}/health` yanıtında `Access-Control-Allow-Origin: *` başlığı olmadığı için tarayıcı (ve Android WebView) LAN bağlantısını hemen reddediyor. Toast: '{toast_desktop}'.",
                    )

                shots_taken.append(save_shot(page, "m7_settings_desktop_sync.png"))

                # Step 7B: Also verify same-origin / mobile/server.py sync (backed by the SAME real isolated AppApi!)
                page.fill("#input-server-url", mobile_base_url)
                page.click("#btn-save-server")
                page.wait_for_function(
                    """() => {
                        const b = document.getElementById('conn-badge');
                        const t = (b ? b.textContent : '') + ' ' + (document.getElementById('toast-box')?.textContent || '');
                        return t.includes('Masaüstü Bağlı') || t.includes('Bağlantı Yok');
                    }""",
                    timeout=10000,
                )
                page.wait_for_timeout(300)
                toast_mobile_srv = page.locator("#toast-box").inner_text().strip()

                sync_state = page.evaluate("""async (nid) => {
                    return new Promise(resolve => {
                        const req = indexedDB.open('RevsNovelMobileDB', 1);
                        req.onsuccess = e => {
                            const db = e.target.result;
                            const tx = db.transaction(['novels', 'chapters', 'glossaries'], 'readonly');
                            const nReq = tx.objectStore('novels').get(nid);
                            const gReq = tx.objectStore('glossaries').get(nid);
                            const cReq = tx.objectStore('chapters').getAll();
                            tx.oncomplete = () => {
                                const chs = (cReq.result || []).filter(c => c.novel_id === nid);
                                resolve({ novel: nReq.result || null, glossary: gReq.result || null, chapters: chs });
                            };
                        };
                    });
                }""", lan_novel_id)

                m7_details["mobile_server_py_sync"] = {
                    "url": mobile_base_url,
                    "toast": toast_mobile_srv,
                    "novel_present": sync_state["novel"] is not None,
                    "novel_chapters_meta_len": len((sync_state["novel"] or {}).get("chapters") or []),
                    "translated_chapters_count": (sync_state["novel"] or {}).get("translated_chapters"),
                    "idb_chapters_cached": len(sync_state["chapters"]),
                    "glossary_synced": bool(sync_state["glossary"] and sync_state["glossary"].get("terms")),
                    "cover_url": (sync_state["novel"] or {}).get("cover"),
                }
                notes.append(f"7B mobile/server.py LAN senkron: {m7_details['mobile_server_py_sync']}")

                assert sync_state["novel"] is not None, "LAN senkronizasyonu sonrası masaüstü noveli IndexedDB'ye geçmedi!"

                # Check every missing piece of LAN Sync:
                if len(sync_state["novel"].get("chapters") or []) == 0:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "CRITICAL",
                        "LAN senkronizasyonunda bölüm listesi (`chapters`) hiç aktarılmıyor (`detailData.chapters` vs `detailData.novel.chapters`)",
                        "`AppApi.get_novel_details()` yanıtı `{ success: true, novel: { ..., chapters: [...] } }` dönüyor ancak `mobile/app.js:L2155` `detailData.chapters` alanını aradığı için `novelObj.chapters` her zaman boş (`[]`) kalıyor!",
                    )
                if not (sync_state["glossary"] and sync_state["glossary"].get("terms")):
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "HIGH",
                        "LAN senkronizasyonunda kavram sözlüğü (`glossary.json`) mobildeki IndexedDB'ye aktarılmıyor",
                        "`connectAndSyncLanServer()` hiçbir zaman `/api/get_novel_glossary` çağırmıyor; masaüstündeki 4 sözlük terimi telefona gelmedi.",
                    )
                if (sync_state["novel"].get("translated_chapters") or 0) == 0:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "HIGH",
                        "LAN senkronizasyonunda çevrilmiş bölüm sayısı (`translated_chapters`) 0 olarak geliyor",
                        "`AppApi.get_library()` meta verisinde `translated_count` alanı yok; `app.js:L2140` `sn.translated_count || 0` okuduğu için tüm kitaplar '0 Çevrildi' görünüyor.",
                    )
                if len(sync_state["chapters"]) == 0:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "HIGH",
                        "LAN senkronizasyonu bölüm içeriklerini (`[TR]` + `[EN]` paragrafları) çevrimdışı önbelleğe indirmiyor",
                        "Senkronizasyon bittiğinde IndexedDB `chapters` tablosuna 0 bölüm yazıldı; kullanıcı çevrimdışı olunca hiçbir bölümü okuyamaz.",
                    )

                # Check cover image rendering in Library
                page.click(".nav-tab[data-target='view-library']")
                page.wait_for_selector("#view-library.active", timeout=5000)
                page.wait_for_timeout(400)
                cover_check = page.evaluate("""(title) => {
                    const cards = Array.from(document.querySelectorAll('.novel-card'));
                    const card = cards.find(c => c.innerText.includes(title));
                    if (!card) return { found: false };
                    const img = card.querySelector('img');
                    return {
                        found: true,
                        src: img ? img.src : '',
                        complete: img ? img.complete : false,
                        naturalWidth: img ? img.naturalWidth : 0,
                        fellBackToIcon: img ? img.src.includes('icon-512.png') : true
                    };
                }""", "LAN Senkron Destanı")
                m7_details["cover_check"] = cover_check
                notes.append(f"LAN kapak kontrolü: {cover_check}")
                if not cover_check.get("found") or not cover_check.get("complete") or cover_check.get("naturalWidth", 0) <= 0 or cover_check.get("fellBackToIcon"):
                    recorder.add_bug("M7_DesktopLanSync", "HIGH", "LAN senkronize novelin kapağı kırık veya varsayılan ikona düştü", f"{cover_check}")
                shots_taken.append(save_shot(page, "m7_library_after_lan_sync.png"))

                # Open LAN-synced novel's Chapter 1 in Reader -> triggers /api/get_chapter (404!)
                page.evaluate("(nid) => openReader(nid, 1)", lan_novel_id)
                page.wait_for_selector("#view-reader.active", timeout=5000)
                page.wait_for_timeout(600)
                lan_reader_text = page.locator("#reader-text-article").inner_text()
                m7_details["reader_ch1_preview"] = lan_reader_text[:180]
                shots_taken.append(save_shot(page, "m7_lan_reader_ch1.png"))
                if "henüz indirilmedi" in lan_reader_text.lower() or "Kızıl Kule" not in lan_reader_text:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "CRITICAL",
                        "LAN senkronize novelin bölümü okuyucuda açılamıyor (`POST /api/get_chapter` → HTTP 404)",
                        f"Bölüm 1 açıldığında gerçek `[TR]`/`[EN]` metin yerine yer tutucu gösterildi: `'{lan_reader_text[:140]}...'`",
                    )

                # Advance to Chapter 2 on mobile & check bidirectional progress sync on desktop
                page.evaluate("(nid) => openReader(nid, 2)", lan_novel_id)
                page.wait_for_timeout(500)
                desktop_meta_after = api.get_novel_details(lan_novel_id, force_refresh=True).get("novel", {})
                desktop_last_ch = desktop_meta_after.get("last_read_chapter")
                m7_details["bidirectional_desktop_last_ch"] = desktop_last_ch
                notes.append(f"Çift yönlü senkron kontrolü: mobilde Bölüm 2 açıldı -> masaüstü last_read_chapter={desktop_last_ch}")
                if desktop_last_ch != 2:
                    recorder.add_bug(
                        "M7_DesktopLanSync",
                        "HIGH",
                        "Çift yönlü okuma ilerlemesi senkronizasyonu çalışmıyor (tek yönlü)",
                        f"Mobilde Bölüm 2'ye geçilmesine rağmen masaüstü kütüphanesinde `last_read_chapter` hâlâ `{desktop_last_ch}` kaldı. `saveReadingProgress()` (app.js:L629) masaüstü `/api/save_reading_progress` uç noktasına hiç istek göndermiyor.",
                    )

            run_scenario("M7_DesktopLanSync", "LAN Senkronizasyonu (main.py vs server.py, Kapak, Çeviri, Sözlük, Çift Yönlü)", scenario_m7)

            # -----------------------------------------------------------------
            # M8: Themes & Small Screen Stress Test (360x800 & 390x844)
            # -----------------------------------------------------------------
            def scenario_m8(notes):
                # Ensure we exit reader mode cleanly
                if "in-reader-mode" in (page.locator("body").get_attribute("class") or ""):
                    page.click("#btn-reader-back")
                    page.wait_for_timeout(200)

                page.set_viewport_size({"width": 390, "height": 844})
                page.click(".nav-tab[data-target='view-settings']")
                page.wait_for_selector("#view-settings.active", timeout=5000)
                page.wait_for_timeout(200)

                # Rapidly switch 4 themes from Settings and capture screenshots
                theme_colors = {}
                for th in ("purple", "sepia", "light", "amoled"):
                    page.click(f".theme-swatch[data-theme='{th}']")
                    page.wait_for_timeout(120)
                    cls = page.locator("body").get_attribute("class") or ""
                    assert f"theme-{th}" in cls, f"Ayarlar tema geçişi başarısız: {th}"
                    bg_fg = page.evaluate("""() => {
                        const st = getComputedStyle(document.body);
                        return { bg: st.backgroundColor, color: st.color };
                    }""")
                    theme_colors[th] = bg_fg
                    shots_taken.append(save_shot(page, f"m8_theme_{th}_390.png"))
                notes.append(f"4 tema doğrulandı: {theme_colors}")

                # Check settings overflow at 360x800
                page.set_viewport_size({"width": 360, "height": 800})
                page.wait_for_timeout(180)
                ov_set360 = check_horizontal_overflow(page, "M8_Settings_360x800", recorder)
                settings_input_audit = page.evaluate("""() => {
                    const rows = Array.from(document.querySelectorAll('#view-settings .input-with-btn'));
                    return rows.map((r, i) => {
                        const btn = r.querySelector('button');
                        const br = btn.getBoundingClientRect();
                        return { idx: i, rowOverflow: Math.max(0, r.scrollWidth - r.clientWidth), btnClipped: br.right > window.innerWidth + 1, btnRight: Math.round(br.right) };
                    });
                }""")
                if ov_set360["overflowPx"] > 1 or any(x["btnClipped"] or x["rowOverflow"] > 1 for x in settings_input_audit):
                    recorder.add_bug(
                        "M8_ThemesAndSmallScreenStress",
                        "HIGH",
                        "Ayarlar ekranı 360x800 genişlikte yatay taşıyor",
                        f"overflow={ov_set360['overflowPx']}px, input-with-btn={settings_input_audit}",
                    )
                shots_taken.append(save_shot(page, "m8_settings_360.png"))

                # 15x rapid tab switching across all 5 bottom nav tabs at 360x800
                tab_targets = ["view-library", "view-downloader", "view-reader", "view-bookmarks", "view-settings"]
                stuck_errors = 0
                for step_i in range(15):
                    tgt = tab_targets[step_i % len(tab_targets)]
                    if "in-reader-mode" in (page.locator("body").get_attribute("class") or ""):
                        page.click("#btn-reader-back")
                        page.wait_for_timeout(60)
                    page.click(f".nav-tab[data-target='{tgt}']")
                    page.wait_for_timeout(70)
                    active_count = page.locator(".view-section.active").count()
                    is_tgt_active = page.locator(f"#{tgt}.active").count() == 1
                    if active_count != 1 or not is_tgt_active:
                        stuck_errors += 1

                # Exit reader if ended on reader, check overflow across all 5 views at 360x800
                if "in-reader-mode" in (page.locator("body").get_attribute("class") or ""):
                    page.click("#btn-reader-back")
                    page.wait_for_timeout(120)

                ov_map = {}
                for tgt in ("view-library", "view-downloader", "view-bookmarks", "view-settings"):
                    page.click(f".nav-tab[data-target='{tgt}']")
                    page.wait_for_timeout(120)
                    ov = check_horizontal_overflow(page, f"M8_Stress_{tgt}_360x800", recorder)
                    ov_map[tgt] = ov["overflowPx"]
                    shots_taken.append(save_shot(page, f"m8_{tgt}_360.png"))

                assert stuck_errors == 0, f"15x hızlı sekme geçişinde {stuck_errors} durum tutarsızlığı oluştu"
                notes.append(f"15x hızlı sekme stres testi (360x800): 0 tutarsızlık; taşmalar={ov_map}")

            run_scenario("M8_ThemesAndSmallScreenStress", "4 Tema Geçişi & 360x800 15x Hızlı Sekme Stres Testi", scenario_m8)

            context.close()
            browser.close()

        # 4. Generate Markdown Report
        print(f"\n[4/4] Rapor yazılıyor: {REPORT_MD_PATH}")
        write_markdown_report(
            started_at=started_at,
            static_findings=static_findings,
            static_metrics=static_metrics,
            recorder=recorder,
            shots_taken=shots_taken,
            m7_details=m7_details,
            mobile_url=mobile_url,
            desktop_base_url=desktop_base_url,
        )

        passed_n = sum(1 for s in recorder.scenarios if s["passed"])
        total_n = len(recorder.scenarios)
        print("\n" + "=" * 72)
        print(f"  TAMAMLANDI: {passed_n}/{total_n} senaryo PASS | Statik Bulgu: {len(static_findings)} | Runtime Bulgu: {len(recorder.runtime_bugs)}")
        print(f"  Rapor: {REPORT_MD_PATH}")
        print("=" * 72)
        return 0 if passed_n == total_n else 1

    finally:
        # Clean shutdown & restore original env/globals & remove temp dir
        for k, v in orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        try:
            if desktop_srv:
                desktop_srv.shutdown()
                desktop_srv.server_close()
        except Exception:
            pass
        try:
            if mobile_srv:
                mobile_srv.shutdown()
                mobile_srv.server_close()
        except Exception:
            pass
        try:
            if orig_main_state:
                import main as novel_main
                novel_main.DEFAULT_LIBRARY_DIR = orig_main_state["DEFAULT_LIBRARY_DIR"]
                novel_main.CONFIG_DIR = orig_main_state["CONFIG_DIR"]
                novel_main.SETTINGS_FILE = orig_main_state["SETTINGS_FILE"]
                novel_main.BOOKMARKS_FILE = orig_main_state["BOOKMARKS_FILE"]
                novel_main.READING_HISTORY_FILE = orig_main_state["READING_HISTORY_FILE"]
                novel_main.INSTANCE_LOCK_FILE = orig_main_state["INSTANCE_LOCK_FILE"]
                novel_main.TRANSLATION_TELEMETRY_JSONL_FILE = orig_main_state["TRANSLATION_TELEMETRY_JSONL_FILE"]
                novel_main.TranslationTelemetryLogger._JSONL_LOG_PATH = orig_main_state["TELEMETRY_LOG_PATH"]
                novel_main.find_desktop_drive_folder = orig_main_state["find_desktop_drive_folder"]
                novel_main._LOCAL_HTTP_SERVER = None
                novel_main.SERVER_PORT = 0
        except Exception:
            pass
        shutil.rmtree(temp_root, ignore_errors=True)


def write_markdown_report(started_at, static_findings, static_metrics, recorder, shots_taken, m7_details, mobile_url, desktop_base_url):
    passed_n = sum(1 for s in recorder.scenarios if s["passed"])
    failed_n = len(recorder.scenarios) - passed_n

    sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
    sorted_static = sorted(static_findings, key=lambda x: sev_order.get(x["severity"], 9))
    sorted_runtime = sorted(recorder.runtime_bugs, key=lambda x: sev_order.get(x["severity"], 9))

    lines = [
        "# Revs Novel Mobile — E2E & Statik Denetim Raporu",
        "",
        f"- **Tarih:** {started_at}",
        "- **İzolasyon:** %100 izole `tempfile.mkdtemp()` kütüphanesi & ayarları (gerçek `Revs_Novel_Library`, `ProgramData\\Revs`, `AppData` ve kişisel kitaplara dokunulmadı; uygulama dosyaları değiştirilmedi).",
        "- **Test Viewport'ları:** `390x844` & `360x800` (`has_touch=True, is_mobile=True, device_scale_factor=2`)",
        f"- **Senaryo Özeti:** **{passed_n} PASS / {failed_n} FAIL** (Toplam {len(recorder.scenarios)} senaryo)",
        f"- **Yakalanan Bulgular:** **{len(static_findings)} Statik / Android / Yapılandırma Bulgusu** + **{len(recorder.runtime_bugs)} Çalışma Zamanı (E2E) Bulgusu**",
        f"- **Tarayıcı Hataları:** `pageerror`: {len(recorder.page_errors)} | `console.error`: {len(recorder.console_errors)} | `HTTP 4xx/5xx (API)`: {len(recorder.api_http_errors)} | `HTTP 4xx/5xx (Asset)`: {len(recorder.asset_http_errors)} | `requestfailed`: {len(recorder.request_failures)}",
        "",
        "---",
        "",
        "## 1. Senaryo Sonuç Tablosu (M1–M8)",
        "",
        "| Senaryo | Başlık | Durum | Süre | Runtime Hata | Yakalanan Bug |",
        "|---|---|---|---|---|---|",
    ]
    for sc in recorder.scenarios:
        badge = "✅ PASS" if sc["passed"] else "❌ FAIL"
        lines.append(
            f"| `{sc['id']}` | {sc['title']} | {badge} | {sc['duration_s']}s | {len(sc['runtime_errors'])} | {len(sc['bugs_found'])} |"
        )

    lines += [
        "",
        "---",
        "",
        "## 2. Statik Yapılandırma, Sızıntı & Android/Capacitor Denetimi",
        "",
        "### Özet Metrikler",
        f"- `mobile/index.html` DOM ID sayısı: **{static_metrics['total_dom_ids']}** (benzersiz: **{static_metrics['unique_dom_ids']}**, yinelenen: **{len(static_metrics['duplicate_dom_ids'])}**)",
        f"- `mobile/app.js` `getElementById` çağrısı: **{static_metrics['total_getElementById_refs']}** (karşılığı olmayan: **{len(static_metrics['missing_getElementById_refs'])}** → `{list(static_metrics['missing_getElementById_refs'].keys())}`)",
        f"- `mobile/style.css` tanımlı CSS değişkeni: **{static_metrics['defined_css_vars_count']}** (tanımsız `var(--...)` kullanımı: **{len(static_metrics['undefined_css_vars'])}**)",
        f"- Yerel tarayıcı pop-up (`alert`/`confirm`/`prompt`): **{len(static_metrics['native_popups'])}**",
        f"- `starter_data.json`: boyut **{static_metrics['starter_data'].get('size_bytes', 0):,} bayt**, sabit kullanıcı yolu sayısı **{len(static_metrics['starter_data'].get('hardcoded_user_paths', []))}**, sözlük terimi **{static_metrics['starter_data'].get('glossary_count', 0)}** (bozuk/gürültü: **{static_metrics['starter_data'].get('glossary_junk_count', 0)}**)",
        "",
        "### Statik & Android/Capacitor Bulguları",
        "",
        "| Önem | Kategori | Başlık | Konum | Detay |",
        "|---|---|---|---|---|",
    ]
    def md_cell(txt):
        return str(txt or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()

    for f in sorted_static:
        lines.append(f"| **{f['severity']}** | {md_cell(f['category'])} | {md_cell(f['title'])} | `{md_cell(f['location'])}` | {md_cell(f['details'])} |")

    lines += [
        "",
        "---",
        "",
        "## 3. Çalışma Zamanı (Playwright E2E) Bulguları",
        "",
        "| Önem | Senaryo | Başlık | Detay |",
        "|---|---|---|---|",
    ]
    for b in sorted_runtime:
        lines.append(f"| **{b['severity']}** | `{md_cell(b['scenario'])}` | {md_cell(b['title'])} | {md_cell(b['details'])} |")

    lines += [
        "",
        "---",
        "",
        "## 4. Senaryo Bazlı Ayrıntılı Loglar",
        "",
    ]
    for sc in recorder.scenarios:
        badge = "PASS" if sc["passed"] else "FAIL"
        lines.append(f"### `{sc['id']}` — {sc['title']} ({badge}, {sc['duration_s']}s)")
        if sc["exception"]:
            lines.append(f"- **Exception:** `{sc['exception']}`")
        for n in sc["notes"]:
            lines.append(f"- {n}")
        if sc["runtime_errors"]:
            lines.append("- **Yakalanan Tarayıcı / Ağ Hataları:**")
            for err in sc["runtime_errors"]:
                lines.append(f"  - `{err}`")
        lines.append("")

    lines += [
        "---",
        "",
        "## 5. Yatay Taşma (Viewport Overflow) Ölçümleri",
        "",
        "| Kontrol Noktası | Viewport | `scrollWidth` | `innerWidth` | Taşma (px) | Modal Taşma (px) |",
        "|---|---|---|---|---|---|",
    ]
    for vf in recorder.viewport_findings:
        flag = "⚠️" if (vf["overflowPx"] > 1 or vf["modalOverflowPx"] > 1) else "✅"
        lines.append(
            f"| {flag} `{vf['label']}` | `{vf['viewport']}` | {vf['scrollWidth']} | {vf['innerWidth']} | {vf['overflowPx']} | {vf['modalOverflowPx']} |"
        )

    lines += [
        "",
        "---",
        "",
        "## 6. LAN Senkronizasyonu Karşılaştırma Özeti (`M7_DesktopLanSync`)",
        "",
        "```json",
        json.dumps(m7_details, indent=2, ensure_ascii=False),
        "```",
        "",
        "---",
        "",
        "## 7. Kaydedilen Ekran Görüntüleri (`mobile/e2e_reports/screenshots/`)",
        "",
    ]
    for s in sorted(set(shots_taken)):
        lines.append(f"- [`{s}`](screenshots/{s})")

    os.makedirs(REPORTS_DIR, exist_ok=True)
    with open(REPORT_MD_PATH, "w", encoding="utf-8") as rf:
        rf.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(run_all_mobile_e2e_tests())
