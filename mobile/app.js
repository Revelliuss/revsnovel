/* ==========================================================================
   REVS NOVEL MOBILE MASTER ENGINE (v1.0.0 NATIVE MOBILE)
   - 100% Bağımsız Mobil Çalışma (IndexedDB & LocalStorage)
   - Doğrudan İstemci Taraflı Google Gemini AI Çeviri Motoru
   - Özel İsim Korumalı Kavram Sözlüğü (Lord of the Mysteries vb.)
   - WebNovel URL Tarayıcı & İndirici
   - TXT Dosyası İçe Aktarma & Otomatik Bölüm Ayrıştırma
   - Dışa Aktarma (TXT, HTML, EPUB)
   - Dokunmatik Jestler (Swipe Bölüm Değiştirme, Tap Chrome Aç/Kapat)
   - Cümle & Paragraf Vurgulamalı Sesli Okuma (TTS)
   - Otomatik Akıcı Kaydırma (Auto-Scroll)
   - Yer İmleri Yönetimi & Alıntı Kaydı
   ========================================================================== */

/* ==========================================================================
   ONE-TIME UI V3 MIGRATION (Siyah Tema & Sıkı Paragraf Boşluğu Varsayılanı)
   ========================================================================== */
if (!localStorage.getItem('revs_ui_v3_migrated')) {
  localStorage.setItem('revs_theme', 'amoled');
  localStorage.setItem('revs_line_height', '1.55');
  localStorage.setItem('revs_para_spacing', '0.55');
  localStorage.setItem('revs_ui_v3_migrated', '1');
}

const APP_STATE = {
  db: null,
  activeTab: 'view-library',
  activeCategory: 'all',
  libraryViewMode: localStorage.getItem('revs_view_mode') || 'grid',
  searchQuery: '',
  novels: [],
  selectedNovel: null,
  selectedNovelChapters: [],
  chSortAsc: true,
  chFilterMode: 'all',
  currentReading: {
    novelId: null,
    novelTitle: '',
    chapterNum: 1,
    chapterTitle: '',
    totalChapters: 1,
    prevNum: null,
    nextNum: null,
    lang: 'tr',
    origParagraphs: [],
    transParagraphs: [],
    activeParagraphs: [],
    engine: 'Gemini AI'
  },
  readerSettings: {
    theme: localStorage.getItem('revs_theme') || 'amoled',
    fontSize: parseInt(localStorage.getItem('revs_font_size') || '18', 10),
    lineHeight: parseFloat(localStorage.getItem('revs_line_height') || '1.55'),
    paraSpacing: parseFloat(localStorage.getItem('revs_para_spacing') || '0.55'),
    fontFamily: localStorage.getItem('revs_font_family') || 'merriweather',
    autoScrollSpeed: parseInt(localStorage.getItem('revs_scroll_speed') || '3', 10)
  },
  settings: {
    geminiKey: localStorage.getItem('revs_gemini_key') || '',
    geminiModel: localStorage.getItem('revs_gemini_model') || 'gemini-3.5-flash',
    geminiMode: localStorage.getItem('revs_gemini_mode') || 'turbo',
    autoGlossary: localStorage.getItem('revs_auto_glossary') !== 'false',
    serverUrl: localStorage.getItem('revs_server_url') || ''
  },
  autoScroll: {
    timer: null,
    running: false
  },
  chromeVisible: true,
  probedNovel: null,
  probedSelected: new Set()
};

/* ==========================================================================
   INDEXEDDB DATABASE ENGINE
   ========================================================================== */
const DB_NAME = 'RevsNovelMobileDB';
const DB_VERSION = 1;

function openDatabase() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = (e) => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains('novels')) {
        db.createObjectStore('novels', { keyPath: 'id' });
      }
      if (!db.objectStoreNames.contains('chapters')) {
        const chStore = db.createObjectStore('chapters', { keyPath: 'key' });
        chStore.createIndex('novel_id', 'novel_id', { unique: false });
      }
      if (!db.objectStoreNames.contains('glossaries')) {
        db.createObjectStore('glossaries', { keyPath: 'novel_id' });
      }
      if (!db.objectStoreNames.contains('bookmarks')) {
        db.createObjectStore('bookmarks', { keyPath: 'id', autoIncrement: true });
      }
    };
    req.onsuccess = (e) => {
      APP_STATE.db = e.target.result;
      resolve(APP_STATE.db);
    };
    req.onerror = (e) => {
      console.error('IndexedDB open error:', e);
      reject(e);
    };
  });
}

function dbPut(storeName, value) {
  return new Promise((resolve, reject) => {
    const tx = APP_STATE.db.transaction(storeName, 'readwrite');
    const store = tx.objectStore(storeName);
    const req = store.put(value);
    req.onsuccess = () => resolve(req.result);
    req.onerror = (e) => reject(e);
  });
}

function dbGet(storeName, key) {
  return new Promise((resolve, reject) => {
    const tx = APP_STATE.db.transaction(storeName, 'readonly');
    const store = tx.objectStore(storeName);
    const req = store.get(key);
    req.onsuccess = () => resolve(req.result);
    req.onerror = (e) => reject(e);
  });
}

function dbGetAll(storeName) {
  return new Promise((resolve, reject) => {
    const tx = APP_STATE.db.transaction(storeName, 'readonly');
    const store = tx.objectStore(storeName);
    const req = store.getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = (e) => reject(e);
  });
}

function dbDelete(storeName, key) {
  return new Promise((resolve, reject) => {
    const tx = APP_STATE.db.transaction(storeName, 'readwrite');
    const store = tx.objectStore(storeName);
    const req = store.delete(key);
    req.onsuccess = () => resolve();
    req.onerror = (e) => reject(e);
  });
}

/* ==========================================================================
   COMMON DESKTOP LAN API CLIENT (Always sends { args, kwargs })
   ========================================================================== */
async function fetchWithTimeout(url, options = {}, timeoutMs = 10000) {
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  let timer = null;
  if (controller && timeoutMs > 0) {
    timer = setTimeout(() => controller.abort(), timeoutMs);
  }
  try {
    const opts = controller ? { ...options, signal: controller.signal } : options;
    return await fetch(url, opts);
  } finally {
    if (timer) clearTimeout(timer);
  }
}

async function callDesktopApi(serverUrl, method, args = [], kwargs = {}, timeoutMs = 10000) {
  const base = String(serverUrl || APP_STATE.settings.serverUrl || '').trim().replace(/\/+$/, '');
  if (!base) throw new Error('Sunucu adresi tanımlı değil');
  const opts = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      args: Array.isArray(args) ? args : [],
      kwargs: (kwargs && typeof kwargs === 'object' && !Array.isArray(kwargs)) ? kwargs : {}
    })
  };
  const resp = await fetchWithTimeout(`${base}/api/${method}`, opts, timeoutMs);
  if (!resp.ok) {
    throw new Error(`API HTTP ${resp.status} (${method})`);
  }
  return await resp.json();
}

/* ==========================================================================
   STARTER DATA SEEDING (Temiz boş başlangıç)
   ========================================================================== */
async function seedInitialDataIfNeeded() {
  // Kütüphane temiz başlar; kullanıcı LAN senkron, TXT/PDF veya RevsPack ile ekler.
}

/* ==========================================================================
   UI HELPERS & MODALS
   ========================================================================== */
function showToast(msg, duration = 2500) {
  const box = document.getElementById('toast-box');
  if (!box) return;
  box.textContent = msg;
  box.classList.add('show');
  setTimeout(() => box.classList.remove('show'), duration);
}

function openInAppDialog(title, desc, confirmLabel, onConfirm) {
  const backdrop = document.getElementById('inapp-dialog-backdrop');
  document.getElementById('dialog-title').textContent = title;
  document.getElementById('dialog-desc').textContent = desc;
  const btnConf = document.getElementById('btn-dialog-confirm');
  btnConf.textContent = confirmLabel || 'Onayla';
  backdrop.classList.remove('hidden');

  document.getElementById('btn-dialog-cancel').onclick = () => {
    backdrop.classList.add('hidden');
  };
  btnConf.onclick = async () => {
    backdrop.classList.add('hidden');
    await onConfirm();
  };
}

/* ==========================================================================
   NAVIGATION ENGINE
   ========================================================================== */
function switchTab(targetViewId) {
  APP_STATE.activeTab = targetViewId;
  document.querySelectorAll('.view-section').forEach(sec => sec.classList.remove('active'));
  const target = document.getElementById(targetViewId);
  if (target) target.classList.add('active');

  const isReader = (targetViewId === 'view-reader');
  document.body.classList.toggle('in-reader-mode', isReader);
  if (!isReader) {
    document.body.classList.remove('reader-focus-mode');
  } else {
    document.body.classList.toggle('reader-focus-mode', !APP_STATE.chromeVisible);
  }

  if (!isReader && window.stopTTS) {
    window.stopTTS();
  }

  // Bottom Nav items
  document.querySelectorAll('.nav-tab').forEach(tab => {
    if (tab.getAttribute('data-target') === targetViewId) {
      tab.classList.add('active');
    } else {
      tab.classList.remove('active');
    }
  });

  // Header & Search Visibility
  const header = document.getElementById('app-header');
  const searchWrap = document.getElementById('search-bar-wrap');
  if (isReader) {
    if (header) header.style.transform = 'translateY(-120%)';
    if (searchWrap) searchWrap.classList.add('hidden');
  } else {
    if (header) header.style.transform = 'translateY(0)';
  }

  // Refresh target view data
  if (targetViewId === 'view-library') renderLibrary();
  if (targetViewId === 'view-bookmarks') renderBookmarks();

  if (target) target.scrollTop = 0;
}

/* ==========================================================================
   LIBRARY ENGINE
   ========================================================================== */
async function loadLibrary() {
  APP_STATE.novels = await dbGetAll('novels');
  renderLibrary();
}

function renderLibrary() {
  const grid = document.getElementById('novel-grid');
  const countBadge = document.getElementById('library-count-badge');
  if (!grid) return;

  grid.className = `novel-grid mode-${APP_STATE.libraryViewMode}`;

  // Update counts
  const allCount = APP_STATE.novels.length;
  const readCount = APP_STATE.novels.filter(n => (n.last_read_ch || 0) > 0).length;
  const dlCount = APP_STATE.novels.filter(n => (n.downloaded_chapters || 0) > 0).length;
  const trCount = APP_STATE.novels.filter(n => (n.translated_chapters || 0) > 0).length;

  document.getElementById('cat-cnt-all').textContent = allCount;
  document.getElementById('cat-cnt-reading').textContent = readCount;
  document.getElementById('cat-cnt-downloaded').textContent = dlCount;
  document.getElementById('cat-cnt-translated').textContent = trCount;

  let filtered = APP_STATE.novels;

  // Search filter
  if (APP_STATE.searchQuery.trim()) {
    const q = APP_STATE.searchQuery.toLowerCase();
    filtered = filtered.filter(n => 
      (n.title || '').toLowerCase().includes(q) || 
      (n.author || '').toLowerCase().includes(q)
    );
  }

  // Category filter
  if (APP_STATE.activeCategory === 'reading') {
    filtered = filtered.filter(n => (n.last_read_ch || 0) > 0);
  } else if (APP_STATE.activeCategory === 'downloaded') {
    filtered = filtered.filter(n => (n.downloaded_chapters || 0) > 0);
  } else if (APP_STATE.activeCategory === 'translated') {
    filtered = filtered.filter(n => (n.translated_chapters || 0) > 0);
  } else if (APP_STATE.activeCategory === 'custom') {
    filtered = filtered.filter(n => n.is_custom);
  }

  if (countBadge) countBadge.textContent = `${filtered.length} Eser`;

  // Update Hero Continue Card (always reflects most recently read novel)
  const heroCard = document.getElementById('continue-hero');
  const readingNovels = APP_STATE.novels
    .filter(n => (n.last_read_ch || 0) > 0)
    .sort((a, b) => (b.last_read_ts || 0) - (a.last_read_ts || 0));
  const heroNovel = readingNovels[0] || null;
  if (heroCard) {
    if (heroNovel) {
      heroCard.classList.remove('hidden');
      document.getElementById('hero-cover').src = heroNovel.cover || 'icon-512.png';
      document.getElementById('hero-novel-title').textContent = heroNovel.title;
      document.getElementById('hero-ch-title').textContent = `Bölüm ${heroNovel.last_read_ch || 1}`;
      const pct = heroNovel.last_read_progress || Math.min(100, Math.round(((heroNovel.last_read_ch || 1) / Math.max(1, heroNovel.total_chapters || 1)) * 100));
      document.getElementById('hero-progress-fill').style.width = `${pct}%`;
      document.getElementById('btn-hero-resume').onclick = () => {
        openReader(heroNovel.id, heroNovel.last_read_ch || 1);
      };
    } else {
      heroCard.classList.add('hidden');
    }
  }

  if (filtered.length === 0) {
    grid.innerHTML = `
      <div style="grid-column: 1 / -1; text-align: center; padding: 48px 16px; color: var(--text-muted);">
        <p style="font-size: 15px; margin-bottom: 8px;">Kütüphanede uygun novel bulunamadı.</p>
        <button class="btn btn-sm btn-primary" onclick="openAddNovelModal()">+ Yeni Novel Ekle</button>
      </div>
    `;
    return;
  }

  if (APP_STATE.libraryViewMode === 'list') {
    grid.innerHTML = filtered.map(n => `
      <div class="novel-list-item" onclick="openNovelDetail('${n.id}')">
        <img src="${n.cover || 'icon-512.png'}" alt="${n.title}" class="novel-list-cover" onerror="this.src='icon-512.png'">
        <div class="novel-list-meta">
          <div class="novel-list-title">${n.title}</div>
          <div class="novel-list-author">${n.author || 'Bilinmiyor'}</div>
          <div class="novel-list-tags">
            <span class="detail-stat-pill">📖 ${n.total_chapters || 0} Bölüm</span>
            <span class="detail-stat-pill">💾 ${n.downloaded_chapters || 0} İndirildi</span>
          </div>
        </div>
        <svg viewBox="0 0 24 24" width="18" height="18" stroke="var(--text-dim)" fill="none" stroke-width="2">
          <polyline points="9 18 15 12 9 6"></polyline>
        </svg>
      </div>
    `).join('');
  } else {
    grid.innerHTML = filtered.map(n => `
      <div class="novel-card" onclick="openNovelDetail('${n.id}')">
        <div class="novel-cover-box">
          <img src="${n.cover || 'icon-512.png'}" alt="${n.title}" class="novel-cover-img" onerror="this.src='icon-512.png'">
          <span class="novel-badge-top">${n.total_chapters || n.downloaded_chapters || 0} Bölüm</span>
        </div>
        <div class="novel-card-info">
          <div class="novel-card-title">${n.title}</div>
          <div class="novel-card-sub">${n.author || 'Bilinmiyor'}</div>
        </div>
      </div>
    `).join('');
  }
}

/* ==========================================================================
   NOVEL DETAIL ENGINE
   ========================================================================== */
function updateDetailHeaderStats(novel) {
  if (!novel) return;
  const totalEl = document.getElementById('detail-stat-total');
  const dlEl = document.getElementById('detail-stat-dl');
  const trEl = document.getElementById('detail-stat-tr');
  if (totalEl) totalEl.textContent = `📖 ${novel.total_chapters || 0} Bölüm`;
  if (dlEl) dlEl.textContent = `💾 ${novel.downloaded_chapters || 0} İndirildi`;
  if (trEl) trEl.textContent = `✨ ${novel.translated_chapters || 0} Çevrildi`;
}

