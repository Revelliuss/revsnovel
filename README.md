# Revs Novel Studio v0.5 — Master Edition

## v0.5 Kritik Düzeltmeler
- **🤖 Gemini 3.8 Flash & Otomatik Model Keşfi (HTTP 404 Çözümü):**
  - Yeni Google AI Studio hesaplarında `gemini-2.5-flash` yerine kullanılan **`gemini-3.8-flash`** varsayılan model yapıldı.
  - Ayrıca bir model 404 döndürürse hata mesajındaki önerilen modeli (`models/gemini-3.8-flash`) ve `/v1beta/models` listesindeki aktif modelleri otomatik algılayıp anında yeniden dener.
- **🌐 API'siz ve API'li Çeviri Motoru Tam Onarımı:**
  - Başlıktaki `"Bölüm 1:"` öneki ve Türkçe sözlük kelimeleri yüzünden çeviri motorunun İngilizce metni Türkçe sanıp çevirmeden bırakması (`sl=auto` hatası) giderildi; açık kaynak dil tespiti (`sl=en`), yer tutucu koruma (`ZXGLOSS`) ve `POST` tabanlı çoklu çeviri motoru devreye alındı.
- **🚫 Tarayıcı Pop-up'ları (`127.0.0.1:48850 şunu diyor:`) Kaldırıldı:**
  - Tüm `prompt()`, `confirm()` ve `alert()` pencereleri kaldırıldı; yer imi tek tıkla anında kaydedilir, silme onayları ise uygulama içi modern kartlarla yapılır.
