/* ==========================================================================
   REVS NOVEL STUDIO — ORTAK TR / EN ARAYÜZ SÖZLÜĞÜ (Revs Ekosistemi i18n)
   ========================================================================== */
(function () {
  'use strict';

  const DICT = {
    tr: {
      // Titlebar & Sidebar
      'win.min': 'Küçült',
      'win.max': 'Tam Ekran',
      'win.close': 'Kapat',
      'nav.library': 'Kütüphanem',
      'nav.downloader': 'Novel İndir',
      'nav.reader': 'Okuyucu',
      'nav.queue': 'İndirme Kuyruğu',
      'nav.bookmarks': 'Yer İmleri',
      'nav.tools': 'Araçlar',
      'sidebar.last_read': 'SON OKUNAN',
      'sidebar.continue': 'Devam Et',
      'sidebar.folder': 'Klasör',
      'sidebar.drive': 'Drive Yedek',
      'sidebar.settings_title': 'Ayarlar',
      'sidebar.folder_title': 'Kütüphane Klasörünü Aç',
      'sidebar.drive_title': "Tüm Kütüphaneyi ve Çevirileri Masaüstü Bağlı Drive'a Yedekle",
      'sidebar.no_reading': 'Henüz okuma kaydı yok',

      // Library Tab
      'lib.heading': '📚 Kütüphanem',
      'lib.add_novel': '➕ Novel Ekle',
      'lib.refresh_title': 'Yenile',
      'lib.cat_all': 'Tümü',
      'lib.cat_reading': 'Okunuyor',
      'lib.cat_fav': 'Favoriler',
      'lib.cat_plan': 'Planlanan',
      'lib.cat_done': 'Tamamlandı',
      'lib.search_ph': 'Novel veya yazar ara...',
      'lib.view_grid': '⊞ Kart',
      'lib.view_list': '☰ Liste',
      'lib.empty_shelf': '📭 Bu rafta henüz novel bulunmuyor',
      'lib.go_downloader': '🌐 Novel İndiriciye Git',
      'lib.chapters_count': '{count} Bölüm',
      'lib.read_short': '{read}/{total} Okundu',
      'lib.continue_btn': '📖 Oku',
      'lib.detail_btn': 'Detay',
      'lib.delete_title': 'Sil',

      // Novel Detail
      'detail.back': '← Kütüphaneye Dön',
      'detail.ai_translate': '🌐 AI Çeviri',
      'detail.translate_target': 'Tümünü Çevir ({lang})',
      'detail.translate_target_sub': 'Seçili çeviri hedef dilinde kaydeder',
      'detail.translate_tr': 'Tümünü Çevir ve [TR] Kaydet',
      'detail.translate_tr_sub': 'Türkçe dil versiyonunu oluşturur',
      'detail.translate_en': 'Tümünü Çevir ve [EN] Kaydet',
      'detail.translate_en_sub': 'İngilizce versiyonunu kaydeder',
      'detail.glossary': '📘 Terim Sözlüğü',
      'detail.actions': '⚙️ İşlemler',
      'detail.check_updates': 'Güncellemeleri Denetle',
      'detail.open_folder': 'Klasörü Aç',
      'detail.del_fallback': 'Sadece Fallback (Translate) Çevirileri Sil',
      'detail.del_fallback_sub': "Normal Gemini çevirilerine dokunmadan yalnız Translate'e düşmüş bölümleri temizler",
      'detail.reset_trans': 'Çevirileri Sıfırla',
      'detail.reset_trans_sub': 'Çevrilen bölümleri siler, orijinal bölümleri korur',
      'detail.reset_gloss': 'Terim Sözlüğünü Sıfırla',
      'detail.reset_gloss_sub': 'Bu novelin kavram hafızasını temizler',
      'detail.delete_novel': 'Noveli Sil',
      'detail.rename': '✏️ İsmi Düzenle',
      'detail.saved_langs': '📚 Kayıtlı Dil Versiyonları:',
      'detail.orig': '📄 Orijinal',
      'detail.progress': 'İlerleme: {read} / {total} Bölüm (%{pct})',
      'detail.last_read': 'Son Okunan: Bölüm {num}',
      'detail.read_ch': '📖 Oku (Bölüm {num})',
      'detail.fav_add': '🤍 Favori Ekle',
      'detail.fav_in': '❤️ Favorilerde',
      'detail.chapters_heading': '📑 Bölümler',
      'detail.filter_all': 'Tümü',
      'detail.filter_unread': 'Okunmayanlar',
      'detail.filter_downloaded': 'İndirilenler',
      'detail.filter_missing': 'İndirilmeyenler',
      'detail.add_chapter': '➕ Bölüm Ekle',
      'detail.dl_missing': '⬇️ Eksikleri İndir ({count})',
      'detail.ch_search_ph': 'Bölüm ara...',
      'detail.status_ongoing': 'Devam Ediyor',
      'detail.ch_downloaded': '{total} Bölüm ({dl} İndirildi)',

      // Downloader / Explore Tab
      'dl.heading': '🌐 Novel İndir & Ara',
      'dl.url_ph': "Novel veya bölüm URL'si yapıştırın (https://...) ya da novel adı yazın...",
      'dl.fetch_btn': '🚀 Getir / Ara',
      'dl.search_results': '🔎 Bulunan Noveller',
      'dl.range_label': 'Aralık:',
      'dl.apply_range': 'Seç',
      'dl.chain_label': 'Zincirleme Takip:',
      'dl.chapter_unit': 'Bölüm',
      'dl.read_first': '📖 İlk Bölümü Oku',
      'dl.download_btn': '⬇️ İndir',
      'dl.select_all': '☑️ Tümünü Seç',
      'dl.select_none': '⬜ Temizle',
      'dl.invert': '🔄 Ters Çevir',
      'dl.probe_search_ph': 'Bölümlerde ara...',
      'dl.explore_badge': '🌟 EDİTÖRÜN SEÇTİKLERİ',
      'dl.explore_title': '✨ Keşfet: Popüler & Kaliteli İngilizce Web Noveller',
      'dl.explore_desc': 'Tüm bölümleri eksiksiz ve sansürsüz, sorunsuz indirilebilen en kaliteli İngilizce web romanlar. Beğendiğiniz novelin "⚡ İncele & İndir" tuşuna basarak anında bölümlerini getirebilir ve indirebilirsiniz.',
      'dl.explore_refresh': '🔄 Kataloğu Yenile',
      'dl.inspect_download': '⚡ İncele & İndir',

      // Reader Tab
      'reader.chapters_btn': '📑 Bölümler',
      'reader.prev_title': 'Önceki Bölüm',
      'reader.next_title': 'Sonraki Bölüm',
      'reader.ch_search_ph': 'Bölüm ara veya numara yaz...',
      'reader.orig_pill': 'Orijinal',
      'reader.ai_translate': '🌐 AI Çeviri',
      'reader.orig_lang': 'ORİJİNAL DİL: {lang}',
      'reader.tr_save_target': 'Çevir ve Kaydet ({lang})',
      'reader.tr_save_target_sub': 'Seçili çeviri hedef dilinde çevirir',
      'reader.tr_save_tr': 'Çevir ve [TR] Olarak Kaydet',
      'reader.tr_save_tr_sub': 'Bu bölümü Türkçeye çevirir',
      'reader.tr_save_en': 'Çevir ve [EN] Olarak Kaydet',
      'reader.tr_save_en_sub': 'İngilizce versiyonunu kaydeder',
      'reader.tr_from_here': 'Bu Bölümden Sonrasını Çevir ({lang})',
      'reader.tr_from_here_sub': 'Kaldığın yerden sona kadar otomatik çevirir',
      'reader.del_tr': 'Bu Bölümün Çevirisini Sil',
      'reader.del_tr_sub': 'Kaydedilen çeviriyi silip orijinal metne döner',
      'reader.glossary': 'Terim Sözlüğü',
      'reader.glossary_sub': 'Özel isim ve kavram eşleştirmeleri',
      'reader.bookmark': 'Yer İmi Ekle',
      'reader.bookmark_sub': 'Kaldığın yeri kaydeder (Kısayol: B)',
      'reader.autoscroll': 'Otomatik Kaydırma',
      'reader.autoscroll_sub': 'Eller serbest akıcı okuma (Kısayol: S)',
      'reader.focus': 'Tam Odak Modu',
      'reader.focus_sub': 'Kenar çubuklarını gizler (Kısayol: F)',
      'reader.settings_btn': '🎨 Okuma Ayarları',
      'reader.font_label': '🔤 Yazı Fontu (10 Font Ailesi)',
      'reader.fontsize_label': '📏 Yazı Büyüklüğü',
      'reader.align_label': '📐 Metin Hizalama',
      'reader.align_left': '⬅ Sola',
      'reader.align_center': '↕ Ortala',
      'reader.align_right': '➡ Sağa',
      'reader.align_justify': '↔ İki Yana',
      'reader.paraspacing_label': '↕️ Paragraf Boşluğu',
      'reader.textcolor_label': '🖍️ Yazı Rengi',
      'reader.paperbg_label': '🎨 Kağıt Arka Planı',
      'reader.paper_studio': 'Stüdyo',
      'reader.paper_oled': 'OLED',
      'reader.paper_sepia': 'Sepya',
      'reader.paper_slate': 'Arduvaz',
      'reader.paper_cyber': 'Siber',
      'reader.paper_forest': 'Orman',
      'reader.paper_ivory': 'Fildişi',
      'reader.lineheight_label': '↕️ Satır Aralığı',
      'reader.width_label': 'Genişlik',
      'reader.footer_prev': '⬅️ Önceki Bölüm',
      'reader.footer_mark_read': '✅ Okundu İşaretle',
      'reader.footer_next': 'Sonraki Bölüm ➡️',
      'reader.words_min': '📝 {words} kelime • ⏱️ ~{mins} dk',
      'reader.words_only': '📝 {words} kelime',
      'reader.mins_only': '⏱️ ~{mins} dk',

      // Queue & Bookmarks
      'queue.heading': '⬇️ İndirme & Çeviri Kuyruğu',
      'queue.pause': '⏸️ Duraklat',
      'queue.resume': '▶️ Devam Et',
      'queue.clear': '🧹 Temizle',
      'queue.empty': 'Kuyrukta aktif indirme veya çeviri görevi bulunmuyor.',
      'bm.heading': '🔖 Yer İmleri & İstatistikler',
      'bm.stat_novels': '📚 Novel',
      'bm.stat_downloaded': '⬇️ İndirilen Bölüm',
      'bm.stat_read': '✅ Okunan Bölüm',
      'bm.stat_bookmarks': '🔖 Yer İmi',
      'bm.my_bookmarks': '🔖 Yer İmlerim',
      'bm.recent_reads': '🕒 Son Okunanlar',
      'bm.empty_bm': 'Henüz yer imi eklenmemiş.',
      'bm.empty_hist': 'Henüz okuma geçmişi bulunmuyor.',
      'bm.delete': 'Sil',

      // Tools Tab
      'tools.heading': '🛠️ Araçlar & Bakım Merkezi',
      'tools.open_qa': '🩺 QA Denetçisi',
      'tools.open_glossary': '📘 Terim Sözlüğü',
      'tools.target_book': '📚 Hedef Kitap:',
      'tools.refresh': '🔄 Yenile',
      'tools.tab_cleaner': '🧹 Sözlük Temizleyici',
      'tools.tab_io': '📦 İçe & Dışa Aktar',
      'tools.tab_replace': '🔁 Bul & Güncelle',
      'tools.tab_models': '📊 Model Dağılımı',
      'tools.tab_lab': '🧪 Çeviri Laboratuvarı',
      'tools.analyze_btn': '🔍 Sözlüğü Analiz Et',
      'tools.not_analyzed': 'Henüz analiz yapılmadı',
      'tools.restore_backup': '↩️ Son Yedeği Geri Yükle',
      'tools.stat_total': '📘 Toplam Kayıt',
      'tools.stat_bloat': '🧹 Şişkinlik / Gürültü',
      'tools.stat_dupes': '🧬 Kök Kopyası',
      'tools.stat_conflicts': '⚖️ Çelişkili Kök',
      'tools.bloat_title': '🧹 Şişkinlik & Gürültü Kayıtları',
      'tools.bloat_desc': 'Yiyecek/içecek, meslek, sıradan tamlama, renk/sıfat, ders adı, hitap varyantı ve ters/ekli kayıtlar.',
      'tools.all_cats': 'Tüm Kategoriler',
      'tools.select_all': 'Tümünü Seç',
      'tools.select_none': 'Bırak',
      'tools.clean_bloat': '🧹 Seçili Şişkinlikleri Temizle',
      'tools.bloat_hint': 'Analiz etmek için "Sözlüğü Analiz Et" butonuna tıklayın.',
      'tools.dupes_title': '🧬 Kök Kopyaları (Aynı Çeviriye Sahip Fazla Varyantlar)',
      'tools.dupes_desc': 'Aynı köke ve aynı karşılığa sahip gereksiz önek/çoğul kopyalarını tek yalın kök kayda indirger.',
      'tools.dedupe_all': '🧬 Tüm Kopyaları Tek Köke İndirge',
      'tools.conflicts_title': '⚖️ Çelişkili Kökler (Farklı Karşılıklar)',
      'tools.conflicts_desc': 'Aynı kökte farklı çeviriler için tek kesin karar seçin; isterseniz eski çevrilmiş bölümleri de güncelleyin.',
      'tools.sync_old': 'Eski çevirilerde de güncelle',
      'tools.apply_conflicts': '⚖️ Çelişkileri Uygula',
      'tools.import_title': '📥 Kütüphaneye İçe Aktar',
      'tools.import_desc': 'Bilgisayarınızdaki PDF, RevsPack/ZIP veya TXT dosyalarını otomatik bölüm tespitiyle kütüphanenize ekleyin.',
      'tools.import_pdf': 'PDF İçe Aktar',
      'tools.import_pdf_sub': 'PDF e-kitaptan otomatik bölüm oluşturur',
      'tools.import_pack': 'RevsPack / ZIP Paket İçe Aktar',
      'tools.import_pack_sub': 'Çift dilli bölümler, kapak ve sözlük paketi',
      'tools.import_txt': 'TXT İçe Aktar',
      'tools.import_txt_sub': 'Düz metin dosyasını bölümlere ayırarak ekler',
      'tools.export_title': '📤 Seçili Kitabı Dışa Aktar',
      'tools.export_desc_prefix': 'Yukarıda seçili hedef kitabı',
      'tools.export_desc_suffix': 'istediğiniz formatta dışa aktarın.',
      'tools.export_pack_sub': 'Tüm bölümler, çeviriler, kapak ve sözlük',
      'tools.export_pdf': 'PDF E-Kitap',
      'tools.export_pdf_sub': 'Çeviri, Orijinal veya Çift Dilli PDF',
      'tools.export_epub': 'EPUB E-Kitap',
      'tools.export_epub_sub': 'Apple Books, Kobo ve Kindle uyumlu',
      'tools.export_html': 'HTML Web Kitabı',
      'tools.export_html_sub': 'Tarayıcıda çevrimdışı okunabilir tek dosya',
      'tools.export_txt': 'TXT Düz Metin',
      'tools.export_txt_sub': 'Temiz düz metin belgesi',
      'tools.replace_title': '🔁 Novel Geneli Bul & Güncelle',
      'tools.replace_desc': 'Seçili kitabın çevrilmiş tüm bölümlerinde tek hamlede önizlemeli ve atomik terim güncellemesi yapın.',
      'tools.find_label': 'Eski Metin (Aranacak)',
      'tools.replace_label': 'Yeni Metin (Değiştirilecek)',
      'tools.case_sensitive': 'Büyük/küçük harf duyarlı',
      'tools.preview_btn': '🔍 Önizle',
      'tools.apply_all_btn': '✅ Tüm Bölümlerde Uygula',
      'tools.replace_hint': 'Önce eski ve yeni metni girip "Önizle" butonuna tıklayın; etkilenecek bölüm sayısı ve ilk 5 örnek burada görünecektir.',
      'tools.models_title': '📊 Kitap Bazlı Model Dağılımı',
      'tools.models_desc': 'Seçili kitabın hangi bölümlerinin hangi yapay zekâ modeliyle çevrildiğini inceleyin ve gerekirse tek bir modelin çevirilerini temizleyin.',
      'tools.no_book': 'Henüz kitap seçilmedi.',
      'tools.no_model': 'Model Seçilmedi',
      'tools.del_model_tr': '🗑️ Bu Modelin Çevirilerini Sil',
      'tools.filter_ch_ph': 'Bölüm numarası veya başlığı ile filtrele...',
      'tools.lab_title': '🧪 Çeviri & Sözlük Laboratuvarı',
      'tools.lab_desc': 'Uzun novel çevirmeden 0 kotalı kök/filtre testini veya 12 cümlelik canlı AI altın testini tek tıkla çalıştırın (gerçek kütüphaneye dokunmaz).',
      'tools.lab_offline': '⚡ Kural & Filtre Testi (0 Kota)',
      'tools.lab_live': '🚀 Canlı 12 Cümle Altın Testi (AI)',
      'tools.lab_ready': 'Hazır',
      'tools.lab_hint': 'Yukarıdaki butonlardan birine tıklayarak laboratuvar testini başlatabilirsiniz.',

      // Settings Tab
      'settings.heading': '⚙️ Ayarlar',
      'settings.sub_ai': '🤖 Yapay Zeka Çeviri & API',
      'settings.sub_telemetry': '📊 Çeviri Telemetri & Loglar',
      'settings.sub_themes': '🎨 Temalar & Görünüm',
      'settings.sub_general': '📁 Klasör & Bağlı Drive',
      'settings.sub_mobile': '📱 Mobil Senkronizasyon (LAN)',
      'settings.sub_discord': '🎮 Discord RPC',

      // Dual Language Settings Card
      'settings.lang_card_title': '🌐 Dil Ayarları (Arayüz & Çeviri Hedef Dili)',
      'settings.ui_lang_label': '🖥️ Arayüz Dili (UI Language):',
      'settings.ui_lang_auto': 'Otomatik (Sistem)',
      'settings.ui_lang_tr': 'Türkçe',
      'settings.ui_lang_en': 'English',
      'settings.ui_lang_hint': 'Arayüz dili çeviri hedef dilinden tamamen bağımsızdır; değiştiği an sayfa yenilenmeden uygulanır.',
      'settings.target_lang_label': '📖 Çeviri Hedef Dili (Translation Target):',
      'settings.target_lang_original': 'Orijinal — Çeviri Kapalı (0 Kota)',
      'settings.target_lang_custom': 'Diğer / Özel...',
      'settings.target_lang_custom_ph': 'Özel hedef dil yazın (örn: Italiano, Polski, Português, 日本語)',
      'settings.target_lang_hint': 'Türkçe seçiliyken altın standart Türkçe edebi motor çalışır; diğer tüm dillerde evrensel İngilizce edebi motor ve ayrı sözlük kullanılır.',

      // AI & CLI Card
      'settings.ai_card_title': '🤖 Google Gemini AI & Edebi Çeviri Motoru',
      'settings.ai_studio_title': '🤖 Google Gemini AI (AI Studio & Flash Modelleri)',
      'settings.apikey_label': '🔑 Gemini API Anahtarı (API Key):',
      'settings.apikey_ph': 'AIzaSy... (Çoklu ücretsiz anahtar için virgülle ayırabilirsiniz)',
      'settings.save_test_btn': '🔌 Kaydet & Test Et',
      'settings.reset_quota_btn': '🔄 Model Limit Kayıtlarını Sıfırla',
      'settings.gemini_model_label': '🧠 Gemini Çeviri Modeli (Seç veya Elle Yaz):',
      'settings.refresh_models_btn': '🔄 Modelleri Yenile',
      'settings.gemini_model_ph': 'Model seçin veya özel model adı yazın (örn. gemini-flash-lite-latest)',
      'settings.gemini_models_hint': 'Varsayılan: Hareketli aliaslar aktif; API anahtarıyla canlı liste çekilebilir veya özel model adı yazılabilir.',
      'settings.tr_mode_label': '⚡ Çeviri Hız & Motor Modu:',
      'settings.tr_mode_deep': '⭐ Derin 3-Aşama Modu (Tavsiye Edilen: Taslak + Edebi Stilist + Deyim & Dilbilgisi Hakemi)',
      'settings.tr_mode_turbo': '⚡ Turbo Edebi Mod (Hızlı - Tek Geçiş)',
      'settings.auto_tr_label': '🌐 İndirirken Otomatik Çevir ve Kaydet:',
      'settings.auto_tr_none': 'Kapalı (İstediğimde Çevir)',
      'settings.auto_tr_tr': '🇹🇷 İndirirken [TR] Versiyonunu da Oluştur',
      'settings.auto_tr_en': '🇬🇧 İndirirken [EN] Versiyonunu da Oluştur',
      'settings.turbo_tip': '💡 Turbo Mod: Edebi akıcılık kurallarını tek bir usta hamlede birleştirir; 1000+ bölümü dakikalar içinde çevirir.',
      'settings.auto_glossary': 'Yeni özel isim ve terimleri otomatik öğrenip Novel Sözlüğüne ekle',
      'settings.allow_fallback': "Google Translate (Fallback) Yedek Çevirisini Kullan (Kapalıysa kota dolduğunda asla Translate'e düşmez)",
      'settings.cli_title': '⚡ PowerShell Gemini CLI (Google Hesabı OAuth)',
      'settings.cli_discover': '🔄 CLI Modellerini Keşfet',
      'settings.cli_test': '🧪 CLI Bağlantısını Test Et',
      'settings.cli_desc': 'Google AI Studio API anahtarına ek olarak kişisel Google hesabınızın (Antigravity CLI / OAuth) kotasını çeviri havuzuna dahil eder. Otomatik (auto) seçiliyken --model bayrağı gönderilmez.',
      'settings.cli_model_label': '🖥️ CLI Modeli (Otomatik veya Özel Model):',
      'settings.cli_auto_btn': '✨ Otomatik',
      'settings.cli_model_ph': 'auto (CLI Varsayılanı) veya özel model adı',
      'settings.cli_effort_label': '🎚️ CLI Akıl Yürütme Seviyesi (--effort):',
      'settings.cli_effort_default': 'Varsayılan (Bayrak Gönderme)',

      // Telemetry Subpage
      'settings.telem_title': '📊 Çeviri Telemetri, Model Kotaları & Loglar',
      'settings.telem_desc': 'Tüm Gemini modellerinin anlık kota durumları, yanıt süreleri ve detaylı adım logları',
      'settings.telem_refresh': '🔄 Yenile',
      'settings.telem_reset': '🔄 Kota Sayaçlarını Sıfırla',
      'settings.telem_open': '📂 Log Dosyasını Aç',
      'settings.telem_clear': '🧹 Logları Temizle',
      'settings.telem_models_heading': '🚦 Model Kota & Soğuma Durumları',
      'settings.telem_col_model': 'Model Adı',
      'settings.telem_col_status': 'Durum',
      'settings.telem_col_cd': 'Kalan Soğuma',
      'settings.telem_col_ok': 'Başarılı (200 OK)',
      'settings.telem_col_429': 'Kota Hatası (429)',
      'settings.telem_avg_ch': 'Ortalama Bölüm Süresi',
      'settings.telem_avg_wait': 'Ortalama Kota Beklemesi',
      'settings.telem_last_ch': 'Son Çevrilen Bölüm Süresi',
      'settings.telem_success_rate': 'Gemini Başarı Oranı',
      'settings.telem_steps_heading': '📋 Canlı Çeviri Adımları (Son 200 İstek)',
      'settings.telem_copy': '📋 Kopyala',
      'settings.telem_col_time': 'Zaman',
      'settings.telem_col_novel': 'Novel & Bölüm',
      'settings.telem_col_stage': 'Aşama',
      'settings.telem_col_dur': 'Süre',
      'settings.telem_col_wait': 'Bekleme',
      'settings.telem_col_detail': 'Detay',

      // Themes Subpage
      'settings.themes_title': '🎨 Arayüz Tasarım Teması',
      'settings.theme_purple': 'Neon Mor',
      'settings.theme_cyan': 'Siber Camgöbeği',
      'settings.theme_oled': 'OLED Siyah',
      'settings.theme_emerald': 'Zümrüt Yeşili',
      'settings.bg_title': '🌌 Arka Plan Ambiyansı & Dokusu',
      'settings.bg_none': 'Sade / Boş',
      'settings.bg_none_sub': 'Düz koyu arka plan',
      'settings.bg_aurora': 'Siber Aurora',
      'settings.bg_aurora_sub': 'Temaya duyarlı parıltı',
      'settings.bg_hologram': 'Siber Dalga & Hologram',
      'settings.bg_hologram_sub': 'Hologram su damgası',
      'settings.bg_grid': 'Siber Izgara',
      'settings.bg_grid_sub': 'Geometrik matris dokusu',
      'settings.bg_custom': 'Özel Duvar Kağıdı',
      'settings.bg_custom_sub': 'Bilgisayardan görsel',
      'settings.bg_custom_lbl': '🖼️ Özel Görsel:',
      'settings.bg_not_selected': 'Seçilmedi',
      'settings.bg_select_btn': '📁 Görsel Seç',
      'settings.bg_clear_btn': '🗑️ Kaldır',
      'settings.bg_opacity': 'Yoğunluk (Opaklık):',
      'settings.bg_blur': 'Bulanıklık (Blur):',

      // General, Mobile & Discord Subpages
      'settings.libdir_title': '📁 Novel Kütüphane Dizini (`Revs_Novel_Library`)',
      'settings.change_btn': 'Değiştir',
      'settings.open_btn': 'Aç',
      'settings.drive_title': '☁️ Masaüstü "bağlı drive" Yedekleme',
      'settings.select_btn': 'Seç',
      'settings.sync_drive_btn': "☁️ Tüm Kütüphaneyi Drive'a Yedekle",
      'settings.concurrency_label': '⚡ Eşzamanlı Bölüm İndirme Sayısı:',
      'settings.mobile_title': '📱 Mobil Uygulama Senkronizasyonu (Wi-Fi / LAN)',
      'settings.mobile_desc': 'Masaüstündeki tüm novel kütüphanenizi, indirdiğiniz bölümleri ve çevirileri telefonunuza aktarmak için:',
      'settings.mobile_url_lbl': 'Bağlantı Adresiniz:',
      'settings.copy_btn': '📋 Kopyala',
      'settings.mobile_howto': 'Nasıl Kullanılır?',
      'settings.mobile_step1': 'Bilgisayarınız ile telefonunuzun aynı Wi-Fi ağına bağlı olduğundan emin olun.',
      'settings.mobile_step2': 'Masaüstü Revs Novel uygulamasının açık olması yeterlidir (sunucu arka planda otomatik çalışır).',
      'settings.mobile_step3': 'Telefondaki mobil uygulamadan Ayarlar > Veri & Masaüstü Senkronizasyonu bölümüne yukarıdaki adresi yazıp "Bağlan & Senkronize Et" butonuna dokunun.',
      'settings.discord_enable': 'Discord Entegrasyonunu Etkinleştir',
      'settings.test_btn': 'Test Et',
      'settings.reset_btn': 'Sıfırla',

      // Bottom Reading Bar
      'brb.prev': '⏮ Önceki',
      'brb.reader': '📖 Okuyucu',
      'brb.next': 'Sonraki ⏭',
      'brb.paper': 'Kağıt:',
      'brb.rtheme_studio': '✨ Stüdyo Teması',
      'brb.rtheme_oled': '🌑 Gece OLED',
      'brb.rtheme_sepia': '📜 Antik Sepya',
      'brb.rtheme_slate': '🌌 Koyu Arduvaz',
      'brb.rtheme_cyber': '🔮 Siber Loş',
      'brb.rtheme_forest': '🌲 Orman Yeşili',
      'brb.rtheme_ivory': '☀️ Gündüz Fildişi',
      'brb.ch_counter': 'Bölüm {num} / {total}',

      // QA Modal
      'qa.title': '🔍 Çeviri Kalite Denetçisi ve Otomatik Onarım',
      'qa.stat_total': 'Toplam Çevrilen',
      'qa.stat_clean': 'Kusursuz Bölüm',
      'qa.stat_l1': 'Otomatik Onarılabilir',
      'qa.stat_l2': 'Yeniden Çeviri Gerekli',
      'qa.auto_heal': '⚡ Seviye 1 Onar (0 Kota)',
      'qa.repair_paras': '🩹 Hatalı Paragrafları Onar (AI)',
      'qa.retrans_heavy': '🔄 Ağır Hatalıları Yeniden Çevir',
      'qa.deep_ai': '🧠 AI Detaylı Tarama (CLI)',
      'qa.rescan': '🔄 Yeniden Tara',
      'qa.findings_heading': '📋 Detaylı Kalite Bulguları',

      // Toasts
      'toast.ui_lang_changed': '🌐 Arayüz dili güncellendi: {lang}',
      'toast.target_lang_changed': '📖 Çeviri hedef dili güncellendi: {lang}',
      'toast.pass_through': '⚡ 0 Kota: Orijinal metin doğrudan kullanıldı.',
    },

    en: {
      // Titlebar & Sidebar
      'win.min': 'Minimize',
      'win.max': 'Fullscreen',
      'win.close': 'Close',
      'nav.library': 'My Library',
      'nav.downloader': 'Download Novel',
      'nav.reader': 'Reader',
      'nav.queue': 'Download Queue',
      'nav.bookmarks': 'Bookmarks',
      'nav.tools': 'Tools',
      'sidebar.last_read': 'LAST READ',
      'sidebar.continue': 'Continue',
      'sidebar.folder': 'Folder',
      'sidebar.drive': 'Drive Sync',
      'sidebar.settings_title': 'Settings',
      'sidebar.folder_title': 'Open Library Folder',
      'sidebar.drive_title': 'Back up full library and translations to Desktop Drive',
      'sidebar.no_reading': 'No reading history yet',

      // Library Tab
      'lib.heading': '📚 My Library',
      'lib.add_novel': '➕ Add Novel',
      'lib.refresh_title': 'Refresh',
      'lib.cat_all': 'All',
      'lib.cat_reading': 'Reading',
      'lib.cat_fav': 'Favorites',
      'lib.cat_plan': 'Planned',
      'lib.cat_done': 'Completed',
      'lib.search_ph': 'Search novel or author...',
      'lib.view_grid': '⊞ Grid',
      'lib.view_list': '☰ List',
      'lib.empty_shelf': '📭 No novels on this shelf yet',
      'lib.go_downloader': '🌐 Go to Novel Downloader',
      'lib.chapters_count': '{count} Chapters',
      'lib.read_short': '{read}/{total} Read',
      'lib.continue_btn': '📖 Read',
      'lib.detail_btn': 'Details',
      'lib.delete_title': 'Delete',

      // Novel Detail
      'detail.back': '← Back to Library',
      'detail.ai_translate': '🌐 AI Translate',
      'detail.translate_target': 'Translate All ({lang})',
      'detail.translate_target_sub': 'Translates into your selected target language',
      'detail.translate_tr': 'Translate All & Save [TR]',
      'detail.translate_tr_sub': 'Creates Turkish translated version',
      'detail.translate_en': 'Translate All & Save [EN]',
      'detail.translate_en_sub': 'Saves English version',
      'detail.glossary': '📘 Glossary',
      'detail.actions': '⚙️ Actions',
      'detail.check_updates': 'Check for Updates',
      'detail.open_folder': 'Open Folder',
      'detail.del_fallback': 'Delete Fallback (Translate) Translations Only',
      'detail.del_fallback_sub': 'Removes only fallback chapters while keeping Gemini translations intact',
      'detail.reset_trans': 'Reset Translations',
      'detail.reset_trans_sub': 'Deletes translated chapters and keeps originals',
      'detail.reset_gloss': 'Reset Glossary',
      'detail.reset_gloss_sub': 'Clears the terminology memory of this novel',
      'detail.delete_novel': 'Delete Novel',
      'detail.rename': '✏️ Edit Info',
      'detail.saved_langs': '📚 Saved Language Versions:',
      'detail.orig': '📄 Original',
      'detail.progress': 'Progress: {read} / {total} Chapters ({pct}%)',
      'detail.last_read': 'Last Read: Chapter {num}',
      'detail.read_ch': '📖 Read (Chapter {num})',
      'detail.fav_add': '🤍 Add Favorite',
      'detail.fav_in': '❤️ Favorited',
      'detail.chapters_heading': '📑 Chapters',
      'detail.filter_all': 'All',
      'detail.filter_unread': 'Unread',
      'detail.filter_downloaded': 'Downloaded',
      'detail.filter_missing': 'Not Downloaded',
      'detail.add_chapter': '➕ Add Chapter',
      'detail.dl_missing': '⬇️ Download Missing ({count})',
      'detail.ch_search_ph': 'Search chapters...',
      'detail.status_ongoing': 'Ongoing',
      'detail.ch_downloaded': '{total} Chapters ({dl} Downloaded)',

      // Downloader / Explore Tab
      'dl.heading': '🌐 Download & Search Novels',
      'dl.url_ph': 'Paste a novel or chapter URL (https://...) or type a novel title...',
      'dl.fetch_btn': '🚀 Fetch / Search',
      'dl.search_results': '🔎 Found Novels',
      'dl.range_label': 'Range:',
      'dl.apply_range': 'Select',
      'dl.chain_label': 'Chain Follow:',
      'dl.chapter_unit': 'Chapters',
      'dl.read_first': '📖 Read First Chapter',
      'dl.download_btn': '⬇️ Download',
      'dl.select_all': '☑️ Select All',
      'dl.select_none': '⬜ Clear',
      'dl.invert': '🔄 Invert',
      'dl.probe_search_ph': 'Search chapters...',
      'dl.explore_badge': "🌟 EDITOR'S PICKS",
      'dl.explore_title': '✨ Explore: Popular & Top-Rated English Web Novels',
      'dl.explore_desc': 'Complete, high-quality web novels ready for seamless download. Click "⚡ Inspect & Download" on any novel to fetch its chapters immediately.',
      'dl.explore_refresh': '🔄 Refresh Catalog',
      'dl.inspect_download': '⚡ Inspect & Download',

      // Reader Tab
      'reader.chapters_btn': '📑 Chapters',
      'reader.prev_title': 'Previous Chapter',
      'reader.next_title': 'Next Chapter',
      'reader.ch_search_ph': 'Search chapter or enter number...',
      'reader.orig_pill': 'Original',
      'reader.ai_translate': '🌐 AI Translate',
      'reader.orig_lang': 'ORIGINAL LANG: {lang}',
      'reader.tr_save_target': 'Translate & Save ({lang})',
      'reader.tr_save_target_sub': 'Translates into your active target language',
      'reader.tr_save_tr': 'Translate & Save as [TR]',
      'reader.tr_save_tr_sub': 'Translates this chapter into Turkish',
      'reader.tr_save_en': 'Translate & Save as [EN]',
      'reader.tr_save_en_sub': 'Saves English version',
      'reader.tr_from_here': 'Translate From Here Onward ({lang})',
      'reader.tr_from_here_sub': 'Translates all remaining downloaded chapters automatically',
      'reader.del_tr': 'Delete This Chapter Translation',
      'reader.del_tr_sub': 'Removes saved translation and returns to original text',
      'reader.glossary': 'Glossary',
      'reader.glossary_sub': 'Proper noun and lore terminology mappings',
      'reader.bookmark': 'Add Bookmark',
      'reader.bookmark_sub': 'Saves your current reading position (Shortcut: B)',
      'reader.autoscroll': 'Auto-Scroll',
      'reader.autoscroll_sub': 'Hands-free smooth reading (Shortcut: S)',
      'reader.focus': 'Full Focus Mode',
      'reader.focus_sub': 'Hides sidebars for distraction-free reading (Shortcut: F)',
      'reader.settings_btn': '🎨 Reader Settings',
      'reader.font_label': '🔤 Font Family (10 Fonts)',
      'reader.fontsize_label': '📏 Font Size',
      'reader.align_label': '📐 Text Alignment',
      'reader.align_left': '⬅ Left',
      'reader.align_center': '↕ Center',
      'reader.align_right': '➡ Right',
      'reader.align_justify': '↔ Justify',
      'reader.paraspacing_label': '↕️ Paragraph Spacing',
      'reader.textcolor_label': '🖍️ Text Color',
      'reader.paperbg_label': '🎨 Paper Background',
      'reader.paper_studio': 'Studio',
      'reader.paper_oled': 'OLED',
      'reader.paper_sepia': 'Sepia',
      'reader.paper_slate': 'Slate',
      'reader.paper_cyber': 'Cyber',
      'reader.paper_forest': 'Forest',
      'reader.paper_ivory': 'Ivory',
      'reader.lineheight_label': '↕️ Line Height',
      'reader.width_label': 'Width',
      'reader.footer_prev': '⬅️ Previous Chapter',
      'reader.footer_mark_read': '✅ Mark as Read',
      'reader.footer_next': 'Next Chapter ➡️',
      'reader.words_min': '📝 {words} words • ⏱️ ~{mins} min',
      'reader.words_only': '📝 {words} words',
      'reader.mins_only': '⏱️ ~{mins} min',

      // Queue & Bookmarks
      'queue.heading': '⬇️ Download & Translation Queue',
      'queue.pause': '⏸️ Pause',
      'queue.resume': '▶️ Resume',
      'queue.clear': '🧹 Clear',
      'queue.empty': 'No active download or translation tasks in queue.',
      'bm.heading': '🔖 Bookmarks & Statistics',
      'bm.stat_novels': '📚 Novels',
      'bm.stat_downloaded': '⬇️ Downloaded Chapters',
      'bm.stat_read': '✅ Read Chapters',
      'bm.stat_bookmarks': '🔖 Bookmarks',
      'bm.my_bookmarks': '🔖 My Bookmarks',
      'bm.recent_reads': '🕒 Recently Read',
      'bm.empty_bm': 'No bookmarks saved yet.',
      'bm.empty_hist': 'No reading history yet.',
      'bm.delete': 'Delete',

      // Tools Tab
      'tools.heading': '🛠️ Tools & Maintenance Center',
      'tools.open_qa': '🩺 QA Scanner',
      'tools.open_glossary': '📘 Glossary',
      'tools.target_book': '📚 Target Book:',
      'tools.refresh': '🔄 Refresh',
      'tools.tab_cleaner': '🧹 Glossary Cleaner',
      'tools.tab_io': '📦 Import & Export',
      'tools.tab_replace': '🔁 Find & Replace',
      'tools.tab_models': '📊 Model Breakdown',
      'tools.tab_lab': '🧪 Translation Lab',
      'tools.analyze_btn': '🔍 Analyze Glossary',
      'tools.not_analyzed': 'Not analyzed yet',
      'tools.restore_backup': '↩️ Restore Last Backup',
      'tools.stat_total': '📘 Total Entries',
      'tools.stat_bloat': '🧹 Bloat / Noise',
      'tools.stat_dupes': '🧬 Duplicate Roots',
      'tools.stat_conflicts': '⚖️ Conflicting Roots',
      'tools.bloat_title': '🧹 Bloat & Noise Entries',
      'tools.bloat_desc': 'Food/drinks, professions, ordinary phrases, color adjectives, course titles, honorific variants, and reversed entries.',
      'tools.all_cats': 'All Categories',
      'tools.select_all': 'Select All',
      'tools.select_none': 'Clear',
      'tools.clean_bloat': '🧹 Clean Selected Bloat',
      'tools.bloat_hint': 'Click "Analyze Glossary" to inspect entries.',
      'tools.dupes_title': '🧬 Duplicate Roots (Extra Variants with Same Rendering)',
      'tools.dupes_desc': 'Consolidates redundant prefix/plural copies sharing the same root and rendering into a single clean entry.',
      'tools.dedupe_all': '🧬 Consolidate All Duplicates',
      'tools.conflicts_title': '⚖️ Conflicting Roots (Different Renderings)',
      'tools.conflicts_desc': 'Pick one canonical rendering for conflicting root terms and optionally sync past translated chapters.',
      'tools.sync_old': 'Also update past translations',
      'tools.apply_conflicts': '⚖️ Apply Conflict Decisions',
      'tools.import_title': '📥 Import Into Library',
      'tools.import_desc': 'Add local PDF, RevsPack/ZIP, or TXT files to your library with automatic chapter detection.',
      'tools.import_pdf': 'Import PDF',
      'tools.import_pdf_sub': 'Creates chapters automatically from a PDF e-book',
      'tools.import_pack': 'Import RevsPack / ZIP Package',
      'tools.import_pack_sub': 'Multilingual chapters, cover, and glossary bundle',
      'tools.import_txt': 'Import TXT',
      'tools.import_txt_sub': 'Splits plain text into chapters automatically',
      'tools.export_title': '📤 Export Selected Book',
      'tools.export_desc_prefix': 'Export the selected target book',
      'tools.export_desc_suffix': 'in your preferred format.',
      'tools.export_pack_sub': 'All chapters, translations, cover, and glossary',
      'tools.export_pdf': 'PDF E-Book',
      'tools.export_pdf_sub': 'Translated, Original, or Bilingual PDF',
      'tools.export_epub': 'EPUB E-Book',
      'tools.export_epub_sub': 'Compatible with Apple Books, Kobo, and Kindle',
      'tools.export_html': 'HTML Web Book',
      'tools.export_html_sub': 'Single offline-readable file for any browser',
      'tools.export_txt': 'TXT Plain Text',
      'tools.export_txt_sub': 'Clean plain text document',
      'tools.replace_title': '🔁 Novel-Wide Find & Replace',
      'tools.replace_desc': 'Preview and atomically replace terms across all translated chapters of the selected book.',
      'tools.find_label': 'Find Text',
      'tools.replace_label': 'Replace With',
      'tools.case_sensitive': 'Case sensitive',
      'tools.preview_btn': '🔍 Preview',
      'tools.apply_all_btn': '✅ Apply Across All Chapters',
      'tools.replace_hint': 'Enter old and new text and click "Preview" to inspect affected chapters and sample matches.',
      'tools.models_title': '📊 Per-Book Model Breakdown',
      'tools.models_desc': 'Inspect which AI model translated each chapter and optionally remove translations from a single model.',
      'tools.no_book': 'No book selected yet.',
      'tools.no_model': 'No Model Selected',
      'tools.del_model_tr': '🗑️ Delete This Model Translations',
      'tools.filter_ch_ph': 'Filter by chapter number or title...',
      'tools.lab_title': '🧪 Translation & Glossary Lab',
      'tools.lab_desc': 'Run 0-quota offline root/filter tests or the 12-sentence live AI benchmark without touching your real library.',
      'tools.lab_offline': '⚡ Rules & Filter Test (0 Quota)',
      'tools.lab_live': '🚀 Live 12-Sentence Gold Test (AI)',
      'tools.lab_ready': 'Ready',
      'tools.lab_hint': 'Click one of the buttons above to launch the lab test.',

      // Settings Tab
      'settings.heading': '⚙️ Settings',
      'settings.sub_ai': '🤖 AI Translation & API',
      'settings.sub_telemetry': '📊 Telemetry & Logs',
      'settings.sub_themes': '🎨 Themes & Appearance',
      'settings.sub_general': '📁 Folders & Desktop Drive',
      'settings.sub_mobile': '📱 Mobile Sync (LAN)',
      'settings.sub_discord': '🎮 Discord RPC',

      // Dual Language Settings Card
      'settings.lang_card_title': '🌐 Language Settings (UI & Translation Target)',
      'settings.ui_lang_label': '🖥️ UI Language:',
      'settings.ui_lang_auto': 'Auto (System)',
      'settings.ui_lang_tr': 'Türkçe',
      'settings.ui_lang_en': 'English',
      'settings.ui_lang_hint': 'UI language is completely independent from translation target language and applies instantly without reload.',
      'settings.target_lang_label': '📖 Translation Target Language:',
      'settings.target_lang_original': 'Original — Translation Off (0 Quota)',
      'settings.target_lang_custom': 'Other / Custom...',
      'settings.target_lang_custom_ph': 'Type custom target language (e.g. Italiano, Polski, Português, 日本語)',
      'settings.target_lang_hint': 'Turkish preserves the gold-standard Turkish literary engine; all other languages use the universal literary engine and isolated glossaries.',

      // AI & CLI Card
      'settings.ai_card_title': '🤖 Google Gemini AI & Literary Translation Engine',
      'settings.ai_studio_title': '🤖 Google Gemini AI (AI Studio & Flash Models)',
      'settings.apikey_label': '🔑 Gemini API Key:',
      'settings.apikey_ph': 'AIzaSy... (Separate multiple free keys with commas)',
      'settings.save_test_btn': '🔌 Save & Test',
      'settings.reset_quota_btn': '🔄 Reset Model Cooldowns',
      'settings.gemini_model_label': '🧠 Gemini Translation Model (Pick or Type):',
      'settings.refresh_models_btn': '🔄 Refresh Models',
      'settings.gemini_model_ph': 'Select model or type custom model name (e.g. gemini-flash-lite-latest)',
      'settings.gemini_models_hint': 'Default: Moving aliases enabled; fetch live models with your API key or type any custom model ID.',
      'settings.tr_mode_label': '⚡ Translation Speed & Engine Mode:',
      'settings.tr_mode_deep': '⭐ Deep 3-Stage Mode (Recommended: Draft + Literary Stylist + Consistency Polish)',
      'settings.tr_mode_turbo': '⚡ Turbo Literary Mode (Fast - Single Pass)',
      'settings.auto_tr_label': '🌐 Auto-Translate & Save on Download:',
      'settings.auto_tr_none': 'Off (Translate Manually)',
      'settings.auto_tr_tr': '🇹🇷 Also Create [TR] Version on Download',
      'settings.auto_tr_en': '🇬🇧 Also Create [EN] Version on Download',
      'settings.turbo_tip': '💡 Turbo Mode combines literary fluency into a single pass, translating 1000+ chapters in minutes.',
      'settings.auto_glossary': 'Automatically learn new proper nouns and terms into the Novel Glossary',
      'settings.allow_fallback': 'Use Google Translate (Fallback) when quota is exhausted (if off, never falls back to Translate)',
      'settings.cli_title': '⚡ PowerShell Gemini CLI (Google Account OAuth)',
      'settings.cli_discover': '🔄 Discover CLI Models',
      'settings.cli_test': '🧪 Test CLI Connection',
      'settings.cli_desc': 'Adds your personal Google account OAuth quota (Antigravity CLI) into the translation pool. When Auto is selected, --model is omitted so CLI uses its latest default model.',
      'settings.cli_model_label': '🖥️ CLI Model (Auto or Custom):',
      'settings.cli_auto_btn': '✨ Auto',
      'settings.cli_model_ph': 'auto (CLI Default) or custom model name',
      'settings.cli_effort_label': '🎚️ CLI Reasoning Effort (--effort):',
      'settings.cli_effort_default': 'Default (Omit Flag)',

      // Telemetry Subpage
      'settings.telem_title': '📊 Translation Telemetry, Model Quotas & Logs',
      'settings.telem_desc': 'Live quota status, response latencies, and step-by-step logs for all Gemini models',
      'settings.telem_refresh': '🔄 Refresh',
      'settings.telem_reset': '🔄 Reset Quota Counters',
      'settings.telem_open': '📂 Open Log File',
      'settings.telem_clear': '🧹 Clear Logs',
      'settings.telem_models_heading': '🚦 Model Quota & Cooldown Status',
      'settings.telem_col_model': 'Model Name',
      'settings.telem_col_status': 'Status',
      'settings.telem_col_cd': 'Cooldown Left',
      'settings.telem_col_ok': 'Succeeded (200 OK)',
      'settings.telem_col_429': 'Quota Errors (429)',
      'settings.telem_avg_ch': 'Avg Chapter Time',
      'settings.telem_avg_wait': 'Avg Quota Wait',
      'settings.telem_last_ch': 'Last Chapter Time',
      'settings.telem_success_rate': 'Gemini Success Rate',
      'settings.telem_steps_heading': '📋 Live Translation Steps (Last 200 Requests)',
      'settings.telem_copy': '📋 Copy',
      'settings.telem_col_time': 'Time',
      'settings.telem_col_novel': 'Novel & Chapter',
      'settings.telem_col_stage': 'Stage',
      'settings.telem_col_dur': 'Duration',
      'settings.telem_col_wait': 'Wait',
      'settings.telem_col_detail': 'Details',

      // Themes Subpage
      'settings.themes_title': '🎨 Interface Design Theme',
      'settings.theme_purple': 'Neon Purple',
      'settings.theme_cyan': 'Cyber Cyan',
      'settings.theme_oled': 'OLED Black',
      'settings.theme_emerald': 'Emerald Green',
      'settings.bg_title': '🌌 Background Ambiance & Texture',
      'settings.bg_none': 'Plain / None',
      'settings.bg_none_sub': 'Solid dark background',
      'settings.bg_aurora': 'Cyber Aurora',
      'settings.bg_aurora_sub': 'Theme-aware ambient glow',
      'settings.bg_hologram': 'Cyber Wave & Hologram',
      'settings.bg_hologram_sub': 'Subtle hologram watermark',
      'settings.bg_grid': 'Cyber Grid',
      'settings.bg_grid_sub': 'Geometric matrix texture',
      'settings.bg_custom': 'Custom Wallpaper',
      'settings.bg_custom_sub': 'Local image file',
      'settings.bg_custom_lbl': '🖼️ Custom Image:',
      'settings.bg_not_selected': 'Not selected',
      'settings.bg_select_btn': '📁 Choose Image',
      'settings.bg_clear_btn': '🗑️ Remove',
      'settings.bg_opacity': 'Opacity:',
      'settings.bg_blur': 'Blur:',

      // General, Mobile & Discord Subpages
      'settings.libdir_title': '📁 Novel Library Directory (`Revs_Novel_Library`)',
      'settings.change_btn': 'Change',
      'settings.open_btn': 'Open',
      'settings.drive_title': '☁️ Desktop Drive Backup',
      'settings.select_btn': 'Select',
      'settings.sync_drive_btn': '☁️ Back Up Full Library to Drive',
      'settings.concurrency_label': '⚡ Concurrent Chapter Downloads:',
      'settings.mobile_title': '📱 Mobile App Sync (Wi-Fi / LAN)',
      'settings.mobile_desc': 'To sync your desktop novel library, downloaded chapters, and translations to your phone:',
      'settings.mobile_url_lbl': 'Your Connection URL:',
      'settings.copy_btn': '📋 Copy',
      'settings.mobile_howto': 'How to Use?',
      'settings.mobile_step1': 'Make sure your PC and phone are connected to the same Wi-Fi network.',
      'settings.mobile_step2': 'Keep the desktop Revs Novel Studio app open (the LAN server runs automatically).',
      'settings.mobile_step3': 'In the mobile app, open Settings > Data & Desktop Sync, enter the URL above, and tap "Connect & Sync".',
      'settings.discord_enable': 'Enable Discord Rich Presence Integration',
      'settings.test_btn': 'Test',
      'settings.reset_btn': 'Reset',

      // Bottom Reading Bar
      'brb.prev': '⏮ Prev',
      'brb.reader': '📖 Reader',
      'brb.next': 'Next ⏭',
      'brb.paper': 'Paper:',
      'brb.rtheme_studio': '✨ Studio Theme',
      'brb.rtheme_oled': '🌑 Night OLED',
      'brb.rtheme_sepia': '📜 Antique Sepia',
      'brb.rtheme_slate': '🌌 Dark Slate',
      'brb.rtheme_cyber': '🔮 Cyber Dim',
      'brb.rtheme_forest': '🌲 Forest Green',
      'brb.rtheme_ivory': '☀️ Day Ivory',
      'brb.ch_counter': 'Chapter {num} / {total}',

      // QA Modal
      'qa.title': '🔍 Translation Quality Scanner & Auto-Heal',
      'qa.stat_total': 'Total Translated',
      'qa.stat_clean': 'Clean Chapters',
      'qa.stat_l1': 'Auto-Healable',
      'qa.stat_l2': 'Retranslation Needed',
      'qa.auto_heal': '⚡ Auto-Heal Level 1 (0 Quota)',
      'qa.repair_paras': '🩹 Repair Faulty Paragraphs (AI)',
      'qa.retrans_heavy': '🔄 Retranslate Heavy Errors',
      'qa.deep_ai': '🧠 Deep AI Audit (CLI)',
      'qa.rescan': '🔄 Rescan',
      'qa.findings_heading': '📋 Detailed Quality Findings',

      // Toasts
      'toast.ui_lang_changed': '🌐 UI language updated: {lang}',
      'toast.target_lang_changed': '📖 Translation target language updated: {lang}',
      'toast.pass_through': '⚡ 0 Quota: Original text passed through directly.',
    }
  };

  function detectInitialLang() {
    try {
      const boot = window.__REVS_BOOT__;
      if (boot && (boot.effective_language === 'tr' || boot.effective_language === 'en')) {
        return boot.effective_language;
      }
      const docLang = (document.documentElement.getAttribute('lang') || '').trim().toLowerCase();
      if (docLang === 'tr' || docLang === 'en') return docLang;
      const ls = (localStorage.getItem('revs_effective_lang') || '').trim().toLowerCase();
      if (ls === 'tr' || ls === 'en') return ls;
    } catch (e) {}
    return 'tr';
  }

  let currentLang = detectInitialLang();

  function getLang() {
    return currentLang;
  }

  function t(key, params) {
    const pack = DICT[currentLang] || DICT.en;
    let val = Object.prototype.hasOwnProperty.call(pack, key)
      ? pack[key]
      : (Object.prototype.hasOwnProperty.call(DICT.en, key) ? DICT.en[key] : key);
    if (params && typeof params === 'object') {
      Object.keys(params).forEach(k => {
        val = val.replace(new RegExp('\\{' + k + '\\}', 'g'), String(params[k]));
      });
    }
    return val;
  }

  function _setText(sel, key, params) {
    const el = document.querySelector(sel);
    if (el) el.textContent = t(key, params);
  }

  function _setAttr(sel, attr, key, params) {
    const el = document.querySelector(sel);
    if (el) el.setAttribute(attr, t(key, params));
  }

  function applyTranslations(rootEl) {
    const scope = rootEl || document;

    // 1. Declarative data-i18n attributes
    scope.querySelectorAll('[data-i18n]').forEach(el => {
      const k = el.getAttribute('data-i18n');
      if (k) el.textContent = t(k);
    });
    scope.querySelectorAll('[data-i18n-html]').forEach(el => {
      const k = el.getAttribute('data-i18n-html');
      if (k) el.innerHTML = t(k);
    });
    scope.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
      const k = el.getAttribute('data-i18n-placeholder');
      if (k) el.setAttribute('placeholder', t(k));
    });
    scope.querySelectorAll('[data-i18n-title]').forEach(el => {
      const k = el.getAttribute('data-i18n-title');
      if (k) el.setAttribute('title', t(k));
    });

    if (rootEl && rootEl !== document) return;

    // 2. Comprehensive ID / selector translation map for static chrome across all 7 tabs
    _setAttr('#btn-win-min', 'title', 'win.min');
    _setAttr('#btn-win-max', 'title', 'win.max');
    _setAttr('#btn-win-close', 'title', 'win.close');

    _setText('#nav-btn-kutuphane > span:first-of-type', 'nav.library');
    _setText('#nav-btn-indirici > span', 'nav.downloader');
    _setText('#nav-btn-okuyucu > span', 'nav.reader');
    _setText('#nav-btn-kuyruk > span:first-of-type', 'nav.queue');
    _setText('#nav-btn-yerimleri > span', 'nav.bookmarks');
    _setText('#nav-btn-araclar > span', 'nav.tools');

    _setText('#sidebar-continue-card .scc-header', 'sidebar.last_read');
    _setText('#btn-sidebar-continue', 'sidebar.continue');
    _setText('#btn-sidebar-open-lib-folder > span', 'sidebar.folder');
    _setAttr('#btn-sidebar-open-lib-folder', 'title', 'sidebar.folder_title');
    _setText('#btn-sidebar-sync-drive > span', 'sidebar.drive');
    _setAttr('#btn-sidebar-sync-drive', 'title', 'sidebar.drive_title');
    _setAttr('#btn-sidebar-settings-gear', 'title', 'sidebar.settings_title');

    // Library
    _setText('#lib-grid-screen .view-header h2', 'lib.heading');
    _setText('#btn-open-custom-novel-modal', 'lib.add_novel');
    _setAttr('#btn-refresh-lib', 'title', 'lib.refresh_title');
    _setAttr('#inp-lib-search', 'placeholder', 'lib.search_ph');
    _setText('#btn-view-grid', 'lib.view_grid');
    _setText('#btn-view-list', 'lib.view_list');

    const catMap = [
      ['[data-cat="all"]', 'lib.cat_all', 'cnt-cat-all'],
      ['[data-cat="Okunuyor"]', 'lib.cat_reading', 'cnt-cat-reading'],
      ['[data-cat="Favoriler"]', 'lib.cat_fav', 'cnt-cat-fav'],
      ['[data-cat="Planlanan"]', 'lib.cat_plan', 'cnt-cat-plan'],
      ['[data-cat="Tamamlandı"]', 'lib.cat_done', 'cnt-cat-done'],
    ];
    catMap.forEach(([sel, key, cntId]) => {
      const btn = document.querySelector('#lib-category-pills ' + sel);
      if (btn) {
        const cntEl = document.getElementById(cntId);
        const cntTxt = cntEl ? cntEl.textContent : '0';
        btn.innerHTML = `${t(key)} (<span id="${cntId}">${cntTxt}</span>)`;
      }
    });

    // Novel detail
    _setText('#btn-back-to-lib', 'detail.back');
    const trDdBtn = document.getElementById('btn-trigger-translate-dd');
    if (trDdBtn) trDdBtn.innerHTML = `${t('detail.ai_translate')} <span class="dd-arrow">▾</span>`;
    _setText('#btn-detail-translate-tr strong', 'detail.translate_tr');
    _setText('#btn-detail-translate-tr small', 'detail.translate_tr_sub');
    _setText('#btn-detail-translate-en strong', 'detail.translate_en');
    _setText('#btn-detail-translate-en small', 'detail.translate_en_sub');
    _setText('#btn-detail-glossary', 'detail.glossary');
    const moreDdBtn = document.getElementById('btn-trigger-more-dd');
    if (moreDdBtn) moreDdBtn.innerHTML = `${t('detail.actions')} <span class="dd-arrow">▾</span>`;
    _setText('#btn-detail-check-updates strong', 'detail.check_updates');
    _setText('#btn-detail-open-folder strong', 'detail.open_folder');
    _setText('#btn-detail-delete-fallback-translations strong', 'detail.del_fallback');
    _setText('#btn-detail-delete-fallback-translations small', 'detail.del_fallback_sub');
    _setText('#btn-detail-reset-translations strong', 'detail.reset_trans');
    _setText('#btn-detail-reset-translations small', 'detail.reset_trans_sub');
    _setText('#btn-detail-reset-glossary strong', 'detail.reset_gloss');
    _setText('#btn-detail-reset-glossary small', 'detail.reset_gloss_sub');
    _setText('#btn-detail-delete-novel strong', 'detail.delete_novel');
    _setText('#btn-detail-rename-novel', 'detail.rename');
    _setText('.saved-versions-row .svr-label', 'detail.saved_langs');
    _setText('#detail-ch-filter-pills [data-filter="all"]', 'detail.filter_all');
    _setText('#detail-ch-filter-pills [data-filter="unread"]', 'detail.filter_unread');
    _setText('#detail-ch-filter-pills [data-filter="downloaded"]', 'detail.filter_downloaded');
    _setText('#detail-ch-filter-pills [data-filter="missing"]', 'detail.filter_missing');
    _setText('#btn-detail-add-chapter', 'detail.add_chapter');
    _setAttr('#inp-detail-ch-search', 'placeholder', 'detail.ch_search_ph');
    ['#detail-category-select', '#probe-category-select'].forEach(sel => {
      const s = document.querySelector(sel);
      if (!s) return;
      const optMap = { 'Okunuyor': 'lib.cat_reading', 'Planlanan': 'lib.cat_plan', 'Tamamlandı': 'lib.cat_done' };
      Array.from(s.options).forEach(o => { if (optMap[o.value]) o.textContent = t(optMap[o.value]); });
    });

    // Downloader / Explore
    _setText('#tab-indirici .view-header h2', 'dl.heading');
    _setAttr('#inp-novel-url', 'placeholder', 'dl.url_ph');
    _setText('#btn-smart-fetch', 'dl.fetch_btn');
    _setText('#novel-search-results-card h3', 'dl.search_results');
    _setText('#btn-apply-range', 'dl.apply_range');
    _setText('#btn-read-first-probed', 'dl.read_first');
    const probeCntBadge = document.getElementById('probe-count-badge');
    if (probeCntBadge) {
      const mNum = (probeCntBadge.textContent || '').match(/\d+/);
      if (mNum) probeCntBadge.textContent = t('lib.chapters_count', { count: mNum[0] });
    }
    const probeStBadge = document.getElementById('probe-status-badge');
    if (probeStBadge && (probeStBadge.textContent.trim() === 'Devam Ediyor' || probeStBadge.textContent.trim() === 'Ongoing')) {
      probeStBadge.textContent = t('detail.status_ongoing');
    }
    _setText('#btn-probe-select-all', 'dl.select_all');
    _setText('#btn-probe-select-none', 'dl.select_none');
    _setText('#btn-probe-invert', 'dl.invert');
    _setAttr('#inp-probe-ch-search', 'placeholder', 'dl.probe_search_ph');
    _setText('#explore-section .explore-badge-top', 'dl.explore_badge');
    _setText('#explore-section h3', 'dl.explore_title');
    _setText('#explore-section p', 'dl.explore_desc');
    _setText('#btn-refresh-explore', 'dl.explore_refresh');

    // Reader
    _setText('#btn-reader-to-novel', 'reader.chapters_btn');
    _setAttr('#btn-reader-prev', 'title', 'reader.prev_title');
    _setAttr('#btn-reader-next', 'title', 'reader.next_title');
    _setAttr('#inp-reader-ch-search', 'placeholder', 'reader.ch_search_ph');
    _setText('#btn-reader-translate-dd > span:first-child', 'reader.ai_translate');
    _setText('#btn-translate-save-tr strong', 'reader.tr_save_tr');
    _setText('#btn-translate-save-tr small', 'reader.tr_save_tr_sub');
    _setText('#btn-translate-save-en strong', 'reader.tr_save_en');
    _setText('#btn-translate-save-en small', 'reader.tr_save_en_sub');
    _setText('#btn-reader-delete-tr strong', 'reader.del_tr');
    _setText('#btn-reader-delete-tr small', 'reader.del_tr_sub');
    _setText('#btn-reader-bookmark strong', 'reader.bookmark');
    _setText('#btn-reader-bookmark small', 'reader.bookmark_sub');
    _setText('#btn-reader-autoscroll strong', 'reader.autoscroll');
    _setText('#btn-reader-autoscroll small', 'reader.autoscroll_sub');
    _setText('#btn-reader-focus strong', 'reader.focus');
    _setText('#btn-reader-focus small', 'reader.focus_sub');
    _setText('#btn-reader-dropdown-toggle > span:first-child', 'reader.settings_btn');
    _setText('#reader-align-pills [data-align="left"]', 'reader.align_left');
    _setText('#reader-align-pills [data-align="center"]', 'reader.align_center');
    _setText('#reader-align-pills [data-align="right"]', 'reader.align_right');
    _setText('#reader-align-pills [data-align="justify"]', 'reader.align_justify');
    _setText('#reader-theme-swatches [data-rtheme="app-theme"]', 'reader.paper_studio');
    _setText('#reader-theme-swatches [data-rtheme="oled-night"]', 'reader.paper_oled');
    _setText('#reader-theme-swatches [data-rtheme="sepia"]', 'reader.paper_sepia');
    _setText('#reader-theme-swatches [data-rtheme="slate"]', 'reader.paper_slate');
    _setText('#reader-theme-swatches [data-rtheme="cyber-purple"]', 'reader.paper_cyber');
    _setText('#reader-theme-swatches [data-rtheme="forest"]', 'reader.paper_forest');
    _setText('#reader-theme-swatches [data-rtheme="ivory"]', 'reader.paper_ivory');
    _setText('#btn-footer-prev', 'reader.footer_prev');
    _setText('#btn-footer-mark-read', 'reader.footer_mark_read');
    _setText('#btn-footer-next', 'reader.footer_next');

    // Queue & Bookmarks
    _setText('#tab-kuyruk .view-header h2', 'queue.heading');
    _setText('#btn-clear-completed', 'queue.clear');
    _setText('#tab-yerimleri .view-header h2', 'bm.heading');
    const bmLabels = document.querySelectorAll('#tab-yerimleri .stat-card .stat-lbl');
    if (bmLabels.length >= 4) {
      bmLabels[0].textContent = t('bm.stat_novels');
      bmLabels[1].textContent = t('bm.stat_downloaded');
      bmLabels[2].textContent = t('bm.stat_read');
      bmLabels[3].textContent = t('bm.stat_bookmarks');
    }
    const bmCardsH3 = document.querySelectorAll('#tab-yerimleri .dual-columns-grid h3');
    if (bmCardsH3.length >= 2) {
      bmCardsH3[0].textContent = t('bm.my_bookmarks');
      bmCardsH3[1].textContent = t('bm.recent_reads');
    }

    // Tools Tab
    _setText('#tab-araclar .view-header h2', 'tools.heading');
    _setText('#btn-tools-open-qa', 'tools.open_qa');
    _setText('#btn-tools-open-glossary', 'tools.open_glossary');
    _setText('label[for="sel-tools-novel"]', 'tools.target_book');
    _setText('#btn-tools-refresh', 'tools.refresh');
    _setText('#btn-tools-tab-cleaner', 'tools.tab_cleaner');
    _setText('#btn-tools-tab-io', 'tools.tab_io');
    _setText('#btn-tools-tab-replace', 'tools.tab_replace');
    _setText('#btn-tools-tab-models', 'tools.tab_models');
    _setText('#btn-tools-tab-lab', 'tools.tab_lab');
    _setText('#btn-tools-analyze-glossary', 'tools.analyze_btn');
    _setText('#btn-tools-restore-backup', 'tools.restore_backup');
    const toolStatLbls = document.querySelectorAll('#tools-sub-cleaner .tools-stats-grid .stat-lbl');
    if (toolStatLbls.length >= 4) {
      toolStatLbls[0].textContent = t('tools.stat_total');
      toolStatLbls[1].textContent = t('tools.stat_bloat');
      toolStatLbls[2].textContent = t('tools.stat_dupes');
      toolStatLbls[3].textContent = t('tools.stat_conflicts');
    }
    _setText('#btn-tools-bloat-select-all', 'tools.select_all');
    _setText('#btn-tools-bloat-select-none', 'tools.select_none');
    _setText('#btn-tools-clean-bloat', 'tools.clean_bloat');
    _setText('#btn-tools-dedupe-all', 'tools.dedupe_all');
    _setText('#btn-tools-apply-conflicts', 'tools.apply_conflicts');
    _setText('#btn-tools-import-pdf strong', 'tools.import_pdf');
    _setText('#btn-tools-import-pdf small', 'tools.import_pdf_sub');
    _setText('#btn-tools-import-package strong', 'tools.import_pack');
    _setText('#btn-tools-import-package small', 'tools.import_pack_sub');
    _setText('#btn-tools-import-txt strong', 'tools.import_txt');
    _setText('#btn-tools-import-txt small', 'tools.import_txt_sub');
    _setText('#btn-tools-export-package small', 'tools.export_pack_sub');
    _setText('#btn-tools-export-pdf strong', 'tools.export_pdf');
    _setText('#btn-tools-export-pdf small', 'tools.export_pdf_sub');
    _setText('#btn-tools-export-epub strong', 'tools.export_epub');
    _setText('#btn-tools-export-epub small', 'tools.export_epub_sub');
    _setText('#btn-tools-export-html strong', 'tools.export_html');
    _setText('#btn-tools-export-html small', 'tools.export_html_sub');
    _setText('#btn-tools-export-txt strong', 'tools.export_txt');
    _setText('#btn-tools-export-txt small', 'tools.export_txt_sub');
    _setText('label[for="inp-tools-find"]', 'tools.find_label');
    _setText('label[for="inp-tools-replace"]', 'tools.replace_label');
    _setText('#btn-tools-replace-preview', 'tools.preview_btn');
    _setText('#btn-tools-replace-apply', 'tools.apply_all_btn');
    _setText('#btn-model-stats-refresh', 'tools.refresh');
    _setText('#btn-model-stats-delete-model', 'tools.del_model_tr');
    _setAttr('#inp-model-stats-chapter-filter', 'placeholder', 'tools.filter_ch_ph');
    _setText('#btn-tools-lab-offline', 'tools.lab_offline');
    _setText('#btn-tools-lab-live', 'tools.lab_live');

    // Settings Tab
    _setText('#tab-ayarlar .view-header h2', 'settings.heading');
    _setText('[data-settings-sub="sub-ceviri"]', 'settings.sub_ai');
    _setText('[data-settings-sub="sub-telemetri"]', 'settings.sub_telemetry');
    _setText('[data-settings-sub="sub-temalar"]', 'settings.sub_themes');
    _setText('[data-settings-sub="sub-genel"]', 'settings.sub_general');
    _setText('[data-settings-sub="sub-mobil"]', 'settings.sub_mobile');
    _setText('[data-settings-sub="sub-discord"]', 'settings.sub_discord');

    // Language card select options
    const uiLangSel = document.getElementById('sel-ui-language');
    if (uiLangSel) {
      const optAuto = uiLangSel.querySelector('option[value="auto"]');
      if (optAuto) optAuto.textContent = t('settings.ui_lang_auto');
    }
    const tgtLangSel = document.getElementById('sel-translation-target-lang');
    if (tgtLangSel) {
      const optOrig = tgtLangSel.querySelector('option[value="original"]');
      if (optOrig) optOrig.textContent = t('settings.target_lang_original');
      const optCust = tgtLangSel.querySelector('option[value="__custom__"]');
      if (optCust) optCust.textContent = t('settings.target_lang_custom');
    }
    _setAttr('#inp-translation-target-custom', 'placeholder', 'settings.target_lang_custom_ph');

    _setAttr('#inp-gemini-apikey', 'placeholder', 'settings.apikey_ph');
    _setText('#btn-test-gemini', 'settings.save_test_btn');
    _setText('#btn-reset-quota-cache', 'settings.reset_quota_btn');
    _setText('label[for="sel-gemini-model"]', 'settings.gemini_model_label');
    _setText('#btn-refresh-gemini-models', 'settings.refresh_models_btn');
    _setAttr('#sel-gemini-model', 'placeholder', 'settings.gemini_model_ph');
    const trModeSel = document.getElementById('sel-translation-mode');
    if (trModeSel) {
      const oDeep = trModeSel.querySelector('option[value="deep"]');
      const oTurbo = trModeSel.querySelector('option[value="turbo"]');
      if (oDeep) oDeep.textContent = t('settings.tr_mode_deep');
      if (oTurbo) oTurbo.textContent = t('settings.tr_mode_turbo');
    }
    const autoTrSel = document.getElementById('sel-auto-translate');
    if (autoTrSel) {
      const oNone = autoTrSel.querySelector('option[value="none"]');
      const oTr = autoTrSel.querySelector('option[value="tr"]');
      const oEn = autoTrSel.querySelector('option[value="en"]');
      if (oNone) oNone.textContent = t('settings.auto_tr_none');
      if (oTr) oTr.textContent = t('settings.auto_tr_tr');
      if (oEn) oEn.textContent = t('settings.auto_tr_en');
    }
    _setText('#btn-refresh-cli-models', 'settings.cli_discover');
    _setText('#btn-test-gemini-cli', 'settings.cli_test');
    _setText('label[for="inp-cli-model"]', 'settings.cli_model_label');
    _setText('#btn-cli-model-auto', 'settings.cli_auto_btn');
    _setAttr('#inp-cli-model', 'placeholder', 'settings.cli_model_ph');
    _setText('label[for="sel-cli-effort"]', 'settings.cli_effort_label');
    const cliEffSel = document.getElementById('sel-cli-effort');
    if (cliEffSel && cliEffSel.options.length > 0) {
      cliEffSel.options[0].textContent = t('settings.cli_effort_default');
    }

    // Telemetry
    _setText('#btn-telemetry-refresh-sub', 'settings.telem_refresh');
    _setText('#btn-telemetry-reset-models-sub', 'settings.telem_reset');
    _setText('#btn-telemetry-open-file-sub', 'settings.telem_open');
    _setText('#btn-telemetry-clear-sub', 'settings.telem_clear');
    _setText('#btn-telemetry-copy-sub', 'settings.telem_copy');

    // Themes
    _setText('[data-theme-id="purple"] strong', 'settings.theme_purple');
    _setText('[data-theme-id="cyan"] strong', 'settings.theme_cyan');
    _setText('[data-theme-id="oled"] strong', 'settings.theme_oled');
    _setText('[data-theme-id="emerald"] strong', 'settings.theme_emerald');
    _setText('.bg-style-card[data-bg-style="none"] .bg-style-info strong', 'settings.bg_none');
    _setText('.bg-style-card[data-bg-style="none"] .bg-style-info span', 'settings.bg_none_sub');
    _setText('.bg-style-card[data-bg-style="aurora"] .bg-style-info strong', 'settings.bg_aurora');
    _setText('.bg-style-card[data-bg-style="aurora"] .bg-style-info span', 'settings.bg_aurora_sub');
    _setText('.bg-style-card[data-bg-style="hologram"] .bg-style-info strong', 'settings.bg_hologram');
    _setText('.bg-style-card[data-bg-style="hologram"] .bg-style-info span', 'settings.bg_hologram_sub');
    _setText('.bg-style-card[data-bg-style="grid"] .bg-style-info strong', 'settings.bg_grid');
    _setText('.bg-style-card[data-bg-style="grid"] .bg-style-info span', 'settings.bg_grid_sub');
    _setText('.bg-style-card[data-bg-style="custom"] .bg-style-info strong', 'settings.bg_custom');
    _setText('.bg-style-card[data-bg-style="custom"] .bg-style-info span', 'settings.bg_custom_sub');
    _setText('.wallpaper-label', 'settings.bg_custom_lbl');
    const bgPathEl = document.getElementById('bg-custom-path-label');
    if (bgPathEl && (bgPathEl.textContent.trim() === 'Seçilmedi' || bgPathEl.textContent.trim() === 'Not selected')) {
      bgPathEl.textContent = t('settings.bg_not_selected');
    }
    _setText('#btn-select-bg-image', 'settings.bg_select_btn');
    _setText('#btn-clear-bg-image', 'settings.bg_clear_btn');

    // General / Mobile / Discord
    _setText('#btn-change-libdir', 'settings.change_btn');
    _setText('#btn-open-libdir', 'settings.open_btn');
    _setText('#btn-change-drivedir', 'settings.select_btn');
    _setText('#btn-sync-desktop-drive', 'settings.sync_drive_btn');
    _setText('#btn-copy-lan-url', 'settings.copy_btn');
    _setText('#btn-test-discord', 'settings.test_btn');
    _setText('#btn-reset-discord', 'settings.reset_btn');

    // Bottom Reading Bar
    _setText('#btn-brb-prev', 'brb.prev');
    _setText('#btn-brb-open-reader', 'brb.reader');
    _setText('#btn-brb-next', 'brb.next');
    _setText('.brb-theme-label', 'brb.paper');
    const brbSel = document.getElementById('brb-quick-rtheme');
    if (brbSel) {
      const rMap = {
        'app-theme': 'brb.rtheme_studio',
        'oled-night': 'brb.rtheme_oled',
        'sepia': 'brb.rtheme_sepia',
        'slate': 'brb.rtheme_slate',
        'cyber-purple': 'brb.rtheme_cyber',
        'forest': 'brb.rtheme_forest',
        'ivory': 'brb.rtheme_ivory',
      };
      Array.from(brbSel.options).forEach(o => { if (rMap[o.value]) o.textContent = t(rMap[o.value]); });
    }

    // QA Modal
    _setText('#modal-qa-title', 'qa.title');
    _setText('#btn-qa-auto-heal', 'qa.auto_heal');
    _setText('#btn-qa-deep-ai-audit', 'qa.deep_ai');
    _setText('#btn-qa-rescan', 'qa.rescan');
  }

  function setLang(lang) {
    const normalized = String(lang || '').trim().toLowerCase() === 'en' ? 'en' : 'tr';
    currentLang = normalized;
    try {
      document.documentElement.setAttribute('lang', normalized);
      localStorage.setItem('revs_effective_lang', normalized);
    } catch (e) {}
    applyTranslations(document);
    try {
      window.dispatchEvent(new CustomEvent('revs:langchange', { detail: { lang: normalized } }));
    } catch (e) {}
    return normalized;
  }

  window.RevsI18n = {
    t,
    applyTranslations,
    getLang,
    setLang,
    DICT,
  };
})();