async function openNovelDetail(novelId) {
  let novel = APP_STATE.novels.find(n => n.id === novelId);
  if (!novel) novel = await dbGet('novels', novelId);
  if (!novel) return;

  APP_STATE.selectedNovel = novel;

  // Set header details
  document.getElementById('detail-title').textContent = novel.title;
  document.getElementById('detail-author').textContent = `Yazar: ${novel.author || 'Bilinmiyor'}`;
  document.getElementById('detail-description').textContent = novel.description || 'Açıklama mevcut değil.';
  document.getElementById('detail-cover-img').src = novel.cover || 'icon-512.png';

  updateDetailHeaderStats(novel);

  const tagsEl = document.getElementById('detail-tags');
  if (tagsEl) {
    const tags = novel.tags || ['Web Novel'];
    tagsEl.innerHTML = tags.map(t => `<span class="tag-badge">${t}</span>`).join('');
  }

  // Hook Start Reading Button
  const startBtn = document.getElementById('btn-detail-start-reading');
  startBtn.onclick = () => {
    const targetCh = (novel.last_read_ch && novel.last_read_ch > 0)
      ? novel.last_read_ch
      : (novel.chapters && novel.chapters.length > 0 ? (novel.chapters[0].chapter_num || 1) : 1);
    openReader(novel.id, targetCh);
  };

  // Hook Action Buttons
  document.getElementById('btn-detail-glossary-btn').onclick = () => {
    openGlossaryModal(novel.id);
  };

  document.getElementById('btn-detail-rename-novel').onclick = () => {
    openRenameNovelModal(novel);
  };

  document.getElementById('btn-detail-batch-translate').onclick = () => {
    startBatchTranslation(novel.id);
  };

  document.getElementById('btn-detail-add-chapter').onclick = () => {
    openAddChapterModal(novel.id);
  };

  document.getElementById('btn-detail-export-package').onclick = () => {
    exportNovelPackage(novel.id);
  };

  document.getElementById('btn-detail-export-pdf').onclick = () => {
    openMobileExportPdfModal(novel.id);
  };

  document.getElementById('btn-detail-export-novel').onclick = () => {
    exportNovelAsTxt(novel.id);
  };

  document.getElementById('btn-detail-delete-novel').onclick = () => {
    openInAppDialog('Noveli Sil', `"${novel.title}" novelini ve tüm kayıtlı bölümlerini silmek istediğinizden emin misiniz?`, 'Sil', async () => {
      await dbDelete('novels', novel.id);
      showToast('Novel kütüphaneden silindi');
      await loadLibrary();
      switchTab('view-library');
    });
  };

  // Load and render chapter list
  await loadAndRenderDetailChapters(novel);

  switchTab('view-detail');
}

async function loadAndRenderDetailChapters(novel) {
  let chapters = Array.isArray(novel.chapters) ? [...novel.chapters] : [];
  if (chapters.length === 0) {
    const total = Number(novel.total_chapters || 0);
    if (total > 0) {
      chapters = Array.from({ length: total }, (_, i) => ({
        chapter_num: i + 1,
        title: `Bölüm ${i + 1}`,
        is_downloaded: i < (novel.downloaded_chapters || 0),
        is_translated: i < (novel.translated_chapters || 0)
      }));
      novel.chapters = chapters;
    } else {
      novel.chapters = [];
    }
  } else {
    chapters = chapters.map((c, i) => ({
      ...c,
      chapter_num: c.chapter_num || c.num || (i + 1),
      title: c.title || `Bölüm ${c.chapter_num || c.num || (i + 1)}`
    }));
    novel.chapters = chapters;
  }
  APP_STATE.selectedNovelChapters = chapters;
  updateDetailHeaderStats(novel);
  renderDetailChapters();
}

function renderDetailChapters() {
  const container = document.getElementById('detail-chapter-list');
  if (!container) return;

  let list = [...APP_STATE.selectedNovelChapters];

  // Search Filter
  const q = (document.getElementById('ch-filter-input')?.value || '').toLowerCase().trim();
  if (q) {
    list = list.filter(ch => (ch.title || '').toLowerCase().includes(q) || String(ch.chapter_num) === q);
  }

  // Filter Pill
  if (APP_STATE.chFilterMode === 'translated') {
    list = list.filter(ch => ch.is_translated);
  } else if (APP_STATE.chFilterMode === 'unread') {
    const lastRead = APP_STATE.selectedNovel.last_read_ch || 0;
    list = list.filter(ch => ch.chapter_num > lastRead);
  }

  // Sort Order
  if (!APP_STATE.chSortAsc) {
    list.reverse();
  }

  if (list.length === 0) {
    const msg = APP_STATE.selectedNovelChapters.length === 0
      ? 'Henüz bölüm eklenmedi. Yukarıdaki "Bölüm Ekle" butonuyla ilk bölümü ekleyebilirsiniz.'
      : 'Filtreye uygun bölüm yok.';
    container.innerHTML = `<p style="text-align:center; padding:20px; color:var(--text-dim);">${msg}</p>`;
    return;
  }

  container.innerHTML = list.map(ch => `
    <div class="chapter-row" onclick="openReader('${APP_STATE.selectedNovel.id}', ${ch.chapter_num})">
      <div class="ch-row-left">
        <span class="ch-row-title">${ch.title || `Bölüm ${ch.chapter_num}`}</span>
        <span class="ch-row-sub">Bölüm ${ch.chapter_num}</span>
      </div>
      <div class="ch-row-right">
        ${ch.is_translated ? '<span class="badge-tr">TR</span>' : ''}
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="9 18 15 12 9 6"></polyline>
        </svg>
      </div>
    </div>
  `).join('');
}

/* ==========================================================================
   IMMERSIVE READER ENGINE
   ========================================================================== */
async function syncSelectedNovelForReader(novel) {
  if (!novel) return;
  APP_STATE.selectedNovel = novel;
  let chapters = Array.isArray(novel.chapters) ? [...novel.chapters] : [];
  if (chapters.length === 0) {
    try {
      const allChs = await dbGetAll('chapters');
      const novelChs = allChs
        .filter(c => c.novel_id === novel.id)
        .sort((a, b) => (a.chapter_num || 0) - (b.chapter_num || 0));
      if (novelChs.length > 0) {
        chapters = novelChs.map(c => ({
          chapter_num: c.chapter_num,
          title: c.title || `Bölüm ${c.chapter_num}`,
          is_downloaded: true,
          is_translated: !!c.is_translated
        }));
      } else if ((novel.total_chapters || 0) > 0) {
        chapters = Array.from({ length: novel.total_chapters }, (_, i) => ({
          chapter_num: i + 1,
          title: `Bölüm ${i + 1}`,
          is_downloaded: i < (novel.downloaded_chapters || 0),
          is_translated: i < (novel.translated_chapters || 0)
        }));
      }
    } catch (e) {}
  } else {
    chapters = chapters.map((c, i) => ({
      ...c,
      chapter_num: c.chapter_num || c.num || (i + 1),
      title: c.title || `Bölüm ${c.chapter_num || c.num || (i + 1)}`
    }));
  }
  APP_STATE.selectedNovelChapters = chapters;
}

function parseDesktopChapterResponse(novelId, chapterNum, srvData, fallbackOrig = null) {
  if (!srvData || !srvData.success || !srvData.chapter) return null;
  const ch = srvData.chapter;
  const activeMode = String(srvData.active_lang_mode || 'orig').toLowerCase();
  const availLangs = Array.isArray(srvData.available_translations)
    ? srvData.available_translations.map(x => String(x || '').toLowerCase())
    : [];
  const trEmbedded = (ch.translations && (ch.translations.tr || ch.translations.TR)) || null;
  const hasTr = activeMode === 'tr' || availLangs.includes('tr') || !!(trEmbedded && Array.isArray(trEmbedded.paragraphs) && trEmbedded.paragraphs.length > 0);

  let trParas = [];
  if (activeMode === 'tr' && Array.isArray(ch.paragraphs) && ch.paragraphs.length > 0) {
    trParas = ch.paragraphs;
  } else if (trEmbedded && Array.isArray(trEmbedded.paragraphs) && trEmbedded.paragraphs.length > 0) {
    trParas = trEmbedded.paragraphs;
  }

  let origParas = [];
  if (Array.isArray(ch.orig_paragraphs) && ch.orig_paragraphs.length > 0) {
    origParas = ch.orig_paragraphs;
  } else if (Array.isArray(fallbackOrig) && fallbackOrig.length > 0) {
    origParas = fallbackOrig;
  } else if (activeMode !== 'tr' && Array.isArray(ch.paragraphs) && ch.paragraphs.length > 0) {
    origParas = ch.paragraphs;
  } else {
    origParas = trParas;
  }

  const trTitle = (activeMode === 'tr' ? ch.title : (trEmbedded && trEmbedded.title)) || '';
  const origTitle = ch.orig_title || (activeMode !== 'tr' ? ch.title : '') || `Chapter ${chapterNum}`;

  return {
    key: `${novelId}_${chapterNum}`,
    novel_id: novelId,
    chapter_num: chapterNum,
    title: trTitle || origTitle || `Bölüm ${chapterNum}`,
    orig_title: origTitle,
    paragraphs: hasTr ? trParas : [],
    orig_paragraphs: origParas,
    is_translated: hasTr && trParas.length > 0
  };
}

async function openReader(novelId, chapterNum) {
  let novel = APP_STATE.novels.find(n => n.id === novelId);
  if (!novel) novel = await dbGet('novels', novelId);
  if (!novel) novel = APP_STATE.selectedNovel;
  if (!novel) return;

  await syncSelectedNovelForReader(novel);

  APP_STATE.currentReading.novelId = novelId;
  APP_STATE.currentReading.novelTitle = novel.title;
  APP_STATE.currentReading.chapterNum = chapterNum;

  switchTab('view-reader');

  document.getElementById('reader-top-title').textContent = `Bölüm ${chapterNum}`;
  document.getElementById('reader-top-novel').textContent = novel.title;
  document.getElementById('reader-chapter-title').textContent = `Bölüm ${chapterNum} Yükleniyor...`;
  document.getElementById('reader-text-article').innerHTML = `
    <p style="color:var(--text-muted); text-align:center; padding: 40px 0;">
      Metin yükleniyor...
    </p>
  `;

  // Fetch chapter from IndexedDB
  const chKey = `${novelId}_${chapterNum}`;
  let chData = await dbGet('chapters', chKey);

  // LAN server fallback if chapter is not cached
  if (!chData && APP_STATE.settings.serverUrl) {
    try {
      const srvData = await callDesktopApi(
        APP_STATE.settings.serverUrl,
        'get_chapter_content',
        [novelId, chapterNum, 'tr', true],
        {},
        8000
      );
      let fallbackOrig = null;
      if (srvData && srvData.success && srvData.chapter && !Array.isArray(srvData.chapter.orig_paragraphs) && srvData.active_lang_mode === 'tr') {
        try {
          const origResp = await callDesktopApi(
            APP_STATE.settings.serverUrl,
            'get_chapter_content',
            [novelId, chapterNum, 'orig', true],
            {},
            6000
          );
          if (origResp && origResp.success && origResp.chapter && Array.isArray(origResp.chapter.paragraphs)) {
            fallbackOrig = origResp.chapter.paragraphs;
          }
        } catch (oe) {}
      }
      const parsed = parseDesktopChapterResponse(novelId, chapterNum, srvData, fallbackOrig);
      if (parsed) {
        chData = parsed;
        await dbPut('chapters', chData);
      }
    } catch (e) {
      console.warn('LAN chapter fetch fallback:', e);
    }
  }

  if (!chData) {
    chData = {
      key: chKey,
      novel_id: novelId,
      chapter_num: chapterNum,
      title: `Bölüm ${chapterNum}`,
      orig_title: `Chapter ${chapterNum}`,
      paragraphs: [],
      orig_paragraphs: [
        `Bu bölüm henüz indirilmedi.`,
        `Yukarıdaki "Yeniden Çevir" butonuna dokunarak doğrudan Gemini AI ile Türkçeye çevirebilir veya masaüstü LAN senkronizasyonu ile indirebilirsiniz.`
      ],
      is_translated: false
    };
  }

  APP_STATE.currentReading.chapterTitle = chData.title || `Bölüm ${chapterNum}`;
  APP_STATE.currentReading.transParagraphs = chData.is_translated ? (chData.paragraphs || []) : [];
  APP_STATE.currentReading.origParagraphs = (chData.orig_paragraphs && chData.orig_paragraphs.length > 0)
    ? chData.orig_paragraphs
    : (chData.paragraphs || []);
  APP_STATE.currentReading.totalChapters = Math.max(
    novel.total_chapters || 0,
    (APP_STATE.selectedNovelChapters || []).length,
    chapterNum
  );
  APP_STATE.currentReading.prevNum = chapterNum > 1 ? chapterNum - 1 : null;
  APP_STATE.currentReading.nextNum = chapterNum < APP_STATE.currentReading.totalChapters ? chapterNum + 1 : null;

  renderChapterArticle();
  saveReadingProgress(novelId, chapterNum, 0);
}

function renderChapterArticle(preserveRatio = null) {
  const cr = APP_STATE.currentReading;
  const isTr = cr.lang === 'tr';
  const rawParas = (isTr && cr.transParagraphs.length > 0) ? cr.transParagraphs : cr.origParagraphs;
  const paras = reflowBrokenSentences(rawParas);
  cr.activeParagraphs = paras;

  document.getElementById('reader-chapter-title').textContent = cr.chapterTitle;
  document.getElementById('reader-top-title').textContent = cr.chapterTitle;
  document.getElementById('reader-lang-tag').textContent = isTr ? 'TR' : 'ORJ';

  const totalWords = paras.join(' ').split(/\s+/).filter(Boolean).length;
  const estMinutes = Math.max(1, Math.round(totalWords / 180));
  document.getElementById('reader-word-count').textContent = `${totalWords} kelime`;
  document.getElementById('reader-reading-time').textContent = `~${estMinutes} dk okuma`;

  const article = document.getElementById('reader-text-article');
  article.innerHTML = paras.map((p, idx) => `<p data-idx="${idx}">${escapeHtml(p)}</p>`).join('');

  // AI Banner toggle
  const aiBanner = document.getElementById('reader-ai-banner');
  if (isTr && cr.transParagraphs.length > 0) {
    aiBanner.classList.remove('hidden');
    document.getElementById('reader-active-engine-badge').textContent = '🤖 Gemini AI';
  } else {
    aiBanner.classList.add('hidden');
    document.getElementById('reader-active-engine-badge').textContent = '📖 Orijinal Metin';
  }

  // End navigation buttons
  document.getElementById('btn-end-prev').style.display = cr.prevNum ? 'block' : 'none';
  document.getElementById('btn-end-next').style.display = cr.nextNum ? 'block' : 'none';

  // Progress slider
  const pct = (preserveRatio !== null && preserveRatio > 0) ? Math.round(preserveRatio * 100) : 0;
  document.getElementById('reader-prog-num').textContent = `Bölüm ${cr.chapterNum}`;
  document.getElementById('reader-prog-pct').textContent = `%${pct}`;
  document.getElementById('reader-prog-slider').value = pct;

  // Restore or reset scroll position
  const scrollEl = document.getElementById('reader-body-scroll');
  if (scrollEl) {
    if (preserveRatio !== null && preserveRatio > 0) {
      requestAnimationFrame(() => {
        const maxScroll = scrollEl.scrollHeight - scrollEl.clientHeight;
        scrollEl.scrollTop = Math.round(preserveRatio * maxScroll);
      });
    } else {
      scrollEl.scrollTop = 0;
    }
  }
}

async function saveReadingProgress(novelId, chapterNum, scrollPct = 0) {
  let novel = APP_STATE.novels.find(n => n.id === novelId);
  if (!novel) {
    novel = await dbGet('novels', novelId);
    if (novel) APP_STATE.novels.push(novel);
  }
  const safeScroll = Math.max(0, Math.min(100, Math.round(Number(scrollPct) || 0)));
  if (novel) {
    novel.last_read_ch = chapterNum;
    novel.last_read_ts = Date.now();
    novel.last_read_scroll_pct = safeScroll;
    const totalCh = Math.max(1, novel.total_chapters || (novel.chapters ? novel.chapters.length : 1));
    novel.last_read_progress = Math.min(100, Math.round((chapterNum / totalCh) * 100));
    await dbPut('novels', novel);
  }
  // Çift yönlü ilerleme senkronu (masaüstü sunucu bağlıysa sessizce arka planda bildir)
  if (APP_STATE.settings.serverUrl) {
    callDesktopApi(
      APP_STATE.settings.serverUrl,
      'save_reading_progress',
      [novelId, chapterNum, safeScroll, safeScroll >= 85],
      {},
      4000
    ).catch(() => {});
  }
}

