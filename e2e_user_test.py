# -*- coding: utf-8 -*-
"""
Revs Novel Studio v0.9 — Gerçek Tarayıcı (Playwright) Son Kullanıcı E2E Test Paketi
==================================================================================
Gerçek kütüphaneye, Drive'a, AppData'ya ve Gemini API kotasına KESİNLİKLE dokunmadan,
tamamen izole geçici bir dizinde yerel HTTP sunucusunu ayağa kaldırır ve gerçek
Chromium tıklamalarıyla tüm temel son kullanıcı akışlarını denetler.

Çalıştırma:
    python e2e_user_test.py
"""
import os
import re
import sys
import json
import time
import shutil
import tempfile
import traceback
from datetime import datetime

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

REPORTS_DIR = os.path.join(APP_DIR, "e2e_reports")
SCREENSHOTS_DIR = os.path.join(REPORTS_DIR, "screenshots")
REPORT_MD_PATH = os.path.join(REPORTS_DIR, "report.md")


def ensure_report_dirs():
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    for fn in os.listdir(SCREENSHOTS_DIR):
        if fn.lower().endswith(".png"):
            try:
                os.remove(os.path.join(SCREENSHOTS_DIR, fn))
            except Exception:
                pass


class ScenarioRecorder:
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
        failure = req.failure
        is_api = "/api/" in url
        self.request_failures.append({
            "scenario": self.current_scenario,
            "url": url,
            "method": req.method,
            "failure": str(failure),
            "is_api": is_api,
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
            if "/api/" in url:
                self.api_http_errors.append(entry)
            else:
                self.asset_http_errors.append(entry)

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
                errs.append(f"[API HTTP {e['status']}] {e['method']} {e['url']}")
        for e in self.request_failures:
            if e["scenario"] == scenario_name and e["is_api"]:
                errs.append(f"[API requestfailed] {e['method']} {e['url']} ({e['failure']})")
        return errs


def check_horizontal_overflow(page, label, recorder):
    info = page.evaluate("""() => {
        const doc = document.documentElement;
        const body = document.body;
        const vpW = window.innerWidth;
        const vpH = window.innerHeight;
        const scrollW = Math.max(doc ? doc.scrollWidth : 0, body ? body.scrollWidth : 0);
        const culprits = [];
        if (scrollW > vpW + 1) {
            const els = document.querySelectorAll('body *');
            for (const el of els) {
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden') continue;
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.height > 0 && r.right > vpW + 2) {
                    culprits.push({
                        tag: el.tagName.toLowerCase(),
                        id: el.id || '',
                        cls: (typeof el.className === 'string' ? el.className : '').slice(0, 60),
                        right: Math.round(r.right),
                        vpW
                    });
                    if (culprits.length >= 8) break;
                }
            }
        }
        return { vpW, vpH, scrollW, overflowPx: Math.max(0, scrollW - vpW), culprits };
    }""")
    finding = {
        "label": label,
        "viewport": f"{info['vpW']}x{info['vpH']}",
        "scrollWidth": info["scrollW"],
        "innerWidth": info["vpW"],
        "overflowPx": info["overflowPx"],
        "culprits": info["culprits"],
    }
    recorder.viewport_findings.append(finding)
    return finding


def check_element_hit_test(page, selector):
    """Gerçek tıklama koordinatında başka katman (overlay/z-index) elemanı örtüyor mu kontrol eder."""
    return page.evaluate("""(sel) => {
        const el = document.querySelector(sel);
        if (!el) return { found: false, ok: false, reason: 'not_found' };
        const st = window.getComputedStyle(el);
        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) {
            return { found: true, ok: false, reason: 'hidden_style' };
        }
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) {
            return { found: true, ok: false, reason: 'zero_rect' };
        }
        const cx = r.left + r.width / 2;
        const cy = r.top + r.height / 2;
        if (cx < 0 || cy < 0 || cx > window.innerWidth || cy > window.innerHeight) {
            return { found: true, ok: false, reason: 'offscreen', rect: { l: r.left, t: r.top, r: r.right, b: r.bottom } };
        }
        const topEl = document.elementFromPoint(cx, cy);
        const ok = Boolean(topEl && (topEl === el || el.contains(topEl) || topEl.contains(el)));
        return {
            found: true,
            ok,
            reason: ok ? 'clickable' : 'intercepted',
            topTag: topEl ? topEl.tagName.toLowerCase() : null,
            topId: topEl ? (topEl.id || '') : null,
            topCls: topEl && typeof topEl.className === 'string' ? topEl.className.slice(0, 60) : null
        };
    }""", selector)


def save_shot(page, filename):
    path = os.path.join(SCREENSHOTS_DIR, filename)
    try:
        page.screenshot(path=path, full_page=False)
    except Exception:
        pass
    return path


def set_range_value(page, selector, val):
    page.locator(selector).evaluate("""(el, v) => {
        el.value = String(v);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
    }""", val)


def run_all_e2e_tests():
    ensure_report_dirs()

    # 1. İzolasyon: Gerçek AppData, Drive ve kütüphaneye dokunmadan geçici ortam hazırla
    temp_root = tempfile.mkdtemp(prefix="revs_novel_e2e_")
    custom_lib_dir = os.path.join(temp_root, "Revs_Novel_Library")
    temp_cfg_dir = os.path.join(temp_root, "config")
    os.makedirs(custom_lib_dir, exist_ok=True)
    os.makedirs(temp_cfg_dir, exist_ok=True)

    import main as novel_main

    orig_state = {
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

    server_port = 0
    api = None
    recorder = None
    test_novel_id = None
    test_novel_renamed_title = "E2E Gölge Günlükleri (Güncel)"
    shots_taken = []

    try:
        novel_main.DEFAULT_LIBRARY_DIR = custom_lib_dir
        novel_main.CONFIG_DIR = temp_cfg_dir
        novel_main.SETTINGS_FILE = os.path.join(temp_root, "settings.json")
        novel_main.BOOKMARKS_FILE = os.path.join(temp_root, "bookmarks.json")
        novel_main.READING_HISTORY_FILE = os.path.join(temp_root, "reading_history.json")
        novel_main.INSTANCE_LOCK_FILE = os.path.join(temp_root, "instance.json")
        novel_main.TRANSLATION_TELEMETRY_JSONL_FILE = os.path.join(temp_root, "translation_telemetry.jsonl")
        novel_main.TranslationTelemetryLogger._JSONL_LOG_PATH = novel_main.TRANSLATION_TELEMETRY_JSONL_FILE
        novel_main.find_desktop_drive_folder = lambda: ""

        # AppApi oluşturulmadan önce güvenli, çevrimdışı ve kotasız ayarları yaz
        isolated_settings = {
            "library_dir": custom_lib_dir,
            "desktop_drive_dir": "",
            "auto_sync_desktop_drive": False,
            "gemini_api_key": "",
            "use_gemini_cli": False,
            "discord_enabled": False,
            "auto_translate_on_download": "none",
            "allow_fallback_translate": False,
            "language": "tr",
            "translation_target_lang": "Türkçe",
            "theme": "purple",
            "bg_style": "aurora",
            "reader_theme": "app-theme",
            "reader_font_family": "georgia",
            "reader_font_size": 19,
            "reader_line_height": 1.85,
            "reader_max_width": 780,
            "reader_text_align": "left",
        }
        with open(novel_main.SETTINGS_FILE, "w", encoding="utf-8") as sf:
            json.dump(isolated_settings, sf, indent=2, ensure_ascii=False)

        api = novel_main.AppApi()
        api.save_settings(isolated_settings)
        api._ensure_starter_sample_novels()
        server_port = novel_main.start_local_server()
        assert server_port > 0, "Yerel HTTP sunucusu başlatılamadı!"

        base_url = f"http://127.0.0.1:{server_port}/web/index.html"
        print(f"[E2E] İzole sunucu hazır: {base_url}")
        print(f"[E2E] Geçici kütüphane: {custom_lib_dir}")

        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()
            page.set_default_timeout(12000)
            recorder = ScenarioRecorder(page)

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
                    notes.append("Exception traceback:\n" + "\n".join(tb_last))
                    shots_taken.append(save_shot(page, f"fail_{sc_id}.png"))

                runtime_errs = recorder.errors_for_scenario(sc_id)
                passed = (exc_msg is None) and (len(runtime_errs) == 0)
                dur = time.time() - t0
                recorder.scenarios.append({
                    "id": sc_id,
                    "title": sc_title,
                    "passed": passed,
                    "duration_s": round(dur, 2),
                    "exception": exc_msg,
                    "runtime_errors": runtime_errs,
                    "notes": notes,
                })
                status_str = "PASS" if passed else "FAIL"
                print(f"[{status_str}] {sc_id} — {sc_title} ({dur:.2f}s)")
                if exc_msg:
                    print(f"    -> Hata: {exc_msg}")
                for re_err in runtime_errs:
                    print(f"    -> Runtime: {re_err}")

            # -----------------------------------------------------------------
            # SENARYO 1: Açılış & Kütüphane (#tab-kutuphane)
            # -----------------------------------------------------------------
            def scenario_1_library(notes):
                page.goto(base_url, wait_until="domcontentloaded")
                page.wait_for_selector("#library-novels-container .novel-card, #library-novels-container .novel-list-row", timeout=10000)
                page.wait_for_timeout(400)

                ov_1280 = check_horizontal_overflow(page, "S1_Library_Grid_1280", recorder)
                notes.append(f"1280x800 yatay taşma: {ov_1280['overflowPx']}px")
                shots_taken.append(save_shot(page, "01_library_grid_1280.png"))

                cards_count = page.locator("#library-novels-container > *").count()
                assert cards_count >= 1, f"Başlangıç novelleri yüklenmedi (adet={cards_count})"
                # Kütüphanem üst barı sadeleştirme doğrulaması: yalnızca 2 buton (Novel Ekle + Yenile)
                lib_header_btns = page.locator("#lib-grid-screen .header-actions > button").count()
                assert lib_header_btns == 2, f"Kütüphanem üst barında 2 buton beklenirken {lib_header_btns} bulundu"
                for removed_id in ("#btn-import-pdf-novel", "#btn-import-package-novel", "#btn-import-txt-novel", "#btn-go-downloader-from-lib"):
                    assert page.locator(removed_id).count() == 0, f"Kaldırılan buton hâlâ DOM'da: {removed_id}"
                notes.append(f"İlk yüklenen örnek novel sayısı: {cards_count} | Kütüphane üst bar: {lib_header_btns} buton")

                # Liste ve Kart görünümü geçişleri
                page.click("#btn-view-list")
                page.wait_for_timeout(250)
                list_cls = page.locator("#library-novels-container").get_attribute("class") or ""
                assert "list" in list_cls.lower() or page.locator("#btn-view-list.active").count() == 1, "Liste görünümü aktif olmadı"
                shots_taken.append(save_shot(page, "01_library_list_1280.png"))
                ov_list = check_horizontal_overflow(page, "S1_Library_List_1280", recorder)
                notes.append(f"Liste görünümü taşma: {ov_list['overflowPx']}px")

                page.click("#btn-view-grid")
                page.wait_for_timeout(200)
                assert page.locator("#btn-view-grid.active").count() == 1, "Kart görünümüne geri dönülemedi"

                # Kategori pill'lerinin tamamına sırayla tıkla
                pills = page.locator("#lib-category-pills .filter-pill")
                pill_count = pills.count()
                assert pill_count >= 4, f"Beklenen kategori pill sayısı eksik ({pill_count})"
                for i in range(pill_count):
                    pill = pills.nth(i)
                    pill.click()
                    page.wait_for_timeout(120)
                    assert "active" in (pill.get_attribute("class") or ""), f"Kategori pill #{i} active olmadı"
                # Tekrar "Tümü" seç
                pills.first.click()
                page.wait_for_timeout(150)

                # Arama kutusu testi (var olan & var olmayan kelime)
                first_title = page.locator("#library-novels-container .novel-card-title, #library-novels-container .nc-title, #library-novels-container h3, #library-novels-container h4").first.inner_text().strip()
                search_token = first_title.split()[0] if first_title else "Kül"
                page.fill("#inp-lib-search", search_token)
                page.wait_for_timeout(200)
                found_count = page.locator("#library-novels-container .novel-card").count()
                assert found_count >= 1, f"Var olan kelime ('{search_token}') aramasında sonuç çıkmadı"

                page.fill("#inp-lib-search", "ZZZZ_OLMAYAN_KITAP_99999")
                page.wait_for_timeout(200)
                zero_cards = page.locator("#library-novels-container .novel-card").count()
                assert zero_cards == 0, f"Var olmayan kelime aramasında {zero_cards} kart kaldı"

                page.fill("#inp-lib-search", "")
                page.wait_for_timeout(200)
                restored_count = page.locator("#library-novels-container .novel-card").count()
                assert restored_count == cards_count, f"Arama temizlenince kart sayısı dönmedi ({restored_count} != {cards_count})"
                notes.append(f"Arama/filtreleme doğrulandı ('{search_token}' -> {found_count}, olmayan -> 0, temizle -> {restored_count})")

            run_scenario("S1_Library", "Açılış & Kütüphane (#tab-kutuphane)", scenario_1_library)

            # -----------------------------------------------------------------
            # SENARYO 2: Novel Oluşturma, İsim Düzenleme & Bölüm CRUD (Modallar)
            # -----------------------------------------------------------------
            def scenario_2_novel_crud(notes):
                nonlocal test_novel_id
                page.click("#btn-open-custom-novel-modal")
                page.wait_for_selector("#modal-custom-novel:not(.hidden)", timeout=5000)
                hit_create_btn = check_element_hit_test(page, "#btn-mdl-create-novel")
                assert hit_create_btn["ok"], f"Yeni novel oluştur butonu tıklanamıyor: {hit_create_btn}"

                page.fill("#mdl-nov-title", "E2E Gölge Günlükleri")
                page.fill("#mdl-nov-author", "Test Yazarı")
                page.fill("#mdl-nov-syn", "Playwright E2E testi için oluşturulmuş geçici roman özeti.")
                page.click("#btn-mdl-create-novel")

                page.wait_for_selector("#lib-novel-detail-screen.active", timeout=8000)
                page.wait_for_timeout(350)
                title_now = page.locator("#detail-novel-title").inner_text().strip()
                assert "E2E Gölge Günlükleri" in title_now, f"Detay ekranı başlığı eşleşmedi: {title_now}"
                notes.append(f"Yeni novel oluşturuldu ve detay ekranı açıldı: '{title_now}'")

                # İsim düzenleme
                page.click("#btn-detail-rename-novel")
                page.wait_for_selector("#modal-custom-novel:not(.hidden)", timeout=5000)
                page.fill("#mdl-nov-title", test_novel_renamed_title)
                page.click("#btn-mdl-save-rename")
                page.wait_for_selector("#modal-custom-novel.hidden", state="attached", timeout=6000)
                page.wait_for_timeout(400)
                renamed_now = page.locator("#detail-novel-title").inner_text().strip()
                assert renamed_now == test_novel_renamed_title, f"Başlık güncellenmedi: '{renamed_now}' != '{test_novel_renamed_title}'"
                notes.append(f"Novel adı başarıyla güncellendi: '{renamed_now}'")

                # Yeni oluşturulan novel'ın gerçek ID'sini state üzerinden oku
                test_novel_id = page.evaluate("() => window.state?.selectedNovel?.id || (typeof state !== 'undefined' && state.selectedNovel ? state.selectedNovel.id : null)")
                if not test_novel_id:
                    lib_res = api.get_library()
                    for nv in lib_res.get("novels", []):
                        if nv.get("title") == test_novel_renamed_title:
                            test_novel_id = nv["id"]
                            break
                assert test_novel_id, "Yeni oluşturulan test novel'ın ID'si bulunamadı"
                notes.append(f"Test novel ID: {test_novel_id}")

                # Bölüm 1 ve Bölüm 2 ekle (okuyucu + QA senaryoları için zengin uzunlukta içerik)
                ch1_text = "\n\n".join([
                    "Mister K spoke slowly in the dim cathedral while the Sequence 5 Beyonders listened in silence.",
                    "The mist rolled across the cobblestone street as cold wind rattled the iron lantern above the doorway.",
                    "Every shadow seemed to hide an ancient whisper from the forgotten fourth epoch of the northern continent.",
                    "He turned the brass key twice and stepped into the archive filled with leather-bound journals and dust.",
                    "None of the scholars dared to open the sealed ledger before midnight because of the old warning.",
                    "A faint crimson glow reflected off the tall glass windows overlooking the quiet harbor below.",
                    "Steps echoed along the marble corridor, growing steadier with each passing second of the long night.",
                    "By dawn, the secret covenant would either be restored or lost forever beneath the rising tide."
                ])
                ch2_text = "\n\n".join([
                    "Walking down the dark street, he noticed a strange inscription carved into the weathered stone wall.",
                    "Raindrops tapped rhythmically against his coat as he paused beside the quiet bridge over the canal.",
                    "Lantern light flickered through the fog, illuminating rows of locked merchant stalls along the square.",
                    "He checked his pocket watch and realized the midnight bell was less than five minutes away.",
                    "Somewhere behind the clocktower, a raven cried out and vanished into the low clouds above the roofs.",
                    "Pulling his collar higher against the chill, he continued toward the meeting house at the edge of town."
                ])

                # 1. bölümü gerçek modal tıklamasıyla ekle
                page.click("#btn-detail-add-chapter")
                page.wait_for_selector("#modal-custom-novel:not(.hidden)", timeout=5000)
                page.fill("#mdl-ch-num", "1")
                page.fill("#mdl-ch-title", "Bölüm 1: Sisin Ardındaki Sır")
                page.fill("#mdl-ch-content", ch1_text)
                page.click("#btn-mdl-save-chapter")
                page.wait_for_selector("#modal-custom-novel.hidden", state="attached", timeout=6000)
                page.wait_for_timeout(350)

                # 2. bölümü de gerçek modal tıklamasıyla ekle (Okuyucu prev/next ve QA L2 için)
                page.click("#btn-detail-add-chapter")
                page.wait_for_selector("#modal-custom-novel:not(.hidden)", timeout=5000)
                page.fill("#mdl-ch-num", "2")
                page.fill("#mdl-ch-title", "Bölüm 2: Gece Yarısı Köprüsü")
                page.fill("#mdl-ch-content", ch2_text)
                page.click("#btn-mdl-save-chapter")
                page.wait_for_selector("#modal-custom-novel.hidden", state="attached", timeout=6000)
                page.wait_for_timeout(350)

                # 3. bölüm ekle (arama & sıralama testleri daha anlamlı olsun)
                page.click("#btn-detail-add-chapter")
                page.wait_for_selector("#modal-custom-novel:not(.hidden)", timeout=5000)
                page.fill("#mdl-ch-num", "3")
                page.fill("#mdl-ch-title", "Bölüm 3: Saat Kulesi Yankısı")
                page.fill("#mdl-ch-content", ch2_text)
                page.click("#btn-mdl-save-chapter")
                page.wait_for_selector("#modal-custom-novel.hidden", state="attached", timeout=6000)
                page.wait_for_timeout(350)

                ch_total = page.locator("#detail-ch-total-count").inner_text().strip()
                assert int(ch_total) >= 3, f"Eklenen bölümler sayaca yansımadı (total={ch_total})"

                # Filtre pill'leri, sıralama ve bölüm arama
                ch_pills = page.locator("#detail-ch-filter-pills .filter-pill")
                for i in range(ch_pills.count()):
                    ch_pills.nth(i).click()
                    page.wait_for_timeout(120)
                ch_pills.first.click()
                page.wait_for_timeout(120)

                sort_before = page.locator("#btn-sort-chapters").inner_text().strip()
                page.click("#btn-sort-chapters")
                page.wait_for_timeout(150)
                sort_after = page.locator("#btn-sort-chapters").inner_text().strip()
                assert sort_before != sort_after, f"Sıralama butonu değişmedi: '{sort_before}'"
                page.click("#btn-sort-chapters")
                page.wait_for_timeout(150)

                page.fill("#inp-detail-ch-search", "Köprüsü")
                page.wait_for_timeout(150)
                filtered_rows = page.locator("#detail-chapters-container .chapter-row, #detail-chapters-container > div").count()
                assert filtered_rows == 1, f"Bölüm arama 'Köprüsü' için 1 satır beklenirken {filtered_rows} geldi"
                page.fill("#inp-detail-ch-search", "")
                page.wait_for_timeout(150)

                shots_taken.append(save_shot(page, "02_novel_detail_1280.png"))
                ov_det = check_horizontal_overflow(page, "S2_NovelDetail_1280", recorder)
                notes.append(f"Detay ekranı yatay taşma: {ov_det['overflowPx']}px")
                assert ov_det["overflowPx"] == 0, f"Detay ekranında yatay taşma oluştu: {ov_det}"

                # Regresyon 1: Çevrilmemiş yeni novelde sahte [TR]/[EN] dil pili olmamalı
                detail_langs_txt = page.locator("#detail-saved-langs-bar").inner_text().strip()
                assert "[TR]" not in detail_langs_txt and "[EN]" not in detail_langs_txt, f"Çevrilmemiş novelde sahte dil pili var: '{detail_langs_txt}'"

                # Regresyon 3: Bölüm listesinde yinelenen 'Bölüm X' öneki olmamalı
                cr_titles = page.locator("#detail-chapters-container .cr-title").all_inner_texts()
                for ct in cr_titles:
                    assert not re.match(r"^\s*Bölüm\s+\d+\s*:", ct, re.I), f"Bölüm satırında yinelenen önek var: '{ct}'"

                # Regresyon 4: 3 bölüm eklendikten sonra sol alt SON OKUNAN kartı güncel bölüm sayısını göstermeli
                scc_sub = page.locator("#scc-chapter-label").inner_text().strip()
                scc_title = page.locator("#scc-novel-title").inner_text().strip()
                if scc_title == test_novel_renamed_title:
                    assert "/ 3" in scc_sub, f"Sol alt SON OKUNAN kartı stale kaldı: '{scc_sub}'"

                # Novel Detay üst barı sadeleştirme doğrulaması: yalnızca 3 temiz buton, tek satır, NVIDIA butonları DOM'da yok
                cmd_bar_layout = page.evaluate("""() => {
                    const bar = document.querySelector('.detail-top-bar.modern-cmd-bar');
                    const btns = Array.from(document.querySelectorAll('.detail-top-bar.modern-cmd-bar .cmd-bar-actions > .btn, .detail-top-bar.modern-cmd-bar .cmd-bar-actions > .dropdown-group > .dropdown-trigger'));
                    if (!bar || btns.length === 0) return null;
                    const tops = btns.map(b => Math.round(b.getBoundingClientRect().top));
                    const barRect = bar.getBoundingClientRect();
                    return {
                        count: btns.length,
                        minTop: Math.min(...tops),
                        maxTop: Math.max(...tops),
                        rowSpread: Math.max(...tops) - Math.min(...tops),
                        barHeight: Math.round(barRect.height)
                    };
                }""")
                assert cmd_bar_layout and cmd_bar_layout["count"] == 3, f"Novel Detay üst barında 3 buton beklenirken: {cmd_bar_layout}"
                assert cmd_bar_layout["rowSpread"] <= 6, f".modern-cmd-bar butonları tek satıra sığmadı: {cmd_bar_layout}"
                assert page.locator(".chapters-section-header .csh-right #btn-detail-add-chapter").count() == 1, "#btn-detail-add-chapter .csh-right içinde değil"
                for gone_id in ("#btn-detail-delete-nvidia-translations", "#btn-qa-delete-nvidia", "#btn-detail-qa-scanner", "#btn-trigger-export-dd"):
                    assert page.locator(gone_id).count() == 0, f"Kaldırılan/taşınan buton hâlâ DOM'da: {gone_id}"
                notes.append(f"Regresyon doğrulandı: sahte [TR] yok, .modern-cmd-bar 3 buton tek satır (height={cmd_bar_layout['barHeight']}px, spread={cmd_bar_layout['rowSpread']}px), NVIDIA butonları yok.")

                # Üst bar açılır menüleri: birbirini kapatma ve hit-test kontrolü
                dd_pairs = [
                    ("#btn-trigger-translate-dd", "#menu-translate-dd", "#btn-detail-translate-tr"),
                    ("#btn-trigger-more-dd", "#menu-more-dd", "#btn-detail-check-updates"),
                ]
                for idx, (trig, menu_sel, item_sel) in enumerate(dd_pairs):
                    page.click(trig)
                    page.wait_for_timeout(150)
                    assert page.locator(f"{menu_sel}:not(.hidden)").count() == 1, f"{menu_sel} açılmadı"
                    # Diğer menüler kapalı olmalı
                    for j, (_, other_menu, _) in enumerate(dd_pairs):
                        if j != idx:
                            assert page.locator(f"{other_menu}.hidden").count() == 1, f"{trig} açılınca {other_menu} kapanmadı!"
                    hit = check_element_hit_test(page, item_sel)
                    assert hit["ok"], f"Dropdown öğesi ({item_sel}) başka katman altında kaldı veya tıklanamıyor: {hit}"
                    if idx == 1:
                        shots_taken.append(save_shot(page, "02_dropdown_open_1280.png"))
                # Son açık menüyü kapat
                page.click("#btn-trigger-more-dd")
                page.wait_for_timeout(120)
                assert page.locator("#menu-more-dd.hidden").count() == 1, "#menu-more-dd tekrar tıklayınca kapanmadı"
                notes.append("Üst bar 2 dropdown menüsü aç/kapa, karşılıklı kapanma ve hit-test doğrulandı.")

            run_scenario("S2_NovelCRUD", "Novel Oluşturma, İsim Düzenleme & Bölüm CRUD", scenario_2_novel_crud)

            # -----------------------------------------------------------------
            # SENARYO 3: Okuyucu Gerçek Kullanım & Sabırsız Kullanıcı Stres Testi
            # -----------------------------------------------------------------
            def scenario_3_reader(notes):
                page.click("#btn-detail-continue")
                page.wait_for_selector("#tab-okuyucu.active", timeout=8000)
                page.wait_for_timeout(450)

                ov_r = check_horizontal_overflow(page, "S3_Reader_1280", recorder)
                notes.append(f"Okuyucu 1280x800 yatay taşma: {ov_r['overflowPx']}px")
                rtb_clip = page.evaluate("""() => {
                    const bar = document.getElementById('reader-topbar');
                    const titles = bar ? bar.querySelector('.rtb-titles') : null;
                    const badge = document.getElementById('reader-stats-badge');
                    if (!bar || !titles) return null;
                    const br = bar.getBoundingClientRect();
                    const tr = titles.getBoundingClientRect();
                    const bdr = badge ? badge.getBoundingClientRect() : null;
                    return {
                        barTop: Math.round(br.top),
                        barBottom: Math.round(br.bottom),
                        barHeight: Math.round(br.height),
                        titlesTop: Math.round(tr.top),
                        titlesBottom: Math.round(tr.bottom),
                        titlesWidth: Math.round(tr.width),
                        badgeBottom: bdr ? Math.round(bdr.bottom) : null,
                        overflowsTop: tr.top < br.top - 1,
                        overflowsBottom: (bdr ? Math.max(tr.bottom, bdr.bottom) : tr.bottom) > br.bottom + 1
                    };
                }""")
                assert rtb_clip and rtb_clip["barHeight"] <= 72, f"1280x800'de #reader-topbar yüksekliği 72px sınırını aştı: {rtb_clip}"
                assert not rtb_clip["overflowsTop"] and not rtb_clip["overflowsBottom"], f"#reader-topbar .rtb-titles dikey taşıyor: {rtb_clip}"
                cur_ch_pill_txt = page.locator("#reader-current-ch-label").inner_text().strip()
                assert not re.search(r"Bölüm\s+\d+\s*:\s*Bölüm\s+\d+", cur_ch_pill_txt), f"Bölüm seçici etiketinde yinelenen önek var: '{cur_ch_pill_txt}'"
                notes.append(f"Regresyon doğrulandı: #reader-topbar height={rtb_clip['barHeight']}px (<=72px), etiket='{cur_ch_pill_txt}'")
                shots_taken.append(save_shot(page, "03_reader_1280.png"))

                ch_title_1 = page.locator("#rph-chapter-title").inner_text().strip()
                notes.append(f"Açılan ilk bölüm: {ch_title_1}")

                # Sonraki ve Önceki bölüm geçişleri
                page.click("#btn-reader-next")
                page.wait_for_timeout(450)
                ch_title_2 = page.locator("#rph-chapter-title").inner_text().strip()
                assert ch_title_2 != ch_title_1, f"Sonraki bölüm tuşu bölümü değiştirmedi ('{ch_title_1}' -> '{ch_title_2}')"

                page.click("#btn-reader-prev")
                page.wait_for_timeout(450)
                ch_title_back = page.locator("#rph-chapter-title").inner_text().strip()
                assert ch_title_back == ch_title_1, f"Önceki bölüm tuşu geri dönmedi ('{ch_title_back}' != '{ch_title_1}')"

                # Üst bölüm seçici dropdown + arama + bölüm değiştirme
                page.click("#btn-trigger-reader-ch")
                page.wait_for_selector("#menu-reader-chapter-dd:not(.hidden)", timeout=5000)
                hit_search = check_element_hit_test(page, "#inp-reader-ch-search")
                assert hit_search["ok"], f"Okuyucu bölüm arama kutusu tıklanamıyor: {hit_search}"
                page.fill("#inp-reader-ch-search", "3")
                page.wait_for_timeout(200)
                ch_items = page.locator("#reader-ch-dropdown-list .rch-item:visible")
                assert ch_items.count() >= 1, "Bölüm seçicide '3' araması görünür sonuç döndürmedi"
                ch_items.first.click()
                page.wait_for_timeout(450)
                ch_title_3 = page.locator("#rph-chapter-title").inner_text().strip()
                assert "3" in ch_title_3 or "Saat Kulesi" in ch_title_3, f"Bölüm seçiciden Bölüm 3'e geçilemedi: '{ch_title_3}'"
                notes.append(f"Bölüm seçici ile geçilen bölüm: {ch_title_3}")

                # Okuma Ayarları çekmecesi (#btn-reader-dropdown-toggle -> #reader-settings-drawer)
                page.click("#btn-reader-dropdown-toggle")
                page.wait_for_selector("#reader-settings-drawer:not(.hidden)", timeout=5000)
                page.wait_for_timeout(200)
                # Regresyon 7b: renk seçici tek satırda kalmalı
                swatch_row_check = page.evaluate("""() => {
                    const firstDot = document.querySelector('#reader-textcolor-swatches .color-dot');
                    const picker = document.getElementById('inp-r-custom-textcolor');
                    if (!firstDot || !picker) return null;
                    return {
                        dotTop: Math.round(firstDot.getBoundingClientRect().top),
                        pickerTop: Math.round(picker.getBoundingClientRect().top),
                        diff: Math.abs(Math.round(firstDot.getBoundingClientRect().top) - Math.round(picker.getBoundingClientRect().top))
                    };
                }""")
                assert swatch_row_check and swatch_row_check["diff"] <= 6, f"#inp-r-custom-textcolor renk satırından aşağı düştü: {swatch_row_check}"
                shots_taken.append(save_shot(page, "03_reader_settings_drawer_1280.png"))

                # Font değişimi
                page.select_option("#sel-reader-font", "mono")
                page.wait_for_timeout(150)
                font_fam = page.evaluate("() => window.getComputedStyle(document.getElementById('reader-content-body') || document.getElementById('reader-paper')).fontFamily")
                assert any(k in font_fam.lower() for k in ("consolas", "mono", "courier")), f"Font 'mono' seçildi ancak DOM fontFamily değişmedi: {font_fam}"

                # Yazı boyutu büyüt / küçült
                fs_before = page.locator("#lbl-r-fontsize").inner_text().strip()
                page.click("#btn-fontsize-inc")
                page.click("#btn-fontsize-inc")
                page.wait_for_timeout(150)
                fs_inc = page.locator("#lbl-r-fontsize").inner_text().strip()
                assert fs_inc != fs_before, f"A+ butonu yazı boyutunu değiştirmedi ({fs_before} -> {fs_inc})"
                dom_fs_inc = page.evaluate("() => parseFloat(window.getComputedStyle(document.getElementById('reader-content-body') || document.getElementById('reader-paper')).fontSize)")
                page.click("#btn-fontsize-dec")
                page.wait_for_timeout(150)
                dom_fs_dec = page.evaluate("() => parseFloat(window.getComputedStyle(document.getElementById('reader-content-body') || document.getElementById('reader-paper')).fontSize)")
                assert dom_fs_dec < dom_fs_inc, f"A- butonu DOM fontSize'ı küçültmedi ({dom_fs_inc} -> {dom_fs_dec})"

                # Hizalama pill'leri
                for align_val in ("center", "right", "justify", "left"):
                    btn_align = page.locator(f"#reader-align-pills .align-pill[data-align='{align_val}']")
                    btn_align.click()
                    page.wait_for_timeout(100)
                    dom_align = page.evaluate("() => window.getComputedStyle(document.getElementById('reader-content-body') || document.getElementById('reader-paper')).textAlign")
                    assert align_val in dom_align.lower() or (align_val == "left" and dom_align.lower() == "start"), f"Hizalama '{align_val}' DOM'a yansımadı: {dom_align}"

                # Kağıt temaları + alt bar (#brb-quick-rtheme) senkronizasyonu
                for rtheme in ("sepia", "oled-night", "ivory", "forest"):
                    sw = page.locator(f"#reader-theme-swatches .rt-swatch[data-rtheme='{rtheme}']")
                    sw.click()
                    page.wait_for_timeout(100)
                    attr_th = page.locator("#reader-canvas-scroll").get_attribute("data-reader-theme")
                    assert attr_th == rtheme, f"Kağıt teması '{rtheme}' canvas'a yansımadı (attr={attr_th})"
                    brb_val = page.locator("#brb-quick-rtheme").input_value()
                    assert brb_val == rtheme, f"Alt bar #brb-quick-rtheme senkronize değil ({brb_val} != {rtheme})"

                # Satır aralığı & maksimum genişlik slider'ları
                set_range_value(page, "#rng-r-lineheight", "2.2")
                set_range_value(page, "#rng-r-maxwidth", "950")
                page.wait_for_timeout(150)
                lh_lbl = page.locator("#lbl-r-lineheight").inner_text().strip()
                mw_lbl = page.locator("#lbl-r-maxwidth").inner_text().strip()
                dom_mw = page.evaluate("() => window.getComputedStyle(document.getElementById('reader-paper')).maxWidth")
                assert "2.2" in lh_lbl, f"Satır aralığı etiketi güncellenmedi: {lh_lbl}"
                assert "950" in mw_lbl and "950" in dom_mw, f"Genişlik slider'ı DOM'a yansımadı: lbl={mw_lbl}, css={dom_mw}"

                # Çekmeceyi kapat
                page.click("#btn-reader-dropdown-toggle")
                page.wait_for_timeout(120)

                # AI Çeviri menüsü -> Yer İmi Ekle
                page.click("#btn-reader-translate-dd")
                page.wait_for_selector("#menu-reader-translate-dd:not(.hidden)", timeout=5000)
                hit_bm = check_element_hit_test(page, "#btn-reader-bookmark")
                assert hit_bm["ok"], f"#btn-reader-bookmark tıklanamıyor: {hit_bm}"
                page.click("#btn-reader-bookmark")
                page.wait_for_timeout(350)

                # Tam Odak Modu aç / kapa
                page.click("#btn-reader-translate-dd")
                page.wait_for_selector("#menu-reader-translate-dd:not(.hidden)", timeout=5000)
                page.click("#btn-reader-focus")
                page.wait_for_timeout(200)
                assert page.evaluate("() => document.body.classList.contains('reader-focus-mode')"), "Tam Odak Modu açılmadı"
                shots_taken.append(save_shot(page, "03_reader_focus_1280.png"))

                page.click("#btn-reader-translate-dd")
                page.wait_for_selector("#menu-reader-translate-dd:not(.hidden)", timeout=5000)
                page.click("#btn-reader-focus")
                page.wait_for_timeout(200)
                assert not page.evaluate("() => document.body.classList.contains('reader-focus-mode')"), "Tam Odak Modu kapanmadı"

                # Aşağı kaydırma + #reader-scroll-progress + alt bar tema değişimi
                scroll_info = page.evaluate("""() => {
                    const sc = document.getElementById('reader-canvas-scroll');
                    if (!sc) return { ok: false, maxScroll: 0 };
                    const maxScroll = Math.max(0, sc.scrollHeight - sc.clientHeight);
                    sc.scrollTop = Math.floor(maxScroll * 0.65);
                    sc.dispatchEvent(new Event('scroll', { bubbles: true }));
                    return { ok: true, maxScroll, scrollTop: sc.scrollTop };
                }""")
                page.wait_for_timeout(250)
                prog_style = page.locator("#reader-scroll-progress").get_attribute("style") or ""
                notes.append(f"Scroll testi: {scroll_info}, progress style='{prog_style}'")
                if scroll_info["maxScroll"] > 20:
                    m_pct = re.search(r"width\s*:\s*([\d.]+)%", prog_style)
                    pct_val = float(m_pct.group(1)) if m_pct else 0.0
                    assert pct_val > 5.0, f"Aşağı kaydırınca #reader-scroll-progress artmadı (style='{prog_style}')"
                    # Regresyon 4: Sol alt SON OKUNAN kartı kaydırma ilerlemesiyle senkron olmalı
                    scc_after_scroll = page.locator("#scc-chapter-label").inner_text().strip()
                    assert "/ 3" in scc_after_scroll and "%0" not in scc_after_scroll, f"Sol alt SON OKUNAN kartı scroll sonrası güncellenmedi: '{scc_after_scroll}'"
                    notes.append(f"Sol alt SON OKUNAN kartı güncel: '{scc_after_scroll}'")

                # Alt bardaki #brb-quick-rtheme ile tema değiştir ve üst canvas'la senkronu doğrula
                page.select_option("#brb-quick-rtheme", "slate")
                page.wait_for_timeout(150)
                assert page.locator("#reader-canvas-scroll").get_attribute("data-reader-theme") == "slate", "Alt bar tema seçimi okuyucuya yansımadı"
                notes.append("Okuyucu tipografi, tema, yer imi, odak modu ve scroll ilerleme akışları tamamlandı.")

            run_scenario("S3_Reader", "Okuyucu Gerçek Kullanım & Stres Testi (#tab-okuyucu)", scenario_3_reader)

            # -----------------------------------------------------------------
            # SENARYO 4: Çeviri Kalite Denetçisi (QA) Canlı Arayüz Akışı
            # -----------------------------------------------------------------
            def scenario_4_qa_scanner(notes):
                assert test_novel_id, "Test novel ID mevcut değil"
                # Geçici kütüphanedeki test novel'ının 1. bölümüne Seviye 1, 2. bölümüne Seviye 2 TR JSON yerleştir
                novels_root = os.path.join(custom_lib_dir, "Novels")
                ndir = os.path.join(novels_root, test_novel_id)
                ch_dir = os.path.join(ndir, "chapters")
                assert os.path.isdir(ch_dir), f"Test novel bölüm klasörü bulunamadı: {ch_dir}"

                # 1. Bölüm: Seviye 1 hatalı (Bay K'ın -> Bay K'nin, 5. Dizi Aşkınlar -> 5. Sekans Aşkınlar)
                l1_paras = [
                    "Bay K'ın sözleri 5. Dizi Aşkınlar arasında derin bir sessizlik yarattı.",
                    "Sis arnavut kaldırımlı sokakta ağır ağır ilerlerken soğuk rüzgar kapı üzerindeki demir feneri salladı.",
                    "Her gölge kuzey kıtasının unutulmuş dördüncü çağından kalma kadim bir fısıltı saklıyor gibiydi.",
                    "Pirinç anahtarı iki kez çevirdi ve deri ciltli günlüklerle dolu tozlu arşive adım attı.",
                    "Eski uyarı yüzünden bilginlerin hiçbiri gece yarısından önce mühürlü defteri açmaya cesaret edemiyordu.",
                    "Hafif bir kızıl parıltı aşağıdaki sessiz limana bakan yüksek cam pencerelerden yansıyordu.",
                    "Mermer koridorda yankılanan ayak sesleri uzun gecenin her geçen saniyesinde daha da kararlı hale geliyordu.",
                    "Şafak vakti geldiğinde gizli antlaşma ya yeniden kurulacak ya da yükselen gelgitin altında sonsuza dek kaybolacaktı."
                ]
                ch1_tr_obj = {
                    "num": 1,
                    "title": "Bölüm 1: Sisin Ardındaki Sır",
                    "paragraphs": l1_paras,
                    "content_html": "\n".join(f"<p>{p}</p>" for p in l1_paras),
                    "word_count": sum(len(p.split()) for p in l1_paras),
                    "engine": "gemini-3.5-flash",
                    "ts": time.time() + 10,
                }
                with open(os.path.join(ch_dir, "ch_0001_TR.json"), "w", encoding="utf-8") as f1:
                    json.dump(ch1_tr_obj, f1, indent=2, ensure_ascii=False)

                # 2. Bölüm: Seviye 2 hatalı (Kiril karakterli)
                l2_paras = [
                    "Karanlık sokakta yürürken taş duvara kazınmış Привет мир yazısını fark etti.",
                    "Yağmur damlaları paltosuna ritmik şekilde vururken kanal üzerindeki sessiz köprünün yanında durdu.",
                    "Fener ışığı sisin içinden titreyerek meydan boyunca kilitli tüccar tezgahlarını aydınlatıyordu.",
                    "Cep saatine baktı ve gece yarısı çanına beş dakikadan az kaldığını fark etti.",
                    "Saat kulesinin arkasında bir kuzgun bağırdı ve çatıların üzerindeki alçak bulutların arasında kayboldu.",
                    "Soğuğa karşı yakasını kaldırıp kasabanın kenarındaki buluşma evine doğru yürümeye devam etti."
                ]
                ch2_tr_obj = {
                    "num": 2,
                    "title": "Bölüm 2: Gece Yarısı Köprüsü",
                    "paragraphs": l2_paras,
                    "content_html": "\n".join(f"<p>{p}</p>" for p in l2_paras),
                    "word_count": sum(len(p.split()) for p in l2_paras),
                    "engine": "gemini-3.5-flash",
                    "ts": time.time() + 10,
                }
                with open(os.path.join(ch_dir, "ch_0002_TR.json"), "w", encoding="utf-8") as f2:
                    json.dump(ch2_tr_obj, f2, indent=2, ensure_ascii=False)

                # chapters_index.json saved_langs güncelle
                idx_fp = os.path.join(ndir, "chapters_index.json")
                if os.path.isfile(idx_fp):
                    with open(idx_fp, "r", encoding="utf-8") as fi:
                        ch_idx = json.load(fi)
                    for item in ch_idx:
                        if item.get("num") in (1, 2):
                            langs = list(item.get("saved_langs") or ["orig"])
                            if "tr" not in langs:
                                langs.append("tr")
                            item["saved_langs"] = langs
                    with open(idx_fp, "w", encoding="utf-8") as fi:
                        json.dump(ch_idx, fi, indent=2, ensure_ascii=False)

                # Araçlar sekmesine geç, hedef kitabı seç ve QA Denetçi modalını aç
                page.click("#nav-btn-araclar")
                page.wait_for_selector("#tab-araclar.active", timeout=6000)
                page.wait_for_timeout(250)
                page.select_option("#sel-tools-novel", test_novel_id)
                page.click("#btn-tools-open-qa")
                page.wait_for_selector("#modal-qa-scanner:not(.hidden)", timeout=8000)
                assert page.locator("#btn-qa-delete-nvidia").count() == 0, "#btn-qa-delete-nvidia hâlâ DOM'da"
                # Tarama bitene kadar bekle (#btn-qa-rescan disabled kalksın)
                page.wait_for_function("() => { const b = document.getElementById('btn-qa-rescan'); return b && !b.disabled; }", timeout=10000)
                page.wait_for_timeout(250)

                shots_taken.append(save_shot(page, "04_qa_modal_before_heal_1280.png"))
                ov_qa = check_horizontal_overflow(page, "S4_QAModal_1280", recorder)
                notes.append(f"QA Modalı yatay taşma: {ov_qa['overflowPx']}px")

                l1_before = int(page.locator("#qa-stat-level1").inner_text().strip() or "0")
                l2_before = int(page.locator("#qa-stat-level2").inner_text().strip() or "0")
                total_tr = int(page.locator("#qa-stat-total").inner_text().strip() or "0")
                qa_list_txt = page.locator("#qa-findings-list").inner_text()
                assert not re.search(r"Bölüm\s+\d+\s*:\s*Bölüm\s+\d+", qa_list_txt), f"QA bulgu listesinde yinelenen bölüm öneki var: {qa_list_txt[:120]}"
                notes.append(f"QA ilk tarama: total={total_tr}, L1={l1_before}, L2={l2_before}")
                assert l1_before == 1, f"Seviye 1 hata sayısı 1 beklenirken {l1_before} geldi!"
                assert l2_before == 1, f"Seviye 2 (Kiril) hata sayısı 1 beklenirken {l2_before} geldi!"

                # Seviye 1 otomatik onarım butonuna tıkla
                hit_heal = check_element_hit_test(page, "#btn-qa-auto-heal")
                assert hit_heal["ok"], f"#btn-qa-auto-heal tıklanamıyor: {hit_heal}"
                page.click("#btn-qa-auto-heal")
                # Yeniden tarama tamamlanıp #qa-stat-level1 == '0' olmasını bekle
                page.wait_for_function("() => document.getElementById('qa-stat-level1')?.textContent.trim() === '0'", timeout=10000)
                page.wait_for_function("() => { const b = document.getElementById('btn-qa-rescan'); return b && !b.disabled; }", timeout=10000)
                page.wait_for_timeout(200)

                l1_after = int(page.locator("#qa-stat-level1").inner_text().strip() or "0")
                l2_after = int(page.locator("#qa-stat-level2").inner_text().strip() or "0")
                shots_taken.append(save_shot(page, "04_qa_modal_after_heal_1280.png"))
                assert l1_after == 0, f"Auto-heal sonrası L1 0 olmadı ({l1_after})"
                assert l2_after == 1, f"Auto-heal sonrası L2 beklenmedik şekilde değişti ({l2_after})"
                # Regresyon 7c: disabled #btn-qa-auto-heal belirgin pasif stile sahip olmalı
                heal_disabled_style = page.evaluate("""() => {
                    const b = document.getElementById('btn-qa-auto-heal');
                    const st = window.getComputedStyle(b);
                    return { disabled: !!b.disabled, opacity: parseFloat(st.opacity), cursor: st.cursor };
                }""")
                assert heal_disabled_style["disabled"] and heal_disabled_style["opacity"] <= 0.6, f"Disabled #btn-qa-auto-heal pasif görünmüyor: {heal_disabled_style}"
                notes.append(f"Auto-heal sonrası: L1={l1_after}, L2={l2_after}, disabled_style={heal_disabled_style}")

                # Derin AI Denetimi panelini aç/kapa (AI taraması başlatmadan)
                page.click("#btn-qa-deep-ai-audit")
                page.wait_for_selector("#qa-deep-audit-panel:not(.hidden)", timeout=5000)
                page.wait_for_timeout(250)
                shots_taken.append(save_shot(page, "04_qa_deep_audit_1280.png"))
                page.click("#btn-qa-deep-ai-audit")
                page.wait_for_selector("#qa-deep-audit-panel.hidden", state="attached", timeout=5000)

                # QA modalını kapat ve arka plan perdesinin hidden olduğunu doğrula
                page.click("#btn-close-qa-modal")
                page.wait_for_selector("#modal-qa-scanner.hidden", state="attached", timeout=5000)
                assert page.locator("#modal-qa-scanner.hidden").count() == 1, "#modal-qa-scanner temiz kapanmadı"
                notes.append("Derin AI paneli aç/kapa ve QA modalı temiz kapanma doğrulandı.")

            run_scenario("S4_QAScanner", "Çeviri Kalite Denetçisi (QA) Canlı Arayüz Akışı", scenario_4_qa_scanner)

            # -----------------------------------------------------------------
            # SENARYO 5: Novel İndir & Keşfet (#tab-indirici)
            # -----------------------------------------------------------------
            def scenario_5_explore_probe(notes):
                page.click("#nav-btn-indirici")
                page.wait_for_selector("#tab-indirici.active", timeout=6000)
                # Gerçek keşfet kartlarının (.explore-novel-card) yüklenmesini bekle (spinner div'ini sayma!)
                try:
                    page.wait_for_selector("#explore-novels-grid .explore-novel-card", timeout=10000)
                except Exception:
                    pass
                page.wait_for_timeout(300)

                explore_cards = page.locator("#explore-novels-grid .explore-novel-card").count()
                if explore_cards == 0:
                    fallback_txt = page.locator("#explore-novels-grid").inner_text().strip()[:120]
                    notes.append(f"KEŞFET BULGUSU: #explore-novels-grid içinde gerçek .explore-novel-card yüklenmedi (içerik: '{fallback_txt}').")
                assert explore_cards >= 1, f"#explore-novels-grid içinde gerçek .explore-novel-card kartı yüklenmedi ({explore_cards})"
                notes.append(f"Keşfet gerçek kart sayısı (.explore-novel-card): {explore_cards}")

                # Regresyon 6: Hata yer tutucusu kaldığında loadExploreNovels kilitlenmeden yeniden yüklemeli
                recovered_cards = page.evaluate("""async () => {
                    const g = document.getElementById('explore-novels-grid');
                    if (g) g.innerHTML = '<div>Katalog yüklenemedi.</div>';
                    if (typeof state !== 'undefined') state.exploreLoaded = false;
                    if (typeof loadExploreNovels === 'function') await loadExploreNovels(false);
                    return document.querySelectorAll('#explore-novels-grid .explore-novel-card').length;
                }""")
                assert recovered_cards >= 1, f"Keşfet hata yer tutucusu sonrası yeniden yüklenmedi (kart={recovered_cards})"
                notes.append(f"Keşfet hata sonrası yeniden yükleme doğrulandı ({recovered_cards} kart).")

                # Demo butonunun kaldırıldığını doğrula ve yerel örnek URI ile gerçek arama/analiz kutusundan probe yap
                assert page.locator("#btn-probe-sample").count() == 0, "#btn-probe-sample kaldırılmış olmalıydı"
                page.fill("#inp-novel-url", "revs://sample/shadow-of-the-eternal-throne")
                page.click("#btn-smart-fetch")
                page.wait_for_selector("#probe-result-card:not(.hidden)", timeout=10000)
                page.wait_for_timeout(350)
                shots_taken.append(save_shot(page, "05_explore_probe_1280.png"))

                ov_ind = check_horizontal_overflow(page, "S5_ExploreProbe_1280", recorder)
                notes.append(f"İndirici & Probe 1280x800 yatay taşma: {ov_ind['overflowPx']}px")

                # Aralık seçimi
                page.fill("#inp-range-start", "1")
                page.fill("#inp-range-end", "3")
                page.click("#btn-apply-range")
                page.wait_for_timeout(150)
                checked_range = page.locator("#probe-chapters-list input[type='checkbox']:checked").count()
                assert checked_range == 3, f"1-3 aralığı uygulandı ama seçili checkbox={checked_range}"

                # Tümünü seç / Hiçbirini seçme / Ters çevir
                page.click("#btn-probe-select-all")
                page.wait_for_timeout(120)
                total_cb = page.locator("#probe-chapters-list input[type='checkbox']").count()
                checked_all = page.locator("#probe-chapters-list input[type='checkbox']:checked").count()
                assert checked_all == total_cb and total_cb > 0, f"Tümünü seç başarısız ({checked_all}/{total_cb})"

                page.click("#btn-probe-select-none")
                page.wait_for_timeout(120)
                checked_none = page.locator("#probe-chapters-list input[type='checkbox']:checked").count()
                assert checked_none == 0, f"Seçimi temizle başarısız ({checked_none})"

                page.click("#btn-probe-invert")
                page.wait_for_timeout(120)
                checked_inv = page.locator("#probe-chapters-list input[type='checkbox']:checked").count()
                assert checked_inv == total_cb, f"Ters çevir başarısız ({checked_inv}/{total_cb})"

                # Probe bölüm arama
                page.fill("#inp-probe-ch-search", "2")
                page.wait_for_timeout(150)
                vis_rows = page.locator("#probe-chapters-list > *").count()
                assert vis_rows >= 1, "Probe bölüm araması '2' için sonuç dönmedi"
                page.fill("#inp-probe-ch-search", "")
                page.wait_for_timeout(120)
                notes.append(f"Probe aralık/seçim/arama kontrolleri doğrulandı (toplam bölüm={total_cb}).")

            run_scenario("S5_ExploreProbe", "Novel İndir & Keşfet (#tab-indirici)", scenario_5_explore_probe)

            # -----------------------------------------------------------------
            # SENARYO 6: Kuyruk & Yer İmleri (#tab-kuyruk, #tab-yerimleri)
            # -----------------------------------------------------------------
            def scenario_6_queue_bookmarks(notes):
                page.click("#nav-btn-kuyruk")
                page.wait_for_selector("#tab-kuyruk.active", timeout=6000)
                page.wait_for_timeout(250)
                shots_taken.append(save_shot(page, "06_queue_1280.png"))

                page.click("#btn-toggle-queue")
                page.wait_for_timeout(200)
                page.click("#btn-toggle-queue")
                page.wait_for_timeout(200)
                page.click("#btn-clear-completed")
                page.wait_for_timeout(250)
                notes.append("Kuyruk başlat/duraklat ve tamamlananları temizle butonları hatasız çalıştı.")

                page.click("#nav-btn-yerimleri")
                page.wait_for_selector("#tab-yerimleri.active", timeout=6000)
                page.wait_for_timeout(350)
                shots_taken.append(save_shot(page, "06_bookmarks_1280.png"))

                bm_count_txt = page.locator("#stat-bookmarks-count").inner_text().strip()
                bm_count = int(re.sub(r"\D+", "", bm_count_txt) or "0")
                bm_html = page.locator("#bookmarks-list-container").inner_text().strip()
                notes.append(f"Yer imi sayacı: {bm_count}, liste metni: {bm_html[:80]}")
                assert bm_count >= 1, f"#stat-bookmarks-count en az 1 olmalıydı, gelen: '{bm_count_txt}'"
                assert "Saat Kulesi" in bm_html or "Bölüm 3" in bm_html or test_novel_renamed_title in bm_html, f"Eklenen yer imi listede görünmedi: {bm_html[:120]}"

            run_scenario("S6_QueueBookmarks", "Kuyruk & Yer İmleri (#tab-kuyruk, #tab-yerimleri)", scenario_6_queue_bookmarks)

            # -----------------------------------------------------------------
            # SENARYO 7: Ayarlar, Telemetri, Model Dağılımı & Tema Stres Testi
            # -----------------------------------------------------------------
            def scenario_7_settings_themes(notes):
                page.click("#btn-sidebar-settings-gear")
                page.wait_for_selector("#tab-ayarlar.active", timeout=6000)
                page.wait_for_timeout(250)

                subtabs = [
                    "sub-ceviri", "sub-telemetri",
                    "sub-temalar", "sub-genel", "sub-mobil", "sub-discord"
                ]
                assert page.locator(".settings-subnav .settings-nav-btn").count() == 6, "Ayarlar'da tam 6 alt sekme olmalı"
                assert page.locator("#btn-open-telemetry-modal").count() == 0, "#btn-open-telemetry-modal kaldırılmış olmalı"
                assert page.locator("#modal-translation-telemetry").count() == 0, "#modal-translation-telemetry kaldırılmış olmalı"
                assert page.locator("#sub-model-dagilimi").count() == 0, "#sub-model-dagilimi Araçlar'a taşınmış olmalı"

                for st_id in subtabs:
                    btn = page.locator(f".settings-nav-btn[data-settings-sub='{st_id}']")
                    assert btn.count() == 1, f"Ayarlar alt sekme butonu bulunamadı: {st_id}"
                    btn.click()
                    page.wait_for_timeout(180)
                    assert page.locator(f"#{st_id}.active").count() == 1, f"Alt sekme aktif olmadı: #{st_id}"
                    if st_id == "sub-telemetri":
                        shots_taken.append(save_shot(page, "07_settings_telemetry_1280.png"))
                    ov_st = check_horizontal_overflow(page, f"S7_Settings_{st_id}_1280", recorder)
                    if ov_st["overflowPx"] > 0:
                        notes.append(f"UYARI: #{st_id} 1280x800 taşma: {ov_st['overflowPx']}px")

                # Temalar & Ambiyans stres testi
                page.click(".settings-nav-btn[data-settings-sub='sub-temalar']")
                page.wait_for_selector("#sub-temalar.active", timeout=5000)
                page.wait_for_timeout(200)

                for th in ("cyan", "oled", "emerald", "purple"):
                    page.click(f"#app-theme-selector .theme-card[data-theme-id='{th}']")
                    page.wait_for_timeout(100)
                    cur_th = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
                    assert cur_th == th, f"html[data-theme] '{th}' olmadı (gelen={cur_th})"

                for bg in ("none", "hologram", "grid", "aurora"):
                    page.click(f"#bg-style-selector .bg-style-card[data-bg-style='{bg}']")
                    page.wait_for_timeout(100)
                    cur_bg = page.evaluate("() => document.documentElement.getAttribute('data-bg-style')")
                    assert cur_bg == bg, f"html[data-bg-style] '{bg}' olmadı (gelen={cur_bg})"

                toast_cnt = page.locator("#toast-container .toast-msg").count()
                toast_pe = page.evaluate("() => window.getComputedStyle(document.getElementById('toast-container')).pointerEvents")
                assert toast_cnt <= 3, f"Toast yığılması sınırı (<=3) aşıldı: {toast_cnt}"
                assert toast_pe == "none", f"#toast-container pointer-events 'none' değil: {toast_pe}"
                notes.append(f"Regresyon doğrulandı: toast sayısı={toast_cnt} (<=3), pointer-events={toast_pe}")
                shots_taken.append(save_shot(page, "07_settings_themes_1280.png"))
                notes.append("7 alt sekme, telemetri modalı, model dağılımı, 4 tema ve 4 arka plan ambiyansı doğrulandı.")

            run_scenario("S7_SettingsThemes", "Ayarlar, Telemetri, Model Dağılımı & Tema Stres Testi", scenario_7_settings_themes)

            # -----------------------------------------------------------------
            # SENARYO 8: Hızlı Sekme Stres Testi + 2K (2560x1440) Viewport Denetimi
            # -----------------------------------------------------------------
            def scenario_8_stress_and_2k(notes):
                nav_ids = [
                    "#nav-btn-kutuphane",
                    "#nav-btn-indirici",
                    "#nav-btn-okuyucu",
                    "#nav-btn-kuyruk",
                    "#nav-btn-yerimleri",
                    "#btn-sidebar-settings-gear",
                ]
                for step_i in range(15):
                    target_btn = nav_ids[step_i % len(nav_ids)]
                    page.click(target_btn)
                    page.wait_for_timeout(200)

                # Son tıklanan sekmenin hala tepkili olduğunu doğrula
                page.click("#nav-btn-kutuphane")
                page.wait_for_selector("#tab-kutuphane.active", timeout=5000)
                notes.append("15 hızlı sekme geçişi (200ms aralık) sıfır donma ile tamamlandı.")

                # 2K (2560x1440) viewport görsel & yatay taşma + tıklanabilirlik kontrolü
                page.set_viewport_size({"width": 2560, "height": 1440})
                page.wait_for_timeout(300)

                ov_2k_lib = check_horizontal_overflow(page, "S8_2K_Library_2560", recorder)
                shots_taken.append(save_shot(page, "08_viewport_2560x1440_library.png"))

                page.click("#nav-btn-okuyucu")
                page.wait_for_selector("#tab-okuyucu.active", timeout=5000)
                page.wait_for_timeout(250)
                ov_2k_read = check_horizontal_overflow(page, "S8_2K_Reader_2560", recorder)
                # 2K'da okuyucu dropdown hit-test kontrolü
                page.click("#btn-reader-dropdown-toggle")
                page.wait_for_selector("#reader-settings-drawer:not(.hidden)", timeout=4000)
                hit_2k_font = check_element_hit_test(page, "#sel-reader-font")
                assert hit_2k_font["ok"], f"2K viewport'ta #sel-reader-font tıklanamıyor: {hit_2k_font}"
                shots_taken.append(save_shot(page, "08_viewport_2560x1440_reader.png"))
                page.click("#btn-reader-dropdown-toggle")

                page.click("#btn-sidebar-settings-gear")
                page.wait_for_selector("#tab-ayarlar.active", timeout=5000)
                page.wait_for_timeout(250)
                ov_2k_set = check_horizontal_overflow(page, "S8_2K_Settings_2560", recorder)
                shots_taken.append(save_shot(page, "08_viewport_2560x1440_settings.png"))

                notes.append(
                    f"2K (2560x1440) taşmalar -> Kütüphane: {ov_2k_lib['overflowPx']}px, "
                    f"Okuyucu: {ov_2k_read['overflowPx']}px, Ayarlar: {ov_2k_set['overflowPx']}px"
                )

            run_scenario("S8_StressAnd2K", "Hızlı Sekme Stres Testi (15x) & 2K (2560x1440) Denetim", scenario_8_stress_and_2k)

            # -----------------------------------------------------------------
            # SENARYO 9: Araçlar Sekmesi (#tab-araclar) — Sözlük Temizleyici,
            # Yedek Geri Yükleme, Bul & Güncelle, Offline Laboratuvar & 1280/2K
            # -----------------------------------------------------------------
            def scenario_9_tools_tab(notes):
                page.set_viewport_size({"width": 1280, "height": 800})
                page.wait_for_timeout(200)

                # İzole test novel'ına şişkinlik + kopya + çelişki içeren sözlük ve çeviri yerleştir
                target_nid = test_novel_id
                assert target_nid, "S9_ToolsTab için geçici test novel'ı bulunamadı"
                ndir, _ = api._resolve_novel_dir(target_nid)
                assert ndir and os.path.isdir(ndir), f"Test novel klasörü bulunamadı: {ndir}"

                ch_dir = os.path.join(ndir, "chapters")
                os.makedirs(ch_dir, exist_ok=True)
                ch1_fp = os.path.join(ch_dir, "ch_0001.json")
                with open(ch1_fp, "r", encoding="utf-8") as f:
                    ch1_data = json.load(f)
                tr_payload = {
                    "num": 1,
                    "lang": "tr",
                    "title": "Bölüm 1: Bay Fool ve Yalnız Bar",
                    "paragraphs": [
                        "Bay Fool gri sisin üzerinde otururken Madam Münzevi sessizce izledi.",
                        "Edwina Edwards akşam saatlerinde Yalnız Bar içinde habercisiyle buluştu.",
                    ],
                    "content_html": "<p>Bay Fool gri sisin üzerinde otururken Madam Münzevi sessizce izledi.</p>\n<p>Edwina Edwards akşam saatlerinde Yalnız Bar içinde habercisiyle buluştu.</p>",
                    "engine": "Gemini AI (gemini-3.5-flash)",
                    "ts": 5000.0,
                }
                ch1_data["translations"] = {"tr": dict(tr_payload)}
                with open(ch1_fp, "w", encoding="utf-8") as f:
                    json.dump(ch1_data, f, indent=2, ensure_ascii=False)
                with open(os.path.join(ch_dir, "ch_0001_TR.json"), "w", encoding="utf-8") as f:
                    json.dump(tr_payload, f, indent=2, ensure_ascii=False)

                seed_gloss = {
                    "Apple Whiskey Sour": "Elmalı Viski Ekşisi",
                    "Basic Medicine": "Temel Tıp",
                    "Associate Professor": "Doçent",
                    "Church of Fool": "Aptal Kilisesi",
                    "Church of The Fool": "Aptal Kilisesi",
                    "Mr. Fool": "Bay Fool",
                    "The Fool": "Bay Aptal",
                    "Aurora Order": "Aurora Tarikatı",
                }
                gloss_fp = os.path.join(ndir, "glossary.json")
                with open(gloss_fp, "w", encoding="utf-8") as f:
                    json.dump(seed_gloss, f, indent=2, ensure_ascii=False)

                # Sol menüden Araçlar sekmesine tıkla
                hit_nav = check_element_hit_test(page, "#nav-btn-araclar")
                assert hit_nav["ok"], f"#nav-btn-araclar tıklanamıyor: {hit_nav}"
                page.click("#nav-btn-araclar")
                page.wait_for_selector("#tab-araclar.active", timeout=6000)
                page.wait_for_timeout(300)

                # 1280x800 sol kenar çubuğu görünürlük kontrolü (#sidebar-continue-card ve .sidebar-footer kesilmemeli)
                sb_check = page.evaluate("""() => {
                    const vh = window.innerHeight;
                    const nav = document.getElementById('nav-btn-araclar')?.getBoundingClientRect();
                    const scc = document.getElementById('sidebar-continue-card')?.getBoundingClientRect();
                    const foot = document.querySelector('.sidebar-footer')?.getBoundingClientRect();
                    return {
                        vh,
                        navOk: !!(nav && nav.height > 0 && nav.bottom <= vh + 1),
                        sccOk: !!(scc && scc.height > 0 && scc.bottom <= vh + 1),
                        footOk: !!(foot && foot.height > 0 && foot.bottom <= vh + 1),
                        sccBottom: scc ? Math.round(scc.bottom) : -1,
                        footBottom: foot ? Math.round(foot.bottom) : -1
                    };
                }""")
                assert sb_check["navOk"] and sb_check["sccOk"] and sb_check["footOk"], (
                    f"1280x800 sol kenar çubuğu taştı/kesildi: {sb_check}"
                )
                ov_1280 = check_horizontal_overflow(page, "S9_Tools_Cleaner_1280", recorder)
                assert ov_1280["overflowPx"] == 0, f"Araçlar 1280x800 yatay taşma: {ov_1280}"
                notes.append(f"1280x800 sidebar kontrolü: {sb_check}, yatay taşma={ov_1280['overflowPx']}px")

                # Hedef kitabı seç ve analiz et
                page.select_option("#sel-tools-novel", target_nid)
                page.click("#btn-tools-analyze-glossary")
                page.wait_for_function(
                    "() => document.getElementById('tools-stat-total')?.textContent.trim() === '8'",
                    timeout=8000,
                )
                page.wait_for_timeout(200)
                shots_taken.append(save_shot(page, "09_tools_cleaner_1280.png"))

                st_bloat = int(page.locator("#tools-stat-bloat").inner_text().strip() or "0")
                st_dupes = int(page.locator("#tools-stat-dupes").inner_text().strip() or "0")
                st_conf = int(page.locator("#tools-stat-conflicts").inner_text().strip() or "0")
                assert st_bloat >= 3, f"En az 3 şişkinlik beklenirken {st_bloat} bulundu"
                assert st_dupes == 1, f"1 kök kopyası beklenirken {st_dupes} bulundu"
                assert st_conf == 1, f"1 çelişki beklenirken {st_conf} bulundu"
                notes.append(f"İlk analiz: total=8, bloat={st_bloat}, dupes={st_dupes}, conflicts={st_conf}")

                # Şişkinlikleri temizle (onay modalıyla)
                page.click("#btn-tools-clean-bloat")
                page.wait_for_selector("#btn-mdl-do-confirm", timeout=5000)
                page.click("#btn-mdl-do-confirm")
                page.wait_for_function(
                    "() => document.getElementById('tools-stat-bloat')?.textContent.trim() === '0'",
                    timeout=8000,
                )
                page.wait_for_timeout(200)
                restore_enabled = page.evaluate("() => !document.getElementById('btn-tools-restore-backup')?.disabled")
                assert restore_enabled, "Temizleme sonrası 'Son Yedeği Geri Yükle' aktif olmalıydı"

                # Çelişkiyi 'Eski çevirilerde de güncelle' açık hâlde çöz (Fool -> Bay Aptal)
                page.fill("#tools-conflicts-list .tools-conflict-key-inp", "Fool")
                page.fill("#tools-conflicts-list .tools-conflict-val-inp", "Bay Aptal")
                page.click("#btn-tools-apply-conflicts")
                page.wait_for_selector("#btn-mdl-do-confirm", timeout=5000)
                page.click("#btn-mdl-do-confirm")
                page.wait_for_function(
                    "() => document.getElementById('tools-stat-conflicts')?.textContent.trim() === '0'",
                    timeout=8000,
                )
                page.wait_for_timeout(200)

                # Eski bölüm metninin gerçekten 'Bay Aptal' olarak güncellendiğini doğrula
                with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f:
                    ch1_after_conf = json.load(f)
                assert "Bay Aptal" in ch1_after_conf["paragraphs"][0] and "Bay Fool" not in ch1_after_conf["paragraphs"][0], (
                    f"Çelişki senkronizasyonu bölüm metnini güncellemedi: {ch1_after_conf['paragraphs'][0]}"
                )
                notes.append("Şişkinlik temizleme + çelişki çözümü + bölüm senkronizasyonu doğrulandı.")

                # Son yedeği geri yükle (çelişki öncesi yedeği geri getirir -> çelişki geri gelir)
                page.click("#btn-tools-restore-backup")
                page.wait_for_selector("#btn-mdl-do-confirm", timeout=5000)
                page.click("#btn-mdl-do-confirm")
                page.wait_for_function(
                    "() => parseInt(document.getElementById('tools-stat-conflicts')?.textContent.trim() || '0', 10) >= 1",
                    timeout=8000,
                )
                notes.append("Son yedeği geri yükleme (restore_glossary_backup) doğrulandı.")

                # Alt Sekme 2: İçe & Dışa Aktar (#tools-sub-io)
                page.click("#btn-tools-tab-io")
                page.wait_for_selector("#tools-sub-io.active", timeout=4000)
                page.wait_for_timeout(200)
                for io_id in (
                    "#btn-tools-import-pdf", "#btn-tools-import-package", "#btn-tools-import-txt",
                    "#btn-tools-export-package", "#btn-tools-export-pdf", "#btn-tools-export-epub",
                    "#btn-tools-export-html", "#btn-tools-export-txt"
                ):
                    hit_io = check_element_hit_test(page, io_id)
                    assert hit_io["ok"], f"İçe & Dışa Aktar butonu tıklanamıyor ({io_id}): {hit_io}"
                ov_io = check_horizontal_overflow(page, "S9_Tools_IO_1280", recorder)
                assert ov_io["overflowPx"] == 0, f"Araçlar İçe & Dışa Aktar 1280x800 taşma: {ov_io}"
                shots_taken.append(save_shot(page, "09_tools_io_1280.png"))
                notes.append("Araçlar → İçe & Dışa Aktar (3 içe + 5 dışa aktarma butonu) doğrulandı.")

                # Alt Sekme 3: Novel Geneli Bul & Güncelle (Önizle + Uygula)
                page.click("#btn-tools-tab-replace")
                page.wait_for_selector("#tools-sub-replace.active", timeout=4000)
                page.fill("#inp-tools-find", "Yalnız Bar")
                page.fill("#inp-tools-replace", "Alone Barı")
                page.click("#btn-tools-replace-preview")
                page.wait_for_function(
                    "() => document.getElementById('tools-replace-preview-box')?.innerText.includes('1 bölümde')",
                    timeout=8000,
                )
                page.wait_for_timeout(200)
                shots_taken.append(save_shot(page, "09_tools_replace_1280.png"))

                page.click("#btn-tools-replace-apply")
                page.wait_for_selector("#btn-mdl-do-confirm", timeout=5000)
                page.click("#btn-mdl-do-confirm")
                page.wait_for_function(
                    "() => document.getElementById('tools-replace-preview-box')?.innerText.includes('atomik olarak güncellendi')",
                    timeout=8000,
                )
                with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f:
                    ch1_after_rep = json.load(f)
                assert "Alone Barı" in ch1_after_rep["paragraphs"][1] and "Yalnız Bar" not in ch1_after_rep["paragraphs"][1], (
                    f"Bul & Güncelle bölüm metnini güncellemedi: {ch1_after_rep['paragraphs'][1]}"
                )
                notes.append("Bul & Güncelle önizleme + atomik uygulama doğrulandı.")

                # Alt Sekme 4: Model Dağılımı (#tools-sub-models) — #sel-tools-novel ile otomatik senkron
                page.click("#btn-tools-tab-models")
                page.wait_for_selector("#tools-sub-models.active", timeout=4000)
                page.wait_for_function(
                    "() => !document.getElementById('model-stats-summary')?.textContent.includes('taranıyor')",
                    timeout=8000,
                )
                page.click("#btn-model-stats-refresh")
                page.wait_for_timeout(300)
                ms_summary = page.locator("#model-stats-summary").inner_text()
                assert "Toplam" in ms_summary or "çevrilmiş" in ms_summary, f"Model dağılımı özeti beklenmedik: {ms_summary}"
                ov_ms = check_horizontal_overflow(page, "S9_Tools_Models_1280", recorder)
                assert ov_ms["overflowPx"] == 0, f"Araçlar Model Dağılımı 1280x800 taşma: {ov_ms}"
                shots_taken.append(save_shot(page, "09_tools_models_1280.png"))
                notes.append(f"Araçlar → Model Dağılımı senkronizasyonu doğrulandı: {ms_summary[:80]}")

                # Alt Sekme 5: Offline Çeviri Laboratuvarı (0 Kota)
                page.click("#btn-tools-tab-lab")
                page.wait_for_selector("#tools-sub-lab.active", timeout=4000)
                page.click("#btn-tools-lab-offline")
                page.wait_for_function(
                    "() => document.getElementById('tools-lab-status')?.textContent.includes('PASS')",
                    timeout=10000,
                )
                page.wait_for_timeout(200)
                lab_status_txt = page.locator("#tools-lab-status").inner_text()
                assert "20/20 PASS" in lab_status_txt, f"Offline laboratuvar 20/20 PASS dönmedi: {lab_status_txt}"
                shots_taken.append(save_shot(page, "09_tools_lab_1280.png"))
                notes.append(f"Offline laboratuvar UI sonucu: {lab_status_txt}")

                # 2K (2560x1440) ekran görüntüsü & yatay taşma kontrolü
                page.set_viewport_size({"width": 2560, "height": 1440})
                page.click("#btn-tools-tab-cleaner")
                page.wait_for_selector("#tools-sub-cleaner.active", timeout=4000)
                page.wait_for_timeout(250)
                ov_2k_tools = check_horizontal_overflow(page, "S9_Tools_Cleaner_2560", recorder)
                assert ov_2k_tools["overflowPx"] == 0, f"Araçlar 2560x1440 yatay taşma: {ov_2k_tools}"
                shots_taken.append(save_shot(page, "09_tools_cleaner_2560.png"))
                notes.append(f"Araçlar 2560x1440 yatay taşma: {ov_2k_tools['overflowPx']}px")

            run_scenario("S9_ToolsTab", "Araçlar Sekmesi (Sözlük Temizleyici, Bul & Güncelle, Laboratuvar)", scenario_9_tools_tab)

            # -----------------------------------------------------------------
            # SENARYO 10: İngilizce (en) Arayüz Modu & Serbest Çeviri Hedef Dili
            # -----------------------------------------------------------------
            def scenario_10_english_i18n_and_custom_target(notes):
                page.set_viewport_size({"width": 1280, "height": 800})
                page.click("#btn-sidebar-settings-gear")
                page.wait_for_selector("#tab-ayarlar.active", timeout=5000)
                page.click('[data-settings-sub="sub-ceviri"]')
                page.wait_for_selector("#sub-ceviri.active", timeout=4000)

                # 1) Arayüz dilini sayfa yenilemeden İngilizceye ('en') geçir
                page.select_option("#sel-ui-language", "en")
                page.wait_for_timeout(300)
                html_lang = page.evaluate("() => document.documentElement.getAttribute('lang')")
                assert html_lang == "en", f"Arayüz dili 'en' olmadı: {html_lang}"

                # 2) Çeviri hedef dilini bağımsız olarak serbest özel dil ('Italiano') yap
                page.select_option("#sel-translation-target-lang", "__custom__")
                page.wait_for_selector("#inp-translation-target-custom:not(.hidden)", timeout=4000)
                page.fill("#inp-translation-target-custom", "Italiano")
                page.locator("#inp-translation-target-custom").dispatch_event("change")
                page.wait_for_timeout(350)

                saved_s = api.get_settings()
                assert saved_s.get("language") == "en", f"Kaydedilen language 'en' değil: {saved_s.get('language')}"
                assert saved_s.get("translation_target_lang") == "Italiano", (
                    f"Serbest hedef dil kaydedilmedi: {saved_s.get('translation_target_lang')}"
                )
                notes.append("Arayüz dili='en' ve bağımsız serbest çeviri hedef dili='Italiano' kaydedildi.")

                # Görünür arayüz kromunda (dil isimleri ve roman içerikleri hariç) 0 Türkçe harf kontrolü
                def _find_visible_tr_chrome_leaks(label):
                    return page.evaluate("""() => {
                        const TR_RE = /[çğıöşüÇĞİÖŞÜ]/;
                        const IGNORE_WORDS = /Türkçe|Español|Français|Русский|日本語|Português/g;
                        const SKIP_CLOSEST = [
                            '#library-novels-container .nc-title',
                            '#library-novels-container .nc-author',
                            '#explore-novels-grid',
                            '#probe-chapters-list',
                            '#probe-title',
                            '#probe-author',
                            '#probe-synopsis',
                            '#scc-novel-title',
                            '#brb-novel-title',
                            '#brb-chapter-title',
                            '#header-reading-text',
                            '#bookmarks-list-container .compact-item',
                            '#reading-history-container .compact-item',
                            '#tools-io-selected-novel-name',
                            '#sel-tools-novel',
                            '#sel-translation-target-lang',
                            '#sel-ui-language',
                            '#toast-container',
                            '#model-stats-summary',
                            '#tools-glossary-meta',
                            '#tools-lab-status',
                            '#tools-lab-results',
                            '#tools-bloat-list',
                            '#tools-dupes-list',
                            '#tools-conflicts-list',
                            '#tools-replace-preview-box',
                            '#telemetry-model-table-sub',
                            '#telemetry-log-table-sub',
                            'select option'
                        ].join(',');
                        const leaks = [];
                        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                        let node;
                        while ((node = walker.nextNode())) {
                            const raw = (node.nodeValue || '').trim();
                            if (!raw) continue;
                            const el = node.parentElement;
                            if (!el) continue;
                            if (el.closest('script,style,datalist,option')) continue;
                            if (el.closest(SKIP_CLOSEST)) continue;
                            const st = window.getComputedStyle(el);
                            if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') continue;
                            const rect = el.getBoundingClientRect();
                            if (rect.width <= 0 || rect.height <= 0) continue;
                            const cleaned = raw.replace(IGNORE_WORDS, '');
                            if (TR_RE.test(cleaned)) {
                                leaks.push({ tag: el.tagName, id: el.id || '', text: cleaned.slice(0, 80) });
                            }
                        }
                        return leaks;
                    }""")

                # 1280x800 ekranlarda taşma (0px) + sıfır çevrilmemiş Türkçe karakter kontrolü
                checks_1280 = [
                    ("S10_EN_Settings_AI_1280", lambda: page.click('[data-settings-sub="sub-ceviri"]')),
                    ("S10_EN_Settings_Themes_1280", lambda: page.click('[data-settings-sub="sub-temalar"]')),
                    ("S10_EN_Settings_General_1280", lambda: page.click('[data-settings-sub="sub-genel"]')),
                    ("S10_EN_Settings_Mobile_1280", lambda: page.click('[data-settings-sub="sub-mobil"]')),
                    ("S10_EN_Library_1280", lambda: page.click("#nav-btn-kutuphane")),
                    ("S10_EN_Downloader_1280", lambda: page.click("#nav-btn-indirici")),
                    ("S10_EN_Queue_1280", lambda: page.click("#nav-btn-kuyruk")),
                    ("S10_EN_Bookmarks_1280", lambda: page.click("#nav-btn-yerimleri")),
                    ("S10_EN_Tools_1280", lambda: page.click("#nav-btn-araclar")),
                ]
                for lbl, act in checks_1280:
                    act()
                    page.wait_for_timeout(220)
                    ov = check_horizontal_overflow(page, lbl, recorder)
                    assert ov["overflowPx"] == 0, f"{lbl} yatay taşma: {ov}"
                    leaks = _find_visible_tr_chrome_leaks(lbl)
                    assert len(leaks) == 0, f"{lbl} İngilizce modda çevrilmemiş Türkçe metin bulundu: {leaks[:8]}"
                shots_taken.append(save_shot(page, "10_en_settings_1280.png"))

                # 2560x1440 (2K) İngilizce mod taşma kontrolü
                page.set_viewport_size({"width": 2560, "height": 1440})
                page.click("#btn-sidebar-settings-gear")
                page.wait_for_selector("#tab-ayarlar.active", timeout=4000)
                page.click('[data-settings-sub="sub-ceviri"]')
                page.wait_for_timeout(250)
                ov_2k_en_set = check_horizontal_overflow(page, "S10_EN_Settings_2560", recorder)
                assert ov_2k_en_set["overflowPx"] == 0, f"EN Ayarlar 2560x1440 taşma: {ov_2k_en_set}"
                shots_taken.append(save_shot(page, "10_en_settings_2560.png"))

                page.click("#nav-btn-kutuphane")
                page.wait_for_timeout(220)
                ov_2k_en_lib = check_horizontal_overflow(page, "S10_EN_Library_2560", recorder)
                assert ov_2k_en_lib["overflowPx"] == 0, f"EN Kütüphane 2560x1440 taşma: {ov_2k_en_lib}"
                notes.append("İngilizce (en) arayüz 1280x800 & 2560x1440 ekranlarda 0px taşma ve 0 çevrilmemiş Türkçe karakterle doğrulandı.")

            run_scenario("S10_EnglishI18n", "İngilizce (en) Arayüz Modu & Serbest Çeviri Hedef Dili", scenario_10_english_i18n_and_custom_target)

            browser.close()

    finally:
        # Sunucuyu kapat ve tüm global yolları eski haline getir + geçici klasörü sil
        try:
            if getattr(novel_main, "_LOCAL_HTTP_SERVER", None) is not None:
                novel_main._LOCAL_HTTP_SERVER.shutdown()
                novel_main._LOCAL_HTTP_SERVER.server_close()
                novel_main._LOCAL_HTTP_SERVER = None
                novel_main.SERVER_PORT = 0
        except Exception:
            pass

        novel_main.DEFAULT_LIBRARY_DIR = orig_state["DEFAULT_LIBRARY_DIR"]
        novel_main.CONFIG_DIR = orig_state["CONFIG_DIR"]
        novel_main.SETTINGS_FILE = orig_state["SETTINGS_FILE"]
        novel_main.BOOKMARKS_FILE = orig_state["BOOKMARKS_FILE"]
        novel_main.READING_HISTORY_FILE = orig_state["READING_HISTORY_FILE"]
        novel_main.INSTANCE_LOCK_FILE = orig_state["INSTANCE_LOCK_FILE"]
        novel_main.TRANSLATION_TELEMETRY_JSONL_FILE = orig_state["TRANSLATION_TELEMETRY_JSONL_FILE"]
        novel_main.TranslationTelemetryLogger._JSONL_LOG_PATH = orig_state["TELEMETRY_LOG_PATH"]
        novel_main.find_desktop_drive_folder = orig_state["find_desktop_drive_folder"]
        shutil.rmtree(temp_root, ignore_errors=True)

    # Markdown raporu üret
    write_markdown_report(recorder, shots_taken)

    passed_cnt = sum(1 for s in recorder.scenarios if s["passed"])
    total_cnt = len(recorder.scenarios)
    print(f"\n[E2E] ÖZET: {passed_cnt}/{total_cnt} senaryo PASS. Rapor: {REPORT_MD_PATH}")
    return 0 if passed_cnt == total_cnt else 1


def write_markdown_report(recorder, shots_taken):
    lines = []
    lines.append("# Revs Novel Studio v0.9 — Playwright E2E Test Raporu")
    lines.append("")
    lines.append(f"- **Tarih:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    passed_cnt = sum(1 for s in recorder.scenarios if s["passed"])
    total_cnt = len(recorder.scenarios)
    lines.append(f"- **Sonuç:** **{passed_cnt} / {total_cnt} PASS**")
    lines.append(f"- **Toplam JS `pageerror`:** {len(recorder.page_errors)}")
    lines.append(f"- **Toplam `console.error`:** {len(recorder.console_errors)}")
    lines.append(f"- **Toplam `/api/*` HTTP 4xx/5xx:** {len(recorder.api_http_errors)}")
    lines.append(f"- **Toplam Statik/Harici HTTP 4xx/5xx:** {len(recorder.asset_http_errors)}")
    lines.append(f"- **Toplam `requestfailed`:** {len(recorder.request_failures)}")
    lines.append("")

    lines.append("## Senaryo Sonuç Tablosu")
    lines.append("")
    lines.append("| # | Senaryo | Durum | Süre (sn) | Yakalanan Runtime Hata |")
    lines.append("|---|---------|-------|-----------|------------------------|")
    for s in recorder.scenarios:
        st = "✅ PASS" if s["passed"] else "❌ FAIL"
        lines.append(f"| `{s['id']}` | {s['title']} | {st} | {s['duration_s']} | {len(s['runtime_errors'])} |")
    lines.append("")

    lines.append("## Senaryo Detayları")
    lines.append("")
    for s in recorder.scenarios:
        st = "✅ PASS" if s["passed"] else "❌ FAIL"
        lines.append(f"### {s['id']} — {s['title']} ({st})")
        if s["exception"]:
            lines.append(f"- **Assertion / Test Hatası:** `{s['exception']}`")
        if s["runtime_errors"]:
            lines.append("- **Runtime Hataları:**")
            for rerr in s["runtime_errors"]:
                lines.append(f"  - `{rerr}`")
        for n in s["notes"]:
            lines.append(f"- {n}")
        lines.append("")

    lines.append("## Viewport Yatay Taşma Denetimi (`1280x800` & `2560x1440`)")
    lines.append("")
    lines.append("| Ekran | Viewport | `scrollWidth` | `innerWidth` | Taşma (px) | Taşan Öğeler |")
    lines.append("|-------|----------|---------------|--------------|------------|--------------|")
    for vf in recorder.viewport_findings:
        culp_str = ", ".join(
            f"{c['tag']}#{c['id']}.{c['cls'][:25]}(r={c['right']})" for c in vf["culprits"][:3]
        ) if vf["culprits"] else "-"
        lines.append(f"| `{vf['label']}` | {vf['viewport']} | {vf['scrollWidth']} | {vf['innerWidth']} | {vf['overflowPx']} | {culp_str} |")
    lines.append("")

    if recorder.asset_http_errors or recorder.request_failures:
        lines.append("## Harici / Statik Ağ Uyarıları (Bilgilendirme)")
        lines.append("")
        for ae in recorder.asset_http_errors[:30]:
            lines.append(f"- `[{ae['scenario']}]` HTTP {ae['status']} — `{ae['method']} {ae['url']}`")
        for rf in recorder.request_failures[:30]:
            lines.append(f"- `[{rf['scenario']}]` requestfailed (`{rf['failure']}`) — `{rf['method']} {rf['url']}`")
        lines.append("")

    lines.append("## Ekran Görüntüleri")
    lines.append("")
    for sp in shots_taken:
        rel = os.path.relpath(sp, REPORTS_DIR).replace("\\", "/")
        lines.append(f"- `{rel}` (`{sp}`)")
    lines.append("")

    with open(REPORT_MD_PATH, "w", encoding="utf-8") as rf:
        rf.write("\n".join(lines))


if __name__ == "__main__":
    sys.exit(run_all_e2e_tests())
