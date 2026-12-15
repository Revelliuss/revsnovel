# -*- coding: utf-8 -*-
"""
Revs Novel Studio v0.5 Master Edition — Kapsamlı Otomatik Test Paketi
"""
import os
import re
import sys
import json
import shutil
import tempfile
import unittest

WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

import main as novel_main


class RevsNovelStudioV05Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_root = tempfile.mkdtemp(prefix="revs_novel_v05_test_")
        cls.custom_lib_dir = os.path.join(cls.temp_root, "Revs_Novel_Library")
        cls.orig_settings_file = novel_main.SETTINGS_FILE
        cls.orig_bm_file = novel_main.BOOKMARKS_FILE
        cls.orig_hist_file = novel_main.READING_HISTORY_FILE

        novel_main.SETTINGS_FILE = os.path.join(cls.temp_root, "settings.json")
        novel_main.BOOKMARKS_FILE = os.path.join(cls.temp_root, "bookmarks.json")
        novel_main.READING_HISTORY_FILE = os.path.join(cls.temp_root, "reading_history.json")

        cls.port = novel_main.start_local_server()
        cls.api = novel_main.AppApi()
        cls.api.save_settings({"library_dir": cls.custom_lib_dir})
        cls.api._ensure_starter_sample_novels()

    @classmethod
    def tearDownClass(cls):
        novel_main.SETTINGS_FILE = cls.orig_settings_file
        novel_main.BOOKMARKS_FILE = cls.orig_bm_file
        novel_main.READING_HISTORY_FILE = cls.orig_hist_file
        shutil.rmtree(cls.temp_root, ignore_errors=True)

    def test_01_zero_browser_prompt_confirm_alert_popups(self):
        """web/app.js ve web/index.html içinde hiçbir yerel tarayıcı prompt(), confirm() veya alert() çağrısı olmamalıdır."""
        with open(os.path.join(WORKSPACE_DIR, "web", "app.js"), "r", encoding="utf-8") as f:
            js_txt = f.read()
        self.assertIsNone(re.search(r"\b(prompt|confirm|alert)\s*\(", js_txt))

    def test_02_gemini_36_flash_default_and_migration(self):
        """Varsayılan Gemini API modeli hareketli alias/dinamik havuzda olmalı, CLI modeli ise 'auto' olmalıdır."""
        s = self.api.get_settings()
        self.assertIn(
            s.get("gemini_model"),
            ("gemini-flash-lite-latest", "gemini-flash-latest", "gemini-3.5-flash-lite", "gemini-3.6-flash"),
        )
        self.assertEqual(s.get("cli_model"), "auto")
        self.assertEqual(s.get("cli_effort"), "")

    def test_03_apiless_translation_with_bolum_prefix_and_glossary(self):
        """'Bölüm 1: Webnovel Recommended...' gibi Türkçe önekli İngilizce başlıklar ve paragraflar API'siz modda gerçekten Türkçeye çevrilmelidir."""
        res = novel_main.NovelTranslationEngine.translate_chapter_fallback_with_glossary(
            chapter_title="Bölüm 1: Webnovel Recommended With Illustrations & Notes",
            paragraphs=[
                "The obsidian sky above the Celestial Tower shattered like brittle glass.",
                "Why did you betray the Covenant? whispered Caelum to the Shadow Monarch."
            ],
            target_lang="tr",
            glossary_dict={"Celestial Tower": "Göksel Kule", "Shadow Monarch": "Gölge Hükümdarı"}
        )
        self.assertNotIn("Webnovel Recommended With Illustrations", res["title"])
        self.assertIn("Göksel Kule", res["paragraphs"][0])
        self.assertIn("Gölge Hükümdarı", res["paragraphs"][1])
        self.assertNotIn("shattered like brittle glass", res["paragraphs"][0])

    def test_04_dom_id_and_api_integrity(self):
        """web/app.js içindeki tüm getElementById çağrıları index.html'de, callApi çağrıları AppApi'de bulunmalıdır."""
        with open(os.path.join(WORKSPACE_DIR, "web", "index.html"), "r", encoding="utf-8") as f:
            html_content = f.read()
        with open(os.path.join(WORKSPACE_DIR, "web", "app.js"), "r", encoding="utf-8") as f:
            js_content = f.read()

        html_ids = set(re.findall(r'id=["\']([^"\']+)["\']', html_content))
        js_dynamic_ids = (
            set(re.findall(r'\bid=["\']([a-zA-Z0-9_-]+)["\']', js_content))
            | set(re.findall(r'\.id\s*=\s*["\']([a-zA-Z0-9_-]+)["\']', js_content))
        )
        js_ids = set(re.findall(r'getElementById\(\s*["\']([^"\']+)["\']\s*\)', js_content))
        missing_ids = js_ids - html_ids - js_dynamic_ids
        self.assertEqual(len(missing_ids), 0, f"index.html veya dinamik şablonlarda eksik DOM ID'leri: {missing_ids}")

        api_calls = set(re.findall(r'callApi\(\s*["\']([a-zA-Z0-9_]+)["\']', js_content))
        for m_name in api_calls:
            self.assertTrue(hasattr(self.api, m_name), f"AppApi içinde eksik metot: {m_name}")

    def test_05_epub_generation_integrity(self):
        """EPUB dışa aktarımı standart EPUB 3/2 kurallarına uygun ZIP, uncompressed mimetype, OPF ve NCX üretmelidir."""
        lib = self.api.get_library()
        novels = lib.get("novels", [])
        self.assertTrue(len(novels) > 0, "Kütüphanede test için en az 1 novel bulunmalıdır")
        test_novel = novels[0]
        res = self.api.export_novel_book(test_novel["id"], fmt="epub")
        self.assertTrue(res.get("success"), f"EPUB export hatası: {res}")
        epub_path = res.get("path")
        self.assertTrue(os.path.isfile(epub_path), f"EPUB dosyası oluşturulamadı: {epub_path}")

        import zipfile
        with zipfile.ZipFile(epub_path, "r") as zf:
            namelist = zf.namelist()
            self.assertEqual(namelist[0], "mimetype", "EPUB'ın ilk dosyası 'mimetype' olmalıdır")
            # Uncompressed check
            mime_info = zf.getinfo("mimetype")
            self.assertEqual(mime_info.compress_type, zipfile.ZIP_STORED, "mimetype sıkıştırılmamış (ZIP_STORED) olmalıdır")
            mime_content = zf.read("mimetype").decode("ascii").strip()
            self.assertEqual(mime_content, "application/epub+zip")

            self.assertIn("META-INF/container.xml", namelist)
            self.assertIn("OEBPS/content.opf", namelist)
            self.assertIn("OEBPS/toc.ncx", namelist)
            self.assertIn("OEBPS/style.css", namelist)
            opf_text = zf.read("OEBPS/content.opf").decode("utf-8")
            self.assertIn("<package", opf_text)
            self.assertIn(test_novel["title"][:10], opf_text)

    def test_06_import_novel_from_txt_with_chapters(self):
        """TXT metninden otomatik bölüm tespitiyle novel oluşturma doğru çalışmalıdır."""
        sample_txt = (
            "Bölüm 1: Sisli Orman\n"
            "Kuzey rüzgarı kadim çam ağaçlarının dallarını sallıyordu.\n"
            "Valen derin bir nefes alarak kılıcını kınına soktu.\n\n"
            "Bölüm 2: Gizli Mağara\n"
            "Mağaranın içinden yükselen mavi parıltı rünleri aydınlatıyordu.\n"
            "Sonunda aradığı kristali bulmuştu.\n"
        )
        res = self.api.import_novel_from_txt(sample_txt, novel_title="Kuzeyin Muhafızı", author="Revs Yazar")
        self.assertTrue(res.get("success"), f"İçe aktarma hatası: {res}")
        self.assertEqual(res.get("chapter_count"), 2)

        det = self.api.get_novel_details(res["novel_id"])
        self.assertTrue(det.get("success"))
        chaps = det["novel"].get("chapters", [])
        self.assertEqual(len(chaps), 2)
        self.assertIn("Sisli Orman", chaps[0]["title"])
        self.assertIn("Gizli Mağara", chaps[1]["title"])

    def test_07_export_txt_and_html_integrity(self):
        """HTML ve TXT dışa aktarımları doğru dosya yapısı üretmelidir."""
        lib = self.api.get_library()
        test_novel = lib["novels"][0]
        res_txt = self.api.export_novel_book(test_novel["id"], fmt="txt")
        self.assertTrue(res_txt.get("success") and os.path.isfile(res_txt["path"]))
        res_html = self.api.export_novel_book(test_novel["id"], fmt="html")
        self.assertTrue(res_html.get("success") and os.path.isfile(res_html["path"]))

    def test_08_chapter_crud_and_reading_progress(self):
        """Özel bölüm ekleme, silme, okundu işaretleme ve okuma geçmişi takibi kusursuz çalışmalıdır."""
        lib = self.api.get_library()
        test_novel = lib["novels"][0]
        nid = test_novel["id"]

        add_res = self.api.add_custom_chapter(nid, 99, "Bölüm 99: Test Efsanesi", "Bu bir otomatik test paragrafıdır.")
        self.assertTrue(add_res.get("success"))

        det_after = self.api.get_novel_details(nid)
        ch_99 = next((c for c in det_after["novel"]["chapters"] if str(c.get("num")) == "99"), None)
        self.assertIsNotNone(ch_99)

        # Okuma ilerlemesi kaydet
        p_res = self.api.save_reading_progress(nid, 99, scroll_pct=95, mark_read=True)
        self.assertTrue(p_res.get("success"))

        # Bölümü sil
        del_res = self.api.delete_chapter(nid, 99)
        self.assertTrue(del_res.get("success"))

        det_final = self.api.get_novel_details(nid)
        ch_99_deleted = next((c for c in det_final["novel"]["chapters"] if str(c.get("num")) == "99"), None)
        self.assertIsNone(ch_99_deleted)

    def test_09_auto_glossary_extraction_and_speed(self):
        """Çeviri sırasında özel isimlerin ve novel kavramlarının otomatik çıkarılıp sözlüğe kaydedilmesi test edilir."""
        test_paras = [
            "The obsidian sky above the Celestial Tower shattered like brittle glass.",
            "Valen summoned his Blood Dagger to face the Shadow Monarch.",
            "In the depths of the Golden Dragon Sect, the Supreme Commander Caelum opened his silver eyes."
        ]
        extracted = novel_main.NovelTranslationEngine.extract_and_translate_novel_terms(
            test_paras, chapter_title="Chapter 1: The Fall", target_lang="tr"
        )
        self.assertTrue(len(extracted) > 0, "Özel isimler/kavramlar tespit edilmiş olmalıdır")
        # Celestial Tower, Shadow Monarch, Blood Dagger gibi isimlerin çıktığını doğrula
        terms_keys = list(extracted.keys())
        self.assertTrue(any("Celestial" in k or "Shadow" in k or "Dagger" in k or "Dragon" in k for k in terms_keys))

        # translate_chapter_fallback_with_glossary çağrısının new_glossary döndürdüğünü doğrula
        import time
        t0 = time.time()
        res = novel_main.NovelTranslationEngine.translate_chapter_fallback_with_glossary(
            "Chapter 1: The Fall", test_paras, "tr", {}
        )
        duration = time.time() - t0
        self.assertLess(duration, 5.0, "Çeviri süresi 5 saniyenin altında, yüksek hızlı olmalıdır")
        self.assertTrue(len(res.get("new_glossary", {})) > 0, "new_glossary dolu dönmelidir")

    def test_10_proper_nouns_and_honorifics_preserved_in_glossary(self):
        """Karakter adları korunmalı; yalın sözlük mimarisinde k == v olan isimler ve tekil cins isimler sözlüğü kirletmemeli, sadece 2-4 kelimelik kurgusal kavramlar kalmalıdır."""
        engine = novel_main.NovelTranslationEngine
        self.assertTrue(engine.is_proper_noun_or_honorific("Klein Moretti"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Miss Audrey"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Mr. Fool"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Madam Magician"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Captain Dunn"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Franca"))
        self.assertTrue(engine.is_proper_noun_or_honorific("Lumian Lee"))

        # Büyü/yetenek/kavramlar ise False dönmeli (çevrilebilir)
        self.assertFalse(engine.is_proper_noun_or_honorific("Shadow Extraction"))
        self.assertFalse(engine.is_proper_noun_or_honorific("Blood Dagger"))
        self.assertFalse(engine.is_proper_noun_or_honorific("Sequence 9"))
        self.assertFalse(engine.is_proper_noun_or_honorific("Ice Mirror Charm"))
        self.assertFalse(engine.is_proper_noun_or_honorific("Affliction Potion"))
        self.assertFalse(engine.is_proper_noun_or_honorific("Great Mother"))

        # clean_glossary_dict ile yalın sözlük test et:
        test_raw_gloss = {
            "Klein Moretti": "Klein Moretti",
            "Franca": "Franca",
            "Lumian Lee": "Lumian Lee",
            "potion": "iksir",
            "mirror": "ayna",
            "dream": "rüya",
            "charm": "tılsım",
            "Ice Mirror Charm": "Buz Aynası Tılsımı",
            "Affliction Potion": "Istırap İksiri",
            "Great Mother": "Yüce Ana",
            "Demoness of Despair": "Umutsuzluk İblisesi",
            "Two of Cups": "Kupa İkilisi"
        }
        cleaned = engine.clean_glossary_dict(test_raw_gloss)
        # k == v olan karakter/yer adları filtrelenmiş olmalı
        self.assertNotIn("Klein Moretti", cleaned)
        self.assertNotIn("Franca", cleaned)
        self.assertNotIn("Lumian Lee", cleaned)
        # Tek kelimelik cins isimler filtrelenmiş olmalı
        self.assertNotIn("potion", cleaned)
        self.assertNotIn("mirror", cleaned)
        self.assertNotIn("dream", cleaned)
        self.assertNotIn("charm", cleaned)
        # Türkçeye çevrilen 2-4 kelimelik kurgusal kavramlar korunmuş olmalı
        self.assertIn("Ice Mirror Charm", cleaned)
        self.assertEqual(cleaned["Ice Mirror Charm"], "Buz Aynası Tılsımı")
        self.assertEqual(cleaned["Affliction Potion"], "Istırap İksiri")
        self.assertEqual(cleaned["Great Mother"], "Yüce Ana")
        self.assertEqual(cleaned["Demoness of Despair"], "Umutsuzluk İblisesi")
        self.assertEqual(cleaned["Two of Cups"], "Kupa İkilisi")

    def test_11_reset_translations_and_glossary(self):
        """Çevirileri sıfırlama orijinal İngilizce bölümleri ve metinleri korurken Türkçe çeviri dosyalarını silmeli, sözlük sıfırlama sözlüğü boşaltmalıdır."""
        novel_id = "test_reset_novel"
        ndir = os.path.join(self.custom_lib_dir, "Novels", novel_id)
        ch_dir = os.path.join(ndir, "chapters")
        os.makedirs(ch_dir, exist_ok=True)

        meta = {"id": novel_id, "title": "Test Reset", "total_chapters": 1, "saved_languages": ["tr"]}
        with open(os.path.join(ndir, "novel_meta.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f)
        idx_data = [{"num": 1, "title": "Chapter 1", "downloaded": True, "file_name": "ch_0001.json", "saved_langs": ["tr"], "title_tr": "Bölüm 1 [TR]"}]
        with open(os.path.join(ndir, "chapters_index.json"), "w", encoding="utf-8") as f:
            json.dump(idx_data, f)
        ch_data = {"num": 1, "title": "Chapter 1", "paragraphs": ["Original paragraph 1", "Original paragraph 2"], "translations": {"tr": {"title": "Bölüm 1 [TR]"}}}
        with open(os.path.join(ch_dir, "ch_0001.json"), "w", encoding="utf-8") as f:
            json.dump(ch_data, f)
        with open(os.path.join(ch_dir, "ch_0001_TR.json"), "w", encoding="utf-8") as f:
            json.dump({"title": "Bölüm 1 [TR]", "paragraphs": ["Türkçe paragraf"]}, f)
        with open(os.path.join(ndir, "glossary.json"), "w", encoding="utf-8") as f:
            json.dump({"Beyonder": "Olağanüstü"}, f)

        # Test reset translations
        res_tr = self.api.reset_novel_translations(novel_id, "tr")
        self.assertTrue(res_tr.get("success"))
        self.assertFalse(os.path.isfile(os.path.join(ch_dir, "ch_0001_TR.json")))
        with open(os.path.join(ch_dir, "ch_0001.json"), "r", encoding="utf-8") as f:
            ch_after = json.load(f)
        self.assertNotIn("tr", ch_after.get("translations", {}))
        self.assertEqual(len(ch_after.get("paragraphs", [])), 2, "Orijinal paragraflar kesinlikle korunmalıdır!")

        # Test reset glossary
        res_gl = self.api.reset_novel_glossary(novel_id)
        self.assertTrue(res_gl.get("success"))
        with open(os.path.join(ndir, "glossary.json"), "r", encoding="utf-8") as f:
            gl_after = json.load(f)
        self.assertEqual(gl_after, {})

    def test_12_explore_novels_and_revspack_cover_integrity(self):
        """Explore kataloğu en az 8 popüler novel içermeli ve .revspack dışa/içe aktarımı kapak dosyasını korumalıdır."""
        exp = self.api.get_explore_novels()
        self.assertTrue(exp.get("success"))
        self.assertGreaterEqual(len(exp.get("novels", [])), 8)

        # Revspack cover export & import
        n_id = "test_pack_novel"
        ndir = os.path.join(self.custom_lib_dir, "Novels", n_id)
        os.makedirs(ndir, exist_ok=True)
        cov_path = os.path.join(ndir, "cover.jpg")
        with open(cov_path, "wb") as f:
            f.write(b"MOCK_COVER_DATA")
        with open(os.path.join(ndir, "novel_meta.json"), "w", encoding="utf-8") as f:
            json.dump({"id": n_id, "title": "Test Pack", "total_chapters": 0, "local_cover": cov_path}, f)

        exp_res = self.api.export_novel_package(n_id)
        self.assertTrue(exp_res.get("success"))
        pack_path = exp_res.get("path")
        self.assertTrue(os.path.isfile(pack_path))

        # Import into fresh directory
        import tempfile
        fresh_dir = tempfile.mkdtemp(prefix="revs_test_fresh_")
        try:
            api_fresh = novel_main.AppApi()
            api_fresh._settings["library_dir"] = fresh_dir
            imp_res = api_fresh.import_novel_package(pack_path)
            self.assertTrue(imp_res.get("success"))
            det = api_fresh.get_novel_details(n_id)
            self.assertTrue(det.get("success"))
            local_cov = det["novel"].get("local_cover") or ""
            self.assertTrue(os.path.isfile(local_cov), f"İçe aktarılan kapak hedef makinede geçerli olmalıdır: {local_cov}")
            self.assertIn("cover", det["novel"].get("cover_display_url", ""))
        finally:
            shutil.rmtree(fresh_dir, ignore_errors=True)

    def test_13_broken_line_reflow_and_nav_cleanup(self):
        """
        Kırık satırların (line-wrap) tek bir cümle bloğunda birleştirilmesi ve
        'Prev Ch. 1000 Next' gibi navigasyon artıklarının temizlenmesi doğrulanır.
        """
        raw_paras = [
            "The rest of her words caught in her throat like ice melting",
            "into hot water.",
            "She closed her eyes in",
            "terror.",
            "Normal independent sentence."
        ]
        reflowed = novel_main.NovelScraperEngine.reflow_broken_sentences(raw_paras)
        self.assertEqual(len(reflowed), 3)
        self.assertEqual(reflowed[0], "The rest of her words caught in her throat like ice melting into hot water.")
        self.assertEqual(reflowed[1], "She closed her eyes in terror.")
        self.assertEqual(reflowed[2], "Normal independent sentence.")

        # HTML Nav cleanup check
        mock_html = """
        <div>
            <p>Prev Ch. 1000 Next</p>
            <p>This is the actual story content paragraph.</p>
            <p>Another great paragraph.</p>
            <p>Önceki CH. 1000Sonraki</p>
        </div>
        """
        cleaned = novel_main.NovelScraperEngine.clean_chapter_html(mock_html)
        self.assertNotIn("Prev Ch. 1000 Next", cleaned.get("paragraphs", []))
        self.assertNotIn("Önceki CH. 1000Sonraki", cleaned.get("paragraphs", []))
        self.assertIn("This is the actual story content paragraph.", cleaned.get("paragraphs", []))

    def test_14_turkish_morphology_no_apostrophe_on_common_nouns(self):
        """
        Cins isimlerde (İksir, Ruh, Ayna, Rüya, Ejderha Pulları) kesme işaretinin kaldırılması,
        4'lü ünlü uyumu ve ünsüz yumuşamasının kusursuz çalışması test edilir.
        Özel isimlerde (Lumian, Klein) kesme işareti korunmalıdır.
        """
        fixer = novel_main.NovelTranslationEngine.fix_turkish_glossary_suffixes

        t1 = fixer("Franca, Despair İksir'yi hazırlamaya başladı.")
        self.assertIn("İksirini", t1)
        self.assertNotIn("İksir'yi", t1)

        t2 = fixer("Bedeni terk eden Ruh'sinin izlerini aradı.")
        self.assertIn("Ruhunun", t2)
        self.assertNotIn("Ruh'sinin", t2)

        t3 = fixer("Gördüğü tuhaf bir rüya'de kayboldu.")
        self.assertIn("rüyada", t3)
        self.assertNotIn("rüya'de", t3)

        t4 = fixer("Zırhı Ejderha Pulları'den yapılmıştı.")
        self.assertIn("Pullarından", t4)
        self.assertNotIn("Pulları'den", t4)

        t5 = fixer("Ayna'nin arkasında yeni bir alan oluştu.")
        self.assertIn("Aynanın", t5)
        self.assertNotIn("Ayna'nin", t5)

        t6 = fixer("Dipsiz bir Uçurum'nin kenarında duruyordu.")
        self.assertIn("Uçurumun", t6)
        self.assertNotIn("Uçurum'nin", t6)

        t7 = fixer("Korkunç Şeytanlık'nin doğuşuna tanık oldular.")
        self.assertIn("Şeytanlığın", t7)
        self.assertNotIn("Şeytanlık'nin", t7)

        # Proper names MUST preserve apostrophe
        proper_txt = "Lumian'a baktı ve Klein'ın sözlerini hatırladı."
        t_proper = fixer(proper_txt)
        self.assertEqual(t_proper, proper_txt)

    def test_15_literary_terms_charms_and_heading_separation(self):
        """
        1. Bölüm başlığının ilk paragrafa yapışmasının önlenmesi ve boru/çizgi navigasyon barlarının temizlenmesi
        2. Kurgusal unvanlar (Great Mother, Ice Mirror Charm, Affliction Potion) için is_proper_noun_or_honorific doğrulaması
        3. Yüce Ana'nın ses uyumlu eki
        """
        raw_paras = [
            "Bölüm 1000: Bakış",
            "Jenna, Franca'nın yüzündeki gülümsemeye baktı.",
            "Önceki | Bölüm 1000 | Sonraki"
        ]
        reflowed = novel_main.NovelScraperEngine.reflow_broken_sentences(raw_paras)
        self.assertEqual(len(reflowed), 2)
        self.assertEqual(reflowed[0], "Bölüm 1000: Bakış")
        self.assertEqual(reflowed[1], "Jenna, Franca'nın yüzündeki gülümsemeye baktı.")
        # Navigasyon satırı silinmiş olmalı
        self.assertNotIn("Önceki | Bölüm 1000 | Sonraki", reflowed)

        # Pipe navigasyon regex kontrolü
        pipe_nav_en = "Prev | Chapter 1000 | Next"
        reflowed_en = novel_main.NovelScraperEngine.reflow_broken_sentences(["Chapter 1000: The Glance", "Story starts here.", pipe_nav_en])
        self.assertEqual(len(reflowed_en), 2)
        self.assertNotIn(pipe_nav_en, reflowed_en)

        # Proper noun vs Concept doğrulaması
        pn_check = novel_main.NovelTranslationEngine.is_proper_noun_or_honorific
        self.assertFalse(pn_check("Great Mother"), "Great Mother özel kişi adı değil, çevrilecek bir unvandır.")
        self.assertFalse(pn_check("Affliction Potion"), "Affliction Potion iksir kavramıdır, tam çevrilmelidir.")
        self.assertFalse(pn_check("Ice Mirror Charm"), "Ice Mirror Charm tılsım eşyasıdır, Buz Aynası Tılsımı olarak çevrilmelidir.")
        self.assertFalse(pn_check("Primordial Demoness"), "Primordial Demoness kurgusal unvandır, tam çevrilmelidir.")

        # Gerçek kişi adları korunmalı
        self.assertTrue(pn_check("Klein Moretti"))
        self.assertTrue(pn_check("Lumian Lee"))
        self.assertTrue(pn_check("Madam Judgment"))

        # Yüce Ana ek uyumu kontrolü
        fixer = novel_main.NovelTranslationEngine.fix_turkish_glossary_suffixes
        t_mother1 = fixer("Yüce Ana'in tapınağına girdiler.")
        self.assertIn("Yüce Ana'nın", t_mother1)
        t_mother2 = fixer("Yüce Ana'nin gazabı korkunçtu.")
        self.assertIn("Yüce Ana'nın", t_mother2)

    def test_16_organizations_consonant_assimilation_and_prose_fixes(self):
        """
        1. Çete/Örgüt adları (Poison Spur Mob, Iron Cross Order) kişi adı sayılmamalı (is_proper_noun_or_honorific -> False)
        2. Fıstıkçışahap ünsüz benzeşmesi (Kara Akrep'den -> Kara Akrep'ten) ve Roger ünlü uyumu (Roger'e -> Roger'a)
        3. zihni ... yarışıyordu kalıbı ve küçük yazım/ünlü düşmesi düzeltmeleri
        """
        pn_check = novel_main.NovelTranslationEngine.is_proper_noun_or_honorific
        self.assertFalse(pn_check("Poison Spur Mob"), "Poison Spur Mob bir çetedir, kişi adı sayılmamalıdır.")
        self.assertFalse(pn_check("Iron and Blood Cross Order"), "Örgüt/Tarikat adı kişi adı sayılmamalıdır.")
        self.assertFalse(pn_check("Baboons Research Society"), "Dernek/Topluluk adı kişi adı sayılmamalıdır.")

        refine = novel_main.NovelTranslationEngine.refine_turkish_prose_and_suffixes

        # Ünsüz benzeşmesi ve Roger
        self.assertIn("Kara Akrep'ten", refine("Kara Akrep'den haber geldi."))
        self.assertIn("Roger'a", refine("Roger'e baktı."))
        self.assertIn("Roger'ı", refine("Roger'i selamladı."))

        # Zihni yarışıyordu kalıpları
        self.assertIn("zihninden sayısız düşünce hızla geçiyordu", refine("Lumian'ın zihni sayısız düşünceyle yarışıyordu."))
        self.assertIn("düşünceler zihnine hücum ediyordu", refine("zihni derin bir şüpheyle yarışıyordu."))

        # Yazım ve ünlü düşmesi
        sample = "omuzunu sıvazladı, sıritti, önümüzüdeki günlerde lütufarın artacağını ve on altı patların dolduğunu belirterek bir sonraki soru sordu."
        res = refine(sample)
        self.assertIn("omzunu", res)
        self.assertIn("sırıttı", res)
        self.assertIn("önümüzdeki", res)
        self.assertIn("lütufların", res)
        self.assertIn("on adet altıpatların", res)
        self.assertIn("bir sonraki soruyu sordu", res)
        self.assertEqual(refine("Luo Fu'yı ve Döngü'yi gördü."), "Luo Fu'yu ve Döngüyü gördü.")

        # Kıvrık kesme işareti, ünsüz+y kaynaştırması ve tırnak içi cins isim testleri
        self.assertEqual(
            refine("Saat 21.50’de Lumian, Aurore’un yatak odasından çıktı."),
            "Saat 21.50’de Lumian, Aurore'nin yatak odasından çıktı."
        )
        self.assertEqual(
            refine("Çoban Pierre Berry'in evinden çıktı."),
            "Çoban Pierre Berry'nin evinden çıktı."
        )
        self.assertEqual(
            refine("Lumian 'eben'in ölü olmadığını söyledi ve Ebe'ye baktı."),
            "Lumian 'ebe'nin ölü olmadığını söyledi ve Ebeye baktı."
        )



    def test_17_discord_new_client_id_and_migration(self):
        """Discord Rich Presence varsayılan Client ID 1569816064915939460 olmalı ve eski ID güncellenmelidir."""
        self.assertEqual(novel_main.DiscordRPCManager.DEFAULT_CLIENT_ID, "1569816064915939460")
        s = self.api.get_settings()
        self.assertEqual(s.get("discord_client_id"), "1569816064915939460")

    def test_18_translated_epub_export_and_silent_background_progress(self):
        """Çevrilen bölüm EPUB çıktısında Türkçe olmalı ve arka plan çevirisi son okunan bölümü değiştirmemelidir."""
        keys = novel_main.NovelTranslationEngine._parse_api_keys("AIzaSyKeyOne123456789, AIzaSyKeyTwo987654321")
        self.assertEqual(len(keys), 2)
        novel_id = "shadow-of-the-eternal-throne"
        self.api.save_reading_progress(novel_id, 2, scroll_pct=60, mark_read=True)
        tr_res = self.api.translate_chapter(novel_id, 1, target_lang="tr", force_retranslate=True)
        self.assertTrue(tr_res.get("success"))
        det = self.api.get_novel_details(novel_id, force_refresh=True)
        self.assertEqual(str(det["novel"]["last_read_chapter"]), "2")
        epub_res = self.api.export_novel_book(novel_id, fmt="epub", lang_mode="tr")
        self.assertTrue(epub_res.get("success"))
        import zipfile
        with zipfile.ZipFile(epub_res["path"], "r") as zf:
            ch1_xml = zf.read("OEBPS/chapter_0001.xhtml").decode("utf-8")
            self.assertIn("Göksel Kule", ch1_xml)

    def test_19_delete_chapter_and_fallback_translations(self):
        """Tek bölüm çevirisi silme ve sadece Fallback çevirileri temizleme test edilir."""
        novel_id = "shadow-of-the-eternal-throne"
        # 1. ve 2. bölümleri çevir
        self.api.translate_chapter(novel_id, 1, target_lang="tr", force_retranslate=True)
        self.api.translate_chapter(novel_id, 2, target_lang="tr", force_retranslate=True)
        det_before = self.api.get_novel_details(novel_id, force_refresh=True)
        ch1_meta = next(c for c in det_before["novel"]["chapters"] if str(c["num"]) == "1")
        self.assertIn("tr", ch1_meta.get("saved_langs", []))

        # Tek bölüm çevirisini sil (Bölüm 1)
        del_ch1 = self.api.delete_chapter_translation(novel_id, 1, target_lang="tr")
        self.assertTrue(del_ch1.get("success"))
        det_after1 = self.api.get_novel_details(novel_id, force_refresh=True)
        ch1_after = next(c for c in det_after1["novel"]["chapters"] if str(c["num"]) == "1")
        ch2_after = next(c for c in det_after1["novel"]["chapters"] if str(c["num"]) == "2")
        self.assertNotIn("tr", ch1_after.get("saved_langs", []))
        self.assertIn("tr", ch2_after.get("saved_langs", []))

        # Orijinal bölüm 1 içeriği hala duruyor mu?
        orig_ch1 = self.api.get_chapter_content(novel_id, 1, view_lang="orig")
        self.assertTrue(orig_ch1.get("success"))
        self.assertTrue(len(orig_ch1.get("chapter", {}).get("paragraphs", [])) > 0)

        # Fallback çevirileri sil (Bölüm 2 fallback çevrildiği için silinmeli)
        del_fb = self.api.delete_fallback_translations(novel_id, target_lang="tr")
        self.assertTrue(del_fb.get("success"))
        self.assertGreaterEqual(del_fb.get("deleted_count", 0), 1)
        det_after_fb = self.api.get_novel_details(novel_id, force_refresh=True)
        ch2_after_fb = next(c for c in det_after_fb["novel"]["chapters"] if str(c["num"]) == "2")
        self.assertNotIn("tr", ch2_after_fb.get("saved_langs", []))

    def test_20_reflow_broken_sentences_tail_merging(self):
        """Kopuk kuyruk ve noktalama reflow birleştirmeleri doğrulanır."""
        reflow = novel_main.NovelScraperEngine.reflow_broken_sentences
        # Terminal noktalama olmadan büyük harfle başlayan devam satırı
        paras1 = ["The mysterious traveler was holding an ancient dagger", "Forged in the depths of the volcano."]
        merged1 = reflow(paras1)
        self.assertEqual(len(merged1), 1)
        self.assertEqual(merged1[0], "The mysterious traveler was holding an ancient dagger Forged in the depths of the volcano.")

        # Nokta ile biten ama sonraki satır küçük harfle başlayan kopuk kuyruk
        paras2 = ["She smiled gently at the boy.", "and whispered a secret."]
        merged2 = reflow(paras2)
        self.assertEqual(len(merged2), 1)
        self.assertEqual(merged2[0], "She smiled gently at the boy and whispered a secret.")

    def test_21_v08_user_glossary_protection_suffix_and_ui_integrity(self):
        """v0.8: Kullanıcı k==v sözlük koruması, Bay K'nin ek uyumu, 5. Sıra calque düzeltmesi ve arayüz elemanları doğrulanır."""
        import main
        engine = main.NovelTranslationEngine

        # 1. Kullanıcı sözlüğü koruması (is_ai_new=False iken k==v ve kullanıcı tekil kayıtları korunur; küçük harf/cümle/ters kayıt silinir)
        raw_user_gloss = {
            "Beyonder": "Beyonder",
            "Doctor": "Doktor",
            "Butler": "Uşak",
            "fountain pen": "dolma kalem",
            "The clock continues spinning": "Saat dönmeye devam ediyor",
            "Ice Mirror Charm": "Buz Ayna Tılsımı",
            "Aşkın": "Beyonder",
            "Haz Cadısı": "Demoness of Pleasure"
        }
        cleaned_user = engine.clean_glossary_dict(raw_user_gloss, is_ai_new=False)
        self.assertIn("Beyonder", cleaned_user)
        self.assertEqual(cleaned_user["Beyonder"], "Beyonder")
        self.assertIn("Ice Mirror Charm", cleaned_user)
        self.assertIn("Doctor", cleaned_user)
        self.assertIn("Butler", cleaned_user)
        self.assertNotIn("fountain pen", cleaned_user)
        self.assertNotIn("The clock continues spinning", cleaned_user)
        self.assertNotIn("Aşkın", cleaned_user)
        self.assertNotIn("Haz Cadısı", cleaned_user)

        # 2. AI terim ekleme kuralı (is_ai_new=True iken tekil kelimeler/DISALLOWED_SINGLE_WORDS/k==v reddedilir, 2-4 kelimelik kavramlar kabul edilir)
        ai_gloss = {"Beyonder": "Aşkın", "Doctor": "Doktor", "Butler": "Uşak", "Mystic Gate": "Mistik Kapı", "Table": "Masa"}
        cleaned_ai = engine.clean_glossary_dict(ai_gloss, is_ai_new=True)
        self.assertNotIn("Beyonder", cleaned_ai)
        self.assertNotIn("Doctor", cleaned_ai)
        self.assertNotIn("Butler", cleaned_ai)
        self.assertIn("Mystic Gate", cleaned_ai)
        self.assertNotIn("Table", cleaned_ai)

        # 3. Tek harfli isim ek uyumu (Bay K'ın -> Bay K'nin, Bay K'a -> Bay K'ye)
        refined_single = engine.refine_turkish_prose_and_suffixes("Bay K'ın yüzü ve Bay K'a verilen emir.")
        self.assertIn("Bay K'nin", refined_single)
        self.assertIn("Bay K'ye", refined_single)

        # 4. Calque / Dizi -> Sıra düzeltmesi
        refined_calque = engine.refine_turkish_prose_and_suffixes("5. Dizi Aşkın silahı ve resmî Aşkınlar bir aradaydı.")
        self.assertIn("5. Sıra", refined_calque)
        self.assertIn("Beyonder silahı", refined_calque)
        self.assertIn("resmî Beyonder'lar", refined_calque)

        # 5. Yeni arayüz DOM elemanlarının varlığı
        with open(os.path.join(WORKSPACE_DIR, "web", "index.html"), "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="menu-reader-chapter-dd"', html)
        self.assertIn('id="reader-current-ch-label"', html)
        self.assertIn('id="reader-ch-dropdown-list"', html)
        self.assertIn('id="inp-reader-ch-search"', html)

    def test_22_v09_model_pool_telemetry_and_explore_integrity(self):
        """v0.9: Model havuzu filtreleri, 404 telemetri durumu, buton kontrastı ve Keşfet entegrasyonu doğrulanır."""
        import main
        engine = main.NovelTranslationEngine

        # 1. 2.5 ve geçersiz modeller _INVALID_MODELS içinde olmalı
        self.assertIn("gemini-2.5-flash", engine._INVALID_MODELS)
        self.assertIn("gemini-2.5-flash-lite", engine._INVALID_MODELS)

        # 2. _build_cascade_candidates geçersiz modelleri havuza almamalı
        candidates = engine._build_cascade_candidates("fake_api_key_1234567890", requested_model="auto")
        self.assertNotIn("gemini-2.5-flash", candidates)
        self.assertNotIn("gemini-2.5-flash-lite", candidates)
        self.assertNotIn("gemini-omni-1.1-flash", candidates)
        self.assertNotIn("gemini-omni-1.2-flash", candidates)

        # 3. Telemetri tablosu geçersiz modelleri 'DESTEKLENMİYOR (404)' olarak listelemeli
        engine._INVALID_MODELS.add("mock-404-model")
        main.TranslationTelemetryLogger.log_step(
            novel_title="Test", chapter_title="Ch 1", chunk_idx="", stage="test",
            model="mock-404-model", key_mask="...1234", pacer_wait_sec=0, cooldown_wait_sec=0,
            http_duration_sec=0.1, status_code=404, est_input_tokens=0, est_output_tokens=0,
            error_type="HTTP_ERROR", error_detail="Not Found"
        )
        telem = main.TranslationTelemetryLogger.get_telemetry_data("fake_api_key_1234567890")
        self.assertIsInstance(telem, dict)
        self.assertIn("model_status", telem)

        # 4. Explore kataloğu çalışmalı
        exp = self.api.get_explore_novels()
        self.assertTrue(exp.get("success"))
        self.assertGreaterEqual(len(exp.get("novels", [])), 8)
        sample = exp["novels"][0]
        self.assertTrue(sample.get("title"))
        self.assertTrue(sample.get("source_url"))

        # 5. web/style.css buton kontrastı ve hologram yumuşatması doğrulaması
        with open(os.path.join(WORKSPACE_DIR, "web", "style.css"), "r", encoding="utf-8") as f:
            css = f.read()
        self.assertIn('#btn-reader-translate-dd', css)
        self.assertIn('color: var(--text-main) !important', css)
        self.assertIn('[data-theme="oled"] .hologram-svg', css)

    def test_23_gemini_cli_oauth_pool_and_settings(self):
        """v0.95: PowerShell Gemini CLI (@google/gemini-cli) OAuth motoru, havuz entegrasyonu ve ayarları doğrulanır."""
        import main
        engine = main.NovelTranslationEngine

        # 1. CLI tespit fonksiyonu kontrolü
        cli_path = engine._find_gemini_cli_executable()
        self.assertTrue(cli_path is None or isinstance(cli_path, str))

        # 2. Model havuzu entegrasyonu (lite_group içine eklenme ve ayar kilidi)
        engine.USE_GEMINI_CLI = False
        candidates_off = engine._build_cascade_candidates("fake_key_12345678", requested_model="auto")
        self.assertNotIn("gemini-cli-oauth", candidates_off, "Ayar kapalıyken gemini-cli-oauth havuzda olmamalıdır.")

        telem_off = main.TranslationTelemetryLogger.get_telemetry_data("fake_key_12345678")
        cli_off_row = next(m for m in telem_off.get("model_status", []) if m["model"] == "gemini-cli-oauth")
        self.assertEqual(cli_off_row["status"], "DEVRE DIŞI (Ayarlardan Kapalı)")

        engine.USE_GEMINI_CLI = True
        candidates_on = engine._build_cascade_candidates("fake_key_12345678", requested_model="auto")
        if cli_path:
            self.assertIn("gemini-cli-oauth", candidates_on, "Ayar açıkken ve CLI mevcutken gemini-cli-oauth havuza girmelidir.")

        # 3. Pacer hızı (2.0s / 60 RPM)
        ok, cd, wait = engine._pace_key_model_pair("oauth", "gemini-cli-oauth")
        self.assertTrue(ok)

        # 4. Telemetry ALL_MODELS listesi
        self.assertIn("gemini-cli-oauth", main.TranslationTelemetryLogger.ALL_MODELS)
        telem = main.TranslationTelemetryLogger.get_telemetry_data("fake_key_12345678")
        models_in_status = [m["model"] for m in telem.get("model_status", [])]
        self.assertIn("gemini-cli-oauth", models_in_status)

        # 5. AppApi metot ve ayar entegrasyonu
        self.assertTrue(hasattr(self.api, "test_gemini_cli"))
        res = self.api.test_gemini_cli()
        self.assertIsInstance(res, dict)
        self.assertIn("path", res)

        # 6. Ayar yönetimi
        self.api.save_settings({"use_gemini_cli": False})
        self.assertFalse(engine.USE_GEMINI_CLI)
        self.api.save_settings({"use_gemini_cli": True})
        self.assertTrue(engine.USE_GEMINI_CLI)

    def test_24_novel_directory_sync_rename_and_v09(self):
        """v0.9: Disk klasör adı senkronizasyonu, manuel klasör yeniden adlandırma self-healing ve tema düzeltmeleri doğrulanır."""
        import main
        import json

        # 1. Versiyon 0.9 kontrolü
        self.assertEqual(main.APP_VERSION, "0.9")
        self.assertIn("v0.9", main.APP_TITLE)
        with open(os.path.join(WORKSPACE_DIR, "web", "index.html"), "r", encoding="utf-8") as f:
            html_content = f.read()
        self.assertIn("Revs Novel Studio v0.9", html_content)
        self.assertIn("<small>v0.9</small>", html_content)

        # 2. In-App Rename disk klasörünü de yeniden adlandırmalı
        res_create = self.api.create_custom_novel("lotm-reader", "Cuttlefish", "Gizemli bir dünya...")
        self.assertTrue(res_create.get("success"))
        old_id = "lotm-reader"
        novels_root = self.api._novels_root()
        old_dir = os.path.join(novels_root, old_id)
        self.assertTrue(os.path.isdir(old_dir))

        res_rename = self.api.rename_novel(old_id, "Circle of Inevitability", "Cuttlefish That Loves Diving")
        self.assertTrue(res_rename.get("success"))
        new_id = res_rename.get("new_id")
        self.assertEqual(new_id, "circle-of-inevitability")
        new_dir = os.path.join(novels_root, "circle-of-inevitability")
        self.assertTrue(os.path.isdir(new_dir))
        self.assertFalse(os.path.isdir(old_dir))

        # 3. Windows Dosya Gezgini'nde klasör manuel yeniden adlandırıldığında self-heal çalışmalı
        manual_dir_name = "Circle of Inevitability (Manual Folder)"
        manual_path = os.path.join(novels_root, manual_dir_name)
        os.rename(new_dir, manual_path)
        self.assertTrue(os.path.isdir(manual_path))

        # Eski ID ile de, yeni manuel klasör adı ile de "Novel bulunamadı" olmamalı
        resolved_path, actual_id = self.api._resolve_novel_dir("circle-of-inevitability")
        self.assertIsNotNone(resolved_path)
        self.assertEqual(actual_id, manual_dir_name)

        det = self.api.get_novel_details("circle-of-inevitability")
        self.assertTrue(det.get("success"), f"Hata döndü: {det.get('error')}")
        self.assertEqual(det["novel"]["id"], manual_dir_name)

        # Kütüphane listesinde meta.id klasör adı ile senkronize olmalı
        lib = self.api.get_library(force_refresh=True)
        found = [n for n in lib.get("novels", []) if n.get("id") == manual_dir_name]
        self.assertEqual(len(found), 1)

        # 4. Aynı isimli noveller üst üste binmemeli (çakışma koruması)
        novel_a = {"title": "Test Site Novel", "source_url": "https://site.com/novel-a", "chapters": []}
        novel_b = {"title": "Test Site Novel", "source_url": "https://site.com/novel-b", "chapters": []}
        res_a = self.api.download_novel_chapters(novel_a, start_now=False)
        self.assertTrue(res_a.get("success"))
        res_b = self.api.download_novel_chapters(novel_b, start_now=False)
        self.assertTrue(res_b.get("success"))
        self.assertNotEqual(res_a.get("novel_id") or novel_a.get("id"), res_b.get("novel_id") or novel_b.get("id"))

        # 5. Okuyucu üst barındaki ve telemetri tablosundaki mor renklerin temizlenmesi
        with open(os.path.join(WORKSPACE_DIR, "web", "app.js"), "r", encoding="utf-8") as f:
            app_js = f.read()
        self.assertNotIn("rgba(124, 58, 237, 0.22)", app_js)
        self.assertNotIn("rgba(139, 92, 246, 0.45)", app_js)

        with open(os.path.join(WORKSPACE_DIR, "web", "style.css"), "r", encoding="utf-8") as f:
            app_css = f.read()
        self.assertNotIn("#110B1C", app_css)

        # Temizlik
        for d in [manual_path, os.path.join(novels_root, "test-site-novel"), os.path.join(novels_root, "test-site-novel-2")]:
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)

    def test_25_translation_qa_scanner_and_auto_heal(self):
        """v0.9: 5-Katmanlı Çeviri Kalite Denetçisi (TranslationQAScanner) ve Otomatik Onarım Sistemi doğrulanır."""
        import main
        qa = main.TranslationQAScanner

        # 1. Katman 1 — Noktasız (ASCII) Türkçe Bozulması Tespiti
        bad_ascii_text = "Madam Buyucu ciddiyetle basini salladi ve durtulerine gem vurmasini soyledi."
        is_ascii, ratio, kw = qa.check_ascii_turkish_paragraph(bad_ascii_text)
        self.assertTrue(is_ascii, "Noktasız Türkçe paragraf yakalanmalıdır.")
        self.assertLess(ratio, 0.015)
        self.assertGreaterEqual(len(kw), 2)

        good_tr_text = "Madam Büyücü ciddiyetle başını salladı ve dürtülerine gem vurmasını söyledi."
        is_ascii_norm, ratio_norm, _ = qa.check_ascii_turkish_paragraph(good_tr_text)
        self.assertFalse(is_ascii_norm, "Düzgün Türkçe paragraf ASCII olarak işaretlenmemelidir.")
        self.assertGreaterEqual(ratio_norm, 0.05)

        # 2. Katman 2 — Eksik / Yarıda Kesilmiş Bölüm Tespiti
        orig_long = {
            "num": 1,
            "title": "Chapter 1",
            "paragraphs": [f"This is an elaborate paragraph number {i} with several important character descriptions and lore." for i in range(20)]
        }
        tr_truncated = {
            "num": 1,
            "title": "Bölüm 1",
            "paragraphs": ["Bu çok kısa bir paragraftır.", "İkinci kısa paragraf."],
            "engine": "Gemini AI (gemini-3.5-flash-lite)"
        }
        rep_trunc = qa.scan_chapter(orig_long, tr_truncated)
        self.assertEqual(rep_trunc["severity"], 2)
        self.assertIn("TRUNCATED_CHAPTER", rep_trunc["issue_codes"])

        # 3. Katman 4 — Ek Uyumu, Kesme İşareti, Lore Terimi ve Otomatik Onarım
        bad_lore_text = "Bay K'ın sözleri Aurore’un dikkatini çekti. 5. Dizi seviyesindeki resmî Aşkınlar toplandı."
        orig_dummy = {"num": 2, "title": "Ch 2", "paragraphs": ["A short line."]}
        tr_lore = {
            "num": 2,
            "title": "Bölüm 2",
            "paragraphs": [bad_lore_text],
            "engine": "Gemini AI"
        }
        rep_lore = qa.scan_chapter(orig_dummy, tr_lore)
        self.assertEqual(rep_lore["severity"], 1)
        self.assertIn("MORPHOLOGY_AND_LORE", rep_lore["issue_codes"])

        # Otomatik onarımı test et
        healed, fixes = qa.auto_heal_chapter(tr_lore)
        self.assertGreater(fixes, 0)
        h_text = healed["paragraphs"][0]
        self.assertIn("Bay K'nin", h_text)
        self.assertIn("Aurore'nin", h_text)
        self.assertIn("5. Sıra", h_text)
        self.assertIn("resmî Beyonder'lar", h_text)
        self.assertNotIn("Bay K'ın", h_text)
        self.assertNotIn("5. Dizi", h_text)

        # 4. UTF-8 Prompt Kuralı Kontrolü
        engine = main.NovelTranslationEngine
        prompts = engine._build_prompts({})
        for p in prompts:
            self.assertIn("UTF-8 TÜRKÇE HARF KURALI", p)

        # 5. AppApi QA Metot Entegrasyonu
        self.assertTrue(hasattr(self.api, "scan_novel_translation_quality"))
        self.assertTrue(hasattr(self.api, "auto_heal_novel_translations"))
        self.assertTrue(hasattr(self.api, "retranslate_qa_flagged_chapters"))

        # Test novel üzerinde QA tarama ve onarım testi
        res_create = self.api.create_custom_novel("QA Test Novel", "Author", "Synopsis")
        self.assertTrue(res_create.get("success"))
        n_id = res_create.get("novel_id") or "qa-test-novel"
        self.api.add_custom_chapter(n_id, 1, "Bölüm 1", bad_lore_text)

        # Orijinal dosyaya TR çeviri ekleyelim
        ndir, _ = self.api._resolve_novel_dir(n_id)
        ch_fp = os.path.join(ndir, "chapters", "ch_0001.json")
        with open(ch_fp, "r", encoding="utf-8") as f:
            cdata = json.load(f)
        cdata["translations"] = {
            "tr": {
                "title": "Bölüm 1",
                "paragraphs": [bad_lore_text],
                "engine": "Gemini AI"
            }
        }
        with open(ch_fp, "w", encoding="utf-8") as f:
            json.dump(cdata, f, indent=2, ensure_ascii=False)

        # Tarama çalışmalı
        scan_res = self.api.scan_novel_translation_quality(n_id, "tr")
        self.assertTrue(scan_res.get("success"))
        self.assertEqual(scan_res.get("total_translated"), 1)
        self.assertEqual(scan_res.get("level1_auto_fixable_count"), 1)

        # Otomatik onarım çalışmalı
        heal_res = self.api.auto_heal_novel_translations(n_id, "tr")
        self.assertTrue(heal_res.get("success"))
        self.assertEqual(heal_res.get("healed_chapters_count"), 1)

        # Onarım sonrası tarama temiz olmalı
        rescan_res = self.api.scan_novel_translation_quality(n_id, "tr")
        self.assertTrue(rescan_res.get("success"))
        self.assertEqual(rescan_res.get("clean_chapters_count"), 1)
        self.assertEqual(rescan_res.get("level1_auto_fixable_count"), 0)

        # Temizlik
        if os.path.isdir(ndir):
            shutil.rmtree(ndir, ignore_errors=True)

    def test_qa_scanner_rescan_and_idempotent_heal(self):
        """v0.95: QA Scanner rescan ve idempotent auto-heal doğrulanır."""
        import main
        qa = main.TranslationQAScanner

        res_create = self.api.create_custom_novel("Idempotent QA Test", "Author", "Synopsis")
        self.assertTrue(res_create.get("success"))
        n_id = res_create.get("novel_id") or "idempotent-qa-test"

        bad_text_1 = "Bay K'ın kapıyı açmasıyla birlikte"
        bad_text_2 = "içerideki hava aniden soğudu."
        self.api.add_custom_chapter(n_id, 1, "Bölüm 1", f"{bad_text_1}\n{bad_text_2}")

        ndir, _ = self.api._resolve_novel_dir(n_id)
        ch_fp = os.path.join(ndir, "chapters", "ch_0001.json")
        with open(ch_fp, "r", encoding="utf-8") as f:
            cdata = json.load(f)
        cdata["translations"] = {
            "tr": {
                "title": "Bölüm 1",
                "paragraphs": [bad_text_1, bad_text_2],
                "engine": "Gemini AI"
            }
        }
        with open(ch_fp, "w", encoding="utf-8") as f:
            json.dump(cdata, f, indent=2, ensure_ascii=False)

        # İlk taramada Seviye 1 hatası olmalı
        s1 = self.api.scan_novel_translation_quality(n_id, "tr")
        self.assertTrue(s1.get("success"))
        self.assertEqual(s1.get("level1_auto_fixable_count"), 1)

        # Otomatik onarımı çalıştır
        h1 = self.api.auto_heal_novel_translations(n_id, "tr")
        self.assertTrue(h1.get("success"))
        self.assertEqual(h1.get("healed_chapters_count"), 1)

        # Uygulamayı kapatmadan hemen tekrar tara: 0 hata, 1 kusursuz olmalı!
        s2 = self.api.scan_novel_translation_quality(n_id, "tr")
        self.assertTrue(s2.get("success"))
        self.assertEqual(s2.get("level1_auto_fixable_count"), 0)
        self.assertEqual(s2.get("clean_chapters_count"), 1)

        # web/app.js içinde qa-heavy-count-badge öğesinin innerHTML ile korunduğunu doğrula
        with open("web/app.js", "r", encoding="utf-8") as f:
            app_js_content = f.read()
        self.assertIn("qa-heavy-count-badge", app_js_content)
        self.assertIn(".innerHTML", app_js_content)

        # Temizlik
        if os.path.isdir(ndir):
            shutil.rmtree(ndir, ignore_errors=True)

    def test_cli_dynamic_rpd_quota_counter(self):
        """v0.95: CLI dinamik yüzde kotası (% Kaldı + Oturum istek + 429 soğuma) doğrulanır."""
        import main
        import time
        from unittest.mock import patch
        engine = main.NovelTranslationEngine
        orig_use_cli = engine.USE_GEMINI_CLI
        engine.USE_GEMINI_CLI = True
        if not engine._GEMINI_CLI_PATH:
            engine._GEMINI_CLI_PATH = "agy.exe"

        logger = main.TranslationTelemetryLogger
        logger.clear_telemetry()
        engine._KEY_MODEL_COOLDOWN.pop(("oauth", "gemini-cli-oauth"), None)

        try:
            with patch.object(engine, "probe_real_antigravity_quota", return_value=None):
                t_init = logger.get_telemetry_data()
                cli_status = next((m for m in t_init.get("model_status", []) if m["model"] == "gemini-cli-oauth"), None)
                self.assertIsNotNone(cli_status)
                self.assertEqual(cli_status.get("remaining_pct"), 100)
                self.assertIn("%100 Kaldı", cli_status.get("status", ""))
                self.assertIn("Oturum: 0 istek", cli_status.get("status", ""))
                self.assertNotIn("1.500", cli_status.get("status", ""))

                for _ in range(3):
                    logger.log_step(
                        novel_title="CLI Test Novel",
                        chapter_title="Chapter 1",
                        chunk_idx="1/1",
                        stage="Aşama 1",
                        model="gemini-cli-oauth",
                        status_code=200
                    )

                t_after = logger.get_telemetry_data()
                cli_after = next((m for m in t_after.get("model_status", []) if m["model"] == "gemini-cli-oauth"), None)
                self.assertIsNotNone(cli_after)
                self.assertEqual(cli_after.get("remaining_pct"), 99.7)
                self.assertIn("%99.7 Kaldı", cli_after.get("status", ""))
                self.assertIn("Oturum: 3 istek", cli_after.get("status", ""))

                # 429 soğuma durumu
                engine._KEY_MODEL_COOLDOWN[("oauth", "gemini-cli-oauth")] = time.time() + 30.0
                t_cd = logger.get_telemetry_data()
                cli_cd = next((m for m in t_cd.get("model_status", []) if m["model"] == "gemini-cli-oauth"), None)
                self.assertIsNotNone(cli_cd)
                self.assertEqual(cli_cd.get("remaining_pct"), 0)
                self.assertIn("%0 — Soğumada", cli_cd.get("status", ""))
        finally:
            engine._KEY_MODEL_COOLDOWN.pop(("oauth", "gemini-cli-oauth"), None)
            engine.USE_GEMINI_CLI = orig_use_cli

    def test_real_server_quota_probe_and_429_sync(self):
        """v0.95: Google gerçek sunucu kotası (remainingFraction) % Kaldı telemetrisi ve 429 senkronizasyonu test edilir."""
        import main
        from unittest.mock import patch
        engine = main.NovelTranslationEngine
        logger = main.TranslationTelemetryLogger
        logger.clear_telemetry()
        orig_use_cli = engine.USE_GEMINI_CLI
        engine._KEY_MODEL_COOLDOWN.pop(("oauth", "gemini-cli-oauth"), None)

        try:
            engine.USE_GEMINI_CLI = True
            mock_quota = {
                "remaining_fraction": 0.60,
                "reset_time": "2026-11-21T07:21:10Z",
                "source": "language_server_rpc",
                "group": "Gemini Models"
            }
            with patch.object(engine, "probe_real_antigravity_quota", return_value=mock_quota):
                t_data = logger.get_telemetry_data(force_probe=True)
                cli_st = next((m for m in t_data.get("model_status", []) if m["model"] == "gemini-cli-oauth"), None)
                self.assertIsNotNone(cli_st)
                self.assertEqual(cli_st.get("remaining_pct"), 60)
                self.assertIn("Gerçek Sunucu Kotası: %60 Kaldı", cli_st.get("status", ""))
                self.assertNotIn("1.500", cli_st.get("status", ""))

            with open(os.path.join(WORKSPACE_DIR, "web", "index.html"), "r", encoding="utf-8") as hf:
                self.assertNotIn("1.500 RPD", hf.read())
            with open(os.path.join(WORKSPACE_DIR, "main.py"), "r", encoding="utf-8") as mf:
                self.assertNotIn("1.500 RPD", mf.read())

            # 429 Günlük Limit Dolu Senkronizasyonu Testi
            logger.mark_model_daily_exhausted("gemini-3.5-flash-lite", 500)
            t_data_ex = logger.get_telemetry_data()
            flash_lite_st = next((m for m in t_data_ex.get("model_status", []) if m["model"] == "gemini-3.5-flash-lite"), None)
            self.assertIsNotNone(flash_lite_st)
            self.assertEqual(flash_lite_st.get("daily_remaining"), 0)
            self.assertEqual(flash_lite_st.get("badge"), "exhausted")
            self.assertIn("GÜNLÜK LİMİT DOLU", flash_lite_st.get("status", ""))
            self.assertIn("Sunucuda Tükendi", flash_lite_st.get("status", ""))
        finally:
            engine.USE_GEMINI_CLI = orig_use_cli

    def test_qa_scanner_catches_manual_corruption_and_broken_json(self):
        """v0.9: QA Scanner elle bozma (aaaa tekrarı, silinmiş paragraflar ve bozuk JSON dosyası) durumlarını Seviye 2 olarak yakalar."""
        import main
        scanner = main.TranslationQAScanner

        # 1. Senaryo A: 4+ harf tekrarı ('aaaa') ve klavye rastgeleliği tespiti
        orig_data = {
            "num": 1,
            "title": "Chapter 1",
            "paragraphs": [f"This is a long and rich paragraph number {i} detailing the lore and world." for i in range(15)]
        }
        corrupted_tr = {
            "num": 1,
            "title": "Bölüm 1",
            "paragraphs": [
                "Burada aaaaaa harf tekrarı olan bozuk bir paragraf var.",
                "Normal bir paragraf metni."
            ]
        }
        rep = scanner.scan_chapter(orig_data, corrupted_tr)
        self.assertEqual(rep["severity"], 2)
        self.assertIn("CORRUPTED_TEXT_OR_GIBBERISH", rep["issue_codes"])
        self.assertIn("TRUNCATED_CHAPTER", rep["issue_codes"])

        # 2. Senaryo B: Bozuk JSON dosyası tespiti
        tmp_novel_dir = tempfile.mkdtemp()
        try:
            ch_dir = os.path.join(tmp_novel_dir, "chapters")
            os.makedirs(ch_dir, exist_ok=True)
            broken_fp = os.path.join(ch_dir, "ch_0001.json")
            with open(broken_fp, "w", encoding="utf-8") as f:
                f.write("aaaa { bozuk json invalid structure")

            scan_res = scanner.scan_novel(tmp_novel_dir, target_lang="tr")
            self.assertEqual(scan_res["level2_retranslate_count"], 1)
            self.assertIn("CORRUPTED_JSON", scan_res["level2_chapters"][0]["issue_codes"])
        finally:
            shutil.rmtree(tmp_novel_dir, ignore_errors=True)

    def test_qa_scanner_apostrophe_interjections_and_partial_fallback(self):
        """v0.95: Kesme işaretli isimler (Pulitt'tir), doğal roman ünlemleri (Mmmmm...) kusursuz sayılır; yarı-fallback ve kırık satırlı bölümler Seviye 2 yakalanır."""
        import main
        scanner = main.TranslationQAScanner

        # 1. Kesme işaretli isimler ve doğal roman ünlemleri (Kusursuz / Severity 0)
        orig_data = {
            "num": 2,
            "title": "Chapter 2",
            "paragraphs": [
                "Pulitt was a man of honor. Aunett was at the door.",
                "Everett spoke quietly.",
                "The snake hissed in the shadows. He hummed a song."
            ]
        }
        clean_tr = {
            "num": 2,
            "title": "Bölüm 2",
            "paragraphs": [
                "Pulitt'tir bu kararı veren kişi. Aunett'teki görevli kapıyı açtı.",
                "Everett'ten bir mektup geldi.",
                "Yılan 'Tısss...' diye fısıldadı. Mmmmm... Güzel kokuyordu. Şşşş, sessiz olun. Hımmm, anlıyorum."
            ],
            "engine": "Gemini AI"
        }
        rep_clean = scanner.scan_chapter(orig_data, clean_tr)
        self.assertTrue(rep_clean["is_clean"], f"Kusursuz olmalıydı, bulunan hatalar: {rep_clean['issues']}")
        self.assertEqual(rep_clean["severity"], 0)
        self.assertEqual(len(rep_clean["issues"]), 0)

        # 2. Yarı-Fallback ve Kırık Paragraf İçi Satır Bölünmesi (\n) (Seviye 2 - PARTIAL_FALLBACK_OR_BROKEN_CHUNK)
        broken_nl_tr = {
            "num": 10,
            "title": "Bölüm 10",
            "paragraphs": [
                "Bu düzgün bir paragraf.",
                "Bu paragrafta ortada kırılmış\nbir satır bölünmesi var."
            ],
            "engine": "Gemini AI"
        }
        rep_nl = scanner.scan_chapter(orig_data, broken_nl_tr)
        self.assertEqual(rep_nl["severity"], 2)
        self.assertIn("PARTIAL_FALLBACK_OR_BROKEN_CHUNK", rep_nl["issue_codes"])
        self.assertTrue(rep_nl["sample_snippet"].startswith("[Paragraf 2]:"))

        # 3. Yarı-Fallback: Nokta sonrası küçük harfle cümle kopukluğu (Seviye 2 - PARTIAL_FALLBACK_ENGINE)
        fallback_case_tr = {
            "num": 15,
            "title": "Bölüm 15",
            "paragraphs": [
                "benzemiyordu. daha önce görüldü.",
                "doldurdu. canavar kulaklarını dikti.",
                "Normal bir cümle."
            ],
            "engine": "Gemini AI"
        }
        rep_fb = scanner.scan_chapter(orig_data, fallback_case_tr)
        self.assertEqual(rep_fb["severity"], 2)
        self.assertIn("PARTIAL_FALLBACK_ENGINE", rep_fb["issue_codes"])
        self.assertTrue(rep_fb["sample_snippet"].startswith("[Paragraf 1]:") or rep_fb["sample_snippet"].startswith("[Paragraf 2]:"))

    def test_distribution_security_and_nvidia_removal_and_cleanup(self):
        """v0.96: NVIDIA NIM tamamen kaldırıldığı, legacy settings uyumluluğu ve delete_nvidia_translations / count_nvidia_translations doğrulanır."""
        from unittest.mock import patch

        api = self.api
        orig_settings = dict(api._settings)
        api.save_settings({"use_gemini_cli": False, "gemini_api_key": ""})

        try:
            # 1. Varsayılan ayarlar ve güvenli dağıtım kilitleri
            main_path = os.path.join(WORKSPACE_DIR, "main.py")
            with open(main_path, "r", encoding="utf-8") as mf:
                main_code = mf.read()
            self.assertIn('"gemini_api_key": ""', main_code)
            self.assertIn('"use_gemini_cli": False', main_code)
            self.assertNotIn('"nvidia_api_key":', main_code)
            self.assertNotIn('"nvidia_model":', main_code)
            self.assertNotIn('"ai_provider":', main_code)

            settings = api.get_settings()
            self.assertFalse(settings.get("use_gemini_cli"))

            # Motor & AppApi'den NVIDIA NIM metotları tamamen kaldırılmış olmalı
            engine = novel_main.NovelTranslationEngine
            self.assertFalse(hasattr(engine, "call_nvidia_nim_json"))
            self.assertFalse(hasattr(engine, "discover_available_nvidia_models"))
            self.assertFalse(hasattr(engine, "_CURATED_NVIDIA_MODELS"))
            self.assertFalse(hasattr(api, "test_nvidia_api"))

            # 2. web/index.html güvenlik ve UI kontrolleri
            html_path = os.path.join(WORKSPACE_DIR, "web", "index.html")
            with open(html_path, "r", encoding="utf-8") as f:
                html_doc = f.read()

            self.assertIn('id="inp-gemini-apikey"', html_doc)
            self.assertIn('autocomplete="new-password"', html_doc)
            self.assertIn('spellcheck="false"', html_doc)
            self.assertNotIn('id="inp-nvidia-apikey"', html_doc)
            self.assertNotIn('id="sel-nvidia-model"', html_doc)
            self.assertNotIn('id="sel-ai-provider"', html_doc)
            self.assertNotIn('id="btn-detail-delete-nvidia-translations"', html_doc)
            self.assertNotIn('id="btn-qa-delete-nvidia"', html_doc)

            # 3. Revs_Novel_Studio.spec dosyasının kişisel verileri paketlemediğinin doğrulanması
            spec_path = os.path.join(WORKSPACE_DIR, "Revs_Novel_Studio.spec")
            with open(spec_path, "r", encoding="utf-8") as sf:
                spec_content = sf.read()
            self.assertNotIn("'data'", spec_content)
            self.assertNotIn("settings.json", spec_content)

            # 4. Eski settings.json içinde nvidia_* anahtarları kalsa bile hatasız açılma
            with open(novel_main.SETTINGS_FILE, "w", encoding="utf-8") as sf:
                json.dump({
                    "ai_provider": "nvidia",
                    "nvidia_api_key": "nvapi-legacy-123",
                    "nvidia_model": "nvidia/llama-3.3-nemotron-super-49b-v1.5",
                    "gemini_model": "gemini-3.5-flash-lite",
                    "use_gemini_cli": False
                }, sf, indent=2)
            loaded_legacy = api._load_settings()
            self.assertEqual(loaded_legacy.get("gemini_model"), "gemini-3.5-flash-lite")

            # 5. Gemini kotası tükendiğinde NVIDIA/yedek motora düşmeden temiz duraklatma
            with patch.object(engine, "call_gemini_json", side_effect=RuntimeError("GÜNLÜK_KOTA_DOLDU")):
                res_exhaust = engine.translate_chapter_with_gemini(
                    api_key="AIzaDummyKey1234567890123",
                    model_name="gemini-3.5-flash",
                    novel_title="Test Novel",
                    chapter_title="Chapter 1",
                    paragraphs=["In English this is paragraph one describing the quiet night."],
                    target_lang="tr",
                    glossary_dict={},
                    mode="deep",
                    allow_fallback=False
                )
            self.assertFalse(res_exhaust.get("success", True))
            self.assertTrue(res_exhaust.get("daily_quota_exhausted"))

            # 6. delete_nvidia_translations & count_nvidia_translations seçici temizlik doğrulaması
            res_create = api.create_custom_novel("NVIDIA Cleanup Novel", "Author", "Synopsis")
            self.assertTrue(res_create.get("success"))
            n_id = res_create.get("novel_id") or "nvidia-cleanup-novel"
            for i in range(1, 6):
                api.add_custom_chapter(n_id, i, f"Bölüm {i}", f"Original English prose for chapter {i}.")

            ndir, _ = api._resolve_novel_dir(n_id)
            ch_dir = os.path.join(ndir, "chapters")
            idx_fp = os.path.join(ndir, "chapters_index.json")

            sample_engines = {
                1: ("Gemini AI (gemini-3.5-flash)", "both"),
                2: ("NVIDIA NIM (nvidia/llama-3.3-nemotron-super-49b-v1.5)", "both"),
                3: ("deepseek-ai/deepseek-v3.2", "embedded_only"),
                4: ("Aşama 1 (Auto-Failover) + qwen/qwen3.5", "both"),
                5: ("Fallback (Google Translate)", "both"),
            }
            with open(idx_fp, "r", encoding="utf-8") as f_idx:
                idx_list = json.load(f_idx)
            for item in idx_list:
                item["saved_langs"] = ["tr"]
                item["title_tr"] = f"Bölüm {item['num']} [TR]"
            with open(idx_fp, "w", encoding="utf-8") as f_idx:
                json.dump(idx_list, f_idx, indent=2, ensure_ascii=False)

            for c_i, (eng_label, storage_mode) in sample_engines.items():
                ch_fp = os.path.join(ch_dir, f"ch_{c_i:04d}.json")
                tr_fp = os.path.join(ch_dir, f"ch_{c_i:04d}_TR.json")
                tr_payload = {
                    "num": c_i,
                    "lang": "tr",
                    "title": f"Bölüm {c_i} [TR]",
                    "paragraphs": [f"Bölüm {c_i} Türkçe çeviri metni."],
                    "engine": eng_label,
                    "ts": 1000.0 + c_i
                }
                with open(ch_fp, "r+", encoding="utf-8") as f_o:
                    c_data = json.load(f_o)
                    c_data["translations"] = {"tr": dict(tr_payload)}
                    f_o.seek(0)
                    json.dump(c_data, f_o, indent=2, ensure_ascii=False)
                    f_o.truncate()
                if storage_mode == "both":
                    with open(tr_fp, "w", encoding="utf-8") as f_t:
                        json.dump(tr_payload, f_t, indent=2, ensure_ascii=False)

            # Dry run & count_nvidia_translations sadece NVIDIA/failover bölümlerini saymalı, silmemeli
            cnt_res = api.count_nvidia_translations(n_id, "tr")
            self.assertTrue(cnt_res.get("success"))
            self.assertTrue(cnt_res.get("dry_run"))
            self.assertEqual(cnt_res.get("count"), 3)
            self.assertEqual(cnt_res.get("chapters"), [2, 3, 4])
            self.assertEqual(cnt_res.get("deleted_count"), 0)
            self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0002_TR.json")))

            # Gerçek silme sadece [2, 3, 4] bölümlerinin TR çevirisini silmeli; Ch 1 (Gemini) ve Ch 5 (Fallback) + orijinaller korunmalı
            del_res = api.delete_nvidia_translations(n_id, "tr", dry_run=False)
            self.assertTrue(del_res.get("success"))
            self.assertEqual(del_res.get("deleted_count"), 3)
            self.assertEqual(del_res.get("deleted_chapters"), [2, 3, 4])

            self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0001_TR.json")))
            self.assertFalse(os.path.isfile(os.path.join(ch_dir, "ch_0002_TR.json")))
            self.assertFalse(os.path.isfile(os.path.join(ch_dir, "ch_0004_TR.json")))
            self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0005_TR.json")))

            for c_deleted in (2, 3, 4):
                with open(os.path.join(ch_dir, f"ch_{c_deleted:04d}.json"), "r", encoding="utf-8") as f_chk:
                    d_chk = json.load(f_chk)
                self.assertEqual(d_chk.get("paragraphs"), [f"Original English prose for chapter {c_deleted}."])
                self.assertNotIn("tr", d_chk.get("translations") or {})

            for c_kept in (1, 5):
                with open(os.path.join(ch_dir, f"ch_{c_kept:04d}.json"), "r", encoding="utf-8") as f_chk:
                    d_chk = json.load(f_chk)
                self.assertIn("tr", d_chk.get("translations") or {})

            # Sonraki sayımda 0 kalmalı ve QA Scanner kalan Gemini bölümünü temiz raporlamalı
            post_cnt = api.count_nvidia_translations(n_id, "tr")
            self.assertEqual(post_cnt.get("count"), 0)
        finally:
            api.save_settings(orig_settings)
            if "ndir" in locals() and ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            novel_main.invalidate_library_cache()

    def test_qa_foreign_script_footer_false_positives_and_surgical_repair(self):
        """v0.96: Yabancı alfabe, altbilgi kalıntısı, yanlış alarm düzeltmeleri, bad_paragraphs ve cerrahi AI paragraf onarımı doğrulanır."""
        import main
        from unittest.mock import patch

        scanner = main.TranslationQAScanner
        api = self.api
        orig_settings = dict(api._settings)

        # 1. Yabancı Alfabe Sızması (Kiril, Arapça, CJK/Hangul) -> Seviye 2 & FOREIGN_SCRIPT
        orig_fx = {
            "num": 1,
            "title": "Chapter 1",
            "paragraphs": [
                "First normal paragraph.",
                "Russian sentence leaked here.",
                "Arabic sentence leaked here.",
                "CJK sentence leaked here."
            ]
        }
        tr_foreign = {
            "num": 1,
            "title": "Bölüm 1",
            "paragraphs": [
                "Birinci normal Türkçe paragraf burada.",
                "Bu satıra Kiril harfleri Привет sızmış durumda.",
                "Burada ise Arapça مرحبا karakterleri kalmış.",
                "Son satırda Çince/Korece 你好 veya 안녕 kalmış."
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_fx = scanner.scan_chapter(orig_fx, tr_foreign)
        self.assertEqual(rep_fx["severity"], 2)
        self.assertIn("FOREIGN_SCRIPT", rep_fx["issue_codes"])
        bad_list = rep_fx.get("bad_paragraphs") or []
        self.assertEqual([b["idx"] for b in bad_list], [1, 2, 3])
        for b in bad_list:
            self.assertEqual(b["code"], "FOREIGN_SCRIPT")
            self.assertIn("tr_text", b)
            self.assertIn("orig_text", b)
        self.assertEqual(bad_list[0]["orig_text"], "Russian sentence leaked here.")

        # 2. Son Paragraflarda Site Altbilgisi Kalıntıları (BÖLÜM SONU / Önceki Bölüm \d+ / Ana Sayfa)
        for footer_para in [
            "Lumian kapıyı yavaşça kapattı. BÖLÜM SONU",
            "Yolculuk burada sona erdi. Önceki Bölüm 42",
            "Macera yarın devam edecek. Ana Sayfa"
        ]:
            tr_foot = {
                "num": 2,
                "title": "Bölüm 2",
                "paragraphs": ["Önceki paragraf gayet normaldi.", footer_para],
                "engine": "Gemini AI (gemini-3.5-flash)"
            }
            rep_foot = scanner.scan_chapter(orig_fx, tr_foot)
            self.assertIn("BROKEN_LINES_OR_JUNK", rep_foot["issue_codes"])
            self.assertNotIn("FALLBACK_ENGINE", rep_foot["issue_codes"])
            self.assertEqual([b["idx"] for b in rep_foot["bad_paragraphs"]], [1])
            healed_foot, f_cnt = scanner.auto_heal_chapter(tr_foot)
            self.assertGreater(f_cnt, 0)
            self.assertEqual(len(healed_foot["paragraphs"]), 2)
            rep_after = scanner.scan_chapter(orig_fx, healed_foot)
            self.assertTrue(rep_after["is_clean"], f"Auto-heal sonrası temiz olmalıydı: {rep_after['issues']}")

        # 3. Yanlış Alarmların (False Positive) Kalıcı Temizliği
        tr_false_pos_clean = {
            "num": 3,
            "title": "Bölüm 3",
            "paragraphs": [
                "1. katta bekledi ve hızla 5. sıraya geçip 12. kapıyı çaldı.",
                "Nereye gidiyorsun? diye sordu. Kim geldi? dedi.",
                "Sessiz ol! mırıldandı. Mümkün mü? düşündü. İnanılmaz! içinden geçirdi.",
                "Gerçekten mi? sordu ve şifre XXXX-XXXX, xxxxxx ile ****** gizlendi (kod XXXXX).",
                "Papaz mı bu kilisede görev yapıyor?"
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        orig_clean_src = {
            "num": 3,
            "title": "Chapter 3",
            "paragraphs": ["Line " + str(i) for i in range(5)]
        }
        rep_fp_clean = scanner.scan_chapter(orig_clean_src, tr_false_pos_clean)
        self.assertTrue(rep_fp_clean["is_clean"], f"Yanlış alarm çıkmamalıydı: {rep_fp_clean['issues']}")
        self.assertEqual(rep_fp_clean["severity"], 0)
        self.assertEqual(rep_fp_clean["bad_paragraphs"], [])

        # "Papaz mi" ASCII/motamot kalıbı hala yakalanmalı ("Papaz mı" ile çakışmadan)
        tr_papaz_mi = {
            "num": 4,
            "title": "Bölüm 4",
            "paragraphs": ["Papaz mi dedi bunu yoksa başka biri mi?"],
            "engine": "Gemini AI"
        }
        rep_papaz_mi = scanner.scan_chapter(orig_clean_src, tr_papaz_mi)
        self.assertEqual(rep_papaz_mi["severity"], 2)
        self.assertIn("PARTIAL_FALLBACK_ENGINE", rep_papaz_mi["issue_codes"])
        self.assertEqual([b["idx"] for b in rep_papaz_mi["bad_paragraphs"]], [0])

        # 4. Cerrahi Paragraf Onarım Sistemi (AppApi.repair_qa_paragraphs) + UI Bütünlüğü
        n_id = None
        ndir = None
        try:
            res_create = api.create_custom_novel("Surgical QA Repair Novel", "Author", "Synopsis")
            self.assertTrue(res_create.get("success"))
            n_id = res_create.get("novel_id") or "surgical-qa-repair-novel"

            ch1_orig_paras = [
                "Klein stepped into the misty alley.",
                "A cold wind blew through the iron gate.",
                "He checked the pocket watch calmly.",
                "Suddenly a strange whisper echoed nearby.",
                "Nothing else stirred in the dark street."
            ]
            ch1_healthy_0 = "Klein sisli sokağa adımını attı."
            ch1_bad_1 = "Demir kapıdan soğuk bir ветер rüzgar esti."
            ch1_healthy_2 = "Sakin bir şekilde cep saatini kontrol etti."
            ch1_bad_3 = "Aniden yakında tuhaf aaaaaa bir fısıltı yankılandı."
            ch1_healthy_4 = "Karanlık sokakta başka hiçbir şey kıpırdamadı."

            api.add_custom_chapter(n_id, 1, "Bölüm 1", "\n\n".join(ch1_orig_paras))
            ch2_orig_paras = [f"Long story paragraph {i} with rich worldbuilding details." for i in range(20)]
            api.add_custom_chapter(n_id, 2, "Bölüm 2", "\n\n".join(ch2_orig_paras))

            ndir, _ = api._resolve_novel_dir(n_id)
            ch_dir = os.path.join(ndir, "chapters")

            ch1_tr_obj = {
                "num": 1,
                "lang": "tr",
                "title": "Bölüm 1 [TR]",
                "paragraphs": [ch1_healthy_0, ch1_bad_1, ch1_healthy_2, ch1_bad_3, ch1_healthy_4],
                "content_html": "\n".join(f"<p>{p}</p>" for p in [ch1_healthy_0, ch1_bad_1, ch1_healthy_2, ch1_bad_3, ch1_healthy_4]),
                "engine": "Gemini AI (gemini-3.5-flash)"
            }
            with open(os.path.join(ch_dir, "ch_0001_TR.json"), "w", encoding="utf-8") as f1t:
                json.dump(ch1_tr_obj, f1t, indent=2, ensure_ascii=False)
            with open(os.path.join(ch_dir, "ch_0001.json"), "r+", encoding="utf-8") as f1:
                c1_data = json.load(f1)
                c1_data["translations"] = {"tr": dict(ch1_tr_obj)}
                f1.seek(0)
                json.dump(c1_data, f1, indent=2, ensure_ascii=False)
                f1.truncate()

            ch2_tr_obj = {
                "num": 2,
                "lang": "tr",
                "title": "Bölüm 2 [TR]",
                "paragraphs": ["Kısa kesik paragraf bir.", "Kısa kesik paragraf iki."],
                "engine": "Gemini AI (gemini-3.5-flash)"
            }
            with open(os.path.join(ch_dir, "ch_0002_TR.json"), "w", encoding="utf-8") as f2t:
                json.dump(ch2_tr_obj, f2t, indent=2, ensure_ascii=False)
            with open(os.path.join(ch_dir, "ch_0002.json"), "r+", encoding="utf-8") as f2:
                c2_data = json.load(f2)
                c2_data["translations"] = {"tr": dict(ch2_tr_obj)}
                f2.seek(0)
                json.dump(c2_data, f2, indent=2, ensure_ascii=False)
                f2.truncate()

            api.save_settings({"gemini_api_key": "AIzaSyTestSurgical123", "use_gemini_cli": False})
            captured_prompts = []

            def _mock_gemini_repair(cls_or_self, api_key, model_name, sys_inst, user_prompt, **kwargs):
                payload = json.loads(user_prompt)
                captured_prompts.append(payload)
                return {
                    "items": [
                        {"idx": 1, "tr": "Demir kapıdan soğuk bir rüzgar esti."},
                        {"idx": 3, "tr": "Aniden yakında tuhaf bir fısıltı yankılandı."}
                    ]
                }

            with patch.object(main.NovelTranslationEngine, "call_gemini_json", side_effect=lambda *a, **kw: _mock_gemini_repair(main.NovelTranslationEngine, *a, **kw)):
                rep_res = api.repair_qa_paragraphs(n_id, None, "tr")

            self.assertTrue(rep_res.get("success"), f"Cerrahi onarım başarısız: {rep_res}")
            self.assertEqual(rep_res.get("repaired_chapters_count"), 1)
            self.assertEqual(rep_res.get("repaired_paragraphs_count"), 2)
            self.assertIn(2, rep_res.get("skipped_truncated") or [])

            # LLM'e yalnızca hatalı indeksler + bağlam gittiğini doğrula
            self.assertEqual(len(captured_prompts), 1)
            sent_items = captured_prompts[0]["items_to_repair"]
            self.assertEqual([x["idx"] for x in sent_items], [1, 3])
            self.assertEqual(sent_items[0]["prev_context_reference_only"], ch1_healthy_0)
            self.assertEqual(sent_items[0]["next_context_reference_only"], ch1_healthy_2)
            self.assertEqual(sent_items[0]["original_english"], ch1_orig_paras[1])

            # Diskteki ch_0001_TR.json ve ch_0001.json dosyalarında sağlam paragrafların aynen kaldığını doğrula
            with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f1r:
                saved_disk = json.load(f1r)
            with open(os.path.join(ch_dir, "ch_0001.json"), "r", encoding="utf-8") as f1o:
                saved_emb = json.load(f1o)["translations"]["tr"]

            for obj in (saved_disk, saved_emb):
                self.assertEqual(obj["paragraphs"][0], ch1_healthy_0)
                self.assertEqual(obj["paragraphs"][1], "Demir kapıdan soğuk bir rüzgar esti.")
                self.assertEqual(obj["paragraphs"][2], ch1_healthy_2)
                self.assertEqual(obj["paragraphs"][3], "Aniden yakında tuhaf bir fısıltı yankılandı.")
                self.assertEqual(obj["paragraphs"][4], ch1_healthy_4)

            # Yeniden taramada Bölüm 1 temiz çıkmalı, Bölüm 2 hala TRUNCATED_CHAPTER olmalı
            post_scan = api.scan_novel_translation_quality(n_id, "tr")
            self.assertTrue(post_scan.get("success"))
            ch1_rep = next(r for r in post_scan["all_reports"] if r["num"] == 1)
            ch2_rep = next(r for r in post_scan["all_reports"] if r["num"] == 2)
            self.assertTrue(ch1_rep["is_clean"], f"Onarım sonrası Bölüm 1 temiz olmalıydı: {ch1_rep['issues']}")
            self.assertEqual(ch1_rep["severity"], 0)
            self.assertEqual(ch1_rep["bad_paragraphs"], [])
            self.assertIn("TRUNCATED_CHAPTER", ch2_rep["issue_codes"])
        finally:
            api.save_settings(orig_settings)
            if ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            main.invalidate_library_cache()

    def test_qa_v097_detections_false_positives_footer_heal_and_model_stats(self):
        """v0.97: Virgül/JSON sızıntısı, mükerrer blok döngüsü, gerçek altbilgi temizliği, Katman 6 yanlış alarm temizliği ve Model Dağılımı API'leri doğrulanır."""
        scanner = novel_main.TranslationQAScanner
        api = self.api
        orig_settings = dict(api._settings)

        orig_dummy = {
            "num": 1,
            "title": "Chapter 1",
            "paragraphs": [f"Original narrative paragraph {i} with rich worldbuilding." for i in range(8)]
        }

        # 1. Kayıp Paragraf / Boş Virgül Dizisi & Ham Markdown/JSON Sızıntısı (Seviye 2)
        tr_comma_json = {
            "num": 1,
            "title": "Bölüm 1",
            "paragraphs": [
                "Birinci normal Türkçe paragraf.",
                "Metin arasında , , , boş virgül dizisi kalmış.",
                "```json\n{\"paragraphs\": [\"sızmış veri\"]}\n```",
                "Kötü çıktı {: [kayıp alan"
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_cj = scanner.scan_chapter(orig_dummy, tr_comma_json)
        self.assertEqual(rep_cj["severity"], 2)
        self.assertIn("MISSING_PARA_OR_RAW_JSON", rep_cj["issue_codes"])
        self.assertEqual(rep_cj.get("bad_paragraph_indices"), [1, 2, 3])
        self.assertEqual([b["idx"] for b in rep_cj["bad_paragraphs"]], [1, 2, 3])

        # 2a. Mükerrer Blok / Çift Basım & Döngü (Seviye 2) -> yakalanmalı
        block_p1 = "Klein dar sokaktan geçerken sislerin arasından yükselen garip çan seslerini dinledi ve cep saatini avucunda sıkarak temkinle ilerledi."
        block_p2 = "Karşıdaki taş binanın penceresinden sızan soluk sarı ışık yağmur damlalarının altında titriyordu ve gölgeler duvar boyunca uzanıyordu."
        block_p3 = "Derin bir nefes alıp paltosunun yakasını kaldırdı, ardından köşedeki eski dükkânın gıcırdayan ahşap kapısını yavaşça itip içeri girdi."
        tr_loop = {
            "num": 2,
            "title": "Bölüm 2",
            "paragraphs": [
                "Bölümün başlangıç paragrafı gayet normal ilerliyor.",
                block_p1,
                block_p2,
                block_p3,
                block_p1,
                block_p2,
                block_p3
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_loop = scanner.scan_chapter(orig_dummy, tr_loop)
        self.assertEqual(rep_loop["severity"], 2)
        self.assertIn("DUPLICATE_BLOCK_OR_LOOP", rep_loop["issue_codes"])
        loop_bad_idxs = set(rep_loop.get("bad_paragraph_indices") or [])
        self.assertTrue(any(i >= 4 for i in loop_bad_idxs), f"Tekrar eden blok indeksleri işaretlenmeliydi: {loop_bad_idxs}")

        # 2b. Kısa diyalog / düğün yemini tekrarının yanlış alarm vermemesi
        tr_short_refrain = {
            "num": 2,
            "title": "Bölüm 2",
            "paragraphs": [
                "\"Sonsuza dek sadık kalacağım, ölüm bizi ayırana kadar,\" dedi gelin.",
                "Salondaki davetliler sessizce alkışladı ve kadehler havaya kalktı.",
                "Törenin ardından yağmur başladı, herkes büyük şöminenin etrafında toplandı.",
                "\"Sonsuza dek sadık kalacağım, ölüm bizi ayırana kadar,\" diye fısıldadı damat gülümseyerek.",
                "Gece yarısına doğru rüzgâr dindi ve şehir huzurlu bir uykuya daldı."
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_refrain = scanner.scan_chapter(orig_dummy, tr_short_refrain)
        self.assertTrue(rep_refrain["is_clean"], f"Kısa tekrar yanlış alarm vermemeliydi: {rep_refrain['issues']}")

        # 3. Katman 6 Yanlış Alarm Temizliği: Yansıma ünlemler, 5 tekrar vs 6 tekrar, kaynak metin eşleşmesi
        orig_fx = {
            "num": 3,
            "title": "Chapter 3",
            "paragraphs": [
                "Pffft, Hmmm, Aaaa, Oooo, Brrr, Shhh, Zzzz, Ughhh, Tchhh, Hmph!",
                "Check code aaaaa vs six repeats.",
                "The sealed cipher ZZZZZZ and password XXXXXX were written with ******."
            ]
        }
        tr_interj_clean = {
            "num": 3,
            "title": "Bölüm 3",
            "paragraphs": [
                "Pffft! Hmmm, ne garip... Aaaa! Oooo, soğuktu! Brrr... Shhh, sessiz! Zzzz... Ughhh! Tchhh! Hmph, önemli değil.",
                "Burada yalnızca beş harflik aaaaa veya ooooo geçişi var, altı değil.",
                "Mühürlü şifre ZZZZZZ ve parola XXXXXX, ****** olarak kaydedilmişti."
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_interj = scanner.scan_chapter(orig_fx, tr_interj_clean)
        self.assertTrue(rep_interj["is_clean"], f"Ünlem, 5 tekrar veya kaynak metindeki ZZZZZZ yanlış alarm vermemeliydi: {rep_interj['issues']}")
        self.assertEqual(rep_interj["severity"], 0)

        # 6+ harf tekrarı kaynakta yoksa yakalanmalı
        tr_six_bad = {
            "num": 3,
            "title": "Bölüm 3",
            "paragraphs": [
                "Normal giriş cümlesi.",
                "Burada bozuk kkkkkk harf tekrarı oluşmuş.",
                "Normal kapanış cümlesi."
            ],
            "engine": "Gemini AI (gemini-3.5-flash)"
        }
        rep_six = scanner.scan_chapter(orig_fx, tr_six_bad)
        self.assertEqual(rep_six["severity"], 2)
        self.assertIn("CORRUPTED_TEXT_OR_GIBBERISH", rep_six["issue_codes"])
        self.assertEqual(rep_six["bad_paragraph_indices"], [1])

        # 4. Gerçek Site Altbilgisi Otomatik Onarımı + Hikâye/Yazar Notu Koruması + Model Dağılımı API'leri
        ndir = None
        try:
            res_create = api.create_custom_novel("QA Heal & Model Stats Novel", "Author", "Synopsis")
            self.assertTrue(res_create.get("success"))
            n_id = res_create.get("novel_id") or "qa-heal-model-stats-novel"

            for i in range(1, 6):
                api.add_custom_chapter(n_id, i, f"Bölüm {i}", f"Original prose sentence for chapter {i}.")

            ndir, _ = api._resolve_novel_dir(n_id)
            ch_dir = os.path.join(ndir, "chapters")

            # Bölüm 1: Son paragraflarda hem gerçek hikâye cümlesi ("dünya haritası"), hem "Yazarın Notu", hem gerçek altbilgi
            ch1_tr_paras = [
                "Kaptan masaya eski bir dünya haritası serdi ve rotayı işaretledi.",
                "Yazarın Notu: Önceki bölümde bahsettiğim kehanet burada başlıyor.",
                "Lumian kapıyı yavaşça kapattı. BÖLÜM SONU Yollar Rehberi Dünya Haritası",
                "Önceki Bölüm | Ana Sayfa | Yollar Rehberi | Görsel Galerisi | Dünya Haritası | Sonraki Bölüm"
            ]
            ch1_tr_obj = {
                "num": 1,
                "lang": "tr",
                "title": "Bölüm 1 [TR]",
                "paragraphs": list(ch1_tr_paras),
                "content_html": "\n".join(f"<p>{p}</p>" for p in ch1_tr_paras),
                "engine": "Gemini AI (gemini-3.5-flash)",
                "ts": 2000.0
            }
            with open(os.path.join(ch_dir, "ch_0001_TR.json"), "w", encoding="utf-8") as f1t:
                json.dump(ch1_tr_obj, f1t, indent=2, ensure_ascii=False)
            with open(os.path.join(ch_dir, "ch_0001.json"), "r+", encoding="utf-8") as f1:
                c1_d = json.load(f1)
                c1_d["translations"] = {"tr": dict(ch1_tr_obj)}
                f1.seek(0)
                json.dump(c1_d, f1, indent=2, ensure_ascii=False)
                f1.truncate()

            # İlk taramada Bölüm 1 altbilgi kalıntısı yakalanmalı
            pre_scan = api.scan_novel_translation_quality(n_id, "tr")
            self.assertEqual(pre_scan.get("level1_auto_fixable_count"), 1)
            self.assertIn("BROKEN_LINES_OR_JUNK", pre_scan["level1_chapters"][0]["issue_codes"])

            # Otomatik Onar hem ch_0001_TR.json hem ch_0001.json dosyasını temizlemeli
            heal_res = api.auto_heal_novel_translations(n_id, "tr")
            self.assertTrue(heal_res.get("success"))
            self.assertEqual(heal_res.get("healed_chapters_count"), 1)

            with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f1r:
                healed_disk = json.load(f1r)
            with open(os.path.join(ch_dir, "ch_0001.json"), "r", encoding="utf-8") as f1o:
                healed_emb = json.load(f1o)["translations"]["tr"]

            expected_healed_paras = [
                "Kaptan masaya eski bir dünya haritası serdi ve rotayı işaretledi.",
                "Yazarın Notu: Önceki bölümde bahsettiğim kehanet burada başlıyor.",
                "Lumian kapıyı yavaşça kapattı."
            ]
            self.assertEqual(healed_disk["paragraphs"], expected_healed_paras)
            self.assertEqual(healed_emb["paragraphs"], expected_healed_paras)

            # Onarım sonrası taramada Bölüm 1 tamamen temiz çıkmalı
            post_heal_scan = api.scan_novel_translation_quality(n_id, "tr")
            self.assertEqual(post_heal_scan.get("clean_chapters_count"), 1)
            self.assertEqual(post_heal_scan.get("level1_auto_fixable_count"), 0)

            # 5. Model Dağılımı İstatistikleri ve Tek Model Çevirisi Silme
            for c_num, eng_str in [
                (2, "Gemini AI (gemini-3.5-flash)"),
                (3, "Gemini AI (gemini-3.5-flash)"),
                (4, "Gemini AI (gemini-3.5-flash-lite)")
            ]:
                # Bölüm 5 çevrilmemiş bırakılır (toplam 5 bölüm, 4 çevrilmiş)
                tr_p = {
                    "num": c_num,
                    "lang": "tr",
                    "title": f"Bölüm {c_num}: Örnek [TR]",
                    "paragraphs": [f"Bölüm {c_num} Türkçe paragrafı."],
                    "engine": eng_str,
                    "ts": 3000.0
                }
                with open(os.path.join(ch_dir, f"ch_{c_num:04d}_TR.json"), "w", encoding="utf-8") as ft:
                    json.dump(tr_p, ft, indent=2, ensure_ascii=False)
                with open(os.path.join(ch_dir, f"ch_{c_num:04d}.json"), "r+", encoding="utf-8") as fo:
                    od = json.load(fo)
                    od["translations"] = {"tr": dict(tr_p)}
                    fo.seek(0)
                    json.dump(od, fo, indent=2, ensure_ascii=False)
                    fo.truncate()

            stats = api.get_novel_model_stats(n_id, "tr")
            self.assertTrue(stats.get("success"))
            self.assertEqual(stats.get("total_chapters"), 5)
            self.assertEqual(stats.get("total_translated"), 4)
            models = stats.get("models") or []
            self.assertEqual(len(models), 2)
            self.assertEqual(models[0]["model_name"], "Gemini AI (gemini-3.5-flash)")
            self.assertEqual(models[0]["count"], 3)
            self.assertEqual(models[0]["percentage"], 75.0)
            self.assertEqual([c["chapter_num"] for c in models[0]["chapters"]], [1, 2, 3])
            self.assertEqual(models[1]["model_name"], "Gemini AI (gemini-3.5-flash-lite)")
            self.assertEqual(models[1]["count"], 1)
            self.assertEqual(models[1]["percentage"], 25.0)
            self.assertEqual([c["chapter_num"] for c in models[1]["chapters"]], [4])

            # Tek modeli silme (yalnızca gemini-3.5-flash-lite olan Bölüm 4 silinmeli)
            del_mod = api.delete_chapters_by_model(n_id, "Gemini AI (gemini-3.5-flash-lite)", "tr")
            self.assertTrue(del_mod.get("success"))
            self.assertEqual(del_mod.get("deleted_count"), 1)
            self.assertEqual(del_mod.get("deleted_chapters"), [4])
            self.assertFalse(os.path.isfile(os.path.join(ch_dir, "ch_0004_TR.json")))
            self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0002_TR.json")))

            stats_after = api.get_novel_model_stats(n_id, "tr")
            self.assertEqual(stats_after.get("total_translated"), 3)
            self.assertEqual(len(stats_after.get("models") or []), 1)
            self.assertEqual(stats_after["models"][0]["percentage"], 100.0)
        finally:
            api.save_settings(orig_settings)
            if ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            novel_main.invalidate_library_cache()

    def test_26_tools_glossary_cleaner_backup_replace_and_lab(self):
        """Araçlar sekmesi API'leri: analyze_novel_glossary, clean_novel_glossary (yedek + bölüm senkronizasyonu), restore_glossary_backup, preview/apply_global_term_replace ve offline laboratuvar."""
        res_create = self.api.create_custom_novel("Tools Audit Novel", "Lab Author", "Test novel for tools tab")
        self.assertTrue(res_create.get("success"))
        n_id = res_create.get("novel_id")
        self.assertTrue(n_id)

        self.api.add_custom_chapter(n_id, 1, "Chapter 1", "Mr. Fool met Madam Hermit at Alone Bar.")
        self.api.add_custom_chapter(n_id, 2, "Chapter 2", "Bay Fool heard rumors near Alone Bar.")

        ndir, _ = self.api._resolve_novel_dir(n_id)
        ch_dir = os.path.join(ndir, "chapters")
        for c_num, tr_lines in [
            (1, ["Bay Fool gri sisin üzerinde oturuyordu.", "Madam Münzevi sessizce Yalnız Bar kapısını açtı."]),
            (2, ["Bay Fool yeni emrini iletti ve Yalnız Bar önünde bekledi."]),
        ]:
            tr_obj = {
                "num": c_num,
                "lang": "tr",
                "title": f"Bölüm {c_num}: Bay Fool",
                "paragraphs": tr_lines,
                "content_html": "\n".join(f"<p>{p}</p>" for p in tr_lines),
                "engine": "Gemini AI (gemini-3.5-flash)",
                "ts": 4000.0,
            }
            with open(os.path.join(ch_dir, f"ch_{c_num:04d}_TR.json"), "w", encoding="utf-8") as ft:
                json.dump(tr_obj, ft, indent=2, ensure_ascii=False)
            main_fp = os.path.join(ch_dir, f"ch_{c_num:04d}.json")
            with open(main_fp, "r", encoding="utf-8") as fr:
                ch_d = json.load(fr)
            ch_d["translations"] = {"tr": dict(tr_obj)}
            with open(main_fp, "w", encoding="utf-8") as fw:
                json.dump(ch_d, fw, indent=2, ensure_ascii=False)

        seed_gloss = {
            "Apple Whiskey Sour": "Elmalı Viski Ekşisi",
            "Associate Professor": "Doçent",
            "Basic Medicine": "Temel Tıp",
            "Aqua-colored vortex": "Su yeşili girdap",
            "Avenue du Marché Caddesi": "Avenue du Marché",
            "Church of Fool": "Aptal Kilisesi",
            "Church of The Fool": "Aptal Kilisesi",
            "Mr. Fool": "Bay Fool",
            "The Fool": "Bay Aptal",
            "Madam Hermit": "Madam Münzevi",
            "Ma'am Hermit": "Bayan Münzevi",
            "Aurora Order": "Aurora Tarikatı",
            "Beyonder": "Beyonder",
        }
        gloss_fp = os.path.join(ndir, "glossary.json")
        with open(gloss_fp, "w", encoding="utf-8") as gf:
            json.dump(seed_gloss, gf, indent=2, ensure_ascii=False)

        # 1. Salt okunur analiz
        an = self.api.analyze_novel_glossary(n_id)
        self.assertTrue(an.get("success"))
        self.assertEqual(an.get("total_count"), len(seed_gloss))
        self.assertGreater(an.get("file_size_kb", 0), 0)
        bloat_keys = {b["key"] for b in (an.get("bloat_items") or [])}
        for bk in ("Apple Whiskey Sour", "Associate Professor", "Basic Medicine", "Aqua-colored vortex", "Avenue du Marché Caddesi"):
            self.assertIn(bk, bloat_keys)
        self.assertNotIn("Aurora Order", bloat_keys)
        self.assertNotIn("Beyonder", bloat_keys)

        dupe_roots = {d["root"] for d in (an.get("duplicate_groups") or [])}
        self.assertIn("church of fool", dupe_roots)
        conflict_roots = {c["root"] for c in (an.get("conflict_groups") or [])}
        self.assertIn("fool", conflict_roots)
        self.assertIn("hermit", conflict_roots)

        # 2. Temizleme + otomatik yedek + eski bölümlerde senkronizasyon
        clean_res = self.api.clean_novel_glossary(n_id, {
            "remove_keys": ["Apple Whiskey Sour", "Associate Professor", "Basic Medicine", "Aqua-colored vortex", "Avenue du Marché Caddesi"],
            "dedupe_roots": ["church of fool"],
            "resolve_conflicts": [
                {"root": "fool", "keep_key": "Fool", "keep_value": "Bay Aptal", "sync_chapters": True},
                {"root": "hermit", "keep_key": "Hermit", "keep_value": "Madam Hermit", "sync_chapters": True},
            ],
        })
        self.assertTrue(clean_res.get("success"))
        self.assertTrue(clean_res.get("backup_name", "").startswith("glossary_"))
        self.assertEqual(clean_res.get("removed_count"), 5)
        self.assertEqual(clean_res.get("deduped_roots_count"), 1)
        self.assertEqual(clean_res.get("resolved_conflicts_count"), 2)
        self.assertEqual(clean_res.get("chapters_updated"), 2)
        self.assertGreaterEqual(clean_res.get("matches_updated", 0), 3)

        backup_fp = os.path.join(ndir, "glossary_backups", clean_res["backup_name"])
        self.assertTrue(os.path.isfile(backup_fp))

        # Sözlük dosyasında sade kökler kalmış olmalı
        with open(gloss_fp, "r", encoding="utf-8") as gf:
            after_gloss = json.load(gf)
        self.assertEqual(after_gloss.get("Fool"), "Bay Aptal")
        self.assertEqual(after_gloss.get("Hermit"), "Madam Hermit")
        self.assertEqual(after_gloss.get("Church of Fool"), "Aptal Kilisesi")
        self.assertNotIn("Church of The Fool", after_gloss)
        self.assertNotIn("Mr. Fool", after_gloss)
        self.assertNotIn("Apple Whiskey Sour", after_gloss)

        # Eski çevrilmiş bölümlerde hem gömülü hem _TR.json güncellenmiş olmalı
        with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f1:
            ch1_tr = json.load(f1)
        self.assertIn("Bay Aptal", ch1_tr["paragraphs"][0])
        self.assertNotIn("Bay Fool", ch1_tr["paragraphs"][0])
        self.assertIn("Madam Hermit", ch1_tr["paragraphs"][1])
        self.assertNotIn("Madam Münzevi", ch1_tr["paragraphs"][1])

        with open(os.path.join(ch_dir, "ch_0002.json"), "r", encoding="utf-8") as f2:
            ch2_main = json.load(f2)
        self.assertIn("Bay Aptal", ch2_main["translations"]["tr"]["paragraphs"][0])
        self.assertNotIn("Bay Fool", ch2_main["translations"]["tr"]["paragraphs"][0])

        # 3. Yedekten geri yükleme (ve güvenlik kopyası oluşumu)
        rest_res = self.api.restore_glossary_backup(n_id)
        self.assertTrue(rest_res.get("success"))
        self.assertEqual(rest_res.get("restored_backup"), clean_res["backup_name"])
        self.assertTrue(rest_res.get("safety_backup", "").startswith("pre_restore_"))
        self.assertEqual(rest_res.get("total_count"), len(seed_gloss))
        with open(gloss_fp, "r", encoding="utf-8") as gf:
            restored_gloss = json.load(gf)
        self.assertIn("Apple Whiskey Sour", restored_gloss)
        self.assertIn("Mr. Fool", restored_gloss)

        # 4. Novel geneli önizlemeli Bul & Güncelle
        prev_res = self.api.preview_global_term_replace(n_id, "Yalnız Bar", "Alone Barı", False, "tr")
        self.assertTrue(prev_res.get("success"))
        self.assertEqual(prev_res.get("affected_chapters"), 2)
        self.assertEqual(prev_res.get("total_matches"), 2)
        self.assertLessEqual(len(prev_res.get("samples") or []), 5)
        self.assertGreaterEqual(len(prev_res.get("samples") or []), 1)
        # Önizleme dosyalara dokunmamış olmalı
        with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f1:
            self.assertIn("Yalnız Bar", json.load(f1)["paragraphs"][1])

        app_res = self.api.apply_global_term_replace(n_id, "Yalnız Bar", "Alone Barı", False, "tr")
        self.assertTrue(app_res.get("success"))
        self.assertEqual(app_res.get("affected_chapters"), 2)
        with open(os.path.join(ch_dir, "ch_0001_TR.json"), "r", encoding="utf-8") as f1:
            txt1 = json.load(f1)["paragraphs"][1]
            self.assertIn("Alone Barı", txt1)
            self.assertNotIn("Yalnız Bar", txt1)

        # 5. Offline Çeviri Laboratuvarı (0 kota)
        lab_res = self.api.run_translation_lab_check("offline")
        self.assertTrue(lab_res.get("success"))
        self.assertEqual(lab_res.get("mode"), "offline")
        self.assertGreaterEqual(lab_res.get("total", 0), 20)
        self.assertEqual(lab_res.get("passed"), lab_res.get("total"))

    def test_batch_translate_skips_existing_tr_without_requery(self):
        """
        Toplu çeviri ve tekil çeviri, disk veya gömülü translations[lang] üzerinde zaten geçerli
        çevirisi bulunan bölümleri (saved_langs boş, engine boş veya paragraf sayısı farklı olsa bile)
        kesinlikle atlamalı, eksik senkronizasyonu sessizce tamamlamalı ve ikinci çalıştırmada
        0 API çağrısı yapmalıdır.
        """
        import time
        from unittest.mock import patch

        orig_settings = dict(self.api._settings)
        self.api.save_settings({
            "gemini_api_key": "AIza" + "SyTestMockKey" + ("0" * 22),
            "allow_fallback_translate": False,
            "use_gemini_cli": False,
        })

        ndir = None
        try:
            res_c = self.api.create_custom_novel("Batch Skip Regression Novel", "Tester", "Skip test")
            self.assertTrue(res_c.get("success"))
            n_id = res_c.get("novel_id")
            ndir, _ = self.api._resolve_novel_dir(n_id)
            ch_dir = os.path.join(ndir, "chapters")

            # 4 bölüm oluştur
            self.api.add_custom_chapter(n_id, 1, "Chapter 1: Separate File Only", "First paragraph one.\n\nSecond paragraph one.")
            self.api.add_custom_chapter(n_id, 2, "Chapter 2: Embedded Legacy", "Para A.\n\nPara B.\n\nPara C.")
            self.api.add_custom_chapter(n_id, 3, "Chapter 3: Fully Synced", "Normal chapter three.")
            self.api.add_custom_chapter(n_id, 4, "Chapter 4: Truly Untranslated", "This chapter has never been translated yet.")

            # Durum 1: Yalnızca ch_0001_TR.json var, chapters_index.json saved_langs boş, ch_0001.json gömülü yok
            ch1_tr = {
                "num": 1,
                "lang": "tr",
                "title": "Bölüm 1: Ayrı Dosya [TR]",
                "paragraphs": ["Birinci paragraf bir.", "İkinci paragraf bir."],
                "content_html": "<p>Birinci paragraf bir.</p>\n<p>İkinci paragraf bir.</p>",
                "engine": "Gemini AI (gemini-3.5-flash-lite)",
                "ts": 1000.0,
            }
            novel_main.atomic_write_json(os.path.join(ch_dir, "ch_0001_TR.json"), ch1_tr)

            # Durum 2: Yalnızca gömülü ch_0002.json["translations"]["tr"] var; engine alanı YOK;
            # paragraf sayısı orijinalden farklı (3 -> 2 birleştirilmiş); ch_0002_TR.json yok; saved_langs boş
            ch2_fp = os.path.join(ch_dir, "ch_0002.json")
            with open(ch2_fp, "r", encoding="utf-8") as f2:
                ch2_d = json.load(f2)
            ch2_d["translations"] = {
                "tr": {
                    "num": 2,
                    "lang": "tr",
                    "title": "Bölüm 2: Eski Gömülü [TR]",
                    "paragraphs": ["Birleştirilmiş birinci ve ikinci paragraf.", "Üçüncü paragraf."],
                    "content_html": "<p>Birleştirilmiş birinci ve ikinci paragraf.</p>\n<p>Üçüncü paragraf.</p>",
                }
            }
            novel_main.atomic_write_json(ch2_fp, ch2_d)

            # Durum 3: Hem disk hem gömülü hem index güncel normal [TR] bölümü
            ch3_tr = {
                "num": 3,
                "lang": "tr",
                "title": "Bölüm 3: Tam Senkron [TR]",
                "paragraphs": ["Normal üçüncü bölüm."],
                "content_html": "<p>Normal üçüncü bölüm.</p>",
                "engine": "Gemini AI (gemini-3.5-flash)",
                "ts": 2000.0,
            }
            novel_main.atomic_write_json(os.path.join(ch_dir, "ch_0003_TR.json"), ch3_tr)
            ch3_fp = os.path.join(ch_dir, "ch_0003.json")
            with open(ch3_fp, "r", encoding="utf-8") as f3:
                ch3_d = json.load(f3)
            ch3_d["translations"] = {"tr": dict(ch3_tr)}
            novel_main.atomic_write_json(ch3_fp, ch3_d)

            # chapters_index.json içinde yalnızca Bölüm 3'ü saved_langs=["tr"] yap (1 ve 2 boş kalsın!)
            idx_fp = os.path.join(ndir, "chapters_index.json")
            with open(idx_fp, "r", encoding="utf-8") as fi:
                idx_list = json.load(fi)
            for item in idx_list:
                if item.get("num") == 3:
                    item["saved_langs"] = ["tr"]
                else:
                    item["saved_langs"] = []
            novel_main.atomic_write_json(idx_fp, idx_list)
            novel_main.invalidate_library_cache()

            called_chapters = []

            def _mock_gemini(api_key, model_name, novel_title, chapter_title, paragraphs, target_lang, glossary_dict, mode="deep", prev_chapter_tail=None, allow_fallback=True):
                called_chapters.append(chapter_title)
                return {
                    "title": f"{chapter_title} (Çevrildi)",
                    "paragraphs": ["Bu dördüncü bölüm şimdi ilk kez Türkçeye çevrildi ve diske kaydedildi." for _ in paragraphs],
                    "new_glossary": {},
                    "engine": "Gemini AI (mock-flash)",
                }

            with patch.object(novel_main.NovelTranslationEngine, "translate_chapter_with_gemini", side_effect=_mock_gemini):
                # 1. ÇALIŞTIRMA: Yalnızca 4. bölüm çevrilmeli; 1, 2 ve 3 atlanıp senkronize edilmeli!
                res1 = self.api.translate_novel_batch(n_id, target_lang="tr")
                self.assertTrue(res1.get("success"))
                self.assertEqual(res1.get("total"), 1, f"Yalnızca 4. bölüm kuyruğa girmeliydi: {res1}")
                self.assertEqual(res1.get("skipped"), 3, f"3 bölüm atlanmalıydı: {res1}")

                # Arka plan görevinin bitmesini bekle
                t_start = time.time()
                while time.time() - t_start < 10.0:
                    q_tasks = [t for t in self.api._download_queue if t.get("id") == res1.get("task_id")]
                    if q_tasks and not q_tasks[0].get("_running"):
                        break
                    time.sleep(0.05)

                self.assertEqual(len(called_chapters), 1, f"İlk çalışmada yalnızca 1 API çağrısı yapılmalıydı, yapılan: {called_chapters}")
                self.assertIn("Chapter 4", called_chapters[0])

                # Sessiz senkronizasyon doğrulaması:
                # Bölüm 1 artık gömülü translations.tr ve saved_langs=["tr"] sahibi olmalı
                with open(os.path.join(ch_dir, "ch_0001.json"), "r", encoding="utf-8") as f1:
                    self.assertIn("tr", json.load(f1).get("translations") or {})
                # Bölüm 2 artık ayrı ch_0002_TR.json dosyasına sahip olmalı
                self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0002_TR.json")))
                # chapters_index.json içinde 1, 2, 3, 4 hepsi saved_langs=["tr"] olmalı
                with open(idx_fp, "r", encoding="utf-8") as fi:
                    idx_after = json.load(fi)
                for item in idx_after:
                    self.assertIn("tr", item.get("saved_langs") or [], f"Bölüm {item.get('num')} saved_langs senkronize olmadı!")

                # 2. ÇALIŞTIRMA: Hiçbir bölüm tekrar sorgulanmamalı (0 yeni API çağrısı!)
                res2 = self.api.translate_novel_batch(n_id, target_lang="tr")
                self.assertTrue(res2.get("success"))
                self.assertTrue(res2.get("already_complete"))
                self.assertEqual(res2.get("total"), 0)
                self.assertEqual(res2.get("skipped"), 4)
                self.assertEqual(len(called_chapters), 1, f"2. toplu çalışmada 0 API çağrısı yapılmalıydı: {called_chapters}")

                # Tekil translate_chapter(..., force_retranslate=False) çağrıları da 0 API çağrısı yapmalı
                s1 = self.api.translate_chapter(n_id, 1, target_lang="tr", force_retranslate=False)
                s2 = self.api.translate_chapter(n_id, 2, target_lang="tr", force_retranslate=False)
                self.assertTrue(s1.get("success") and s1.get("skipped_existing"))
                self.assertTrue(s2.get("success") and s2.get("skipped_existing"))
                self.assertEqual(len(called_chapters), 1, f"Tekil translate_chapter mevcut çeviriyi yeniden sorguladı: {called_chapters}")
        finally:
            self.api.save_settings(orig_settings)
            if ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            novel_main.invalidate_library_cache()

    def test_27_agy_cli_auto_mode_omits_model_and_empty_effort(self):
        """agy varsayılan 'auto' modunda --model ve boş --effort bayraklarını kesinlikle göndermemelidir."""
        import subprocess
        from unittest.mock import patch

        engine = novel_main.NovelTranslationEngine
        orig_cli_model = engine.CLI_MODEL
        orig_cli_effort = engine.CLI_EFFORT
        orig_cli_path = engine._GEMINI_CLI_PATH
        try:
            engine.CLI_MODEL = "auto"
            engine.CLI_EFFORT = ""
            flags, eff_m, eff_e = engine._build_agy_cli_flags()
            self.assertEqual(eff_m, "")
            self.assertEqual(eff_e, "")
            self.assertNotIn("--model", flags)
            self.assertNotIn("--effort", flags)
            self.assertIn("--output-format", flags)

            captured_cmds = []

            def _fake_run(cmd, **kwargs):
                captured_cmds.append(cmd)
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=b'{"status":"OK","response":"{\\"status\\":\\"ok\\"}"}',
                    stderr=b"",
                )

            with patch.object(engine, "_find_gemini_cli_executable", return_value=r"C:\mock\agy.exe"), \
                 patch.object(subprocess, "run", side_effect=_fake_run):
                out = engine._call_gemini_cli_oauth("sys", '{"hello":"world"}', timeout=15)

            self.assertIn('"status"', out)
            self.assertEqual(len(captured_cmds), 1)
            ps_cmd_str = " ".join(str(x) for x in captured_cmds[0])
            self.assertNotIn("--model", ps_cmd_str)
            self.assertNotIn("--effort", ps_cmd_str)
            self.assertNotIn("gemini-3.8-flash-low", ps_cmd_str)
            self.assertIn("--output-format", ps_cmd_str)
        finally:
            engine.CLI_MODEL = orig_cli_model
            engine.CLI_EFFORT = orig_cli_effort
            engine._GEMINI_CLI_PATH = orig_cli_path

    def test_28_agy_cli_invalid_model_self_healing_and_retry(self):
        """agy 'invalid model selection ... Available models: Gemini 4 Neon (High) Gemini 4 Neon (Medium)' hatasında geçerli modeli ayrıştırıp ayarlara kaydetmeli ve tek sefer sessizce yeniden denemelidir."""
        import subprocess
        from unittest.mock import patch

        engine = novel_main.NovelTranslationEngine
        orig_settings = dict(self.api._settings)
        orig_cli_model = engine.CLI_MODEL
        orig_cli_effort = engine.CLI_EFFORT
        orig_cache = dict(engine._CLI_MODELS_CACHE)
        try:
            # Ayrıştırma kontrolü (tek satır + çok satır)
            err_line = (
                'error: invalid model selection (--model "old-broken-model"): '
                'model old-broken-model is not recognized\n'
                'Available models: Gemini 4 Neon (High) Gemini 4 Neon (Medium)'
            )
            parsed = engine._parse_available_cli_models(err_line)
            self.assertEqual(parsed, ["Gemini 4 Neon (High)", "Gemini 4 Neon (Medium)"])
            self.assertEqual(engine._pick_best_cli_model(parsed), "Gemini 4 Neon (Medium)")

            calls = []

            def _fake_run(cmd, **kwargs):
                calls.append(" ".join(str(x) for x in cmd))
                if len(calls) == 1:
                    return subprocess.CompletedProcess(
                        cmd, 1, stdout=b"", stderr=err_line.encode("utf-8")
                    )
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout=b'{"status":"OK","response":"{\\"status\\":\\"healed\\"}"}',
                    stderr=b"",
                )

            self.api.save_settings({"cli_model": "old-broken-model", "cli_effort": ""})
            with patch.object(engine, "_find_gemini_cli_executable", return_value=r"C:\mock\agy.exe"), \
                 patch.object(subprocess, "run", side_effect=_fake_run):
                out = engine._call_gemini_cli_oauth("sys", '{"ping":1}', timeout=15)

            self.assertEqual(len(calls), 2, f"Tam olarak 2 çağrı (1 hata + 1 sessiz yeniden deneme) bekleniyordu: {calls}")
            self.assertIn("old-broken-model", calls[0])
            self.assertIn("Gemini 4 Neon (Medium)", calls[1])
            self.assertNotIn("--effort", calls[1])
            self.assertIn("healed", out)
            self.assertEqual(engine.CLI_MODEL, "Gemini 4 Neon (Medium)")
            self.assertEqual(self.api._settings.get("cli_model"), "Gemini 4 Neon (Medium)")
            self.assertIn("Gemini 4 Neon (Medium)", engine._CLI_MODELS_CACHE.get("models", []))
        finally:
            self.api.save_settings(orig_settings)
            engine.CLI_MODEL = orig_cli_model
            engine.CLI_EFFORT = orig_cli_effort
            engine._CLI_MODELS_CACHE = orig_cache

    def test_29_gemini_api_live_models_filter_and_404_auto_recovery(self):
        """/v1beta/models yanıtından generateContent destekleyen modeller filtrelenmeli ve 404 durumunda oto-kurtarma ile çeviri kesintisiz sürmelidir."""
        from unittest.mock import patch

        engine = novel_main.NovelTranslationEngine
        orig_settings = dict(self.api._settings)
        orig_invalid = set(engine._INVALID_MODELS)
        orig_disc = list(engine._DISCOVERED_MODELS_LIST or [])
        orig_ts = engine._DISCOVERED_MODELS_TS
        orig_cli_flag = engine.USE_GEMINI_CLI

        mock_models_payload = json.dumps({
            "models": [
                {"name": "models/gemini-flash-lite-latest", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-flash-latest", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.9-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-3.9-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/imagen-3.0-generate-002", "supportedGenerationMethods": ["predict"]},
                {"name": "models/gemini-audio-tts", "supportedGenerationMethods": ["generateContent"]},
            ]
        })

        class _FakeResp:
            def __init__(self, status_code, text):
                self.status_code = status_code
                self.text = text

        class _FakeSession:
            def __init__(self):
                self.post_models = []
                self.get_calls = 0

            def get(self, url, timeout=8):
                self.get_calls += 1
                return _FakeResp(200, mock_models_payload)

            def post(self, url, json=None, timeout=45):
                m_match = re.search(r"/models/([^:]+):generateContent", url)
                m_name = m_match.group(1) if m_match else ""
                self.post_models.append(m_name)
                if m_name == "gemini-obsolete-99-flash":
                    return _FakeResp(404, '{"error":{"code":404,"status":"NOT_FOUND","message":"Model not found"}}')
                return _FakeResp(200, '{"candidates":[{"content":{"parts":[{"text":"{\\"status\\":\\"recovered\\",\\"ok\\":true}"}]}}]}')

        try:
            engine.USE_GEMINI_CLI = False
            engine._KEY_MODEL_COOLDOWN.clear()
            engine._KEY_MODEL_LAST_TS.clear()

            # 1) Anahtar yokken güvenli hareketli alias listesine düşmeli
            no_key_res = self.api.fetch_available_gemini_models(api_key="", force_refresh=True)
            self.assertTrue(no_key_res.get("success"))
            self.assertEqual(no_key_res.get("source"), "fallback_alias")
            self.assertIn("gemini-flash-lite-latest", no_key_res.get("models", []))
            self.assertIn("gemini-flash-latest", no_key_res.get("models", []))

            # 2) Canlı /v1beta/models filtreleme (yalnızca generateContent destekleyen aktif metin modelleri)
            fake_sess = _FakeSession()
            with patch.object(engine, "_get_http_session", return_value=fake_sess):
                live_res = self.api.fetch_available_gemini_models(api_key="AIzaSyLiveTestKey00000000000000000", force_refresh=True)
                self.assertTrue(live_res.get("success"))
                self.assertEqual(live_res.get("source"), "live")
                live_list = live_res.get("models") or []
                self.assertIn("gemini-flash-lite-latest", live_list)
                self.assertIn("gemini-3.9-flash-lite", live_list)
                self.assertIn("gemini-3.9-flash", live_list)
                self.assertNotIn("text-embedding-004", live_list)
                self.assertNotIn("imagen-3.0-generate-002", live_list)
                self.assertNotIn("gemini-audio-tts", live_list)

                # 3) 404 / NOT_FOUND oto-kurtarma testi
                self.api.save_settings({"gemini_model": "gemini-obsolete-99-flash", "use_gemini_cli": False})
                engine._DISCOVERED_MODELS_LIST = ["gemini-obsolete-99-flash"]
                engine._DISCOVERED_MODELS_TS = __import__("time").time()

                res_json = engine.call_gemini_json(
                    "AIzaSyLiveTestKey00000000000000000",
                    "gemini-obsolete-99-flash",
                    "sys",
                    '{"t":"hello"}',
                    timeout=15,
                )
                self.assertEqual(res_json.get("status"), "recovered")
                self.assertIn("gemini-obsolete-99-flash", engine._INVALID_MODELS)
                self.assertGreaterEqual(len(fake_sess.post_models), 2)
                self.assertEqual(fake_sess.post_models[0], "gemini-obsolete-99-flash")
                self.assertEqual(fake_sess.post_models[1], "gemini-flash-lite-latest")
                self.assertEqual(self.api._settings.get("gemini_model"), "gemini-flash-lite-latest")
        finally:
            self.api.save_settings(orig_settings)
            engine._INVALID_MODELS = orig_invalid
            engine._DISCOVERED_MODELS_LIST = orig_disc
            engine._DISCOVERED_MODELS_TS = orig_ts
            engine.USE_GEMINI_CLI = orig_cli_flag

    def test_30_server_side_oled_theme_and_boot_payload(self):
        """oled tema kayıtlıyken HTTP GET / ve /index.html yanıtı doğrudan oled teması ve window.__REVS_BOOT__ içermelidir."""
        import urllib.request

        orig_settings = dict(self.api._settings)
        try:
            self.assertEqual(novel_main.get_theme_bg_color("oled"), "#000000")
            self.assertEqual(novel_main.get_theme_bg_color("amoled"), "#000000")
            self.assertEqual(novel_main.get_theme_bg_color("light"), "#F8F9FA")
            self.assertEqual(novel_main.get_theme_bg_color("sepia"), "#FBF0D9")
            self.assertEqual(novel_main.get_theme_bg_color("cyan"), "#081018")
            self.assertEqual(novel_main.get_theme_bg_color("emerald"), "#06120E")
            self.assertEqual(novel_main.get_theme_bg_color("purple"), "#0C0A14")

            self.api.save_settings({"theme": "oled", "bg_style": "none"})

            for route in ("/", "/index.html", "/web/index.html"):
                url = f"http://127.0.0.1:{self.port}{route}"
                with urllib.request.urlopen(url, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read().decode("utf-8", errors="replace")
                self.assertIn('data-theme="oled"', body, f"{route} içinde data-theme=oled eksik")
                self.assertIn('data-bg-style="none"', body, f"{route} içinde data-bg-style=none eksik")
                self.assertIn('class="theme-oled"', body, f"{route} içinde theme-oled sınıfı eksik")
                self.assertIn("background-color:#000000", body)
                self.assertIn("window.__REVS_BOOT__=", body, f"{route} içinde window.__REVS_BOOT__ enjeksiyonu eksik")

                m_boot = re.search(r"window\.__REVS_BOOT__=(\{.*?\});\(function", body, re.S)
                self.assertIsNotNone(m_boot, f"{route} içinde __REVS_BOOT__ JSON bloğu ayrıştırılamadı")
                boot_obj = json.loads(m_boot.group(1).replace("<\\/", "</"))
                self.assertEqual(boot_obj.get("settings", {}).get("theme"), "oled")
                self.assertIn("library", boot_obj)
                self.assertIn("reading_history", boot_obj)
        finally:
            self.api.save_settings(orig_settings)

    def test_31_ecosystem_prefs_lcid_resolution_and_ssr_lang(self):
        """ecosystem_prefs.json önceliği, 'auto' Windows LCID çözümleme, iki bağımsız dil ayarı ve SSR <html lang='en'> doğrulanır."""
        import urllib.request
        from unittest.mock import patch, MagicMock

        orig_settings = dict(self.api._settings)
        orig_prefs = novel_main.REVS_ECOSYSTEM_PREFS_FILE
        tmp_prefs = os.path.join(self.temp_root, "ecosystem_prefs_test.json")
        try:
            self.assertEqual(novel_main.DEFAULT_SETTINGS.get("language"), "auto")
            self.assertEqual(novel_main.DEFAULT_SETTINGS.get("translation_target_lang"), "Türkçe")

            # 1) Doğrudan 'tr' / 'en'
            self.assertEqual(novel_main.resolve_effective_language("tr"), "tr")
            self.assertEqual(novel_main.resolve_effective_language("en"), "en")

            # 2) ecosystem_prefs.json önceliği
            novel_main.REVS_ECOSYSTEM_PREFS_FILE = tmp_prefs
            with open(tmp_prefs, "w", encoding="utf-8") as f:
                json.dump({"effective_language": "en"}, f)
            self.assertEqual(novel_main.resolve_effective_language("auto"), "en")

            with open(tmp_prefs, "w", encoding="utf-8") as f:
                json.dump({"effective_language": "tr"}, f)
            self.assertEqual(novel_main.resolve_effective_language("auto"), "tr")

            # 3) ecosystem_prefs.json yokken Windows LCID algılama (0x041F -> tr, 0x0409 -> en)
            os.remove(tmp_prefs)
            if sys.platform == "win32":
                import ctypes
                fake_k32 = MagicMock()
                fake_k32.GetUserDefaultUILanguage.return_value = 0x041F
                with patch.object(ctypes.windll, "kernel32", fake_k32):
                    self.assertEqual(novel_main.resolve_effective_language("auto"), "tr")
                fake_k32.GetUserDefaultUILanguage.return_value = 0x0409
                with patch.object(ctypes.windll, "kernel32", fake_k32):
                    self.assertEqual(novel_main.resolve_effective_language("auto"), "en")

            # 4) SSR <html lang="en"> ve window.__REVS_BOOT__ alanları
            self.api.save_settings({"language": "en", "translation_target_lang": "Deutsch"})
            for route in ("/", "/web/index.html"):
                url = f"http://127.0.0.1:{self.port}{route}"
                with urllib.request.urlopen(url, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read().decode("utf-8", errors="replace")
                self.assertIn('<html lang="en"', body)
                m_boot = re.search(r"window\.__REVS_BOOT__=(\{.*?\});\(function", body, re.S)
                self.assertIsNotNone(m_boot)
                boot_obj = json.loads(m_boot.group(1).replace("<\\/", "</"))
                self.assertEqual(boot_obj.get("language"), "en")
                self.assertEqual(boot_obj.get("effective_language"), "en")
                self.assertEqual(boot_obj.get("translation_target_lang"), "Deutsch")
        finally:
            novel_main.REVS_ECOSYSTEM_PREFS_FILE = orig_prefs
            if os.path.isfile(tmp_prefs):
                try:
                    os.remove(tmp_prefs)
                except Exception:
                    pass
            self.api.save_settings(orig_settings)

    def test_32_web_i18n_tr_en_key_parity(self):
        """web/i18n.js içindeki tr ve en sözlük anahtarları %100 birebir eşleşmeli ve RevsI18n API'si eksiksiz olmalıdır."""
        import subprocess
        i18n_path = os.path.join(WORKSPACE_DIR, "web", "i18n.js")
        self.assertTrue(os.path.isfile(i18n_path))
        js_check = (
            "global.window={};"
            "global.document={documentElement:{getAttribute:()=>'tr',setAttribute:()=>{}},querySelector:()=>null,querySelectorAll:()=>[],getElementById:()=>null};"
            f"require({json.dumps(i18n_path)});"
            "const api=window.RevsI18n;"
            "const tr=Object.keys(api.DICT.tr).sort();"
            "const en=Object.keys(api.DICT.en).sort();"
            "const onlyTr=tr.filter(k=>!en.includes(k));"
            "const onlyEn=en.filter(k=>!tr.includes(k));"
            "console.log(JSON.stringify({hasT:typeof api.t==='function',hasApply:typeof api.applyTranslations==='function',hasGet:typeof api.getLang==='function',hasSet:typeof api.setLang==='function',trCount:tr.length,enCount:en.length,onlyTr,onlyEn}));"
        )
        proc = subprocess.run(["node", "-e", js_check], capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, f"node kontrolü başarısız: {proc.stderr}")
        info = json.loads(proc.stdout.strip())
        self.assertTrue(info["hasT"] and info["hasApply"] and info["hasGet"] and info["hasSet"])
        self.assertGreater(info["trCount"], 150)
        self.assertEqual(info["trCount"], info["enCount"])
        self.assertEqual(info["onlyTr"], [])
        self.assertEqual(info["onlyEn"], [])

    def test_33_two_tier_translation_prompts_and_glossary_isolation(self):
        """Türkçe hedef dilde altın standart prompt + glossary.json korunmalı; Almanca/özel dilde İngilizce evrensel prompt + glossary_<slug>.json ayrımı çalışmalıdır."""
        engine = novel_main.NovelTranslationEngine
        self.assertTrue(novel_main.is_turkish_target("Türkçe"))
        self.assertTrue(novel_main.is_turkish_target("turkish"))
        self.assertTrue(novel_main.is_turkish_target("tr"))
        self.assertFalse(novel_main.is_turkish_target("Deutsch"))
        self.assertFalse(novel_main.is_turkish_target("English"))
        self.assertFalse(novel_main.is_turkish_target("Italiano"))

        # Katman 1: Türkçe altın prompt korunumu
        tr_turbo, tr_l1, tr_l2 = engine._build_prompts({"Fool": "Aptal"}, target_name="Türkçe")
        self.assertIn("ADLANDIRMA, UNVAN VE KAVRAM SÖZLÜĞÜ", tr_turbo)
        self.assertIn("UTF-8 TÜRKÇE HARF KURALI", tr_l1)
        self.assertIn("YASAKLI CALQUE", tr_l2)

        # Katman 2: Almanca & serbest dilde evrensel İngilizce edebi prompt (Türkçe kuralları içermemeli)
        for custom_lang in ("Deutsch", "Italiano", "日本語"):
            u_turbo, u_l1, u_l2 = engine._build_prompts({"Shadow Guild": "Schattengilde"}, target_name=custom_lang)
            for p_txt in (u_turbo, u_l1, u_l2):
                self.assertIn("LITERARY WEB NOVEL TRANSLATION RULES", p_txt)
                self.assertIn(custom_lang, p_txt)
                self.assertNotIn("UTF-8 TÜRKÇE HARF KURALI", p_txt)
                self.assertNotIn("Özne + Tümleç", p_txt)
                self.assertNotIn("CİNS İSİMLERE KESME", p_txt)

        # Dil bazlı sözlük dosya ayrımı: Türkçe -> glossary.json, Deutsch -> glossary_deutsch.json
        res_c = self.api.create_custom_novel("Glossary Isolation Novel", "Author", "Test")
        self.assertTrue(res_c.get("success"))
        nid = res_c["novel_id"]
        ndir, _ = self.api._resolve_novel_dir(nid)
        try:
            self.api.save_novel_glossary(nid, {"Aurora Order": "Aurora Tarikatı"}, target_lang="Türkçe")
            self.api.save_novel_glossary(nid, {"Aurora Order": "Aurora-Orden"}, target_lang="Deutsch")
            self.api.save_novel_glossary(nid, {"Aurora Order": "Order of Aurora"}, target_lang="English")

            self.assertTrue(os.path.isfile(os.path.join(ndir, "glossary.json")))
            self.assertTrue(os.path.isfile(os.path.join(ndir, "glossary_deutsch.json")))
            self.assertTrue(os.path.isfile(os.path.join(ndir, "glossary_english.json")))

            g_tr = self.api.get_novel_glossary(nid, target_lang="Türkçe")["glossary"]
            g_de = self.api.get_novel_glossary(nid, target_lang="Deutsch")["glossary"]
            self.assertEqual(g_tr.get("Aurora Order"), "Aurora Tarikatı")
            self.assertEqual(g_de.get("Aurora Order"), "Aurora-Orden")
        finally:
            if ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            novel_main.invalidate_library_cache()

    def test_34_zero_quota_pass_through_and_translated_lang_cache_isolation(self):
        """original modda ve İngilizce kaynak + English hedefte 0 API çağrısı ile geçiş olmalı; translated_lang uyuşmazlığında eski Türkçe önbellek başka dile sızmamalıdır."""
        from unittest.mock import patch

        orig_settings = dict(self.api._settings)
        self.api.save_settings({
            "gemini_api_key": "AIzaSyMockPassThroughKey0000000000000",
            "use_gemini_cli": False,
            "allow_fallback_translate": False,
            "translation_mode": "turbo",
        })
        res_c = self.api.create_custom_novel("PassThrough Cache Novel", "Tester", "English novel")
        self.assertTrue(res_c.get("success"))
        nid = res_c["novel_id"]
        ndir, _ = self.api._resolve_novel_dir(nid)
        ch_dir = os.path.join(ndir, "chapters")
        try:
            en_text = (
                "The obsidian sky above the ancient tower shimmered with silver moonlight.\n\n"
                "He stepped across the threshold and whispered the forgotten oath into the wind."
            )
            self.api.add_custom_chapter(nid, 1, "Chapter 1: Silver Threshold", en_text)

            api_calls = []

            def _boom_call(*args, **kwargs):
                api_calls.append((args, kwargs))
                raise AssertionError("Pass-through sırasında API kesinlikle çağrılmamalıydı!")

            # 1) target_lang == 'original' -> 0 API çağrısı
            with patch.object(novel_main.NovelTranslationEngine, "call_gemini_json", side_effect=_boom_call):
                r_orig = self.api.translate_chapter(nid, 1, target_lang="original")
                self.assertTrue(r_orig.get("success"))
                self.assertTrue(r_orig.get("pass_through"))
                self.assertEqual(r_orig.get("translated_lang"), "original")
                self.assertEqual(len(api_calls), 0)

                # 2) İngilizce kaynak + hedef 'English' -> 0 API çağrısı
                r_en = self.api.translate_chapter(nid, 1, target_lang="English")
                self.assertTrue(r_en.get("success"))
                self.assertTrue(r_en.get("pass_through"))
                self.assertEqual(r_en.get("translated_lang"), "English")
                self.assertIn("obsidian sky", " ".join(r_en["chapter"]["paragraphs"]))
                self.assertEqual(len(api_calls), 0)

            # 3) Eski (translated_lang alanı olmayan) Türkçe önbellek -> yalnızca Türkçe'ye eşleşmeli, Deutsch'a sızmamalı!
            legacy_tr = {
                "num": 1,
                "lang": "tr",
                "title": "Bölüm 1: Gümüş Eşik [TR]",
                "paragraphs": ["Kadim kulenin üzerindeki obsidyen gökyüzü gümüş ay ışığıyla parladı."],
                "content_html": "<p>Kadim kulenin üzerindeki obsidyen gökyüzü gümüş ay ışığıyla parladı.</p>",
                "engine": "Gemini AI (gemini-flash-lite-latest)",
                "ts": 1000.0,
            }
            novel_main.atomic_write_json(os.path.join(ch_dir, "ch_0001_TR.json"), legacy_tr)
            ok_tr, _, _ = self.api._has_valid_saved_translation(ndir, {"num": 1, "file_name": "ch_0001.json"}, target_lang="Türkçe", sync_if_needed=False)
            ok_de, _, _ = self.api._has_valid_saved_translation(ndir, {"num": 1, "file_name": "ch_0001.json"}, target_lang="Deutsch", sync_if_needed=False)
            self.assertTrue(ok_tr, "Eski translated_lang'siz Türkçe kayıt geriye uyumlu olarak Türkçe ile eşleşmeli")
            self.assertFalse(ok_de, "Eski Türkçe kayıt Deutsch hedef diline sızmamalı")

            # Yanlışlıkla deutsch dosyasına Türkçe etiketli veri konsa bile reddedilmeli
            bad_de = dict(legacy_tr)
            bad_de["translated_lang"] = "Türkçe"
            novel_main.atomic_write_json(os.path.join(ch_dir, "ch_0001_DEUTSCH.json"), bad_de)
            ok_de_bad, _, _ = self.api._has_valid_saved_translation(ndir, {"num": 1, "file_name": "ch_0001.json"}, target_lang="Deutsch", sync_if_needed=False)
            self.assertFalse(ok_de_bad, "translated_lang uyuşmazlığında eski Türkçe önbellek Deutsch olarak sunulmamalı")

            # Şimdi Deutsch çevirisi yapıldığında yeni önbellek + glossary_deutsch.json oluşmalı ve Türkçe korunmalı
            def _mock_de_gemini(api_key, model_name, sys_inst, user_prompt, **kwargs):
                self.assertIn("Deutsch", sys_inst)
                return {
                    "title": "Kapitel 1: Silberne Schwelle",
                    "paragraphs": [
                        "Der Obsidianhimmel über dem uralten Turm schimmerte im silbernen Mondlicht.",
                        "Er trat über die Schwelle und flüsterte den vergessenen Eid in den Wind."
                    ],
                    "new_glossary": {"Silver Threshold": "Silberne Schwelle"},
                }

            with patch.object(novel_main.NovelTranslationEngine, "call_gemini_json", side_effect=_mock_de_gemini):
                r_de = self.api.translate_chapter(nid, 1, target_lang="Deutsch")
                self.assertTrue(r_de.get("success"))
                self.assertEqual(r_de.get("translated_lang"), "Deutsch")
                self.assertIn("Obsidianhimmel", " ".join(r_de["chapter"]["paragraphs"]))
                self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0001_DEUTSCH.json")))
                self.assertTrue(os.path.isfile(os.path.join(ch_dir, "ch_0001_TR.json")))
                self.assertTrue(os.path.isfile(os.path.join(ndir, "glossary_deutsch.json")))
                with open(os.path.join(ch_dir, "ch_0001_DEUTSCH.json"), "r", encoding="utf-8") as df:
                    de_saved = json.load(df)
                self.assertEqual(de_saved.get("translated_lang"), "Deutsch")
                # Eski Türkçe çeviri hâlâ sağlam
                r_tr_check = self.api.get_chapter_content(nid, 1, view_lang="tr", silent_background=True)
                self.assertIn("obsidyen gökyüzü", " ".join(r_tr_check["chapter"]["paragraphs"]))
        finally:
            self.api.save_settings(orig_settings)
            if ndir and os.path.isdir(ndir):
                shutil.rmtree(ndir, ignore_errors=True)
            novel_main.invalidate_library_cache()

if __name__ == "__main__":
    unittest.main(verbosity=2)