function reflowBrokenSentences(paragraphs) {
  if (!Array.isArray(paragraphs) || paragraphs.length === 0) return paragraphs || [];
  const ENDING_PUNCTUATION_REGEX = /[.!?:;"”’'…\])\u201d\u2019]$/;
  const CH_HEAD_RE = /^(?:bölüm|chapter|kısım|part|ep(?:isode)?)\s+\d+/i;
  const JUNK_NAV_RE = /^\s*(?:prev(?:ious)?|önceki|geri|ana\s*sayfa|home|anasayfa|index)\b.*?(?:sonraki|next|ileri|prev|önceki)?\s*$/i;
  const JUNK_NAV_EXACT = [
    /^\s*(?:ana\s*sayfa|home|anasayfa|index)\s*(?:[\|/\-•«»]+\s*)?(?:(?:ch(?:apter|\.)?|bölüm)\s*\d+)?\s*(?:[\|/\-•«»]+\s*)?(?:next|sonraki|ileri|prev|önceki)?\s*$/i,
    /^\s*(?:ana\s*sayfa|home)\s+(?:bölüm|ch(?:apter)?)\s+\d+\s+(?:sonraki|next)\s*$/i,
    /^\s*(?:prev\s*chapter|next\s*chapter|önceki\s*bölüm|sonraki\s*bölüm|içindekiler|all\s*chapters|bölüm\s*listesi)\s*$/i,
    /^\s*(?:prev(?:ious)?|önceki|sonraki|next)\s*(?:ch(?:apter|\.)?|bölüm)?\s*\d*\s*(?:prev(?:ious)?|önceki|sonraki|next)?\s*$/i
  ];
  function isNavJunkLine(text) {
    const s = (text || '').trim();
    if (!s) return false;
    if (JUNK_NAV_RE.test(s)) return true;
    return JUNK_NAV_EXACT.some(rx => rx.test(s));
  }

  const out = [];
  for (const rawP of paragraphs) {
    const p = (rawP || '').trim().replace(/\s+/g, ' ');
    if (!p) continue;
    if (isNavJunkLine(p)) continue;

    if (out.length === 0) {
      out.push(p);
      continue;
    }
    const prev = out[out.length - 1];

    // Bölüm başlıklarını asla paragraflarla birleştirme
    if (CH_HEAD_RE.test(prev) || CH_HEAD_RE.test(p)) {
      out.push(p);
      continue;
    }

    const prevEnds = ENDING_PUNCTUATION_REGEX.test(prev);
    const currStartsLower = /^[a-zçğıöşüâîû0-9,;:]/.test(p);
    const isShortTail = p.split(/\s+/).length <= 2 && !/^[A-ZÇĞİÖŞÜ]/.test(p);
    if (!prevEnds && (currStartsLower || isShortTail)) {
      out[out.length - 1] = `${prev} ${p}`;
    } else {
      out.push(p);
    }
  }

  while (out.length > 0 && JUNK_NAV_RE.test(out[out.length - 1])) {
    out.pop();
  }

  return out;
}

async function callMobileGeminiTranslate(parasToTranslate, key, novelTitle = '') {
  const models = [
    APP_STATE.settings.geminiModel || 'gemini-3.5-flash',
    'gemini-3.5-flash',
    'gemini-3.6-flash',
    'gemini-3.5-flash-lite',
    'gemini-3.1-flash-lite',
    'gemini-flash-latest'
  ];
  // Remove duplicates while keeping order
  const uniqueModels = [...new Set(models.filter(Boolean))];

  const systemPrompt = `Sen usta bir web novel ve edebi kurgu çevirmenisin.
İngilizce verilen paragraf dizisini yüksek kaliteli, akıcı ve edebi bir Türkçe ile çevir.
ÖNEMLİ KURALLAR:
1. Türkçe dilbilgisine ve Öznesel-Nesnesel-Yüklem (SOV) yapısına kesinlikle uy. Yüklemi cümlenin sonuna yerleştir; devrik cümle kurma.
2. Özel karakter isimlerini (örn. Klein, Franca, Lumian, Audrey) asla Türkçeleştirme, orijinal halleriyle koru.
3. EŞYA / TILSIM KURALI: 'Charm' / '... Charm' (ör. 'Ice Mirror Charm') fiziksel nesne/tılsım olduğunda HER ZAMAN 'Tılsım' ('Buz Aynası Tılsımı') olarak çevrilmelidir; asla 'Cazibe' veya 'Çekicilik' deme.
4. İKSİR VE UNVAN BÜTÜNLÜĞÜ: '... Potion' kalıplarında iksirin adını asla yarı İngilizce bırakma ('Affliction Potion' -> 'Istırap İksiri', 'Despair Potion' -> 'Umutsuzluk İksiri'). 'Great Mother' -> 'Yüce Ana', 'Mother' -> 'Ana', 'Child of God' -> 'Tanrı'nın Çocuğu', 'Two of Cups' -> 'Kupa İkilisi' olarak çevir ve ekleri buna göre getir ('Yüce Ana'nın', 'Ana'nın').
5. CİNS İSİMLERE KESME İŞARETİYLE EK GETİRME: 'İksir'yi', 'Ayna'nin', 'Ruh'sinin' yazmak KESİNLİKLE YASAKTIR; 'İksirini', 'Aynanın', 'Ruhunun' yaz.
6. 'mind raced' ifadesini 'zihni yarıştı' diye çevirme ('zihninden binbir düşünce geçti' de). 'found himself' -> 'kendini ... buldu' yapma.
7. Çıktıyı SADECE geçerli bir JSON string dizisi ["paragraf 1", "paragraf 2", ...] olarak döndür. Kod bloğu veya açıklama ekleme.`;

  let lastErr = null;
  for (const model of uniqueModels) {
    const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${key}`;
    const body = {
      contents: [
        {
          role: 'user',
          parts: [
            { text: systemPrompt + (novelTitle ? `\nRoman: ${novelTitle}` : '') + '\n\nÇevrilecek paragraflar:\n' + JSON.stringify(parasToTranslate) }
          ]
        }
      ],
      generationConfig: {
        temperature: 0.35,
        responseMimeType: 'application/json'
      }
    };

    try {
      const resp = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      if (resp.status === 404) {
        lastErr = new Error(`Model bulunamadı: ${model}`);
        continue;
      }
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      const json = await resp.json();
      const rawText = json.candidates?.[0]?.content?.parts?.[0]?.text || '[]';
      const arr = JSON.parse(rawText.replace(/^```json\s*/i, '').replace(/```$/i, '').trim());
      if (Array.isArray(arr) && arr.length > 0) {
        return arr;
      }
    } catch (e) {
      lastErr = e;
      if (e.message && e.message.includes('404')) continue;
      // Other error, retry with fallback model
    }
  }
  throw lastErr || new Error('Gemini çeviri yanıtı alınamadı.');
}

/* ==========================================================================
   DIRECT GEMINI AI TRANSLATION ENGINE (CLIENT-SIDE)
   ========================================================================== */
async function translateCurrentChapterWithGemini() {
  const cr = APP_STATE.currentReading;
  const key = APP_STATE.settings.geminiKey;

  if (!key) {
    showToast('Lütfen Ayarlar sekmesinden Gemini API anahtarınızı girin!');
    switchTab('view-settings');
    return;
  }

  showToast('Gemini AI ile Türkçeye çevriliyor...');
  const rawParas = cr.origParagraphs.length > 0 ? cr.origParagraphs : cr.transParagraphs;
  const parasToTranslate = reflowBrokenSentences(rawParas);

  try {
    const translatedArray = await callMobileGeminiTranslate(parasToTranslate, key);

    if (Array.isArray(translatedArray) && translatedArray.length > 0) {
      cr.transParagraphs = translatedArray;
      cr.lang = 'tr';

      // Save to IndexedDB
      const chKey = `${cr.novelId}_${cr.chapterNum}`;
      let ch = await dbGet('chapters', chKey);
      if (!ch) ch = { key: chKey, novel_id: cr.novelId, chapter_num: cr.chapterNum };
      ch.paragraphs = translatedArray;
      ch.orig_paragraphs = parasToTranslate;
      ch.is_translated = true;
      await dbPut('chapters', ch);

      renderChapterArticle();
      showToast('✨ Çeviri başarıyla tamamlandı!');
    } else {
      throw new Error('Geçersiz çeviri çıktısı');
    }
  } catch (err) {
    console.error('Translation error:', err);
    showToast(`Çeviri hatası: ${err.message || 'Bilinmeyen hata'}`);
  }
}

async function startBatchTranslation(novelId) {
  const key = APP_STATE.settings.geminiKey;
  if (!key) {
    showToast('Toplu çeviri için lütfen Ayarlar sekmesine Gemini API anahtarınızı girin!');
    switchTab('view-settings');
    return;
  }
  const novel = APP_STATE.novels.find(n => n.id === novelId);
  if (!novel) return;

  const allChs = await dbGetAll('chapters');
  const novelChs = allChs.filter(c => c.novel_id === novelId && !c.is_translated && c.orig_paragraphs && c.orig_paragraphs.length > 0);
  novelChs.sort((a, b) => a.chapter_num - b.chapter_num);

  if (novelChs.length === 0) {
    showToast('Çevrilecek bekleyen bölüm bulunamadı!');
    return;
  }

  showToast(`Toplu çeviri başlatıldı: ${novelChs.length} bölüm sırayla çevrilecek...`);

  let count = 0;
  for (const ch of novelChs) {
    try {
      showToast(`Bölüm ${ch.chapter_num} çevriliyor (${count + 1}/${novelChs.length})...`);
      const paras = reflowBrokenSentences(ch.orig_paragraphs || ch.paragraphs || []);
      const trParas = await callMobileGeminiTranslate(paras, key, novel.title);
      if (trParas && trParas.length > 0) {
        ch.paragraphs = trParas;
        ch.is_translated = true;
        await dbPut('chapters', ch);
        count++;
        novel.translated_chapters = (novel.translated_chapters || 0) + 1;
        await dbPut('novels', novel);
        if (APP_STATE.selectedNovel && APP_STATE.selectedNovel.id === novel.id) {
          APP_STATE.selectedNovel = novel;
          updateDetailHeaderStats(novel);
          renderDetailChapters();
        }
      }
    } catch (e) {
      console.warn(`Bölüm ${ch.chapter_num} çevrilemeyen hata:`, e);
    }
  }
  showToast(`✅ Toplu çeviri tamamlandı! (${count} bölüm çevrildi)`);
  await loadLibrary();
}

/* ==========================================================================
   KAVRAM SÖZLÜĞÜ (GLOSSARY ENGINE)
   ========================================================================== */
async function openGlossaryModal(novelId) {
  const novel = APP_STATE.novels.find(n => n.id === novelId) || APP_STATE.selectedNovel;
  document.getElementById('glossary-novel-name').textContent = novel ? novel.title : '';

  let glossData = await dbGet('glossaries', novelId);
  if (!glossData) {
    glossData = { novel_id: novelId, terms: {} };
    await dbPut('glossaries', glossData);
  }

  renderGlossaryTermsList(novelId, glossData.terms);
  document.getElementById('modal-glossary-backdrop').classList.remove('hidden');

  document.getElementById('btn-add-glossary-term').onclick = async () => {
    const k = document.getElementById('input-glossary-key').value.trim();
    const v = document.getElementById('input-glossary-val').value.trim();
    if (!k) return;
    glossData.terms[k] = v || k;
    await dbPut('glossaries', glossData);
    document.getElementById('input-glossary-key').value = '';
    document.getElementById('input-glossary-val').value = '';
    renderGlossaryTermsList(novelId, glossData.terms);
    showToast(`'${k}' terimi sözlüğe eklendi`);
  };
}

function renderGlossaryTermsList(novelId, terms) {
  const container = document.getElementById('glossary-terms-list');
  const entries = Object.entries(terms || {});
  if (entries.length === 0) {
    container.innerHTML = `<p style="text-align:center; padding: 24px; color:var(--text-dim);">Henüz sözlük kaydı bulunmuyor.</p>`;
    return;
  }

  container.innerHTML = entries.map(([key, val]) => `
    <div class="glossary-item-row">
      <div>
        <span class="term-key">${escapeHtml(key)}</span> → 
        <span class="term-val">${escapeHtml(val)}</span>
      </div>
      <button class="icon-btn-sm" onclick="deleteGlossaryTerm('${novelId}', '${escapeHtml(key)}')">✕</button>
    </div>
  `).join('');
}

async function deleteGlossaryTerm(novelId, termKey) {
  let glossData = await dbGet('glossaries', novelId);
  if (glossData && glossData.terms && glossData.terms[termKey]) {
    delete glossData.terms[termKey];
    await dbPut('glossaries', glossData);
    renderGlossaryTermsList(novelId, glossData.terms);
    showToast(`'${termKey}' sözlükten silindi`);
  }
}

/* ==========================================================================
   WEBNOVEL URL PROBE & DOWNLOADER
   ========================================================================== */
function isValidHttpUrl(raw) {
  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false;
    const host = (parsed.hostname || '').trim();
    return Boolean(host && (host.includes('.') || host === 'localhost'));
  } catch (e) {
    return false;
  }
}

async function handleProbeUrl() {
  const url = document.getElementById('probe-url-input').value.trim();
  const resultWrap = document.getElementById('probe-result-wrap');
  if (!url) {
    showToast('Lütfen geçerli bir WebNovel linki girin!');
    return;
  }
  if (!isValidHttpUrl(url)) {
    if (resultWrap) resultWrap.classList.add('hidden');
    showToast('❌ Geçersiz URL! Adres http:// veya https:// ile başlamalıdır.');
    return;
  }

  showToast('WebNovel taranıyor, lütfen bekleyin...');

  try {
    const srv = (APP_STATE.settings.serverUrl || '').replace(/\/+$/, '');
    const slug = url.split('/').filter(Boolean).pop() || 'yeni-novel';
    const formattedTitle = slug.replace(/[-_]/g, ' ').replace(/\b\w/g, l => l.toUpperCase());

    let probed = null;
    if (srv) {
      try {
        const data = await callDesktopApi(srv, 'probe_novel_url', [url], {}, 15000);
        if (data && data.success && data.novel) {
          probed = {
            id: data.novel.id || slug.toLowerCase(),
            title: data.novel.title || formattedTitle,
            author: data.novel.author || 'Web Novel',
            cover: data.novel.cover_url && data.novel.cover_url.startsWith('http')
              ? `${srv}/proxy_cover?url=${encodeURIComponent(data.novel.cover_url)}`
              : (data.novel.cover_url || 'icon-512.png'),
            chapters: (data.novel.chapters || []).map((c, i) => ({
              chapter_num: c.num || (i + 1),
              title: c.title || `Bölüm ${c.num || (i + 1)}`,
              url: c.url || ''
            }))
          };
        }
      } catch (err) {
        console.warn('LAN server probe failed, falling back to client fetch:', err);
      }
    }

    if (!probed) {
      // Standalone Mobile client-side HTML probe via proxy
      let rawHtml = '';
      try {
        const proxyResp = await fetch(`https://api.allorigins.win/raw?url=${encodeURIComponent(url)}`);
        if (proxyResp.ok) rawHtml = await proxyResp.text();
      } catch (e) {}

      if (rawHtml) {
        const doc = new DOMParser().parseFromString(rawHtml, 'text/html');
        const titleCand = doc.querySelector('h1, h2.title, .novel-title')?.textContent?.trim() || formattedTitle;
        const authorCand = doc.querySelector('.author, .novel-author, a[href*="author"]')?.textContent?.trim() || 'Web Novel';
        const coverCand = doc.querySelector('img.novel-cover, .book-cover img, .cover img')?.src || 'icon-512.png';
        const chLinks = Array.from(doc.querySelectorAll('a[href*="chapter"], a[href*="bolum"]'));
        const chs = [];
        let num = 1;
        for (const a of chLinks) {
          const t = a.textContent.trim();
          if (t && chs.length < 500) {
            chs.push({ chapter_num: num++, title: t, url: a.href });
          }
        }
        if (chs.length > 0) {
          probed = {
            id: slug.toLowerCase(),
            title: titleCand,
            author: authorCand,
            cover: coverCand,
            chapters: chs
          };
        }
      }
    }

    if (!probed || !Array.isArray(probed.chapters) || probed.chapters.length === 0) {
      APP_STATE.probedNovel = null;
      if (resultWrap) resultWrap.classList.add('hidden');
      showToast('❌ Bu adresten bölüm alınamadı. URL veya ağ/sunucu bağlantısını kontrol edin.');
      return;
    }

    APP_STATE.probedNovel = probed;

    document.getElementById('probe-title').textContent = probed.title;
    document.getElementById('probe-author').textContent = probed.author;
    document.getElementById('probe-cover').src = probed.cover;
    document.getElementById('probe-ch-count').textContent = `${probed.chapters.length} Bölüm Bulundu`;

    // Render chapter checkboxes
    APP_STATE.probedSelected = new Set(probed.chapters.map(c => c.chapter_num));
    renderProbeChapters();

    if (resultWrap) resultWrap.classList.remove('hidden');
    showToast(`Tarama tamamlandı: ${probed.chapters.length} bölüm bulundu!`);
  } catch (err) {
    if (resultWrap) resultWrap.classList.add('hidden');
    showToast(`Tarama hatası: ${err.message}`);
  }
}

async function handleSearchNovelsOnline() {
  const query = document.getElementById('probe-search-input')?.value.trim();
  if (!query) {
    showToast('Aramak istediğiniz novel adını yazın!');
    return;
  }
  const btn = document.getElementById('btn-do-search-online');
  if (btn) btn.disabled = true;
  showToast('🔍 Noveller aranıyor...');

  try {
    let results = [];
    const srv = (APP_STATE.settings.serverUrl || '').replace(/\/+$/, '');
    if (srv) {
      try {
        const data = await callDesktopApi(srv, 'search_novels_online', [query], {}, 15000);
        if (data && data.success && Array.isArray(data.results)) {
          results = data.results;
        }
      } catch (e) {}
    }

    const starterCurated = [
      { title: 'Shadow Slave', author: 'Guiltythree', url: 'https://novgo.net/shadow-slave.html', cover_url: 'icon-512.png', source: 'Revs' },
      { title: 'Lord of the Mysteries', author: 'Cuttlefish That Loves Diving', url: 'https://novgo.net/lord-of-the-mysteries.html', cover_url: 'icon-512.png', source: 'Revs' },
      { title: 'Reverend Insanity', author: 'Gu Zhen Ren', url: 'https://novgo.net/reverend-insanity.html', cover_url: 'icon-512.png', source: 'Revs' },
      { title: 'Solo Leveling (Only I Level Up)', author: 'Chugong', url: 'https://novgo.net/only-i-level-up-solo-leveling.html', cover_url: 'icon-512.png', source: 'Revs' }
    ];
    for (const item of starterCurated) {
      if (item.title.toLowerCase().includes(query.toLowerCase()) && !results.some(r => r.title.toLowerCase() === item.title.toLowerCase())) {
        results.unshift(item);
      }
    }

    const box = document.getElementById('mobile-search-results-box');
    const grid = document.getElementById('mobile-search-results-grid');
    const badge = document.getElementById('mobile-search-count-badge');

    if (results.length > 0) {
      box.classList.remove('hidden');
      if (badge) badge.textContent = `${results.length} Eser`;
      grid.innerHTML = results.map(r => {
        const cov = r.cover_url && r.cover_url.startsWith('http') && srv
          ? `${srv}/proxy_cover?url=${encodeURIComponent(r.cover_url)}`
          : (r.cover_url || 'icon-512.png');
        return `
        <div class="search-novel-card" data-url="${escapeHtml(r.url)}">
          <div class="snc-cover-wrap">
            <img src="${escapeHtml(cov)}" class="snc-cover-img" alt="${escapeHtml(r.title)}" onerror="this.src='icon-512.png';" loading="lazy">
            <div class="snc-source-pill">${escapeHtml(r.source || 'Web')}</div>
          </div>
          <div class="snc-body">
            <div class="snc-title">${escapeHtml(r.title)}</div>
            <div class="snc-author">${escapeHtml(r.author || 'Bilinmiyor')}</div>
            <button class="btn btn-primary snc-action-btn">Bölümleri Getir</button>
          </div>
        </div>`;
      }).join('');

      grid.querySelectorAll('.search-novel-card').forEach(card => {
        card.onclick = () => {
          const u = card.getAttribute('data-url');
          if (u) {
            document.getElementById('probe-url-input').value = u;
            handleProbeUrl();
          }
        };
      });
    } else {
      showToast('Novel bulunamadı, doğrudan web adresini yapıştırabilirsiniz.');
    }
  } catch (err) {
    showToast(`Arama hatası: ${err.message}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

function renderProbeChapters() {
  const container = document.getElementById('probe-chapters-list');
  container.innerHTML = APP_STATE.probedNovel.chapters.map(ch => `
    <label class="probe-ch-item">
      <input type="checkbox" data-num="${ch.chapter_num}" ${APP_STATE.probedSelected.has(ch.chapter_num) ? 'checked' : ''} onchange="toggleProbeSelect(${ch.chapter_num}, this.checked)">
      <span>${ch.title}</span>
    </label>
  `).join('');
}

function toggleProbeSelect(chNum, checked) {
  if (checked) APP_STATE.probedSelected.add(chNum);
  else APP_STATE.probedSelected.delete(chNum);
}

async function handleDownloadProbedNovel() {
  if (!APP_STATE.probedNovel || APP_STATE.probedSelected.size === 0) {
    showToast('Lütfen en az bir bölüm seçin!');
    return;
  }

  const srv = (APP_STATE.settings.serverUrl || '').replace(/\/+$/, '');
  const selectedNums = Array.from(APP_STATE.probedSelected).sort((a,b)=>a-b);
  showToast(`"${APP_STATE.probedNovel.title}" (${selectedNums.length} bölüm) indiriliyor...`);

  const novel = {
    id: APP_STATE.probedNovel.id,
    title: APP_STATE.probedNovel.title,
    author: APP_STATE.probedNovel.author,
    cover: APP_STATE.probedNovel.cover,
    description: 'Web sitelerinden taranarak mobil kütüphaneye indirilmiştir.',
    total_chapters: selectedNums.length,
    downloaded_chapters: selectedNums.length,
    translated_chapters: 0,
    tags: ['WebNovel', 'İndirilen'],
    last_read_ch: 0,
    last_read_ts: 0,
    chapters: selectedNums.map(num => ({
      chapter_num: num,
      title: `Bölüm ${num}`,
      is_downloaded: true,
      is_translated: false
    }))
  };

  await dbPut('novels', novel);

  for (const num of selectedNums) {
    let chTitle = `Bölüm ${num}`;
    let origParas = [];

    const probedCh = (APP_STATE.probedNovel.chapters || []).find(c => c.chapter_num === num);
    if (probedCh) chTitle = probedCh.title || chTitle;

    // 1. Try server LAN API if connected
    if (srv) {
      try {
        const data = await callDesktopApi(srv, 'get_chapter_content', [novel.id, num, 'orig', true], {}, 10000);
        if (data && data.success && data.chapter) {
          origParas = data.chapter.paragraphs || [];
          chTitle = data.chapter.title || chTitle;
        }
      } catch (e) {}
    }

    if (!origParas || origParas.length === 0) {
      origParas = [
        `Bu bölüm web üzerinden indirilmiştir.`,
        `Okuyucu ekranından 'Yeniden Çevir' butonuna dokunarak Gemini AI ile anında Türkçeye çevirebilirsiniz.`
      ];
    }

    await dbPut('chapters', {
      key: `${novel.id}_${num}`,
      novel_id: novel.id,
      chapter_num: num,
      title: chTitle,
      orig_title: probedCh?.title || `Chapter ${num}`,
      paragraphs: origParas,
      orig_paragraphs: origParas,
      is_translated: false
    });
  }

  showToast(`"${novel.title}" kütüphanenize eklendi!`);
  await loadLibrary();
  switchTab('view-library');
}

/* ==========================================================================
   CUSTOM NOVEL & TXT IMPORT ENGINE
   ========================================================================== */
function openAddNovelModal() {
  document.getElementById('modal-custom-novel-backdrop').classList.remove('hidden');
}

async function handleSaveManualNovel() {
  const title = document.getElementById('input-custom-title').value.trim();
  const author = document.getElementById('input-custom-author').value.trim() || 'Bilinmiyor';
  const desc = document.getElementById('input-custom-desc').value.trim();

  if (!title) {
    showToast('Lütfen novel başlığını yazın!');
    return;
  }

  const novelId = 'custom_' + Date.now();
  const novel = {
    id: novelId,
    title: title,
    author: author,
    description: desc,
    cover: 'icon-512.png',
    total_chapters: 0,
    downloaded_chapters: 0,
    translated_chapters: 0,
    is_custom: true,
    tags: ['Özel Eser'],
    last_read_ch: 0,
    last_read_ts: 0,
    chapters: []
  };

  await dbPut('novels', novel);
  document.getElementById('modal-custom-novel-backdrop').classList.add('hidden');
  showToast(`"${title}" noveli oluşturuldu!`);
  await loadLibrary();
  openNovelDetail(novelId);
}

function handleTxtFileSelected(file) {
  if (!file) return;
  document.getElementById('txt-file-name').textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
  document.getElementById('selected-txt-info').classList.remove('hidden');

  document.getElementById('btn-start-txt-import').onclick = async () => {
    showToast('TXT dosyası okunuyor ve bölümler ayrıştırılıyor...');
    const reader = new FileReader();
    reader.onload = async (e) => {
      const fullText = e.target.result;
      const lines = fullText.split(/\r?\n/);
      
      const novelTitle = file.name.replace(/\.txt$/i, '');
      const novelId = 'txt_' + Date.now();
      
      // Auto-detect chapters
      const chRegex = /^(?:Bölüm|Chapter|Volume|Kısım|Part)\s+(\d+)[:\s]*(.*)$/i;
      const chapters = [];
      let curCh = null;

      for (const line of lines) {
        const m = line.trim().match(chRegex);
        if (m) {
          if (curCh) chapters.push(curCh);
          const chNum = parseInt(m[1], 10);
          curCh = {
            num: chNum,
            title: line.trim(),
            paras: []
          };
        } else if (curCh && line.trim()) {
          curCh.paras.push(line.trim());
        }
      }
      if (curCh) chapters.push(curCh);

      // If no chapters detected, chunk by 50 paragraphs
      if (chapters.length === 0) {
        const paras = lines.map(l => l.trim()).filter(Boolean);
        const chunkSize = 40;
        for (let i = 0; i < paras.length; i += chunkSize) {
          const chNum = Math.floor(i / chunkSize) + 1;
          chapters.push({
            num: chNum,
            title: `Bölüm ${chNum}`,
            paras: paras.slice(i, i + chunkSize)
          });
        }
      }

      const novel = {
        id: novelId,
        title: novelTitle,
        author: 'TXT Dosyası',
        description: `${file.name} dosyasından içe aktarıldı.`,
        cover: 'icon-512.png',
        total_chapters: chapters.length,
        downloaded_chapters: chapters.length,
        translated_chapters: 0,
        is_custom: true,
        tags: ['TXT İçe Aktarım'],
        last_read_ch: 0,
        last_read_ts: 0,
        chapters: chapters.map(c => ({
          chapter_num: c.num,
          title: c.title,
          is_downloaded: true,
          is_translated: false
        }))
      };

      await dbPut('novels', novel);

      for (const c of chapters) {
        await dbPut('chapters', {
          key: `${novelId}_${c.num}`,
          novel_id: novelId,
          chapter_num: c.num,
          title: c.title,
          paragraphs: c.paras,
          orig_paragraphs: c.paras,
          is_translated: false
        });
      }

      document.getElementById('modal-custom-novel-backdrop').classList.add('hidden');
      showToast(`Tebrikler! ${chapters.length} bölüm başarıyla içeri aktarıldı.`);
      await loadLibrary();
      openNovelDetail(novelId);
    };
    reader.readAsText(file);
  };
}

/* ==========================================================================
   CUSTOM CHAPTER ADDITION
   ========================================================================== */
function openAddChapterModal(novelId) {
  document.getElementById('modal-add-chapter-backdrop').classList.remove('hidden');
  document.getElementById('btn-save-new-ch').onclick = async () => {
    const title = document.getElementById('input-new-ch-title').value.trim();
    const content = document.getElementById('input-new-ch-content').value.trim();
    if (!title || !content) {
      showToast('Lütfen başlık ve metin girin!');
      return;
    }

    const novel = APP_STATE.selectedNovel;
    if (!Array.isArray(novel.chapters)) novel.chapters = [];
    const newNum = novel.chapters.length + 1;
    const paras = content.split(/\r?\n+/).map(p => p.trim()).filter(Boolean);

    const chObj = {
      key: `${novel.id}_${newNum}`,
      novel_id: novel.id,
      chapter_num: newNum,
      title: title,
      paragraphs: [],
      orig_paragraphs: paras,
      is_translated: false
    };

    await dbPut('chapters', chObj);

    novel.chapters.push({
      chapter_num: newNum,
      title: title,
      is_downloaded: true,
      is_translated: false
    });
    novel.total_chapters = novel.chapters.length;
    novel.downloaded_chapters = novel.chapters.filter(c => c.is_downloaded !== false).length;
    await dbPut('novels', novel);

    document.getElementById('modal-add-chapter-backdrop').classList.add('hidden');
    document.getElementById('input-new-ch-title').value = '';
    document.getElementById('input-new-ch-content').value = '';
    showToast(`Bölüm ${newNum} başarıyla eklendi!`);
    updateDetailHeaderStats(novel);
    loadAndRenderDetailChapters(novel);
  };
}

/* ==========================================================================
   EXPORT NOVEL AS TXT / EPUB
   ========================================================================== */
async function exportNovelAsTxt(novelId) {
  const novel = APP_STATE.selectedNovel;
  showToast('Metin hazırlanıyor, lütfen bekleyin...');

  let output = `${novel.title}\nYazar: ${novel.author || 'Bilinmiyor'}\n\n====================\n\n`;

  const total = novel.chapters ? novel.chapters.length : 5;
  for (let i = 1; i <= Math.min(total, 50); i++) {
    const ch = await dbGet('chapters', `${novel.id}_${i}`);
    if (ch) {
      output += `\n\n--- ${ch.title} ---\n\n`;
      const paras = ch.paragraphs || ch.orig_paragraphs || [];
      output += paras.join('\n\n');
    }
  }

  const blob = new Blob([output], { type: 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${novel.title.replace(/[^a-zA-Z0-9\-_]/g, '_')}.txt`;
  a.click();
  showToast('TXT dosyası indirildi!');
}

/* ==========================================================================
   PDF IMPORT ENGINE
   ========================================================================== */
let _selectedPdfFile = null;
function handlePdfFileSelected(file) {
  if (!file) return;
  _selectedPdfFile = file;
  document.getElementById('pdf-file-name').textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
  document.getElementById('selected-pdf-info').classList.remove('hidden');
}

async function startPdfImport() {
  const file = _selectedPdfFile;
  if (!file) return;
  if (!window.pdfjsLib) {
    showToast('PDF kütüphanesi hazır değil.');
    return;
  }
  showToast('📄 PDF okunuyor ve metinler ayrıştırılıyor...');
  try {
    pdfjsLib.GlobalWorkerOptions.workerSrc = 'lib/pdf.worker.min.js';
    const arrayBuffer = await file.arrayBuffer();
    const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
    const numPages = pdf.numPages;

    let fullLines = [];
    for (let i = 1; i <= numPages; i++) {
      const page = await pdf.getPage(i);
      const textContent = await page.getTextContent();
      const pageStrs = textContent.items.map(it => (it.str || '').trim()).filter(Boolean);
      fullLines.push(...pageStrs);
    }

    if (fullLines.length === 0) {
      showToast('❌ PDF içinde metin bulunamadı (taranmış görsel olabilir).');
      return;
    }

    // Clean text and reconstruct flowed paragraphs
    let unifiedText = fullLines.join('\n').normalize('NFC');
    unifiedText = unifiedText.replace(/[\u00ad\ufeff\u200b]/g, '');
    unifiedText = unifiedText.replace(/[\u00a0\u2009\u202f]/g, ' ');
    unifiedText = unifiedText.replace(/([a-zA-ZğüşıöçĞÜŞİÖÇIİ])[-—]\s*\n\s*([a-zA-ZğüşıöçĞÜŞİÖÇIİ])/g, '$1$2');
    unifiedText = unifiedText.replace(/\b([a-zA-ZğüşıöçĞÜŞİÖÇIİ]{3,})\s*\n\s*(nın|nin|nun|nün|dan|den|tan|ten|ye|ya|e|a|lar|ler|da|de|ta|te|riye|mıştı|mişti|muştu|müştü|acaktı|ecekti)\b/gi, '$1$2');
    unifiedText = unifiedText.replace(/\bBö\s+lüm\b/gi, 'Bölüm');
    unifiedText = unifiedText.replace(/\biçe\s+riye\b/gi, 'içeriye');
    unifiedText = unifiedText.replace(/\bol\s+acaktı\b/gi, 'olacaktı');
    unifiedText = unifiedText.replace(/\bdedek\s+tif\b/gi, 'dedektif');
    unifiedText = unifiedText.replace(/\başılanmı\s+ştı\b/gi, 'aşılanmıştı');
    unifiedText = unifiedText.replace(/\bhavası\s+nın\b/gi, 'havasının');
    unifiedText = unifiedText.replace(/\bdeğiJ\b/g, 'değil');
    unifiedText = unifiedText.replace(/\bPoirot'\s+ya\b/g, "Poirot'ya");
    unifiedText = unifiedText.replace(/\s+([.,!?:;])/g, '$1');

    const novelTitle = file.name.replace(/\.pdf$/i, '');
    const novelId = 'pdf_' + Date.now();
    const chRegex = /^(?:(?:Bölüm|Chapter|Volume|Kısım|Part|Bö\s*lüm)\s*(\d+)|\d+\.\s*(?:Bölüm|Chapter)|(?:(?:BİRiNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ)\s+(?:KISIM|BÖLÜM)))[:\s]*(.*)$/im;
    
    // Split into chapter sections
    const rawBlocks = unifiedText.split(/\n\s*\n+/);
    const cleanedParas = [];
    for (const b of rawBlocks) {
      const bLines = b.split('\n').map(l => l.trim()).filter(Boolean);
      const filtered = bLines.filter(l => !/^\d+(\s+\d+)*$/.test(l));
      let cur = [];
      for (const line of filtered) {
        if (/^[«"“'—\-]/.test(line) && cur.length > 0) {
          cleanedParas.push(cur.join(' ').replace(/\s{2,}/g, ' ').trim());
          cur = [line];
        } else {
          cur.push(line);
        }
      }
      if (cur.length > 0) {
        cleanedParas.push(cur.join(' ').replace(/\s{2,}/g, ' ').trim());
      }
    }

    const chapters = [];
    let curCh = null;

    for (const p of cleanedParas) {
      const m = p.match(chRegex);
      if (m) {
        if (curCh && curCh.paras.length > 0) chapters.push(curCh);
        curCh = {
          num: m[1] ? parseInt(m[1], 10) : (chapters.length + 1),
          title: p,
          paras: []
        };
      } else if (curCh) {
        curCh.paras.push(p);
      }
    }
    if (curCh && curCh.paras.length > 0) chapters.push(curCh);

    if (chapters.length === 0) {
      const chunkSize = 25;
      for (let i = 0; i < cleanedParas.length; i += chunkSize) {
        const chNum = Math.floor(i / chunkSize) + 1;
        chapters.push({
          num: chNum,
          title: `Bölüm ${chNum}`,
          paras: cleanedParas.slice(i, i + chunkSize)
        });
      }
    }

    const novel = {
      id: novelId,
      title: novelTitle,
      author: 'PDF Kitap',
      description: `${file.name} PDF dosyasından aktarıldı (${numPages} sayfa).`,
      cover: 'icon-512.png',
      total_chapters: chapters.length,
      downloaded_chapters: chapters.length,
      translated_chapters: 0,
      is_custom: true,
      tags: ['PDF İçe Aktarım'],
      last_read_ch: 0,
      last_read_ts: 0,
      chapters: chapters.map(c => ({
        chapter_num: c.num,
        title: c.title,
        is_downloaded: true,
        is_translated: false
      }))
    };

    await dbPut('novels', novel);
    for (const c of chapters) {
      await dbPut('chapters', {
        key: `${novelId}_${c.num}`,
        novel_id: novelId,
        chapter_num: c.num,
        title: c.title,
        paragraphs: c.paras,
        orig_paragraphs: c.paras,
        is_translated: false
      });
    }

    document.getElementById('modal-custom-novel-backdrop').classList.add('hidden');
    showToast(`✅ "${novelTitle}" (${chapters.length} bölüm) PDF'ten başarıyla aktarıldı!`);
    await loadLibrary();
    openNovelDetail(novelId);
  } catch (err) {
    console.error('PDF error:', err);
    showToast(`❌ PDF okunurken hata: ${err.message || err}`);
  }
}

/* ==========================================================================
   REVSPACK (CROSS-DEVICE PACKAGE) IMPORT & EXPORT ENGINE
   ========================================================================== */
let _selectedPackageFile = null;
function handlePackageFileSelected(file) {
  if (!file) return;
  _selectedPackageFile = file;
  document.getElementById('package-file-name').textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;
  document.getElementById('selected-package-info').classList.remove('hidden');
}

async function startPackageImport() {
  const file = _selectedPackageFile;
  if (!file) return;
  if (!window.JSZip) {
    showToast('Zip kütüphanesi hazır değil.');
    return;
  }
  showToast('📦 Novel paketi açılıyor ve veriler yükleniyor...');
  try {
    const zip = await JSZip.loadAsync(file);
    let metaFile = zip.file('novel_meta.json');
    if (!metaFile) {
      const metaKeys = Object.keys(zip.files).filter(k => k.endsWith('novel_meta.json'));
      if (metaKeys.length > 0) metaFile = zip.file(metaKeys[0]);
    }
    if (!metaFile) {
      showToast('❌ Geçersiz paket: novel_meta.json bulunamadı.');
      return;
    }

    const metaRaw = await metaFile.async('text');
    const meta = JSON.parse(metaRaw);
    const novelId = meta.id || 'pack_' + Date.now();
    const novelTitle = meta.title || 'İçe Aktarılan Novel';

    // Glossary
    let glossFile = zip.file('glossary.json') || zip.file(Object.keys(zip.files).find(k => k.endsWith('glossary.json')));
    if (glossFile) {
      try {
        const glossRaw = await glossFile.async('text');
        const glossData = JSON.parse(glossRaw);
        await dbPut('glossaries', { novel_id: novelId, terms: glossData.terms || glossData || {} });
      } catch (ge) {}
    }

    // Cover Extraction
    let coverUrl = meta.cover_url || 'icon-512.png';
    const coverFile = zip.file('cover.jpg') || zip.file('cover.jpeg') || zip.file('cover.png') || zip.file('cover.webp') || zip.file(Object.keys(zip.files).find(k => /(?:^|\/)cover\.(?:jpg|jpeg|png|webp)$/i.test(k)));
    if (coverFile) {
      try {
        const ext = coverFile.name.split('.').pop().toLowerCase();
        const mime = ext === 'png' ? 'image/png' : ext === 'webp' ? 'image/webp' : 'image/jpeg';
        const b64 = await coverFile.async('base64');
        coverUrl = `data:${mime};base64,` + b64;
      } catch (ce) {}
    }

    // Chapters (Supports desktop ch_0001.json, mobile chapter_1.json, and variations)
    const chMap = {};
    for (const filePath of Object.keys(zip.files)) {
      if (zip.files[filePath].dir) continue;
      // Skip translations here
      if (/(?:_TR|_tr|_EN|_en)\.json$/i.test(filePath)) continue;
      
      const m = filePath.match(/(?:^|\/)(?:chapters\/)?(?:ch_|chapter_)?(?:0*)(\d+)\.json$/i);
      if (m) {
        const chNum = parseInt(m[1], 10);
        try {
          const chRaw = await zip.file(filePath).async('text');
          const chData = JSON.parse(chRaw);
          const trs = chData.translations || {};
          const trObj = trs.tr || trs.TR;
          const trParas = (trObj && Array.isArray(trObj.paragraphs) && trObj.paragraphs.length > 0) ? trObj.paragraphs : null;
          const trTitle = (trObj && trObj.title) ? trObj.title : '';

          chMap[chNum] = {
            chapter_num: chNum,
            title: trTitle || chData.title || `Bölüm ${chNum}`,
            orig_title: chData.title || `Chapter ${chNum}`,
            orig_paragraphs: chData.paragraphs || chData.orig_paragraphs || [],
            paragraphs: trParas || [],
            is_translated: !!trParas
          };
        } catch (ce) {}
      }
    }

    // Check for explicit Turkish translation files (_TR.json)
    const trFiles = Object.keys(zip.files).filter(k => /(?:^|\/)(?:chapters\/)?(?:ch_|chapter_)?(?:0*)(\d+)_(?:TR|tr)\.json$/i.test(k));
    for (const trPath of trFiles) {
      const match = trPath.match(/(?:ch_|chapter_)?(?:0*)(\d+)_(?:TR|tr)\.json$/i);
      if (!match) continue;
      const chNum = parseInt(match[1], 10);
      try {
        const trRaw = await zip.file(trPath).async('text');
        const trData = JSON.parse(trRaw);
        const trParas = trData.paragraphs || trData.content || [];
        if (Array.isArray(trParas) && trParas.length > 0) {
          if (!chMap[chNum]) {
            chMap[chNum] = {
              chapter_num: chNum,
              title: trData.title || `Bölüm ${chNum}`,
              orig_title: `Chapter ${chNum}`,
              orig_paragraphs: [],
              paragraphs: trParas,
              is_translated: true
            };
          } else {
            chMap[chNum].paragraphs = trParas;
            if (trData.title) chMap[chNum].title = trData.title;
            chMap[chNum].is_translated = true;
          }
        }
      } catch (te) {}
    }

    const sortedNums = Object.keys(chMap).map(Number).sort((a, b) => a - b);
    let translatedCount = 0;
    for (const num of sortedNums) {
      const item = chMap[num];
      const hasTr = !!item.is_translated && Array.isArray(item.paragraphs) && item.paragraphs.length > 0;
      if (hasTr) translatedCount++;
      await dbPut('chapters', {
        key: `${novelId}_${num}`,
        novel_id: novelId,
        chapter_num: num,
        title: item.title,
        orig_title: item.orig_title || item.title,
        orig_paragraphs: item.orig_paragraphs || [],
        paragraphs: hasTr ? item.paragraphs : [],
        is_translated: hasTr
      });
    }

    const novel = {
      id: novelId,
      title: novelTitle,
      author: meta.author || 'Bilinmiyor',
      description: meta.synopsis || meta.description || `${file.name} paketinden içe aktarıldı.`,
      cover: coverUrl || meta.cover_url || 'icon-512.png',
      total_chapters: sortedNums.length,
      downloaded_chapters: sortedNums.length,
      translated_chapters: translatedCount,
      is_custom: true,
      tags: meta.category ? [meta.category] : ['RevsPack'],
      last_read_ch: 0,
      last_read_ts: 0,
      chapters: sortedNums.map(n => ({
        chapter_num: n,
        title: chMap[n].title,
        is_downloaded: true,
        is_translated: !!chMap[n].is_translated
      }))
    };

    await dbPut('novels', novel);
    document.getElementById('modal-custom-novel-backdrop').classList.add('hidden');
    showToast(`✅ "${novelTitle}" paketi (${sortedNums.length} bölüm, ${translatedCount} çeviri) aktarıldı!`);
    await loadLibrary();
    openNovelDetail(novelId);
  } catch (err) {
    console.error('Package error:', err);
    showToast(`❌ Paket yükleme hatası: ${err.message || err}`);
  }
}

async function exportNovelPackage(novelId) {
  const novel = APP_STATE.selectedNovel || (await dbGet('novels', novelId));
  if (!novel) return;
  if (!window.JSZip) {
    showToast('Zip kütüphanesi hazır değil.');
    return;
  }
  showToast('📦 Novel paketi (.revspack) hazırlanıyor...');
  try {
    const zip = new JSZip();
    const meta = {
      id: novel.id,
      title: novel.title,
      author: novel.author || 'Bilinmiyor',
      synopsis: novel.description || '',
      category: (novel.tags && novel.tags[0]) || 'Okunuyor',
      total_chapters: novel.total_chapters || (novel.chapters ? novel.chapters.length : 0),
      last_read_chapter: novel.last_read_ch || 1,
      cover_url: novel.cover || ''
    };

    // Cover image export into zip
    if (novel.cover && novel.cover.startsWith('data:image/')) {
      const match = novel.cover.match(/^data:image\/([a-zA-Z0-9]+);base64,(.+)$/);
      if (match) {
        const ext = match[1] === 'jpeg' ? 'jpg' : match[1];
        zip.file(`cover.${ext}`, match[2], { base64: true });
        meta.cover_file = `cover.${ext}`;
      }
    } else if (novel.cover && novel.cover.startsWith('http')) {
      try {
        const resp = await fetch(novel.cover);
        if (resp.ok) {
          const blob = await resp.blob();
          const ext = blob.type.includes('png') ? 'png' : blob.type.includes('webp') ? 'webp' : 'jpg';
          zip.file(`cover.${ext}`, blob);
          meta.cover_file = `cover.${ext}`;
        }
      } catch (e) {
        console.warn('Could not fetch remote cover for export:', e);
      }
    }

    zip.file('novel_meta.json', JSON.stringify(meta, null, 2));

    const gloss = await dbGet('glossaries', novelId);
    zip.file('glossary.json', JSON.stringify((gloss && (gloss.terms || gloss)) || {}, null, 2));

    const chaptersFolder = zip.folder('chapters');
    const chList = novel.chapters || [];
    const total = chList.length || novel.total_chapters || 0;
    const chaptersIndex = [];

    for (let i = 1; i <= total; i++) {
      const ch = await dbGet('chapters', `${novel.id}_${i}`);
      if (ch) {
        chaptersIndex.push({ chapter_num: i, title: ch.title, downloaded: true });
        const origData = {
          chapter_num: i,
          title: ch.title,
          paragraphs: ch.orig_paragraphs || ch.paragraphs || []
        };
        const padNum = String(i).padStart(4, '0');
        chaptersFolder.file(`ch_${padNum}.json`, JSON.stringify(origData, null, 2));
        chaptersFolder.file(`chapter_${i}.json`, JSON.stringify(origData, null, 2));

        if (ch.paragraphs && ch.paragraphs.length > 0 && ch.is_translated) {
          const trData = {
            chapter_num: i,
            title: ch.title,
            paragraphs: ch.paragraphs
          };
          chaptersFolder.file(`ch_${padNum}_TR.json`, JSON.stringify(trData, null, 2));
          chaptersFolder.file(`chapter_${i}_TR.json`, JSON.stringify(trData, null, 2));
        }
      }
    }
    zip.file('chapters_index.json', JSON.stringify(chaptersIndex, null, 2));

    const content = await zip.generateAsync({ type: 'blob' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(content);
    a.download = `${(novel.title || 'novel').replace(/[^a-zA-Z0-9\-_]/g, '_')}.revspack`;
    a.click();
    showToast(`✅ Novel paketi başarıyla indirildi: ${a.download}`);
  } catch (err) {
    console.error('Export pack error:', err);
    showToast(`❌ Paket oluşturulamadı: ${err.message || err}`);
  }
}

/* ==========================================================================
   MOBILE PDF EXPORT ENGINE
   ========================================================================== */
function openMobileExportPdfModal(novelId) {
  document.getElementById('modal-export-pdf-backdrop').classList.remove('hidden');
}

async function doExportMobilePdf(novelId) {
  const novel = APP_STATE.selectedNovel || (await dbGet('novels', novelId));
  if (!novel) return;
  const langOpt = document.querySelector('input[name="mobile-pdf-lang-opt"]:checked')?.value || 'tr';
  document.getElementById('modal-export-pdf-backdrop').classList.add('hidden');
  showToast('📄 PDF e-kitap hazırlanıyor...');

  try {
    const total = novel.chapters ? novel.chapters.length : 20;
    let chaptersHtml = '';

    for (let i = 1; i <= Math.min(total, 150); i++) {
      const ch = await dbGet('chapters', `${novel.id}_${i}`);
      if (!ch) continue;
      chaptersHtml += `<div class="chapter-page"><h2>${ch.title}</h2>`;

      if (langOpt === 'tr') {
        const paras = ch.paragraphs || ch.orig_paragraphs || [];
        for (const p of paras) chaptersHtml += `<p>${p}</p>`;
      } else if (langOpt === 'orig') {
        const paras = ch.orig_paragraphs || ch.paragraphs || [];
        for (const p of paras) chaptersHtml += `<p>${p}</p>`;
      } else {
        const origs = ch.orig_paragraphs || [];
        const trans = ch.paragraphs || [];
        const maxLen = Math.max(origs.length, trans.length);
        for (let j = 0; j < maxLen; j++) {
          if (origs[j]) chaptersHtml += `<p class="orig">${origs[j]}</p>`;
          if (trans[j]) chaptersHtml += `<p class="trans">${trans[j]}</p>`;
        }
      }
      chaptersHtml += `</div>`;
    }

    const fullHtml = `<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <title>${novel.title}</title>
  <style>
    @page { margin: 20mm 15mm; size: A4; }
    body { font-family: 'Merriweather', Georgia, serif; font-size: 13pt; line-height: 1.7; color: #111; background: #fff; margin: 0; padding: 20px; }
    .cover { text-align: center; page-break-after: always; padding-top: 120px; }
    .cover h1 { font-size: 28pt; margin-bottom: 20px; color: #222; }
    .cover h3 { font-size: 16pt; color: #666; font-weight: normal; }
    .chapter-page { page-break-before: always; margin-top: 30px; }
    .chapter-page h2 { font-size: 18pt; margin-bottom: 25px; border-bottom: 1px solid #ccc; padding-bottom: 8px; color: #333; }
    p { margin-bottom: 14px; text-align: justify; text-indent: 1.5em; }
    p.orig { color: #555; font-style: italic; margin-bottom: 4px; text-indent: 0; }
    p.trans { color: #111; font-weight: 500; margin-bottom: 18px; text-indent: 0; }
  </style>
</head>
<body>
  <div class="cover">
    <h1>${novel.title}</h1>
    <h3>${novel.author || 'Bilinmiyor'}</h3>
    <p style="margin-top:40px;color:#888;font-size:11pt;">RevsNovel ile oluşturuldu</p>
  </div>
  ${chaptersHtml}
  <script>
    window.onload = function() { window.print(); };
  </script>
</body>
</html>`;

    const blob = new Blob([fullHtml], { type: 'text/html;charset=utf-8' });
    const printWin = window.open(URL.createObjectURL(blob), '_blank');
    if (!printWin) {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `${novel.title.replace(/[^a-zA-Z0-9\-_]/g, '_')}_${langOpt}.html`;
      a.click();
      showToast('E-Kitap HTML/PDF dosyası indirildi!');
    } else {
      showToast('✅ PDF yazdırma penceresi açıldı!');
    }
  } catch (err) {
    console.error('PDF export error:', err);
    showToast(`❌ PDF hatası: ${err.message || err}`);
  }
}

/* ==========================================================================
   RENAME NOVEL ENGINE
   ========================================================================== */
let _renamingNovel = null;
function openRenameNovelModal(novel) {
  _renamingNovel = novel;
  document.getElementById('input-rename-title').value = novel.title || '';
  document.getElementById('input-rename-author').value = novel.author || '';
  document.getElementById('input-rename-category').value = (novel.tags && novel.tags[0]) || 'Okunuyor';
  document.getElementById('input-rename-desc').value = novel.description || '';
  document.getElementById('modal-rename-novel-backdrop').classList.remove('hidden');
}

async function saveRenameNovel() {
  if (!_renamingNovel) return;
  const newTitle = document.getElementById('input-rename-title').value.trim();
  const newAuthor = document.getElementById('input-rename-author').value.trim();
  const newCategory = document.getElementById('input-rename-category').value.trim();
  const newDesc = document.getElementById('input-rename-desc').value.trim();

  if (!newTitle) {
    showToast('Kitap başlığı boş bırakılamaz!');
    return;
  }

  _renamingNovel.title = newTitle;
  if (newAuthor) _renamingNovel.author = newAuthor;
  if (newCategory) _renamingNovel.tags = [newCategory];
  _renamingNovel.description = newDesc;

  await dbPut('novels', _renamingNovel);
  document.getElementById('modal-rename-novel-backdrop').classList.add('hidden');
  showToast('✅ Kitap bilgileri başarıyla güncellendi!');
  await loadLibrary();
  openNovelDetail(_renamingNovel.id);
}


/* ==========================================================================
   TEXT-TO-SPEECH (TTS) AUDIO ENGINE
   ========================================================================== */
let _ttsCurrentParaIdx = 0;
let _ttsIsPlaying = false;

function toggleTTS() {
  if (_ttsIsPlaying) {
    stopTTS();
  } else {
    startTTS(0);
  }
}

function stopTTS() {
  if ('speechSynthesis' in window) {
    try { window.speechSynthesis.cancel(); } catch (e) {}
  }
  _ttsIsPlaying = false;
  document.querySelectorAll('.reader-text-article p.active-tts-para').forEach(el => el.classList.remove('active-tts-para'));
  const btn = document.getElementById('btn-reader-tts');
  if (btn) {
    btn.style.color = '';
    btn.style.background = '';
  }
}

function startTTS(fromIdx = 0) {
  if (!('speechSynthesis' in window)) {
    showToast('Cihazınızda sesli okuma motoru (TTS) bulunamadı.');
    return;
  }
  const paras = APP_STATE.currentReading.activeParagraphs || [];
  if (paras.length === 0) {
    showToast('Okunacak paragraf metni yok.');
    return;
  }

  try { window.speechSynthesis.cancel(); } catch (e) {}
  _ttsIsPlaying = true;
  _ttsCurrentParaIdx = Math.max(0, fromIdx);

  const btn = document.getElementById('btn-reader-tts');
  if (btn) {
    btn.style.color = 'var(--accent)';
    btn.style.background = 'rgba(139, 92, 246, 0.25)';
  }

  showToast('🔊 Sesli okuma başlatıldı (Durdurmak için butona dokunun)');
  speakNextParagraph();
}

function speakNextParagraph() {
  if (!_ttsIsPlaying) return;
  const paras = APP_STATE.currentReading.activeParagraphs || [];
  if (_ttsCurrentParaIdx >= paras.length) {
    stopTTS();
    showToast('Bölüm sesli okuması tamamlandı.');
    if (APP_STATE.currentReading.nextNum) {
      openReader(APP_STATE.currentReading.novelId, APP_STATE.currentReading.nextNum);
      setTimeout(() => startTTS(0), 750);
    }
    return;
  }

  document.querySelectorAll('.reader-text-article p').forEach((el, idx) => {
    if (idx === _ttsCurrentParaIdx) {
      el.classList.add('active-tts-para');
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    } else {
      el.classList.remove('active-tts-para');
    }
  });

  const textToSpeak = paras[_ttsCurrentParaIdx];
  if (!textToSpeak || !textToSpeak.trim()) {
    _ttsCurrentParaIdx++;
    speakNextParagraph();
    return;
  }

  const utter = new SpeechSynthesisUtterance(textToSpeak);
  const isTr = (APP_STATE.currentReading.lang === 'tr');
  utter.lang = isTr ? 'tr-TR' : 'en-US';
  utter.rate = 1.0;
  utter.pitch = 1.0;

  utter.onend = () => {
    if (_ttsIsPlaying) {
      _ttsCurrentParaIdx++;
      speakNextParagraph();
    }
  };

  utter.onerror = (e) => {
    console.warn('TTS error:', e);
    if (_ttsIsPlaying) {
      _ttsCurrentParaIdx++;
      setTimeout(speakNextParagraph, 200);
    }
  };

  window.speechSynthesis.speak(utter);
}

window.toggleTTS = toggleTTS;
window.stopTTS = stopTTS;

/* ==========================================================================
   READER CHAPTER DRAWER (SHEET) ENGINE
   ========================================================================== */
function openReaderChaptersSheet() {
  const sheet = document.getElementById('reader-chapters-sheet-backdrop');
  if (!sheet) return;
  const novel = APP_STATE.selectedNovel;
  const titleEl = document.getElementById('reader-sheet-novel-title');
  if (titleEl) titleEl.textContent = novel ? novel.title : '';
  renderReaderSheetChapters();
  sheet.classList.remove('hidden');

  setTimeout(() => {
    const curEl = sheet.querySelector('.chapter-row.active-reading');
    if (curEl) curEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, 100);
}

function renderReaderSheetChapters(query = '') {
  const container = document.getElementById('reader-sheet-chapters-list');
  if (!container) return;
  const chapters = APP_STATE.selectedNovelChapters || [];
  const curNum = APP_STATE.currentReading.chapterNum;
  const q = query.toLowerCase().trim();

  let filtered = chapters;
  if (q) {
    filtered = filtered.filter(ch => (ch.title || '').toLowerCase().includes(q) || String(ch.chapter_num) === q);
  }

  if (filtered.length === 0) {
    container.innerHTML = `<p style="text-align:center; padding: 24px; color:var(--text-dim);">Eşleşen bölüm bulunamadı.</p>`;
    return;
  }

  container.innerHTML = filtered.map(ch => `
    <div class="chapter-row ${ch.chapter_num === curNum ? 'active-reading' : ''}" onclick="selectChapterFromSheet(${ch.chapter_num})">
      <div class="ch-row-left">
        <span class="ch-row-title">${escapeHtml(ch.title || `Bölüm ${ch.chapter_num}`)}</span>
        <span class="ch-row-sub">Bölüm ${ch.chapter_num} ${ch.chapter_num === curNum ? '• (Şu an okunan)' : ''}</span>
      </div>
      <div class="ch-row-right">
        ${ch.is_translated ? '<span class="badge-tr">TR</span>' : ''}
        ${ch.chapter_num === curNum ? '📖' : ''}
      </div>
    </div>
  `).join('');
}

function selectChapterFromSheet(chNum) {
  document.getElementById('reader-chapters-sheet-backdrop').classList.add('hidden');
  openReader(APP_STATE.currentReading.novelId, chNum);
}
window.selectChapterFromSheet = selectChapterFromSheet;

/* ==========================================================================
   DESKTOP LAN SERVER SYNC ENGINE
   ========================================================================== */
async function syncChaptersBatchFromServer(rawUrl, novelId, chapterEntries, concurrency = 4) {
  const targets = (chapterEntries || []).filter(c => c.is_downloaded !== false);
  let syncedChapters = 0;
  let idx = 0;

  async function worker() {
    while (idx < targets.length) {
      const curIdx = idx++;
      const ch = targets[curIdx];
      const chNum = ch.chapter_num || ch.num;
      if (!chNum) continue;
      try {
        const srvData = await callDesktopApi(rawUrl, 'get_chapter_content', [novelId, chNum, 'tr', true], {}, 8000);
        let fallbackOrig = null;
        if (srvData && srvData.success && srvData.chapter && !Array.isArray(srvData.chapter.orig_paragraphs) && srvData.active_lang_mode === 'tr') {
          try {
            const origResp = await callDesktopApi(rawUrl, 'get_chapter_content', [novelId, chNum, 'orig', true], {}, 6000);
            if (origResp && origResp.success && origResp.chapter && Array.isArray(origResp.chapter.paragraphs)) {
              fallbackOrig = origResp.chapter.paragraphs;
            }
          } catch (oe) {}
        }
        const parsed = parseDesktopChapterResponse(novelId, chNum, srvData, fallbackOrig);
        if (parsed) {
          await dbPut('chapters', parsed);
          if (parsed.is_translated && parsed.title) {
            ch.title = parsed.title;
            ch.is_translated = true;
          }
          syncedChapters++;
        }
      } catch (e) {}
    }
  }

  const workers = Array.from({ length: Math.min(concurrency, Math.max(1, targets.length)) }, () => worker());
  await Promise.all(workers);
  return syncedChapters;
}

async function connectAndSyncLanServer() {
  const urlInput = document.getElementById('input-server-url');
  let rawUrl = (urlInput ? urlInput.value.trim() : '') || APP_STATE.settings.serverUrl;
  if (!rawUrl) {
    showToast('Lütfen masaüstü sunucu adresini girin (Örn: http://192.168.1.15:8088)');
    return;
  }

  if (!rawUrl.startsWith('http://') && !rawUrl.startsWith('https://')) {
    rawUrl = 'http://' + rawUrl;
  }
  rawUrl = rawUrl.replace(/\/+$/, '');

  const badge = document.getElementById('conn-badge');
  if (badge) {
    badge.textContent = '🟡 Bağlanılıyor...';
    badge.style.color = '#fbbf24';
    badge.style.borderColor = 'rgba(251, 191, 36, 0.4)';
  }
  showToast('Masaüstü sunucusuna bağlanılıyor...');

  try {
    const healthResp = await fetchWithTimeout(`${rawUrl}/health`, {}, 4000);
    if (!healthResp.ok) throw new Error('Sunucu yanıt vermedi');

    APP_STATE.settings.serverUrl = rawUrl;
    localStorage.setItem('revs_server_url', rawUrl);
    if (urlInput) urlInput.value = rawUrl;

    const libData = await callDesktopApi(rawUrl, 'get_library', [true], {}, 10000);
    const srvNovels = (libData && libData.novels) || [];
    let importedCount = 0;
    let totalCachedChapters = 0;

    for (const sn of srvNovels) {
      let coverVal = 'icon-512.png';
      if (sn.local_cover) {
        coverVal = `${rawUrl}/cover?path=${encodeURIComponent(sn.local_cover)}`;
      }

      const existing = await dbGet('novels', sn.id);
      const desktopTs = sn.last_read_ts ? Math.round(sn.last_read_ts * 1000) : 0;
      const keepLocalRead = existing && (existing.last_read_ts || 0) > desktopTs && (existing.last_read_ch || 0) > 0;

      const novelObj = {
        id: sn.id,
        title: sn.title,
        author: sn.author || 'Bilinmiyor',
        description: sn.synopsis || sn.description || 'Masaüstü kütüphanesinden senkronize edildi.',
        cover: coverVal,
        total_chapters: sn.total_chapters || 0,
        downloaded_chapters: sn.downloaded_count || sn.total_chapters || 0,
        translated_chapters: Number(sn.translated_count || 0),
        tags: sn.genres || (sn.category ? [sn.category] : ['Masaüstü']),
        last_read_ch: keepLocalRead ? existing.last_read_ch : (sn.last_read_chapter || 0),
        last_read_ts: keepLocalRead ? existing.last_read_ts : desktopTs,
        last_read_progress: keepLocalRead ? (existing.last_read_progress || 0) : 0,
        chapters: []
      };

      // 1. Fetch novel details & chapter index (handles both { novel: { chapters } } and { chapters })
      try {
        const detailData = await callDesktopApi(rawUrl, 'get_novel_details', [sn.id], {}, 8000);
        const rawChapters = (detailData && detailData.novel && Array.isArray(detailData.novel.chapters))
          ? detailData.novel.chapters
          : (detailData && Array.isArray(detailData.chapters) ? detailData.chapters : []);
        if (rawChapters.length > 0) {
          novelObj.chapters = rawChapters.map((c, idx) => {
            const cNum = c.chapter_num || c.num || (idx + 1);
            const langs = Array.isArray(c.saved_langs) ? c.saved_langs.map(x => String(x || '').toLowerCase()) : [];
            const isTr = !!c.is_translated || langs.includes('tr');
            const trTitleClean = (c.title_tr || '').replace(/\s*\[TR\]\s*$/i, '').trim();
            return {
              chapter_num: cNum,
              title: (isTr && trTitleClean) ? trTitleClean : (c.title || `Bölüm ${cNum}`),
              is_downloaded: c.downloaded !== false,
              is_translated: isTr
            };
          });
          novelObj.total_chapters = novelObj.chapters.length;
          novelObj.downloaded_chapters = novelObj.chapters.filter(c => c.is_downloaded).length;
          const computedTr = novelObj.chapters.filter(c => c.is_translated).length;
          novelObj.translated_chapters = Math.max(novelObj.translated_chapters, computedTr);
        }
      } catch (de) {
        console.warn('LAN detail sync error:', sn.id, de);
      }

      // 2. Fetch novel glossary
      try {
        const glossData = await callDesktopApi(rawUrl, 'get_novel_glossary', [sn.id], {}, 6000);
        const termsObj = (glossData && glossData.glossary && typeof glossData.glossary === 'object')
          ? glossData.glossary
          : {};
        if (Object.keys(termsObj).length > 0) {
          await dbPut('glossaries', { novel_id: sn.id, terms: termsObj });
        }
      } catch (ge) {
        console.warn('LAN glossary sync error:', sn.id, ge);
      }

      // 3. Cache chapters ([TR] + [EN]) for offline reading in bounded concurrent batches
      if (novelObj.chapters.length > 0) {
        const cachedN = await syncChaptersBatchFromServer(rawUrl, sn.id, novelObj.chapters, 4);
        totalCachedChapters += cachedN;
        const trAfter = novelObj.chapters.filter(c => c.is_translated).length;
        novelObj.translated_chapters = Math.max(novelObj.translated_chapters, trAfter);
      }

      if (novelObj.last_read_ch > 0 && novelObj.total_chapters > 0) {
        novelObj.last_read_progress = Math.min(100, Math.round((novelObj.last_read_ch / novelObj.total_chapters) * 100));
      }

      await dbPut('novels', novelObj);
      importedCount++;
    }

    if (badge) {
      badge.textContent = `🟢 Masaüstü Bağlı (${importedCount} Eser)`;
      badge.style.color = '#4ade80';
      badge.style.borderColor = 'rgba(74, 222, 128, 0.4)';
    }

    showToast(`✅ Masaüstüne bağlanıldı! ${importedCount} novel, ${totalCachedChapters} bölüm aktarıldı.`);
    await loadLibrary();
  } catch (err) {
    console.error('LAN sync error:', err);
    if (badge) {
      badge.textContent = '🔴 Bağlantı Yok';
      badge.style.color = '#f87171';
      badge.style.borderColor = 'rgba(248, 113, 113, 0.4)';
    }
    showToast('❌ Bağlantı kurulamadı: Wi-Fi ağını ve masaüstü sunucusunu kontrol edin.');
  }
}
window.connectAndSyncLanServer = connectAndSyncLanServer;

/* ==========================================================================
   BOOKMARKS ENGINE
   ========================================================================== */
async function toggleCurrentParagraphBookmark() {
  const cr = APP_STATE.currentReading;
  const quote = cr.activeParagraphs[0] || 'Bölüm başlangıcı';

  const bm = {
    novel_id: cr.novelId,
    novel_title: cr.novelTitle,
    chapter_num: cr.chapterNum,
    chapter_title: cr.chapterTitle,
    quote: quote.slice(0, 140) + '...',
    date: new Date().toLocaleDateString('tr-TR')
  };

  await dbPut('bookmarks', bm);
  showToast('🔖 Yer imi başarıyla kaydedildi!');
}

async function renderBookmarks() {
  const listEl = document.getElementById('bookmarks-list');
  const countEl = document.getElementById('bookmarks-count-badge');
  const bms = await dbGetAll('bookmarks');

  if (countEl) countEl.textContent = `${bms.length} İmi`;

  if (!listEl) return;
  if (bms.length === 0) {
    listEl.innerHTML = `<p style="text-align:center; padding: 48px; color:var(--text-dim);">Henüz yer imi eklemediniz. Okuma ekranındaki yer imi ikonuna dokunarak kaydedebilirsiniz.</p>`;
    return;
  }

  listEl.innerHTML = bms.map(b => `
    <div class="bookmark-card">
      <div class="bookmark-header">
        <span class="bookmark-novel-title">${escapeHtml(b.novel_title)} • Bölüm ${b.chapter_num}</span>
        <span class="bookmark-date">${b.date}</span>
      </div>
      <div class="bookmark-quote">"${escapeHtml(b.quote)}"</div>
      <div class="bookmark-actions">
        <button class="btn btn-sm btn-outline" onclick="deleteBookmark(${b.id})">Sil</button>
        <button class="btn btn-sm btn-primary" onclick="openReader('${b.novel_id}', ${b.chapter_num})">Kaldığım Yere Git</button>
      </div>
    </div>
  `).join('');
}

async function deleteBookmark(id) {
  await dbDelete('bookmarks', id);
  showToast('Yer imi silindi');
  renderBookmarks();
}

/* ==========================================================================
   TOUCH GESTURES & AUTO-SCROLL
   ========================================================================== */
function isInteractiveReaderTarget(target) {
  if (!target || !target.closest) return false;
  return !!target.closest('button, a, input, select, textarea, .reader-end-nav, .reader-ai-banner, .reader-chrome-top, .reader-chrome-bottom');
}

function setupTouchAndGestures() {
  const scrollEl = document.getElementById('reader-body-scroll');
  if (!scrollEl) return;

  let touchStartX = 0;
  let touchStartY = 0;
  let touchStartTime = 0;
  let lastTouchToggleTs = 0;

  scrollEl.addEventListener('touchstart', (e) => {
    if (e.touches.length === 1) {
      touchStartX = e.touches[0].clientX;
      touchStartY = e.touches[0].clientY;
      touchStartTime = Date.now();
      if (APP_STATE.autoScroll.running) stopAutoScroll();
    }
  }, { passive: true });

  scrollEl.addEventListener('touchend', (e) => {
    if (e.changedTouches.length === 1) {
      if (isInteractiveReaderTarget(e.target)) return;

      const deltaX = e.changedTouches[0].clientX - touchStartX;
      const deltaY = e.changedTouches[0].clientY - touchStartY;
      const elapsed = Date.now() - touchStartTime;

      // Single tap anywhere on the reading area toggles Full Focus Mode (Tam Odak Modu)
      if (Math.abs(deltaX) < 16 && Math.abs(deltaY) < 16 && elapsed < 380) {
        const sel = window.getSelection ? window.getSelection().toString().trim() : '';
        if (!sel) {
          lastTouchToggleTs = Date.now();
          toggleReaderChrome();
          return;
        }
      }

      // Horizontal Swipe: Next / Prev Chapter
      if (Math.abs(deltaX) > 85 && Math.abs(deltaY) < 55 && elapsed < 400) {
        if (deltaX < 0 && APP_STATE.currentReading.nextNum) {
          showToast('Sonraki bölüme geçiliyor...');
          openReader(APP_STATE.currentReading.novelId, APP_STATE.currentReading.nextNum);
        } else if (deltaX > 0 && APP_STATE.currentReading.prevNum) {
          showToast('Önceki bölüme geçiliyor...');
          openReader(APP_STATE.currentReading.novelId, APP_STATE.currentReading.prevNum);
        }
      }
    }
  });

  // Fallback click handler for WebView / desktop single tap anywhere on reading area
  scrollEl.addEventListener('click', (e) => {
    if (Date.now() - lastTouchToggleTs < 480) return;
    if (isInteractiveReaderTarget(e.target)) return;
    const sel = window.getSelection ? window.getSelection().toString().trim() : '';
    if (sel) return;
    toggleReaderChrome();
  });

  // Scroll Percentage Tracker (with debounced progress persistence)
  let _scrollSyncTimer = null;
  scrollEl.addEventListener('scroll', () => {
    const maxScroll = scrollEl.scrollHeight - scrollEl.clientHeight;
    if (maxScroll > 0) {
      const pct = Math.round((scrollEl.scrollTop / maxScroll) * 100);
      document.getElementById('reader-prog-pct').textContent = `%${pct}`;
      document.getElementById('reader-prog-slider').value = pct;
      if (_scrollSyncTimer) clearTimeout(_scrollSyncTimer);
      _scrollSyncTimer = setTimeout(() => {
        if (APP_STATE.currentReading.novelId) {
          saveReadingProgress(APP_STATE.currentReading.novelId, APP_STATE.currentReading.chapterNum, pct);
        }
      }, 600);
    }
  }, { passive: true });
}

function setReaderFocusMode(focusOn) {
  APP_STATE.chromeVisible = !focusOn;
  const topChrome = document.getElementById('reader-chrome-top');
  const bottomChrome = document.getElementById('reader-chrome-bottom');
  document.body.classList.toggle('reader-focus-mode', !!focusOn);
  if (topChrome) topChrome.classList.toggle('hidden-chrome', !!focusOn);
  if (bottomChrome) bottomChrome.classList.toggle('hidden-chrome', !!focusOn);
}

function toggleReaderChrome() {
  setReaderFocusMode(APP_STATE.chromeVisible);
}

function toggleAutoScroll() {
  if (APP_STATE.autoScroll.running) {
    stopAutoScroll();
  } else {
    startAutoScroll();
  }
}

function startAutoScroll() {
  const scrollEl = document.getElementById('reader-body-scroll');
  if (!scrollEl) return;
  APP_STATE.autoScroll.running = true;
  showToast('Otomatik kaydırma başlatıldı (Durdurmak için ekrana dokunun)');

  const speed = APP_STATE.readerSettings.autoScrollSpeed || 3;
  const step = Math.max(1, Math.round(speed / 2));

  APP_STATE.autoScroll.timer = setInterval(() => {
    scrollEl.scrollTop += step;
    if (scrollEl.scrollTop + scrollEl.clientHeight >= scrollEl.scrollHeight - 5) {
      stopAutoScroll();
      showToast('Bölüm sonuna gelindi');
    }
  }, 35);
}

function stopAutoScroll() {
  if (APP_STATE.autoScroll.timer) {
    clearInterval(APP_STATE.autoScroll.timer);
    APP_STATE.autoScroll.timer = null;
  }
  APP_STATE.autoScroll.running = false;
}

/* ==========================================================================
   READER SETTINGS & THEMES
   ========================================================================== */
function applyReaderSettings() {
  const { theme, fontSize, lineHeight, fontFamily, autoScrollSpeed } = APP_STATE.readerSettings;
  const paraSpacing = APP_STATE.readerSettings.paraSpacing !== undefined ? APP_STATE.readerSettings.paraSpacing : 0.55;

  document.body.classList.remove('theme-purple', 'theme-amoled', 'theme-sepia', 'theme-light');
  document.body.classList.add(`theme-${theme}`);
  if (APP_STATE.activeTab === 'view-reader') {
    document.body.classList.add('in-reader-mode');
    document.body.classList.toggle('reader-focus-mode', !APP_STATE.chromeVisible);
  }

  // Update system status/navigation bar meta theme-color dynamically
  const themeColorMap = {
    amoled: '#000000',
    purple: '#0B0814',
    sepia: '#fbf0d9',
    light: '#f8f9fa'
  };
  const metaTheme = document.querySelector('meta[name="theme-color"]');
  if (metaTheme) {
    metaTheme.setAttribute('content', themeColorMap[theme] || '#000000');
  }

  // Sync active state on theme buttons in both Reader Sheet and Settings tab
  document.querySelectorAll('.mini-theme-btn, .theme-swatch').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-theme') === theme);
  });

  const root = document.documentElement;
  root.style.setProperty('--reader-font-size', `${fontSize}px`);
  root.style.setProperty('--reader-line-height', lineHeight);
  root.style.setProperty('--reader-para-spacing', `${paraSpacing}em`);

  let fontVal = 'Merriweather, Georgia, serif';
  if (fontFamily === 'inter') fontVal = 'Inter, -apple-system, sans-serif';
  if (fontFamily === 'georgia') fontVal = 'Georgia, serif';
  if (fontFamily === 'jetbrains') fontVal = '"JetBrains Mono", monospace';
  root.style.setProperty('--reader-font-family', fontVal);

  const valFont = document.getElementById('val-font-size');
  if (valFont) valFont.textContent = `${fontSize} px`;
  const sheetFont = document.getElementById('sheet-font-val');
  if (sheetFont) sheetFont.textContent = `${fontSize}px`;

  const valLine = document.getElementById('val-line-height');
  if (valLine) valLine.textContent = lineHeight;
  const sheetLine = document.getElementById('sheet-line-val');
  if (sheetLine) sheetLine.textContent = lineHeight;

  const sheetPara = document.getElementById('sheet-para-val');
  if (sheetPara) sheetPara.textContent = `${paraSpacing}em`;

  const sheetScroll = document.getElementById('sheet-scroll-val');
  if (sheetScroll) sheetScroll.textContent = `Hız ${autoScrollSpeed}`;

  localStorage.setItem('revs_theme', theme);
  localStorage.setItem('revs_font_size', fontSize);
  localStorage.setItem('revs_line_height', lineHeight);
  localStorage.setItem('revs_para_spacing', paraSpacing);
  localStorage.setItem('revs_font_family', fontFamily);
  localStorage.setItem('revs_scroll_speed', autoScrollSpeed);
}

function escapeHtml(str) {
  return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* ==========================================================================
   EVENT INITIALIZATION & BINDINGS
   ========================================================================== */
function initEvents() {
  // Bottom Tab Navigation
  document.querySelectorAll('.nav-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      const target = tab.getAttribute('data-target');
      switchTab(target);
    });
  });

  // Top Search Toggle
  const btnSearch = document.getElementById('btn-header-search');
  const searchWrap = document.getElementById('search-bar-wrap');
  btnSearch.onclick = () => {
    searchWrap.classList.toggle('hidden');
    if (!searchWrap.classList.contains('hidden')) {
      document.getElementById('global-search-input').focus();
    }
  };

  document.getElementById('btn-clear-search').onclick = () => {
    document.getElementById('global-search-input').value = '';
    APP_STATE.searchQuery = '';
    renderLibrary();
    searchWrap.classList.add('hidden');
  };

  document.getElementById('global-search-input').addEventListener('input', (e) => {
    APP_STATE.searchQuery = e.target.value;
    renderLibrary();
  });

  // View Mode: Grid / List
  document.getElementById('btn-view-grid').onclick = () => {
    APP_STATE.libraryViewMode = 'grid';
    localStorage.setItem('revs_view_mode', 'grid');
    document.getElementById('btn-view-grid').classList.add('active');
    document.getElementById('btn-view-list').classList.remove('active');
    renderLibrary();
  };

  document.getElementById('btn-view-list').onclick = () => {
    APP_STATE.libraryViewMode = 'list';
    localStorage.setItem('revs_view_mode', 'list');
    document.getElementById('btn-view-list').classList.add('active');
    document.getElementById('btn-view-grid').classList.remove('active');
    renderLibrary();
  };

  // Category Pills
  document.querySelectorAll('.pill-btn').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.pill-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      APP_STATE.activeCategory = btn.getAttribute('data-cat');
      renderLibrary();
    };
  });

  // Add Novel Button
  document.getElementById('btn-header-add-novel').onclick = openAddNovelModal;
  document.getElementById('btn-close-custom-novel').onclick = () => {
    document.getElementById('modal-custom-novel-backdrop').classList.add('hidden');
  };

  // Custom Novel Tabs
  const customTabs = [
    { btn: 'tab-custom-create', panel: 'panel-manual-novel' },
    { btn: 'tab-custom-txt', panel: 'panel-txt-novel' },
    { btn: 'tab-custom-pdf', panel: 'panel-pdf-novel' },
    { btn: 'tab-custom-package', panel: 'panel-package-novel' }
  ];
  customTabs.forEach(item => {
    const b = document.getElementById(item.btn);
    if (!b) return;
    b.onclick = () => {
      customTabs.forEach(t => {
        document.getElementById(t.btn)?.classList.toggle('active', t.btn === item.btn);
        document.getElementById(t.panel)?.classList.toggle('hidden', t.panel !== item.panel);
      });
    };
  });

  document.getElementById('btn-save-manual-novel').onclick = handleSaveManualNovel;

  // TXT Dropzone
  const dropZone = document.getElementById('txt-drop-zone');
  const fileInput = document.getElementById('file-txt-input');
  if (dropZone && fileInput) {
    dropZone.onclick = () => fileInput.click();
    fileInput.onchange = (e) => handleTxtFileSelected(e.target.files[0]);
  }

  // PDF Dropzone
  const pdfDropZone = document.getElementById('pdf-drop-zone');
  const pdfFileInput = document.getElementById('file-pdf-input');
  if (pdfDropZone && pdfFileInput) {
    pdfDropZone.onclick = () => pdfFileInput.click();
    pdfFileInput.onchange = (e) => handlePdfFileSelected(e.target.files[0]);
  }
  document.getElementById('btn-start-pdf-import')?.addEventListener('click', startPdfImport);

  // Package Dropzone
  const packDropZone = document.getElementById('package-drop-zone');
  const packFileInput = document.getElementById('file-package-input');
  if (packDropZone && packFileInput) {
    packDropZone.onclick = () => packFileInput.click();
    packFileInput.onchange = (e) => handlePackageFileSelected(e.target.files[0]);
  }
  document.getElementById('btn-start-package-import')?.addEventListener('click', startPackageImport);

  // Rename Novel Modal
  document.getElementById('btn-close-rename-novel')?.addEventListener('click', () => {
    document.getElementById('modal-rename-novel-backdrop')?.classList.add('hidden');
  });
  document.getElementById('btn-save-rename-novel')?.addEventListener('click', saveRenameNovel);

  // Export PDF Modal
  document.getElementById('btn-close-export-pdf')?.addEventListener('click', () => {
    document.getElementById('modal-export-pdf-backdrop')?.classList.add('hidden');
  });
  document.getElementById('btn-do-mobile-export-pdf')?.addEventListener('click', () => {
    if (APP_STATE.selectedNovel) doExportMobilePdf(APP_STATE.selectedNovel.id);
  });

  // Close all modal backdrops when tapping outside the sheet
  [
    'modal-custom-novel-backdrop',
    'modal-glossary-backdrop',
    'modal-add-chapter-backdrop',
    'modal-rename-novel-backdrop',
    'modal-export-pdf-backdrop',
    'inapp-dialog-backdrop'
  ].forEach(backdropId => {
    const bd = document.getElementById(backdropId);
    if (bd) {
      bd.addEventListener('click', (e) => {
        if (e.target === bd) bd.classList.add('hidden');
      });
    }
  });

  // Back from Detail
  document.getElementById('btn-detail-back').onclick = () => switchTab('view-library');

  // Chapter Sort & Filter
  document.getElementById('btn-ch-sort').onclick = () => {
    APP_STATE.chSortAsc = !APP_STATE.chSortAsc;
    renderDetailChapters();
    showToast(APP_STATE.chSortAsc ? 'Sıralama: Eskiden Yeniye' : 'Sıralama: Yeniden Eskiye');
  };

  document.getElementById('ch-filter-input').addEventListener('input', renderDetailChapters);

  document.querySelectorAll('.ch-pill').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.ch-pill').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      APP_STATE.chFilterMode = btn.getAttribute('data-chfilter');
      renderDetailChapters();
    };
  });

  // Reader Events
  document.getElementById('btn-reader-back').onclick = () => {
    if (APP_STATE.selectedNovel) switchTab('view-detail');
    else switchTab('view-library');
  };

  const navPrev = () => {
    if (APP_STATE.currentReading.prevNum) {
      openReader(APP_STATE.currentReading.novelId, APP_STATE.currentReading.prevNum);
    } else showToast('İlk bölümdesiniz');
  };
  const navNext = () => {
    if (APP_STATE.currentReading.nextNum) {
      openReader(APP_STATE.currentReading.novelId, APP_STATE.currentReading.nextNum);
    } else showToast('Son bölümdesiniz');
  };

  document.getElementById('btn-ctrl-prev').onclick = navPrev;
  document.getElementById('btn-end-prev').onclick = navPrev;
  document.getElementById('btn-ctrl-next').onclick = navNext;
  document.getElementById('btn-end-next').onclick = navNext;

  // Language Pill [TR] / [ORJ]
  document.getElementById('btn-reader-lang').onclick = () => {
    const scrollEl = document.getElementById('reader-body-scroll');
    const prevRatio = (scrollEl && (scrollEl.scrollHeight - scrollEl.clientHeight) > 0)
      ? (scrollEl.scrollTop / (scrollEl.scrollHeight - scrollEl.clientHeight))
      : 0;
    APP_STATE.currentReading.lang = APP_STATE.currentReading.lang === 'tr' ? 'orig' : 'tr';
    renderChapterArticle(prevRatio);
    showToast(`Görünüm: ${APP_STATE.currentReading.lang === 'tr' ? 'Türkçe Çeviri' : 'Orijinal Metin'}`);
  };

  // Re-translate Current Chapter
  document.getElementById('btn-retranslate-ch').onclick = translateCurrentChapterWithGemini;

  // Bookmark Button in Reader
  document.getElementById('btn-reader-bookmark').onclick = toggleCurrentParagraphBookmark;

  // Auto-scroll button
  document.getElementById('btn-ctrl-autoscroll').onclick = toggleAutoScroll;

  // Chapter List Drawer trigger
  document.getElementById('btn-ctrl-chapters').onclick = () => {
    openReaderChaptersSheet();
  };

  // Reader Settings Sheet
  const sheetBackdrop = document.getElementById('reader-sheet-backdrop');
  document.getElementById('btn-reader-settings-toggle').onclick = () => {
    sheetBackdrop.classList.remove('hidden');
  };
  document.getElementById('btn-close-sheet').onclick = () => {
    sheetBackdrop.classList.add('hidden');
  };
  sheetBackdrop.onclick = (e) => {
    if (e.target === sheetBackdrop) sheetBackdrop.classList.add('hidden');
  };

  // Steppers
  document.getElementById('btn-font-dec').onclick = () => {
    APP_STATE.readerSettings.fontSize = Math.max(14, APP_STATE.readerSettings.fontSize - 1);
    applyReaderSettings();
  };
  document.getElementById('btn-font-inc').onclick = () => {
    APP_STATE.readerSettings.fontSize = Math.min(28, APP_STATE.readerSettings.fontSize + 1);
    applyReaderSettings();
  };
  document.getElementById('btn-line-dec').onclick = () => {
    APP_STATE.readerSettings.lineHeight = Math.max(1.2, Math.round((APP_STATE.readerSettings.lineHeight - 0.05) * 100) / 100);
    applyReaderSettings();
  };
  document.getElementById('btn-line-inc').onclick = () => {
    APP_STATE.readerSettings.lineHeight = Math.min(2.2, Math.round((APP_STATE.readerSettings.lineHeight + 0.05) * 100) / 100);
    applyReaderSettings();
  };
  const btnParaDec = document.getElementById('btn-para-dec');
  if (btnParaDec) {
    btnParaDec.onclick = () => {
      const cur = APP_STATE.readerSettings.paraSpacing !== undefined ? APP_STATE.readerSettings.paraSpacing : 0.55;
      APP_STATE.readerSettings.paraSpacing = Math.max(0.2, Math.round((cur - 0.1) * 100) / 100);
      applyReaderSettings();
    };
  }
  const btnParaInc = document.getElementById('btn-para-inc');
  if (btnParaInc) {
    btnParaInc.onclick = () => {
      const cur = APP_STATE.readerSettings.paraSpacing !== undefined ? APP_STATE.readerSettings.paraSpacing : 0.55;
      APP_STATE.readerSettings.paraSpacing = Math.min(1.4, Math.round((cur + 0.1) * 100) / 100);
      applyReaderSettings();
    };
  }
  const progSlider = document.getElementById('reader-prog-slider');
  if (progSlider) {
    progSlider.addEventListener('input', (e) => {
      const scrollEl = document.getElementById('reader-body-scroll');
      if (!scrollEl) return;
      const pct = parseInt(e.target.value, 10) || 0;
      const maxScroll = scrollEl.scrollHeight - scrollEl.clientHeight;
      if (maxScroll > 0) {
        scrollEl.scrollTop = Math.round((pct / 100) * maxScroll);
      }
      document.getElementById('reader-prog-pct').textContent = `%${pct}`;
    });
  }
  document.getElementById('btn-scroll-dec').onclick = () => {
    APP_STATE.readerSettings.autoScrollSpeed = Math.max(1, APP_STATE.readerSettings.autoScrollSpeed - 1);
    applyReaderSettings();
  };
  document.getElementById('btn-scroll-inc').onclick = () => {
    APP_STATE.readerSettings.autoScrollSpeed = Math.min(10, APP_STATE.readerSettings.autoScrollSpeed + 1);
    applyReaderSettings();
  };

  // Mini Theme Buttons
  document.querySelectorAll('.mini-theme-btn').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.mini-theme-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      APP_STATE.readerSettings.theme = btn.getAttribute('data-theme');
      applyReaderSettings();
    };
  });

  // Font Chips
  document.querySelectorAll('.font-chip').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.font-chip').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      APP_STATE.readerSettings.fontFamily = btn.getAttribute('data-font');
      applyReaderSettings();
    };
  });

  // Glossary Close
  document.getElementById('btn-close-glossary').onclick = () => {
    document.getElementById('modal-glossary-backdrop').classList.add('hidden');
  };
  document.getElementById('btn-reader-open-glossary').onclick = () => {
    openGlossaryModal(APP_STATE.currentReading.novelId);
  };

  // WebNovel Downloader Probe & Online Search
  document.getElementById('btn-do-probe').onclick = handleProbeUrl;
  const btnSearchOnline = document.getElementById('btn-do-search-online');
  if (btnSearchOnline) btnSearchOnline.onclick = handleSearchNovelsOnline;

  document.getElementById('btn-probe-select-all').onclick = () => {
    APP_STATE.probedSelected = new Set(APP_STATE.probedNovel.chapters.map(c => c.chapter_num));
    renderProbeChapters();
  };
  document.getElementById('btn-probe-deselect').onclick = () => {
    APP_STATE.probedSelected.clear();
    renderProbeChapters();
  };
  document.getElementById('btn-probe-start-download').onclick = handleDownloadProbedNovel;

  // Add Chapter Modal Close
  document.getElementById('btn-close-add-ch').onclick = () => {
    document.getElementById('modal-add-chapter-backdrop').classList.add('hidden');
  };

  // Settings: Gemini API Key & Model & Mode
  const geminiInput = document.getElementById('input-gemini-key');
  if (geminiInput) {
    geminiInput.value = APP_STATE.settings.geminiKey;
    document.getElementById('btn-save-gemini').onclick = () => {
      const val = geminiInput.value.trim();
      APP_STATE.settings.geminiKey = val;
      localStorage.setItem('revs_gemini_key', val);
      showToast('Gemini API anahtarı kaydedildi!');
    };
  }

  const modelSelect = document.getElementById('select-gemini-model');
  if (modelSelect) {
    const validVals = Array.from(modelSelect.options).map(o => o.value);
    if (!validVals.includes(APP_STATE.settings.geminiModel)) {
      APP_STATE.settings.geminiModel = validVals[0] || 'gemini-3.5-flash';
      localStorage.setItem('revs_gemini_model', APP_STATE.settings.geminiModel);
    }
    modelSelect.value = APP_STATE.settings.geminiModel;
    modelSelect.onchange = (e) => {
      APP_STATE.settings.geminiModel = e.target.value;
      localStorage.setItem('revs_gemini_model', e.target.value);
      showToast(`Model değiştirildi: ${e.target.value}`);
    };
  }

  const modeSelect = document.getElementById('select-gemini-mode');
  if (modeSelect) {
    modeSelect.value = APP_STATE.settings.geminiMode || 'turbo';
    modeSelect.onchange = (e) => {
      APP_STATE.settings.geminiMode = e.target.value;
      localStorage.setItem('revs_gemini_mode', e.target.value);
      showToast(e.target.value === 'turbo' ? '🚀 Turbo Mod (10x Hızlı) Aktif' : '🔍 Derin Mod Aktif');
    };
  }

  // Backup Export / Import
  document.getElementById('btn-export-backup').onclick = async () => {
    const allNovels = await dbGetAll('novels');
    const allGloss = await dbGetAll('glossaries');
    const allBm = await dbGetAll('bookmarks');
    const allChs = await dbGetAll('chapters');
    const backup = { novels: allNovels, chapters: allChs, glossaries: allGloss, bookmarks: allBm, date: new Date().toISOString() };
    const blob = new Blob([JSON.stringify(backup, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `revs_novel_backup_${Date.now()}.json`;
    a.click();
    showToast(`Yedek dosyası indirildi! (${allNovels.length} novel, ${allChs.length} bölüm)`);
  };

  const backupInput = document.getElementById('file-import-backup');
  document.getElementById('btn-import-backup-trigger').onclick = () => backupInput.click();
  backupInput.onchange = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async (ev) => {
      try {
        const data = JSON.parse(ev.target.result);
        if (data.novels && Array.isArray(data.novels)) {
          for (const n of data.novels) await dbPut('novels', n);
        }
        if (data.chapters && Array.isArray(data.chapters)) {
          for (const c of data.chapters) await dbPut('chapters', c);
        }
        if (data.glossaries && Array.isArray(data.glossaries)) {
          for (const g of data.glossaries) await dbPut('glossaries', g);
        }
        if (data.bookmarks && Array.isArray(data.bookmarks)) {
          for (const b of data.bookmarks) await dbPut('bookmarks', b);
        }
        showToast('Yedek başarıyla yüklendi!');
        await loadLibrary();
      } catch (err) {
        showToast('Geçersiz yedek dosyası!');
      }
    };
    reader.readAsText(file);
  };

  // Clear data
  document.getElementById('btn-clear-cache').onclick = () => {
    openInAppDialog('Tüm Verileri Sıfırla', 'Tüm kütüphane, yer imleri ve sözlük verileri kalıcı olarak silinecektir. Devam edilsin mi?', 'Sıfırla', async () => {
      localStorage.clear();
      indexedDB.deleteDatabase(DB_NAME);
      showToast('Veriler sıfırlandı, uygulama yenileniyor...');
      setTimeout(() => window.location.reload(), 800);
    });
  };

  // Reader TTS Button
  document.getElementById('btn-reader-tts')?.addEventListener('click', toggleTTS);

  // Reader Chapters Sheet Events
  document.getElementById('btn-close-reader-chapters')?.addEventListener('click', () => {
    document.getElementById('reader-chapters-sheet-backdrop')?.classList.add('hidden');
  });
  document.getElementById('reader-chapters-sheet-backdrop')?.addEventListener('click', (e) => {
    if (e.target.id === 'reader-chapters-sheet-backdrop') {
      e.target.classList.add('hidden');
    }
  });
  document.getElementById('reader-ch-filter-input')?.addEventListener('input', (e) => {
    renderReaderSheetChapters(e.target.value);
  });

  // Settings Tab Theme Swatches
  document.querySelectorAll('.theme-swatch').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.theme-swatch').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const th = btn.getAttribute('data-theme');
      APP_STATE.readerSettings.theme = th;
      applyReaderSettings();
    };
  });

  // Settings Tab Sliders
  const sFont = document.getElementById('slider-font-size');
  if (sFont) {
    sFont.value = APP_STATE.readerSettings.fontSize;
    sFont.oninput = (e) => {
      APP_STATE.readerSettings.fontSize = parseInt(e.target.value, 10);
      applyReaderSettings();
    };
  }
  const sLine = document.getElementById('slider-line-height');
  if (sLine) {
    sLine.value = APP_STATE.readerSettings.lineHeight;
    sLine.oninput = (e) => {
      APP_STATE.readerSettings.lineHeight = parseFloat(e.target.value);
      applyReaderSettings();
    };
  }

  // Settings Tab Auto-Glossary
  const chkGloss = document.getElementById('chk-auto-glossary');
  if (chkGloss) {
    chkGloss.checked = APP_STATE.settings.autoGlossary;
    chkGloss.onchange = (e) => {
      APP_STATE.settings.autoGlossary = e.target.checked;
      localStorage.setItem('revs_auto_glossary', e.target.checked);
    };
  }

  // Settings Tab Server Sync
  const btnSaveServer = document.getElementById('btn-save-server');
  if (btnSaveServer) {
    const srvInput = document.getElementById('input-server-url');
    if (srvInput && APP_STATE.settings.serverUrl) {
      srvInput.value = APP_STATE.settings.serverUrl;
    }
    btnSaveServer.onclick = connectAndSyncLanServer;
  }
}

/* ==========================================================================
   APP BOOTSTRAP
   ========================================================================== */
window.addEventListener('DOMContentLoaded', async () => {
  try {
    await openDatabase();
    await seedInitialDataIfNeeded();
    applyReaderSettings();
    initEvents();
    setupTouchAndGestures();
    await loadLibrary();
  } catch (err) {
    console.error('App init failed:', err);
  }

  // Register PWA Service Worker
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js').catch(() => {});
  }
});


// Global function exports for inline HTML onclick handlers
window.openNovelDetail = openNovelDetail;
window.openReader = openReader;
window.openAddNovelModal = openAddNovelModal;
window.deleteGlossaryTerm = deleteGlossaryTerm;
window.toggleProbeSelect = toggleProbeSelect;
window.deleteBookmark = deleteBookmark;
window.selectChapterFromSheet = selectChapterFromSheet;
window.toggleTTS = toggleTTS;
window.stopTTS = stopTTS;
window.openInAppDialog = openInAppDialog;
window.showToast = showToast;
