/* ==========================================================================
   REVS NOVEL STUDIO v0.5 MASTER EDITION — FRONTEND ENGINE
   - Yeni 'E' Dinamik Logo Motoru
   - Orijinali Silmeyen Çoklu Dil Versiyonu ([TR] / [EN]) & Sıfır-Tetiklemeli Geçiş
   - Sağ Üstten Aşağı Açılan Okuyucu Ayar / Font / Renk / Çeviri Paneli
   - Kütüphane ve Bölüm Listesinde Direkt Silme Kısayolları
   ========================================================================== */

const _t = (key, params) => (window.RevsI18n ? window.RevsI18n.t(key, params) : key);
const _isEn = () => (window.RevsI18n && window.RevsI18n.getLang() === 'en');
const PRESET_TRANSLATION_TARGET_LANGS = ['Türkçe', 'English', 'Deutsch', 'Español', 'Français', 'Русский', 'original'];

const state = {
  novels: [],
  activeCategory: 'all',
  libSearchQuery: '',
  libViewMode: (localStorage.getItem('revs_lib_view_mode') || 'grid'),
  selectedNovel: null,
  detailChFilter: 'all',
  detailChSearch: '',
  detailChSortAsc: true,
  probedNovel: null,
  probedSelectedNums: new Set(),
  probeChSearch: '',
  activeViewLang: 'orig',
  currentReading: {
    novelId: null,
    novelTitle: '',
    chapterNum: 0,
    chapterTitle: '',
    prevNum: null,
    nextNum: null,
    totalChapters: 0,
    scrollPct: 0,
    availableTranslations: []
  },
  autoScrollTimer: null,
  settings: {
    theme: (window.__REVS_BOOT__?.settings?.theme || document.documentElement.getAttribute('data-theme') || localStorage.getItem('revs_theme') || 'purple'),
    bg_style: (window.__REVS_BOOT__?.settings?.bg_style || document.documentElement.getAttribute('data-bg-style') || localStorage.getItem('revs_bg_style') || 'aurora'),
    bg_opacity: 22,
    bg_blur: 4,
    reader_theme: 'app-theme',
    reader_font_family: 'georgia',
    reader_font_size: 19,
    reader_line_height: 1.85,
    reader_max_width: 780,
    reader_para_spacing: 18,
    reader_text_align: 'left',
    reader_text_color: 'auto',
    reader_custom_bg: '',
    gemini_model: 'gemini-flash-lite-latest',
    cli_model: 'auto',
    cli_effort: '',
    language: (window.__REVS_BOOT__?.language || 'auto'),
    effective_language: (window.__REVS_BOOT__?.effective_language || document.documentElement.getAttribute('lang') || 'tr'),
    translation_target_lang: (window.__REVS_BOOT__?.translation_target_lang || 'Türkçe')
  }
};

async function callApi(methodName, ...args) {
  if (window.location && window.location.protocol.startsWith('http')) {
    const preferPywebview = ['select_folder', 'select_background_image', 'minimize_window', 'maximize_window', 'close_window', 'resize_and_move_main_window'].includes(methodName);
    if (!preferPywebview) {
      try {
        const resp = await fetch(`/api/${methodName}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ args: args })
        });
        if (resp.ok) {
          return await resp.json();
        }
      } catch (e) {}
    }
  }
  if (window.pywebview && window.pywebview.api && typeof window.pywebview.api[methodName] === 'function') {
    return await window.pywebview.api[methodName](...args);
  }
  try {
    const resp = await fetch(`/api/${methodName}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ args: args })
    });
    if (resp.ok) {
      return await resp.json();
    }
  } catch (e) {}
  return null;
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatChapterHeading(num, title) {
  const cleanTitle = String(title || '').trim();
  const numStr = (num !== undefined && num !== null && String(num).trim() !== '') ? String(num).trim() : '';
  if (!cleanTitle) {
    return numStr ? `Bölüm ${numStr}` : 'Bölüm';
  }
  if (/^(?:b[öo]l[üu]m|chapter|ch\.?)\s*\d+/i.test(cleanTitle)) {
    return cleanTitle;
  }
  return numStr ? `Bölüm ${numStr}: ${cleanTitle}` : cleanTitle;
}

function stripChapterNumPrefix(num, title) {
  const cleanTitle = String(title || '').trim();
  if (!cleanTitle) return '';
  const stripped = cleanTitle.replace(/^(?:b[öo]l[üu]m|chapter|ch\.?)\s*\d+(?:\.\d+)?\s*(?:[:\-–—]\s*|\s+)?/i, '').trim();
  return stripped || cleanTitle;
}


function openInAppConfirmModal(titleText, descText, confirmLabel, onConfirm) {
  const modal = document.getElementById('modal-custom-novel');
  const titleEl = document.getElementById('modal-custom-title');
  const bodyEl = document.getElementById('modal-custom-body');
  if (!modal || !bodyEl) {
    onConfirm();
    return;
  }
  modal.style.zIndex = '10050';
  modal.classList.remove('hidden');
  titleEl.textContent = titleText;
  bodyEl.innerHTML = `
    <p style="font-size:13.5px;color:var(--text-main);line-height:1.5;margin:6px 0 16px;">${escapeHtml(descText)}</p>
    <div style="display:flex;justify-content:flex-end;gap:10px;">
      <button class="btn btn-secondary" id="btn-mdl-cancel-confirm">Vazgeç</button>
      <button class="btn btn-danger" id="btn-mdl-do-confirm">${escapeHtml(confirmLabel || 'Sil')}</button>
    </div>
  `;
  document.getElementById('btn-mdl-cancel-confirm').onclick = () => {
    modal.classList.add('hidden');
  };
  document.getElementById('btn-mdl-do-confirm').onclick = async () => {
    modal.classList.add('hidden');
    await onConfirm();
  };
}

function _getToastCategoryKey(msg) {
  const s = String(msg || '').trim();
  if (s.startsWith('🎨 Tema uygulandı')) return 'theme';
  if (s.startsWith('🌌 Arka plan') || s.startsWith('🖼️ Özel arka plan')) return 'bg-style';
  if (s.startsWith('📚 Görüntüleme dili')) return 'view-lang';
  if (s.startsWith('Kategori "')) return 'category';
  if (s.startsWith('Bölüm eklendi')) return 'chapter-add';
  return `msg:${s}`;
}

function showToast(msg) {
  const box = document.getElementById('toast-container');
  if (!box) return;
  const catKey = _getToastCategoryKey(msg);
  const existing = Array.from(box.querySelectorAll('.toast-msg')).find(el => el.dataset.toastKey === catKey);
  if (existing) {
    existing.textContent = msg;
    if (existing._hideTimer) clearTimeout(existing._hideTimer);
    existing._hideTimer = setTimeout(() => existing.remove(), 3200);
    box.appendChild(existing);
    return;
  }
  while (box.children.length >= 3) {
    const oldest = box.firstElementChild;
    if (oldest && oldest._hideTimer) clearTimeout(oldest._hideTimer);
    oldest?.remove();
  }
  const el = document.createElement('div');
  el.className = 'toast-msg';
  el.dataset.toastKey = catKey;
  el.textContent = msg;
  el._hideTimer = setTimeout(() => {
    el.remove();
  }, 3200);
  box.appendChild(el);
}

/* ---------------- YENİ TEMAYA DUYARLI 'E' LOGO MOTORU (v0.5) ---------------- */
window.getThemeLogoDataUri = function(themeId) {
  const palettes = {
    purple:  { c1: '#d8b4fe', c2: '#a855f7', c3: '#7c3aed', bg1: '#0c0717', bg2: '#1b1033' },
    cyan:    { c1: '#a5f3fc', c2: '#06b6d4', c3: '#0284c7', bg1: '#061019', bg2: '#0c2336' },
    oled:    { c1: '#ffffff', c2: '#e2e8f0', c3: '#94a3b8', bg1: '#000000', bg2: '#141414' },
    emerald: { c1: '#a7f3d0', c2: '#10b981', c3: '#059669', bg1: '#05120e', bg2: '#0a261d' }
  };
  const p = palettes[themeId] || palettes.purple;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
    <defs>
      <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="${p.bg1}"/>
        <stop offset="100%" stop-color="${p.bg2}"/>
      </linearGradient>
      <linearGradient id="eg" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="${p.c1}"/>
        <stop offset="50%" stop-color="${p.c2}"/>
        <stop offset="100%" stop-color="${p.c3}"/>
      </linearGradient>
      <filter id="glow" x="-25%" y="-25%" width="150%" height="150%">
        <feGaussianBlur stdDeviation="4" result="blur"/>
        <feComposite in="SourceGraphic" in2="blur" operator="over"/>
      </filter>
    </defs>
    <rect x="6" y="6" width="108" height="108" rx="26" fill="url(#bg)" stroke="${p.c2}" stroke-width="3.5" stroke-opacity="0.85"/>
    <path d="M 36 32 L 84 32 L 79 43 L 49 43 L 49 54 L 76 54 L 72 65 L 49 65 L 49 77 L 85 77 L 80 88 L 36 88 Z" fill="url(#eg)" filter="url(#glow)"/>
  </svg>`;
  return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
};

window.applyThemeLogos = function(themeId) {
  const th = themeId || document.documentElement.getAttribute('data-theme') || 'purple';
  const uri = window.getThemeLogoDataUri(th);

  document.querySelectorAll('.brand-logo, .custom-titlebar-icon, .fallback-r-logo').forEach(img => {
    if (!img.getAttribute('data-has-custom-thumb')) {
      img.src = uri;
    }
  });

  const favIcon = document.querySelector('link[rel="icon"]');
  if (favIcon) favIcon.href = uri;
};

window.getBookPlaceholderUri = function(title) {
  const t = (title || 'Webnovel').slice(0, 20);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 170">
    <defs>
      <linearGradient id="bkGrad" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#1e1b4b"/>
        <stop offset="50%" stop-color="#0f172a"/>
        <stop offset="100%" stop-color="#2e1065"/>
      </linearGradient>
    </defs>
    <rect width="120" height="170" rx="8" fill="url(#bkGrad)"/>
    <rect x="5" y="5" width="110" height="160" rx="6" fill="none" stroke="rgba(168,85,247,0.35)" stroke-width="1.5"/>
    <text x="60" y="70" text-anchor="middle" font-size="32">📖</text>
    <text x="60" y="105" text-anchor="middle" fill="#c084fc" font-family="system-ui,sans-serif" font-size="10" font-weight="600">${escapeHtml(t)}</text>
  </svg>`;
  return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
};

window.resolveCoverUrl = function(rawUrl) {
  if (!rawUrl) return '';
  let clean = String(rawUrl).trim().replace(/\\/g, '/');
  if (!clean) return '';
  if (clean.startsWith('data:image/')) return clean;
  if (clean.includes('explore_covers/')) {
    const fname = clean.split('explore_covers/').pop().split('?')[0];
    return `/web/explore_covers/${fname}`;
  }
  if (clean.startsWith('/proxy_cover') || clean.startsWith('/cover') || clean.startsWith('/web/')) {
    return clean;
  }
  if (clean.startsWith('http://') || clean.startsWith('https://')) {
    if (clean.includes('127.0.0.1:') || clean.includes('localhost:')) {
      const idx = clean.indexOf('/cover');
      if (idx !== -1) return clean.substring(idx);
    }
    return `/proxy_cover?url=${encodeURIComponent(clean)}`;
  }
  return clean.startsWith('/') ? clean : `/web/${clean}`;
};

window.handleCoverImgError = function(img) {
  if (!img) return;
  const raw = (img.getAttribute('data-raw-cover') || '').trim();
  const title = img.getAttribute('alt') || '';
  const fallbackBook = window.getBookPlaceholderUri ? window.getBookPlaceholderUri(title) : (window.getThemeLogoDataUri ? window.getThemeLogoDataUri(state.settings?.theme) : 'app_icon.png');
  if (img.getAttribute('data-tried-direct') !== 'true' && (raw.startsWith('http://') || raw.startsWith('https://'))) {
    img.setAttribute('data-tried-direct', 'true');
    img.src = raw;
    return;
  }
  if (img.getAttribute('data-tried-alt') !== 'true' && raw.includes('explore_covers/')) {
    img.setAttribute('data-tried-alt', 'true');
    const fname = raw.split('explore_covers/').pop().split('?')[0];
    img.src = `/explore_covers/${fname}`;
    return;
  }
  img.onerror = null;
  img.src = fallbackBook;
  img.classList.add('fallback-book-cover');
};

function applyBackgroundAmbiance(cfg) {
  if (!cfg) return;
  const style = cfg.bg_style || 'aurora';
  const opacity = typeof cfg.bg_opacity === 'number' ? cfg.bg_opacity : 22;
  const blur = typeof cfg.bg_blur === 'number' ? cfg.bg_blur : 4;
  const customUrl = cfg.bg_custom_url || '';
  const customPath = cfg.bg_custom_path || '';

  document.documentElement.setAttribute('data-bg-style', style);
  document.documentElement.style.setProperty('--bg-effect-opacity', (opacity / 100).toFixed(2));
  document.documentElement.style.setProperty('--bg-effect-blur', `${blur}px`);

  document.querySelectorAll('.bg-style-card').forEach(c => {
    c.classList.toggle('active', c.dataset.bgStyle === style);
  });

  const wpEl = document.getElementById('ambient-custom-wallpaper');
  const previewBox = document.getElementById('preview-box-custom');
  const pathLabel = document.getElementById('bg-custom-path-label');

  if (customUrl) {
    if (wpEl) wpEl.style.backgroundImage = `url("${customUrl}")`;
    if (previewBox) previewBox.style.backgroundImage = `url("${customUrl}")`;
    if (pathLabel) pathLabel.textContent = customPath ? customPath.split(/[\\/]/).pop() : (_isEn() ? 'Custom image active' : 'Özel görsel aktif');
  } else {
    if (wpEl) wpEl.style.backgroundImage = 'none';
    if (previewBox) previewBox.style.backgroundImage = '';
    if (pathLabel) pathLabel.textContent = _t('settings.bg_not_selected');
  }

  const opSlider = document.getElementById('slider-bg-opacity');
  const opVal = document.getElementById('bg-opacity-val');
  if (opSlider) opSlider.value = opacity;
  if (opVal) opVal.textContent = `${opacity}%`;

  const blSlider = document.getElementById('slider-bg-blur');
  const blVal = document.getElementById('bg-blur-val');
  if (blSlider) blSlider.value = blur;
  if (blVal) blVal.textContent = `${blur}px`;
}

function switchTab(tabId) {
  document.querySelectorAll('.tab-pane').forEach(p => {
    p.classList.toggle('active', p.id === tabId);
  });
  document.querySelectorAll('.nav-item').forEach(b => {
    b.classList.toggle('active', b.getAttribute('data-tab') === tabId);
  });
  if (tabId === 'tab-kutuphane') {
    loadLibrary(false);
  } else if (tabId === 'tab-yerimleri') {
    loadBookmarksAndStats();
  } else if (tabId === 'tab-araclar') {
    if (typeof refreshToolsTab === 'function') refreshToolsTab(false);
  } else if (tabId === 'tab-kuyruk') {
    pollQueue();
  } else if (tabId === 'tab-indirici') {
    loadExploreNovels();
  } else if (tabId === 'tab-okuyucu') {
    const bodyEl = document.getElementById('reader-content-body');
    const isEmpty = !bodyEl || !bodyEl.children.length || bodyEl.textContent.includes('Bölüm seçilmedi');
    if (isEmpty && state.currentReading && state.currentReading.novelId) {
      openChapterInReader(state.currentReading.novelId, state.currentReading.chapterNum || 1, false);
    } else if (isEmpty && state.novels && state.novels.length > 0) {
      const topNovel = state.novels[0];
      openChapterInReader(topNovel.id, topNovel.last_read_chapter || 1, false);
    }
  }
}

/* ---------------- KÜTÜPHANEM (DİREKT SİLME KISAYOLLU & KAYITLI DİL ROZETLİ) ---------------- */
function applyLibraryData(res) {
  if (res && res.success) {
    state.novels = res.novels || [];
    updateCategoryCounts();
    renderLibraryNovels();
    updateSidebarContinueCard();
  }
}

async function loadLibrary(forceRefresh = false) {
  try {
    const res = await callApi('get_library', forceRefresh);
    applyLibraryData(res);
  } catch (e) {}
}

function updateCategoryCounts() {
  const all = state.novels.length;
  const reading = state.novels.filter(n => n.category === 'Okunuyor').length;
  const fav = state.novels.filter(n => n.is_favorite).length;
  const plan = state.novels.filter(n => n.category === 'Planlanan').length;
  const done = state.novels.filter(n => n.category === 'Tamamlandı').length;

  const setTxt = (id, v) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(v);
  };
  setTxt('badge-lib-count', all);
  setTxt('cnt-cat-all', all);
  setTxt('cnt-cat-reading', reading);
  setTxt('cnt-cat-fav', fav);
  setTxt('cnt-cat-plan', plan);
  setTxt('cnt-cat-done', done);
}

function renderLibraryNovels() {
  const container = document.getElementById('library-novels-container');
  if (!container) return;
  container.classList.toggle('list-mode', state.libViewMode === 'list');
  const isListMode = (state.libViewMode === 'list');

  const q = (state.libSearchQuery || '').trim().toLowerCase();
  const filtered = state.novels.filter(n => {
    if (state.activeCategory === 'Favoriler' && !n.is_favorite) return false;
    if (state.activeCategory !== 'all' && state.activeCategory !== 'Favoriler' && n.category !== state.activeCategory) return false;
    if (q) {
      const hay = `${n.title || ''} ${n.author || ''} ${n.synopsis || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const fallbackLogo = window.getThemeLogoDataUri(state.settings.theme);

  if (filtered.length === 0) {
    container.innerHTML = `
      <div class="card" style="grid-column: 1 / -1; text-align:center; padding: 36px;">
        <h3>📭 Bu rafta henüz novel bulunmuyor</h3>
        <button class="btn btn-primary" style="margin-top:14px;" onclick="switchTab('tab-indirici')">🌐 Novel İndiriciye Git</button>
      </div>
    `;
    return;
  }

  container.innerHTML = filtered.map(n => {
    const covHtml = n.cover_display_url
      ? `<img src="${escapeHtml(n.cover_display_url)}" alt="Kapak" data-has-custom-thumb="1" />`
      : `<img src="${fallbackLogo}" alt="Logo" class="fallback-r-logo" />`;
    const tot = n.total_chapters || 0;
    const dl = n.downloaded_count || 0;
    const rd = n.read_count || 0;
    const pct = n.progress_pct || 0;
    const lastCh = n.last_read_chapter || 1;
    const savedLangs = (n.saved_languages || [])
      .map(l => String(l || '').trim().toLowerCase())
      .filter(l => l && l !== 'orig')
      .map(l => `[${l.toUpperCase()}]`)
      .join(' ');
    const chLabel = _t('lib.chapters_count', { count: tot });
    const readLbl = _isEn() ? `Read: ${rd} / ${tot}` : `Okunan: ${rd} / ${tot}`;
    const pctLbl = _isEn() ? `${pct}%` : `%${pct}`;
    const readBtnLbl = _t('lib.continue_btn');
    const chaptersBtnLbl = _t('reader.chapters_btn');
    const delTitle = _t('detail.delete_novel');
    return `
      <div class="novel-card" data-novel-id="${escapeHtml(n.id)}">
        <div class="nc-cover-wrap">
          ${covHtml}
          ${isListMode ? '' : `
            <div class="nc-badges-top">
              <span class="nc-ch-pill">${chLabel}</span>
              <span class="nc-fav-badge">${n.is_favorite ? '❤️' : '📖'}</span>
            </div>
          `}
        </div>
        <div class="nc-body">
          <div class="nc-title">${escapeHtml(n.title)} ${savedLangs ? `<span class="badge-accent" style="font-size:10px;padding:1px 6px;">${savedLangs}</span>` : ''}</div>
          <div class="nc-author">✍️ ${escapeHtml(n.author || (_isEn() ? 'Unknown Author' : 'Bilinmeyen Yazar'))}</div>
          <div class="nc-progress-box">
            <div class="nc-progress-labels">
              <span>${readLbl}</span>
              <span>${pctLbl}</span>
            </div>
            <div class="nc-progress-bar">
              <div class="nc-progress-fill" style="width:${pct}%"></div>
            </div>
          </div>
          <div class="nc-actions">
            <button class="btn btn-primary btn-sm btn-card-read" data-id="${escapeHtml(n.id)}" data-ch="${lastCh}">${readBtnLbl}</button>
            <button class="btn btn-secondary btn-sm btn-card-details" data-id="${escapeHtml(n.id)}">${chaptersBtnLbl}</button>
            <button class="btn btn-danger btn-sm btn-card-delete" data-id="${escapeHtml(n.id)}" data-title="${escapeHtml(n.title)}" title="${escapeHtml(delTitle)}" style="flex:0 0 34px;padding:6px;">🗑️</button>
          </div>
        </div>
      </div>
    `;
  }).join('');

  container.querySelectorAll('.btn-card-read').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      openChapterInReader(btn.getAttribute('data-id'), btn.getAttribute('data-ch') || 1, true);
    });
  });

  container.querySelectorAll('.btn-card-details').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      openNovelDetailScreen(btn.getAttribute('data-id'));
    });
  });

  container.querySelectorAll('.btn-card-delete').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const nid = btn.getAttribute('data-id');
      const ntitle = btn.getAttribute('data-title');
      openInAppConfirmModal(
        '🗑️ Noveli Sil',
        `"${ntitle}" novelini ve indirilen bölümlerini kütüphaneden silmek istiyor musunuz?`,
        '🗑️ Evet, Sil',
        async () => {
          await callApi('delete_novel', nid);
          showToast(`🗑️ "${ntitle}" kütüphaneden silindi.`);
          loadLibrary(true);
        }
      );
    });
  });

  container.querySelectorAll('.novel-card').forEach(card => {
    card.addEventListener('click', () => {
      openNovelDetailScreen(card.getAttribute('data-novel-id'));
    });
  });
}

async function openNovelDetailScreen(novelId) {
  const res = await callApi('get_novel_details', novelId);
  if (!res || !res.success) {
    showToast(res?.error || 'Novel detayları yüklenemedi.');
    return;
  }
  state.selectedNovel = res.novel;
  document.getElementById('lib-grid-screen')?.classList.remove('active');
  document.getElementById('lib-novel-detail-screen')?.classList.add('active');
  renderSelectedNovelDetail();
}

function renderSelectedNovelDetail() {
  const n = state.selectedNovel;
  if (!n) return;

  const fallbackLogo = window.getThemeLogoDataUri(state.settings.theme);
  const covBox = document.getElementById('detail-novel-cover');
  if (covBox) {
    covBox.innerHTML = n.cover_display_url
      ? `<img src="${escapeHtml(n.cover_display_url)}" alt="Kapak" />`
      : `<img src="${fallbackLogo}" alt="Logo" style="width:88px;height:88px;object-fit:contain;" class="fallback-r-logo" />`;
  }

  document.getElementById('detail-novel-status').textContent = n.status || 'Devam Ediyor';
  document.getElementById('detail-novel-domain').textContent = n.source_domain || 'Yerel Kütüphane';
  document.getElementById('detail-novel-ch-badge').textContent = `${n.total_chapters || 0} Bölüm (${n.downloaded_count || 0} İndirildi)`;
  document.getElementById('detail-novel-title').textContent = n.title || '';
  document.getElementById('detail-novel-author').textContent = `✍️ ${n.author || 'Bilinmeyen Yazar'}`;
  document.getElementById('detail-novel-synopsis').textContent = n.synopsis || '';

  // Kayıtlı Dil Versiyonları Seçicisi (Yalnızca Kayıtlı Olanları Gösterir, Asla Çeviri Başlatmaz!)
  const detailLangsBar = document.getElementById('detail-saved-langs-bar');
  if (detailLangsBar) {
    const saved = (n.saved_languages || [])
      .map(l => String(l || '').trim().toLowerCase())
      .filter(l => l === 'tr' || l === 'en');
    if (state.activeViewLang !== 'orig' && !saved.includes(state.activeViewLang)) {
      state.activeViewLang = 'orig';
    }
    const pills = [
      `<button class="svr-pill ${state.activeViewLang === 'orig' ? 'active' : ''}" data-vlang="orig">📄 Orijinal</button>`
    ];
    if (saved.includes('tr')) {
      pills.push(`<button class="svr-pill ${state.activeViewLang === 'tr' ? 'active' : ''}" data-vlang="tr">🇹🇷 ${escapeHtml(n.title)} [TR]</button>`);
    }
    if (saved.includes('en')) {
      pills.push(`<button class="svr-pill ${state.activeViewLang === 'en' ? 'active' : ''}" data-vlang="en">🇬🇧 ${escapeHtml(n.title)} [EN]</button>`);
    }
    detailLangsBar.innerHTML = pills.join('');
    detailLangsBar.querySelectorAll('.svr-pill').forEach(btn => {
      btn.addEventListener('click', () => {
        state.activeViewLang = btn.getAttribute('data-vlang');
        renderSelectedNovelDetail();
        showToast(`📚 Görüntüleme dili "${btn.textContent.trim()}" olarak seçildi.`);
      });
    });
  }

  // Seçili novelin güncel bölüm ve okuma bilgilerini state.novels ve sol alt SON OKUNAN kartıyla eşitle
  if (Array.isArray(state.novels)) {
    const listItem = state.novels.find(x => String(x.id) === String(n.id));
    if (listItem) {
      listItem.title = n.title || listItem.title;
      listItem.total_chapters = n.total_chapters ?? listItem.total_chapters;
      listItem.downloaded_count = n.downloaded_count ?? listItem.downloaded_count;
      listItem.read_count = n.read_count ?? listItem.read_count;
      listItem.progress_pct = n.progress_pct ?? listItem.progress_pct;
      listItem.last_read_chapter = n.last_read_chapter ?? listItem.last_read_chapter;
      listItem.last_read_scroll_pct = n.last_read_scroll_pct ?? listItem.last_read_scroll_pct;
      listItem.saved_languages = n.saved_languages || [];
    }
  }
  updateSidebarContinueCard();

  const pct = n.progress_pct || 0;
  const lastCh = n.last_read_chapter || 1;
  document.getElementById('detail-progress-text').textContent = `İlerleme: ${n.read_count || 0} / ${n.total_chapters || 0} Bölüm (%${pct})`;
  document.getElementById('detail-last-read-label').textContent = `Son Okunan: Bölüm ${lastCh}`;
  document.getElementById('detail-progress-fill').style.width = `${pct}%`;

  const contBtn = document.getElementById('btn-detail-continue');
  if (contBtn) contBtn.textContent = `📖 Oku (Bölüm ${lastCh})`;

  const favBtn = document.getElementById('btn-detail-fav');
  if (favBtn) favBtn.textContent = n.is_favorite ? '❤️ Favorilerde' : '🤍 Favori Ekle';

  const catSel = document.getElementById('detail-category-select');
  if (catSel) catSel.value = n.category || 'Okunuyor';

  const missingCount = (n.chapters || []).filter(c => !c.downloaded).length;
  const dlMissingBtn = document.getElementById('btn-dl-missing-chapters');
  if (dlMissingBtn) {
    dlMissingBtn.classList.toggle('hidden', missingCount === 0);
    dlMissingBtn.textContent = `⬇️ Eksikleri İndir (${missingCount})`;
  }

  renderDetailChaptersList();
}

function renderDetailChaptersList() {
  const n = state.selectedNovel;
  const box = document.getElementById('detail-chapters-container');
  if (!n || !box) return;

  let list = (n.chapters || []).slice();
  if (!state.detailChSortAsc) {
    list.reverse();
  }

  const q = (state.detailChSearch || '').trim().toLowerCase();
  list = list.filter(c => {
    if (state.detailChFilter === 'unread' && c.is_read) return false;
    if (state.detailChFilter === 'downloaded' && !c.downloaded) return false;
    if (state.detailChFilter === 'missing' && c.downloaded) return false;
    if (q) {
      const hay = `${c.num} ${c.title || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  document.getElementById('detail-ch-total-count').textContent = String(list.length);

  if (list.length === 0) {
    box.innerHTML = `<div class="card" style="text-align:center;">Filtreye uygun bölüm bulunamadı.</div>`;
    return;
  }

  // Fast pagination to avoid thousands of simultaneous DOM elements
  state.detailChPage = state.detailChPage || 1;
  const pageSize = 70;
  const totalPages = Math.ceil(list.length / pageSize);
  if (state.detailChPage > totalPages) state.detailChPage = totalPages;
  if (state.detailChPage < 1) state.detailChPage = 1;

  const startIdx = (state.detailChPage - 1) * pageSize;
  const pageItems = list.slice(startIdx, startIdx + pageSize);

  const rowsHtml = pageItems.map(c => {
    const dlBadge = c.downloaded
      ? `<span class="badge-success">✓ İndirildi</span>`
      : `<span class="badge-muted">☁️ Çevrimiçi</span>`;
    const savedLangBadges = (c.saved_langs || [])
      .map(l => String(l || '').trim().toLowerCase())
      .filter(l => l === 'tr' || l === 'en')
      .map(l => `<span class="badge-accent">[${l.toUpperCase()}]</span>`)
      .join(' ');
    const displayTitle = (state.activeViewLang !== 'orig' && c[`title_${state.activeViewLang}`])
      ? c[`title_${state.activeViewLang}`]
      : c.title;
    const cleanRowTitle = stripChapterNumPrefix(c.num, displayTitle);
    const metaInfo = c.word_count ? `~${c.reading_time_min || 1} dk • ${c.word_count} kelime` : '';
    const isTranslatedTr = (c.saved_langs || []).includes('tr');
    const deleteTrBtnHtml = isTranslatedTr
      ? `<button class="btn btn-secondary btn-sm btn-delete-ch-tr" data-num="${c.num}" title="Sadece Bu Bölümün Çevirisini Sil (Orijinali ve Diğer Bölümleri Korur)" style="padding:5px 8px;font-size:11.5px;">🧹 Çeviriyi Sil</button>`
      : '';
    return `
      <div class="chapter-row ${c.is_read ? 'is-read' : ''}" data-num="${c.num}">
        <div class="cr-left">
          <span class="cr-num-badge">Bölüm ${c.num}</span>
          <span class="cr-title">${escapeHtml(cleanRowTitle)}</span>
          ${savedLangBadges}
        </div>
        <div class="cr-right">
          <span class="cr-meta">${metaInfo}</span>
          ${dlBadge}
          <button class="btn-sm btn-toggle-ch-read" data-num="${c.num}">
            ${c.is_read ? '✅ Okundu' : '⬜ Okunmadı'}
          </button>
          <button class="btn-sm btn-mark-upto" data-num="${c.num}" title="Bu bölüme kadar tümünü okundu işaretle">
            ⏭️ Buraya Kadar
          </button>
          ${deleteTrBtnHtml}
          <button class="btn btn-danger btn-sm btn-delete-ch-row" data-num="${c.num}" title="Bu Bölümü Sil" style="padding:5px 8px;">🗑️</button>
        </div>
      </div>
    `;
  }).join('');

  let paginationHtml = '';
  if (totalPages > 1) {
    paginationHtml = `
      <div class="ch-pagination-bar" style="display:flex;align-items:center;justify-content:center;gap:12px;margin-top:16px;padding:12px;background:var(--bg-card);border:1px solid var(--border);border-radius:10px;">
        <button class="btn btn-secondary btn-sm" id="btn-ch-prev-page" ${state.detailChPage <= 1 ? 'disabled style="opacity:0.5;"' : ''}>
          ◀ Önceki Sayfa
        </button>
        <span style="font-size:13px;font-weight:600;color:var(--text-muted);">
          Sayfa ${state.detailChPage} / ${totalPages} (${list.length} Bölüm)
        </span>
        <button class="btn btn-secondary btn-sm" id="btn-ch-next-page" ${state.detailChPage >= totalPages ? 'disabled style="opacity:0.5;"' : ''}>
          Sonraki Sayfa ▶
        </button>
      </div>
    `;
  }

  box.innerHTML = rowsHtml + paginationHtml;

  // Single delegated click listener on container (High Performance: 0 memory leaks, 0 per-button allocations)
  box.onclick = async (e) => {
    // Pagination clicks
    const prevBtn = e.target.closest('#btn-ch-prev-page');
    if (prevBtn && state.detailChPage > 1) {
      state.detailChPage--;
      renderDetailChaptersList();
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    const nextBtn = e.target.closest('#btn-ch-next-page');
    if (nextBtn && state.detailChPage < totalPages) {
      state.detailChPage++;
      renderDetailChaptersList();
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }

    const row = e.target.closest('.chapter-row');
    if (!row) return;
    const num = row.getAttribute('data-num');

    const toggleBtn = e.target.closest('.btn-toggle-ch-read');
    if (toggleBtn) {
      e.stopPropagation();
      const chObj = (n.chapters || []).find(x => String(x.num) === String(num));
      const nextState = !(chObj && chObj.is_read);
      await callApi('mark_chapter_read_state', n.id, num, nextState);
      openNovelDetailScreen(n.id);
      return;
    }

    const uptoBtn = e.target.closest('.btn-mark-upto');
    if (uptoBtn) {
      e.stopPropagation();
      await callApi('mark_chapters_up_to', n.id, num, true);
      showToast(`Bölüm ${num} ve öncesi okundu işaretlendi.`);
      openNovelDetailScreen(n.id);
      return;
    }

    const delTrBtn = e.target.closest('.btn-delete-ch-tr');
    if (delTrBtn) {
      e.stopPropagation();
      openInAppConfirmModal(
        '🧹 Çeviriyi Sil',
        `Bölüm ${num} için kaydedilmiş Türkçe çeviri silinsin mi? Orijinal İngilizce metin ve diğer bölümler kesinlikle korunacaktır.`,
        '🧹 Çeviriyi Sil',
        async () => {
          await callApi('delete_chapter_translation', n.id, num, 'tr');
          showToast(`🧹 Bölüm ${num} çevirisi silindi.`);
          openNovelDetailScreen(n.id);
          loadLibrary(true);
        }
      );
      return;
    }

    const delBtn = e.target.closest('.btn-delete-ch-row');
    if (delBtn) {
      e.stopPropagation();
      openInAppConfirmModal(
        '🗑️ Bölümü Sil',
        `Bölüm ${num} kütüphaneden silinsin mi?`,
        '🗑️ Bölümü Sil',
        async () => {
          await callApi('delete_chapter', n.id, num);
          showToast(`🗑️ Bölüm ${num} silindi.`);
          await loadLibrary(true);
          openNovelDetailScreen(n.id);
          updateSidebarContinueCard();
        }
      );
      return;
    }

    // Row click
    openChapterInReader(n.id, num, true, state.activeViewLang);
  };
}

/* ---------------- NOVEL ANALİZ, ARAMA & İNDİRİCİ ---------------- */
function isLikelyNovelUrl(val) {
  const s = (val || '').trim();
  if (!s) return false;
  if (/^(https?:\/\/|revs:\/\/)/i.test(s)) return true;
  if (/^[^\s]+\.[a-z]{2,}(\/|$)/i.test(s) && !s.includes(' ')) return true;
  return false;
}

async function handleSmartNovelInput() {
  const inp = document.getElementById('inp-novel-url');
  const q = inp ? inp.value.trim() : '';
  if (!q) {
    showToast('Lütfen bir novel bağlantısı (URL) veya novel adı yazın.');
    return;
  }
  if (isLikelyNovelUrl(q)) {
    const searchBox = document.getElementById('novel-search-results-card');
    if (searchBox) searchBox.classList.add('hidden');
    await handleProbeNovel(q);
    const pCard = document.getElementById('probe-result-card');
    if (pCard && !pCard.classList.contains('hidden')) {
      pCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  } else {
    const probeCard = document.getElementById('probe-result-card');
    if (probeCard) probeCard.classList.add('hidden');
    await handleSearchNovels();
  }
}

async function handleSearchNovels() {
  const inp = document.getElementById('inp-novel-url');
  const q = inp ? inp.value.trim() : '';
  if (!q) {
    showToast('Aramak için bir novel adı yazın.');
    return;
  }
  const btn = document.getElementById('btn-smart-fetch');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Aranıyor...';
  }
  try {
    const res = await callApi('search_novels_online', q);
    const box = document.getElementById('novel-search-results-card');
    const listEl = document.getElementById('novel-search-results-list');
    if (res && res.success && res.results && res.results.length > 0) {
      box.classList.remove('hidden');
      const countBadge = document.getElementById('novel-search-count-badge');
      if (countBadge) {
        countBadge.style.display = 'inline-block';
        countBadge.textContent = `${res.results.length} Eser Bulundu`;
      }
      const fallbackLogo = window.getThemeLogoDataUri ? window.getThemeLogoDataUri(state.settings?.theme) : 'app_icon.png';
      listEl.innerHTML = res.results.map(r => {
        const rawCover = (r.cover_url || '').trim();
        const covImgSrc = window.resolveCoverUrl(rawCover) || fallbackLogo;
        const isFallback = !rawCover;
        return `
        <div class="search-novel-card" data-probe-url="${escapeHtml(r.url)}">
          <div class="snc-cover-wrap">
            <img src="${escapeHtml(covImgSrc)}" data-raw-cover="${escapeHtml(rawCover)}" class="${isFallback ? 'fallback-r-logo' : 'snc-cover-img'}" alt="${escapeHtml(r.title)}" onerror="window.handleCoverImgError(this);" />
            <div class="snc-source-pill">${escapeHtml(r.source)}</div>
          </div>
          <div class="snc-body">
            <div class="snc-title" title="${escapeHtml(r.title)}">${escapeHtml(r.title)}</div>
            <div class="snc-author">✍️ ${escapeHtml(r.author || 'Bilinmiyor')}</div>
            <button class="btn btn-primary snc-action-btn">🔍 Bölümleri Getir</button>
          </div>
        </div>
      `;
      }).join('');
      listEl.querySelectorAll('.search-novel-card').forEach(card => {
        card.addEventListener('click', () => {
          handleProbeNovel(card.getAttribute('data-probe-url'));
        });
      });
    } else {
      showToast('Arama sonucu bulunamadı; doğrudan novel URL adresini yapıştırabilirsiniz.');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '🚀 Getir / Ara';
    }
  }
}

/* ---------------- KEŞFET: EN İYİ İNGİLİZCE WEB NOVELLER ---------------- */
let _exploreLoading = false;
async function loadExploreNovels(forceRefresh = false) {
  const container = document.getElementById('explore-novels-grid');
  if (!container) return;
  const hasRealCards = Boolean(container.querySelector('.explore-novel-card'));
  if (!forceRefresh && state.exploreLoaded && hasRealCards) return;
  if (_exploreLoading && !forceRefresh) return;
  _exploreLoading = true;

  container.innerHTML = `
    <div style="grid-column: 1 / -1; padding: 32px 16px; text-align: center; color: var(--text-muted);">
      <div class="spinner" style="margin: 0 auto 12px auto;"></div>
      <div style="font-weight: 500;">En popüler ve kaliteli web romanlar kataloğu yükleniyor...</div>
    </div>
  `;

  try {
    const res = await callApi('get_explore_novels');
    if (!res || !res.success || !res.novels || res.novels.length === 0) {
      state.exploreLoaded = false;
      container.innerHTML = '<div style="grid-column:1/-1;padding:24px;text-align:center;color:var(--text-muted);">Katalog yüklenemedi.</div>';
      return;
    }

    const novels = [...res.novels];
    if (forceRefresh) {
      for (let i = novels.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [novels[i], novels[j]] = [novels[j], novels[i]];
      }
    }

    const fallbackLogo = window.getThemeLogoDataUri ? window.getThemeLogoDataUri(state.settings?.theme) : 'app_icon.png';
    container.innerHTML = novels.map(novel => {
      const genresHtml = (novel.genres || []).slice(0, 3).map(g => `<span class="exp-genre-pill">${escapeHtml(g)}</span>`).join('');
      const rawCover = (novel.cover_url || '').trim();
      const covImgSrc = window.resolveCoverUrl(rawCover) || fallbackLogo;
      return `
        <div class="explore-novel-card">
          <div class="exp-cover-wrap">
            <img src="${escapeHtml(covImgSrc)}" data-raw-cover="${escapeHtml(rawCover)}" alt="${escapeHtml(novel.title)}" class="exp-cover-img" onerror="window.handleCoverImgError(this);" />
            <div class="exp-tag-badge">${escapeHtml(novel.tag || 'Öne Çıkan')}</div>
            <div class="exp-rating-badge">★ ${escapeHtml(novel.rating || '4.9')}</div>
          </div>
          <div class="exp-content">
            <h4 class="exp-title" title="${escapeHtml(novel.title)}">${escapeHtml(novel.title)}</h4>
            <div class="exp-author">✍️ ${escapeHtml(novel.author)}</div>
            <div class="exp-genres">${genresHtml}</div>
            <div class="exp-meta-row">
              <span class="exp-ch-count">📚 ${escapeHtml(novel.chapters_estimate)}</span>
              <span class="exp-status-pill">${escapeHtml(novel.status)}</span>
            </div>
            <p class="exp-synopsis">${escapeHtml(novel.synopsis || '')}</p>
            <button class="btn btn-primary btn-sm exp-btn-probe" data-url="${escapeHtml(novel.source_url)}" data-title="${escapeHtml(novel.title)}">
              ⚡ İncele & İndir
            </button>
          </div>
        </div>
      `;
    }).join('');

    container.querySelectorAll('.exp-btn-probe').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        const u = e.currentTarget.getAttribute('data-url');
        const t = e.currentTarget.getAttribute('data-title');
        if (u) {
          showToast(`⚡ ${t} inceleniyor, bölümler getiriliyor...`);
          const inp = document.getElementById('inp-novel-url');
          if (inp) {
            inp.value = u;
            inp.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }
          await handleProbeNovel(u);
          const pCard = document.getElementById('probe-result-card');
          if (pCard && !pCard.classList.contains('hidden')) {
            pCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        }
      });
    });
    state.exploreLoaded = true;
  } catch (err) {
    state.exploreLoaded = false;
    container.innerHTML = '<div style="grid-column:1/-1;padding:24px;text-align:center;color:var(--text-muted);">Katalog yüklenirken bir sorun oluştu.</div>';
  } finally {
    _exploreLoading = false;
  }
}

async function handleProbeNovel(overrideUrl = null) {
  const inp = document.getElementById('inp-novel-url');
  const url = overrideUrl !== null ? overrideUrl : (inp ? inp.value.trim() : '');
  if (!url) {
    showToast('Lütfen bir novel bağlantısı (URL) girin.');
    return;
  }
  if (inp && overrideUrl) inp.value = overrideUrl;

  const btn = document.getElementById('btn-smart-fetch');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '⏳ Çekiliyor...';
  }

  try {
    const res = await callApi('probe_novel_url', url);
    if (!res || !res.success) {
      showToast(res?.error || 'Novel analiz edilemedi.');
      return;
    }
    state.probedNovel = res;
    state.probedSelectedNums = new Set((res.chapters || []).map(c => String(c.num)));
    renderProbedNovelCard();
    showToast(`✅ ${res.title}: ${(res.chapters || []).length} bölüm listelendi!`);
  } catch (e) {
    showToast('Analiz sırasında hata oluştu.');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '🚀 Getir / Ara';
    }
  }
}

function renderProbedNovelCard() {
  const p = state.probedNovel;
  const card = document.getElementById('probe-result-card');
  if (!p || !card) return;
  card.classList.remove('hidden');

  const fallbackLogo = window.getThemeLogoDataUri ? window.getThemeLogoDataUri(state.settings?.theme) : 'app_icon.png';
  const cov = document.getElementById('probe-cover-box');
  if (cov) {
    const rawCover = (p.cover_url || '').trim();
    const probeCovSrc = window.resolveCoverUrl(rawCover) || fallbackLogo;
    cov.innerHTML = `<img src="${escapeHtml(probeCovSrc)}" data-raw-cover="${escapeHtml(rawCover)}" alt="Kapak" onerror="window.handleCoverImgError(this);" class="${!rawCover ? 'fallback-r-logo' : 'detail-cover-img'}" />`;
  }

  document.getElementById('probe-status-badge').textContent = p.status || 'Devam Ediyor';
  document.getElementById('probe-domain-badge').textContent = p.source_domain || '';
  document.getElementById('probe-count-badge').textContent = `${(p.chapters || []).length} Bölüm`;
  document.getElementById('probe-title').textContent = p.title || '';
  document.getElementById('probe-author').textContent = `✍️ ${p.author || 'Bilinmeyen Yazar'}`;
  document.getElementById('probe-synopsis').textContent = p.synopsis || '';

  const chs = p.chapters || [];
  if (chs.length > 0) {
    document.getElementById('inp-range-start').value = chs[0].num;
    document.getElementById('inp-range-end').value = chs[chs.length - 1].num;
  }

  const chainInp = document.getElementById('inp-chain-count');
  if (chainInp) {
    chainInp.value = p.is_single_chapter ? 10 : 1;
  }

  renderProbedChaptersList();
}

function renderProbedChaptersList() {
  const p = state.probedNovel;
  const box = document.getElementById('probe-chapters-list');
  if (!p || !box) return;

  const q = (state.probeChSearch || '').trim().toLowerCase();
  const chs = (p.chapters || []).filter(c => {
    if (!q) return true;
    return `${c.num} ${c.title}`.toLowerCase().includes(q);
  });

  document.getElementById('probe-selected-count').textContent = String(state.probedSelectedNums.size);

  box.innerHTML = chs.map(c => {
    const checked = state.probedSelectedNums.has(String(c.num)) ? 'checked' : '';
    return `
      <label class="probe-ch-item">
        <input type="checkbox" data-num="${c.num}" ${checked} />
        <span>#${c.num} — ${escapeHtml(c.title)}</span>
      </label>
    `;
  }).join('');

  box.querySelectorAll('input[type="checkbox"]').forEach(chk => {
    chk.addEventListener('change', () => {
      const n = String(chk.getAttribute('data-num'));
      if (chk.checked) state.probedSelectedNums.add(n);
      else state.probedSelectedNums.delete(n);
      document.getElementById('probe-selected-count').textContent = String(state.probedSelectedNums.size);
    });
  });
}

/* ---------------- HIZLI GEZİNME & SCRUBBER MOTORU ---------------- */
function updateReaderScrubber(pct) {
  const fill = document.getElementById('reader-scrubber-fill');
  const handle = document.getElementById('reader-scrubber-handle');
  const bubble = document.getElementById('reader-scrubber-bubble');
  const progLine = document.getElementById('reader-scroll-progress');
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  if (fill) fill.style.height = `${clamped}%`;
  if (handle) handle.style.top = `${clamped}%`;
  if (bubble) bubble.textContent = `${clamped}%`;
  if (progLine) progLine.style.width = `${clamped}%`;
}

function initReaderScrubber() {
  const scrubber = document.getElementById('reader-fast-scrubber');
  const track = document.getElementById('reader-scrubber-track');
  const canvas = document.getElementById('reader-canvas-scroll');
  if (!scrubber || !canvas || !track) return;

  let isDragging = false;

  const seekToClientY = (clientY) => {
    const rect = track.getBoundingClientRect();
    const pos = Math.max(0, Math.min(rect.height, clientY - rect.top));
    const ratio = rect.height > 0 ? (pos / rect.height) : 0;
    const maxScroll = canvas.scrollHeight - canvas.clientHeight;
    if (maxScroll > 0) {
      canvas.scrollTop = Math.round(ratio * maxScroll);
    }
    updateReaderScrubber(ratio * 100);
  };

  scrubber.addEventListener('mousedown', (e) => {
    isDragging = true;
    scrubber.classList.add('active');
    seekToClientY(e.clientY);
  });

  window.addEventListener('mousemove', (e) => {
    if (!isDragging) return;
    seekToClientY(e.clientY);
  });

  window.addEventListener('mouseup', () => {
    if (isDragging) {
      isDragging = false;
      scrubber.classList.remove('active');
    }
  });

  scrubber.addEventListener('touchstart', (e) => {
    isDragging = true;
    scrubber.classList.add('active');
    if (e.touches && e.touches[0]) seekToClientY(e.touches[0].clientY);
  }, { passive: true });

  window.addEventListener('touchmove', (e) => {
    if (!isDragging || !e.touches || !e.touches[0]) return;
    seekToClientY(e.touches[0].clientY);
  }, { passive: true });

  window.addEventListener('touchend', () => {
    if (isDragging) {
      isDragging = false;
      scrubber.classList.remove('active');
    }
  });

  canvas.addEventListener('scroll', () => {
    if (isDragging) return;
    const maxScroll = canvas.scrollHeight - canvas.clientHeight;
    const ratio = maxScroll > 0 ? (canvas.scrollTop / maxScroll) : 0;
    updateReaderScrubber(ratio * 100);
  }, { passive: true });
}

/* ---------------- OKUYUCU (KAYITLI DİLLER ARASI SIFIR-TETİKLEMELİ GEÇİŞ + ZENGİN FONT/RENK) ---------------- */
async function openChapterInReader(novelId, chapterNum, switchView = true, viewLang = null) {
  stopAutoScroll();

  const canvas = document.getElementById('reader-canvas-scroll');
  const isSameChapter = state.currentReading &&
                        state.currentReading.novelId === novelId &&
                        String(state.currentReading.chapterNum) === String(chapterNum);
  const preservedRatio = (isSameChapter && canvas && (canvas.scrollHeight - canvas.clientHeight) > 0)
    ? (canvas.scrollTop / (canvas.scrollHeight - canvas.clientHeight))
    : null;

  if (switchView) {
    switchTab('tab-okuyucu');
  }
  const requestedLang = viewLang !== null ? viewLang : (state.activeViewLang || 'orig');

  const bodyEl = document.getElementById('reader-content-body');
  if (bodyEl) {
    bodyEl.innerHTML = `<p style="text-align:center;opacity:0.75;">⏳ Bölüm yükleniyor...</p>`;
  }

  const res = await callApi('get_chapter_content', novelId, chapterNum, requestedLang);
  if (!res || !res.success) {
    if (bodyEl) {
      bodyEl.innerHTML = `
        <div class="reader-error-container" style="text-align:center;padding:50px 20px;max-width:540px;margin:40px auto;background:var(--bg-card);border:1px solid var(--border);border-radius:12px;">
          <div style="font-size:38px;margin-bottom:12px;">⚠️</div>
          <h3 style="color:var(--text-main);font-size:17px;margin-bottom:8px;">Bölüm Açılamadı</h3>
          <p style="color:#EF4444;font-size:13px;margin-bottom:20px;line-height:1.5;">${escapeHtml(res?.error || 'Bölüm içeriği diskten okunamadı veya dosya hasarlı.')}</p>
          <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm btn-reader-err-retry">🔄 Tekrar Dene</button>
            <button class="btn btn-secondary btn-sm btn-reader-err-back">📑 Bölüm Listesine Dön</button>
          </div>
        </div>
      `;
      bodyEl.querySelector('.btn-reader-err-retry')?.addEventListener('click', () => {
        openChapterInReader(novelId, chapterNum, false, requestedLang);
      });
      bodyEl.querySelector('.btn-reader-err-back')?.addEventListener('click', () => {
        switchTab('tab-kutuphane');
        openNovelDetailScreen(novelId);
      });
    }
    return;
  }

  const nov = res.novel;
  const ch = res.chapter;
  const availLangs = res.available_translations || [];
  const activeMode = res.active_lang_mode || 'orig';
  state.activeViewLang = activeMode;

  state.currentReading = {
    novelId: nov.id,
    novelTitle: nov.title,
    coverUrl: nov.cover_display_url || '',
    chapterNum: ch.num,
    chapterTitle: ch.title,
    prevNum: res.prev_chapter_num,
    nextNum: res.next_chapter_num,
    totalChapters: nov.total_chapters || 1,
    scrollPct: nov.last_read_scroll_pct || 0,
    availableTranslations: availLangs,
    detectedLang: res.detected_lang || 'tr',
    detectedLangName: res.detected_lang_name || 'Türkçe (TR)'
  };

  const displayNovelTitle = activeMode === 'orig' ? nov.title : `${nov.title} [${activeMode.toUpperCase()}]`;
  document.getElementById('reader-novel-title').textContent = displayNovelTitle;
  document.getElementById('reader-chapter-title').textContent = ch.title;
  document.getElementById('rph-novel-name').textContent = displayNovelTitle;
  document.getElementById('rph-chapter-title').textContent = ch.title;
  document.getElementById('rph-word-count').textContent = `📝 ${ch.word_count || 0} kelime`;
  document.getElementById('rph-read-time').textContent = `⏱️ ~${ch.reading_time_min || 1} dk`;

  const statsBadge = document.getElementById('reader-stats-badge');
  if (statsBadge) {
    const wc = ch.word_count || 0;
    const rm = ch.reading_time_min || Math.max(1, Math.round(wc / 180));
    statsBadge.textContent = `${wc.toLocaleString('tr-TR')} kelime • ~${rm} dk`;
  }

  const detBadge = document.getElementById('reader-detected-lang-badge');
  if (detBadge) {
    detBadge.textContent = `ORİJİNAL DİL: ${(res.detected_lang || 'tr').toUpperCase()}`;
  }
  const langStatus = document.getElementById('rph-lang-status');
  if (langStatus) {
    langStatus.textContent = activeMode === 'orig'
      ? `Orijinal (${(res.detected_lang || 'tr').toUpperCase()})`
      : `Kayıtlı Çeviri [${activeMode.toUpperCase()}] • ${res.active_engine || 'AI'}`;
  }

  const engineBadge = document.getElementById('reader-active-engine-badge');
  if (engineBadge) {
    if (activeMode !== 'orig' && res.active_engine) {
      engineBadge.style.display = 'inline-flex';
      const isAI = res.active_engine.includes('Gemini') || res.active_engine.includes('AI');
      engineBadge.innerHTML = isAI ? `🤖 ${res.active_engine}` : `⚡ ${res.active_engine}`;
      applyReaderTypographyAndTheme();
    } else {
      engineBadge.style.display = 'none';
    }
  }

  // Üst Bardaki Kayıtlı Dil Versiyonu Haplarını Oluştur (Yalnızca Kayıtlı Olanları Gösterir, Asla Çeviri Başlatmaz!)
  renderReaderSavedLangsBar();

  const glossCnt = document.getElementById('reader-glossary-count');
  if (glossCnt) {
    glossCnt.textContent = String(nov.glossary_count || 0);
  }

  bodyEl.innerHTML = ch.content_html || '<p>Bölüm içeriği boş.</p>';
  applyReaderTypographyAndTheme();

  const sel = document.getElementById('reader-chapter-select');
  if (sel) {
    sel.innerHTML = (res.chapters_brief || []).map(c => {
      const selected = String(c.num) === String(ch.num) ? 'selected' : '';
      const mark = c.is_read ? '✓ ' : '';
      return `<option value="${c.num}" ${selected}>${mark}Bölüm ${c.num}</option>`;
    }).join('');
  }

  // Modern Custom Chapter Picker Dropdown Güncellemesi
  const curChLabel = document.getElementById('reader-current-ch-label');
  if (curChLabel) {
    curChLabel.textContent = `✓ ${formatChapterHeading(ch.num, ch.title)}`;
  }
  const chListEl = document.getElementById('reader-ch-dropdown-list');
  if (chListEl && res.chapters_brief) {
    chListEl.innerHTML = res.chapters_brief.map(c => {
      const isCur = String(c.num) === String(ch.num);
      const shortTitle = stripChapterNumPrefix(c.num, c.title || '');
      return `
        <div class="rch-item ${isCur ? 'active' : ''}" data-num="${c.num}">
          <div class="rch-item-left">
            <strong>Bölüm ${c.num}</strong>
            <span class="rch-item-title">${escapeHtml(shortTitle)}</span>
          </div>
          <div class="rch-item-right">
            ${c.is_read ? '<span style="font-size:11px;color:var(--success);">✅</span>' : ''}
          </div>
        </div>
      `;
    }).join('');

    chListEl.querySelectorAll('.rch-item').forEach(item => {
      item.addEventListener('click', (e) => {
        e.stopPropagation();
        const cnum = parseInt(item.getAttribute('data-num'), 10);
        document.getElementById('menu-reader-chapter-dd')?.classList.add('hidden');
        document.getElementById('dd-group-reader-chapter')?.classList.remove('open');
        document.querySelectorAll('.reader-topbar, .modern-cmd-bar').forEach(tb => tb.classList.remove('has-open-dropdown'));
        openChapterInReader(novelId, cnum, false);
      });
    });

    const activeItem = chListEl.querySelector('.rch-item.active');
    if (activeItem) {
      setTimeout(() => activeItem.scrollIntoView({ block: 'nearest' }), 60);
    }
  }

  document.getElementById('btn-reader-prev').disabled = (res.prev_chapter_num === null);
  document.getElementById('btn-reader-next').disabled = (res.next_chapter_num === null);
  document.getElementById('btn-footer-prev').disabled = (res.prev_chapter_num === null);
  document.getElementById('btn-footer-next').disabled = (res.next_chapter_num === null);

  if (canvas) {
    if (preservedRatio !== null && preservedRatio > 0) {
      requestAnimationFrame(() => {
        const maxScroll = canvas.scrollHeight - canvas.clientHeight;
        canvas.scrollTop = Math.round(preservedRatio * maxScroll);
        updateReaderScrubber(preservedRatio * 100);
      });
    } else {
      canvas.scrollTop = 0;
      updateReaderScrubber(0);
    }
  }

  updateBottomAndHeaderReadingBars();
  loadLibrary(true);
}

function openReader(novelId, chapterNum, viewLang = 'tr') {
  return openChapterInReader(novelId, chapterNum, true, viewLang);
}
window.openReader = openReader;

function renderReaderSavedLangsBar() {
  const bar = document.getElementById('reader-saved-langs-bar');
  if (!bar) return;
  const cur = state.currentReading;
  const origCode = (cur.detectedLang || 'orig').toUpperCase();
  const avail = cur.availableTranslations || [];

  const pills = [
    `<button class="svr-pill ${state.activeViewLang === 'orig' ? 'active' : ''}" data-vlang="orig" title="Orijinal Metni Göster">Orijinal (${origCode})</button>`
  ];
  if (avail.includes('tr')) {
    pills.push(`<button class="svr-pill ${state.activeViewLang === 'tr' ? 'active' : ''}" data-vlang="tr" title="Kayıtlı Türkçe [TR] Versiyonunu Göster">🇹🇷 [TR]</button>`);
  }
  if (avail.includes('en')) {
    pills.push(`<button class="svr-pill ${state.activeViewLang === 'en' ? 'active' : ''}" data-vlang="en" title="Kayıtlı İngilizce [EN] Versiyonunu Göster">🇬🇧 [EN]</button>`);
  }

  bar.innerHTML = pills.join('');
  bar.querySelectorAll('.svr-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      const targetLang = btn.getAttribute('data-vlang');
      if (targetLang === state.activeViewLang) return;
      // SADECE kayıtlı versiyonu diskten yükler, ASLA çeviri başlatmaz!
      openChapterInReader(cur.novelId, cur.chapterNum, false, targetLang);
    });
  });
}

async function triggerSaveNewTranslation(targetLang) {
  const inpKeyVal = document.getElementById('inp-gemini-apikey')?.value?.trim();
  if (inpKeyVal) {
    await callApi('save_settings', { gemini_api_key: inpKeyVal });
  }

  const cur = state.currentReading;
  if (!cur || !cur.novelId) return;

  const btnId = targetLang === 'tr' ? 'btn-translate-save-tr' : 'btn-translate-save-en';
  const btn = document.getElementById(btnId);
  const origLabel = btn ? btn.textContent : '';
  if (btn) {
    btn.disabled = true;
    btn.textContent = `⏳ [${targetLang.toUpperCase()}] Çevriliyor & Kaydediliyor...`;
  }
  try {
    const res = await callApi('translate_chapter', cur.novelId, cur.chapterNum, targetLang, true);
    if (res && res.success) {
      await openChapterInReader(cur.novelId, cur.chapterNum, false, targetLang);
      const glossRes = await callApi('get_novel_glossary', cur.novelId);
      const glossCount = Object.keys((glossRes && glossRes.glossary) || {}).length;
      const countEl = document.getElementById('reader-glossary-count');
      if (countEl) countEl.textContent = String(glossCount);
      const newCount = res.new_glossary_count || 0;
      if (newCount > 0) {
        showToast(`✅ Çeviri tamamlandı! (📘 ${newCount} yeni kavram/özel isim sözlüğe eklendi, toplam: ${glossCount})`);
      } else {
        showToast(`✅ Bölüm çevrildi ve [${targetLang.toUpperCase()}] olarak kaydedildi! (📘 Sözlük: ${glossCount} terim)`);
      }
    } else {
      showToast(res?.error || 'Çeviri sırasında hata oluştu.');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = origLabel;
    }
  }
}

async function openGlossaryModal(novelId, novelTitle) {
  const modal = document.getElementById('modal-custom-novel');
  const modalCard = modal ? modal.querySelector('.modal-card') : null;
  const titleEl = document.getElementById('modal-custom-title');
  const bodyEl = document.getElementById('modal-custom-body');
  if (!modal || !bodyEl) return;

  if (modalCard) {
    modalCard.style.width = '780px';
    modalCard.style.maxWidth = '94vw';
  }

  const res = await callApi('get_novel_glossary', novelId);
  const initialGloss = (res && res.glossary) || {};

  // Çalışma kopyası: [{ key, val, origVal }]
  let entries = Object.entries(initialGloss).map(([k, v]) => ({
    key: String(k),
    val: String(v),
    origVal: String(v),
  }));

  // Geriye dönük düzeltme kuralları: [{ old, new }]
  let syncRules = [];
  let activeTab = 'list'; // 'list' | 'bulk' | 'sync'
  let searchQuery = '';
  let sortMode = 'key-asc'; // 'key-asc' | 'key-desc' | 'val-asc' | 'val-desc'

  modal.classList.remove('hidden');
  titleEl.textContent = `📘 ${novelTitle} — Kavram Defteri (${entries.length})`;

  bodyEl.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="btn btn-sm btn-primary" id="btn-gloss-tab-list">📋 Liste</button>
        <button class="btn btn-sm btn-secondary" id="btn-gloss-tab-bulk">📝 Düz Metin</button>
        <button class="btn btn-sm btn-secondary" id="btn-gloss-tab-sync">🔄 Bölümlere Uygula</button>
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex:1;min-width:240px;justify-content:flex-end;">
        <input type="text" id="inp-gloss-search" class="form-control" placeholder="🔍 Terim veya çeviri ara..." style="max-width:240px;padding:6px 10px;font-size:12.5px;" />
        <select id="sel-gloss-sort" class="form-control" style="max-width:160px;padding:6px 8px;font-size:12.5px;">
          <option value="key-asc">A → Z (Orijinal)</option>
          <option value="key-desc">Z → A (Orijinal)</option>
          <option value="val-asc">A → Z (Türkçe)</option>
          <option value="val-desc">Z → A (Türkçe)</option>
        </select>
      </div>
    </div>

    <div id="gloss-pane-list">
      <div style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
        <input type="text" id="inp-gloss-new-key" class="form-control" placeholder="Orijinal (ör. Mr. Chariot | The Chariot)" style="flex:1;min-width:180px;padding:6px 10px;font-size:12.5px;" />
        <input type="text" id="inp-gloss-new-val" class="form-control" placeholder="Türkçe Karşılığı (ör. Bay Chariot)" style="flex:1;min-width:160px;padding:6px 10px;font-size:12.5px;" />
        <button class="btn btn-sm btn-primary" id="btn-gloss-add-row">➕ Ekle</button>
      </div>
      <p style="font-size:11.5px;color:var(--text-muted);margin:0 0 8px 0;line-height:1.4;">
        💡 <code>Mr. Chariot = Bay Chariot</code> yazdığınızda metindeki <code>The Chariot</code> gibi ön ek varyantları da otomatik yakalanır. İsterseniz <code>|</code> ile ek varyant yazabilirsiniz.
      </p>
      <div id="gloss-filter-info" style="font-size:11.5px;color:var(--text-muted);margin-bottom:6px;"></div>
      <div id="gloss-list-container" style="max-height:310px;overflow-y:auto;border:1px solid var(--border-color,rgba(255,255,255,0.12));border-radius:8px;padding:6px;display:flex;flex-direction:column;gap:5px;"></div>
    </div>

    <div id="gloss-pane-bulk" class="hidden">
      <p style="font-size:12px;color:var(--text-muted);margin:0 0 6px 0;line-height:1.4;">
        Her satıra <code>Orijinal Terim = Çevirisi</code> yazın (alfabetik sıralı). Liste görünümüyle anlık senkronize çalışır.
      </p>
      <textarea id="mdl-glossary-text" style="min-height:280px;width:100%;font-family:Consolas,monospace;font-size:12.5px;" placeholder="Mr. Chariot | The Chariot = Bay Chariot&#10;Shadow Monarch = Gölge Hükümdarı"></textarea>
    </div>

    <div id="gloss-pane-sync" class="hidden">
      <p style="font-size:12px;color:var(--text-muted);margin:0 0 8px 0;line-height:1.45;">
        Sözlükte değiştirdiğiniz veya önceden hatalı çevrilmiş ifadeleri <strong>daha önce çevrilmiş tüm bölümlerde</strong> tek tıkla güncelleyin.
      </p>
      <div style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
        <input type="text" id="inp-sync-old" class="form-control" placeholder="Eski İfade (ör. Bay Araba)" style="flex:1;min-width:160px;padding:6px 10px;font-size:12.5px;" />
        <input type="text" id="inp-sync-new" class="form-control" placeholder="Yeni İfade (ör. Bay Chariot)" style="flex:1;min-width:160px;padding:6px 10px;font-size:12.5px;" />
        <button class="btn btn-sm btn-secondary" id="btn-sync-add-rule">➕ Kural Ekle</button>
      </div>
      <div id="gloss-sync-rules" style="max-height:130px;overflow-y:auto;display:flex;flex-direction:column;gap:4px;margin-bottom:8px;"></div>
      <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;flex-wrap:wrap;">
        <label style="font-size:12px;display:flex;align-items:center;gap:5px;color:var(--text-muted);cursor:pointer;">
          <input type="checkbox" id="chk-sync-case" /> Büyük/küçük harf duyarlı
        </label>
        <button class="btn btn-sm btn-secondary" id="btn-sync-preview">🔍 Bölümlerde Önizle</button>
        <button class="btn btn-sm btn-primary" id="btn-sync-apply">✅ Çevrilmiş Bölümlere Uygula</button>
      </div>
      <div id="gloss-sync-preview-box" style="max-height:185px;overflow-y:auto;border:1px solid var(--border-color,rgba(255,255,255,0.12));border-radius:8px;padding:8px;font-size:12px;color:var(--text-muted);">
        Önizleme görmek için kural ekleyip <strong>Bölümlerde Önizle</strong> butonuna tıklayın.
      </div>
    </div>

    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--border-color,rgba(255,255,255,0.1));flex-wrap:wrap;">
      <button class="btn btn-secondary" id="btn-mdl-reset-glossary" style="color:var(--danger,#ef4444);border-color:rgba(239,68,68,0.35);">🧹 Sözlüğü Sıfırla</button>
      <div style="display:flex;gap:8px;align-items:center;">
        <button class="btn btn-primary" id="btn-mdl-save-glossary">💾 Sözlüğü Kaydet</button>
      </div>
    </div>
  `;

  const sortEntries = (list) => {
    const copy = [...list];
    const cmp = (a, b) => a.localeCompare(b, 'tr', { sensitivity: 'base' });
    if (sortMode === 'key-asc') copy.sort((a, b) => cmp(a.key, b.key));
    else if (sortMode === 'key-desc') copy.sort((a, b) => cmp(b.key, a.key));
    else if (sortMode === 'val-asc') copy.sort((a, b) => cmp(a.val, b.val));
    else if (sortMode === 'val-desc') copy.sort((a, b) => cmp(b.val, a.val));
    return copy;
  };

  const updateTitleCount = () => {
    titleEl.textContent = `📘 ${novelTitle} — Kavram Defteri (${entries.length})`;
  };

  const syncBulkFromEntries = () => {
    const txt = document.getElementById('mdl-glossary-text');
    if (!txt) return;
    const sorted = sortEntries(entries);
    txt.value = sorted.map(e => `${e.key} = ${e.val}`).join('\n');
  };

  const syncEntriesFromBulk = () => {
    const txt = document.getElementById('mdl-glossary-text');
    if (!txt) return;
    const origMap = new Map(entries.map(e => [e.key.toLowerCase(), e.origVal]));
    const parsed = [];
    const seen = new Set();
    (txt.value || '').split(/\r?\n/).forEach(line => {
      const idx = line.indexOf('=');
      if (idx > 0) {
        const k = line.slice(0, idx).trim();
        const v = line.slice(idx + 1).trim();
        if (k && v && !seen.has(k.toLowerCase())) {
          seen.add(k.toLowerCase());
          parsed.push({
            key: k,
            val: v,
            origVal: origMap.has(k.toLowerCase()) ? origMap.get(k.toLowerCase()) : v,
          });
        }
      }
    });
    entries = parsed;
    updateTitleCount();
  };

  const collectPendingChangesToSyncRules = () => {
    entries.forEach(e => {
      if (e.origVal && e.val && e.origVal !== e.val) {
        const exists = syncRules.some(r => r.old === e.origVal && r.new === e.val);
        if (!exists) syncRules.push({ old: e.origVal, new: e.val });
      }
    });
  };

  const renderSyncRules = () => {
    const box = document.getElementById('gloss-sync-rules');
    if (!box) return;
    if (!syncRules.length) {
      box.innerHTML = `<div style="font-size:12px;color:var(--text-muted);padding:4px 2px;">Henüz değiştirme kuralı eklenmedi. Yukarıdan ekleyebilir veya Liste sekmesinde bir terimi düzenleyebilirsiniz.</div>`;
      return;
    }
    box.innerHTML = syncRules.map((r, idx) => `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 8px;border-radius:6px;background:rgba(255,255,255,0.04);font-size:12.5px;">
        <span><code style="color:#f87171;">${escapeHtml(r.old)}</code> → <code style="color:#4ade80;">${escapeHtml(r.new)}</code></span>
        <button class="btn-icon" data-sync-del="${idx}" title="Kuralı kaldır" style="font-size:12px;">✕</button>
      </div>
    `).join('');
    box.querySelectorAll('[data-sync-del]').forEach(btn => {
      btn.onclick = () => {
        const idx = parseInt(btn.getAttribute('data-sync-del'), 10);
        if (!isNaN(idx)) {
          syncRules.splice(idx, 1);
          renderSyncRules();
        }
      };
    });
  };

  const renderList = () => {
    const container = document.getElementById('gloss-list-container');
    const infoEl = document.getElementById('gloss-filter-info');
    if (!container) return;

    const q = (searchQuery || '').trim().toLocaleLowerCase('tr');
    const sorted = sortEntries(entries);
    const filtered = q
      ? sorted.filter(e =>
          e.key.toLocaleLowerCase('tr').includes(q) ||
          e.val.toLocaleLowerCase('tr').includes(q)
        )
      : sorted;

    if (infoEl) {
      infoEl.textContent = q
        ? `${filtered.length} / ${entries.length} terim gösteriliyor`
        : `Toplam ${entries.length} terim (alfabetik sıralı)`;
    }

    if (!filtered.length) {
      container.innerHTML = `<div style="padding:18px;text-align:center;color:var(--text-muted);font-size:12.5px;">${q ? 'Aramayla eşleşen terim bulunamadı.' : 'Henüz kavram eklenmemiş.'}</div>`;
      return;
    }

    container.innerHTML = filtered.map((e) => {
      const realIdx = entries.indexOf(e);
      const isModified = e.origVal && e.origVal !== e.val;
      return `
        <div style="display:flex;align-items:center;gap:6px;padding:3px 4px;border-radius:6px;${isModified ? 'background:rgba(250,204,21,0.08);' : ''}">
          <input type="text" class="form-control gloss-row-key" data-idx="${realIdx}" value="${escapeHtml(e.key)}" style="flex:1;padding:5px 8px;font-size:12.5px;" />
          <span style="color:var(--text-muted);font-size:12px;">→</span>
          <input type="text" class="form-control gloss-row-val" data-idx="${realIdx}" value="${escapeHtml(e.val)}" style="flex:1;padding:5px 8px;font-size:12.5px;" />
          <button class="btn-icon gloss-row-del" data-idx="${realIdx}" title="Sil" style="color:var(--danger,#ef4444);padding:4px 6px;">🗑️</button>
        </div>
      `;
    }).join('');

    container.querySelectorAll('.gloss-row-key').forEach(inp => {
      inp.onchange = () => {
        const idx = parseInt(inp.getAttribute('data-idx'), 10);
        if (!isNaN(idx) && entries[idx]) entries[idx].key = inp.value.trim();
      };
    });
    container.querySelectorAll('.gloss-row-val').forEach(inp => {
      inp.onchange = () => {
        const idx = parseInt(inp.getAttribute('data-idx'), 10);
        if (!isNaN(idx) && entries[idx]) {
          entries[idx].val = inp.value.trim();
          renderList();
        }
      };
    });
    container.querySelectorAll('.gloss-row-del').forEach(btn => {
      btn.onclick = () => {
        const idx = parseInt(btn.getAttribute('data-idx'), 10);
        if (!isNaN(idx)) {
          entries.splice(idx, 1);
          updateTitleCount();
          renderList();
        }
      };
    });
  };

  const switchTab = (tab) => {
    if (activeTab === 'bulk' && tab !== 'bulk') syncEntriesFromBulk();
    activeTab = tab;
    const pList = document.getElementById('gloss-pane-list');
    const pBulk = document.getElementById('gloss-pane-bulk');
    const pSync = document.getElementById('gloss-pane-sync');
    const bList = document.getElementById('btn-gloss-tab-list');
    const bBulk = document.getElementById('btn-gloss-tab-bulk');
    const bSync = document.getElementById('btn-gloss-tab-sync');
    const searchInp = document.getElementById('inp-gloss-search');
    const sortSel = document.getElementById('sel-gloss-sort');

    [pList, pBulk, pSync].forEach(p => p && p.classList.add('hidden'));
    [bList, bBulk, bSync].forEach(b => {
      if (!b) return;
      b.classList.remove('btn-primary');
      b.classList.add('btn-secondary');
    });

    if (tab === 'list') {
      pList?.classList.remove('hidden');
      bList?.classList.replace('btn-secondary', 'btn-primary');
      if (searchInp) searchInp.disabled = false;
      if (sortSel) sortSel.disabled = false;
      renderList();
    } else if (tab === 'bulk') {
      pBulk?.classList.remove('hidden');
      bBulk?.classList.replace('btn-secondary', 'btn-primary');
      if (searchInp) searchInp.disabled = true;
      if (sortSel) sortSel.disabled = false;
      syncBulkFromEntries();
    } else if (tab === 'sync') {
      pSync?.classList.remove('hidden');
      bSync?.classList.replace('btn-secondary', 'btn-primary');
      if (searchInp) searchInp.disabled = true;
      if (sortSel) sortSel.disabled = true;
      collectPendingChangesToSyncRules();
      renderSyncRules();
    }
  };

  document.getElementById('btn-gloss-tab-list').onclick = () => switchTab('list');
  document.getElementById('btn-gloss-tab-bulk').onclick = () => switchTab('bulk');
  document.getElementById('btn-gloss-tab-sync').onclick = () => switchTab('sync');

  document.getElementById('inp-gloss-search').oninput = (ev) => {
    searchQuery = ev.target.value || '';
    if (activeTab === 'list') renderList();
  };
  document.getElementById('sel-gloss-sort').onchange = (ev) => {
    sortMode = ev.target.value || 'key-asc';
    if (activeTab === 'list') renderList();
    else if (activeTab === 'bulk') syncBulkFromEntries();
  };

  document.getElementById('btn-gloss-add-row').onclick = () => {
    const kInp = document.getElementById('inp-gloss-new-key');
    const vInp = document.getElementById('inp-gloss-new-val');
    const k = (kInp.value || '').trim();
    const v = (vInp.value || '').trim();
    if (!k || !v) {
      showToast('Lütfen hem orijinal terimi hem de Türkçe karşılığını girin.', 'error');
      return;
    }
    const existing = entries.find(e => e.key.toLowerCase() === k.toLowerCase());
    if (existing) {
      existing.val = v;
      showToast(`"${k}" güncellendi.`);
    } else {
      entries.push({ key: k, val: v, origVal: v });
      showToast(`"${k}" eklendi.`);
    }
    kInp.value = '';
    vInp.value = '';
    updateTitleCount();
    renderList();
  };

  document.getElementById('btn-sync-add-rule').onclick = () => {
    const oInp = document.getElementById('inp-sync-old');
    const nInp = document.getElementById('inp-sync-new');
    const oldT = (oInp.value || '').trim();
    const newT = (nInp.value || '').trim();
    if (!oldT || !newT || oldT === newT) {
      showToast('Farklı bir Eski ve Yeni ifade girin.', 'error');
      return;
    }
    if (!syncRules.some(r => r.old === oldT && r.new === newT)) {
      syncRules.push({ old: oldT, new: newT });
    }
    oInp.value = '';
    nInp.value = '';
    renderSyncRules();
  };

  document.getElementById('btn-sync-preview').onclick = async () => {
    const box = document.getElementById('gloss-sync-preview-box');
    if (!syncRules.length) {
      showToast('Önizleme için en az bir kural ekleyin.', 'error');
      return;
    }
    const caseSensitive = !!document.getElementById('chk-sync-case')?.checked;
    box.innerHTML = '⏳ Çevrilmiş bölümler taranıyor...';
    const pRes = await callApi('preview_glossary_sync', novelId, syncRules, 'tr', caseSensitive);
    if (!pRes || !pRes.success) {
      box.innerHTML = `<span style="color:var(--danger,#ef4444);">${escapeHtml((pRes && pRes.error) || 'Önizleme başarısız.')}</span>`;
      return;
    }
    if (!pRes.total_matches) {
      box.innerHTML = 'ℹ️ Çevrilmiş bölümlerde bu kurallarla eşleşen ifade bulunamadı.';
      return;
    }
    const sampleHtml = (pRes.samples || []).map(s => `
      <div style="padding:5px 6px;border-bottom:1px solid rgba(255,255,255,0.06);">
        <div style="font-weight:600;color:var(--text-primary);margin-bottom:2px;">Bölüm ${escapeHtml(String(s.chapter_num))}</div>
        <div style="color:#f87171;">- ...${escapeHtml(s.before)}...</div>
        <div style="color:#4ade80;">+ ...${escapeHtml(s.after)}...</div>
      </div>
    `).join('');
    box.innerHTML = `
      <div style="font-weight:600;color:var(--text-primary);margin-bottom:6px;">
        ✅ ${pRes.affected_chapters} bölümde toplam ${pRes.total_matches} eşleşme bulundu:
      </div>
      ${sampleHtml}
    `;
  };

  document.getElementById('btn-sync-apply').onclick = async () => {
    const box = document.getElementById('gloss-sync-preview-box');
    if (!syncRules.length) {
      showToast('Uygulamak için en az bir kural ekleyin.', 'error');
      return;
    }
    const caseSensitive = !!document.getElementById('chk-sync-case')?.checked;
    box.innerHTML = '⏳ Çevrilmiş bölümler güncelleniyor...';
    const aRes = await callApi('apply_glossary_sync', novelId, syncRules, 'tr', caseSensitive);
    if (!aRes || !aRes.success) {
      box.innerHTML = `<span style="color:var(--danger,#ef4444);">${escapeHtml((aRes && aRes.error) || 'Güncelleme başarısız.')}</span>`;
      return;
    }
    box.innerHTML = `<div style="color:#4ade80;font-weight:600;">✅ ${aRes.affected_chapters} bölümde toplam ${aRes.total_matches} ifade güncellendi!</div>`;
    showToast(`🔄 ${aRes.affected_chapters} bölümde ${aRes.total_matches} ifade güncellendi!`);
    // Okuyucu şu an bu novelin çevrilmiş bölümündeyse anında yenile
    if (state.currentReading && state.currentReading.novelId === novelId && typeof loadChapterIntoReader === 'function') {
      try {
        await loadChapterIntoReader(novelId, state.currentReading.chapterNum, state.currentReading.viewLang || 'tr');
      } catch (_) {}
    }
  };

  document.getElementById('btn-mdl-reset-glossary')?.addEventListener('click', () => {
    openInAppConfirmModal(
      '📘 Terim Sözlüğünü Sıfırla',
      `"${novelTitle}" için kaydedilmiş tüm kavram ve özel terim sözlüğü sıfırlanacaktır. Emin misiniz?`,
      '🧹 Evet, Sıfırla',
      async () => {
        const rRes = await callApi('reset_novel_glossary', novelId);
        if (rRes && rRes.success) {
          entries = [];
          syncRules = [];
          updateTitleCount();
          syncBulkFromEntries();
          renderList();
          const cntEl = document.getElementById('reader-glossary-count');
          if (cntEl) cntEl.textContent = '0';
          showToast('🧹 Terim sözlüğü sıfırlandı.');
        } else {
          showToast((rRes && rRes.error) || 'Sözlük sıfırlanamadı.', 'error');
        }
      }
    );
  });

  document.getElementById('btn-mdl-save-glossary').onclick = async () => {
    if (activeTab === 'bulk') syncEntriesFromBulk();
    const dict = {};
    entries.forEach(e => {
      const k = (e.key || '').trim();
      const v = (e.val || '').trim();
      if (k && v) dict[k] = v;
    });
    const sRes = await callApi('save_novel_glossary', novelId, dict);
    if (sRes && sRes.success) {
      const cntEl = document.getElementById('reader-glossary-count');
      if (cntEl) cntEl.textContent = String(sRes.count || 0);
      const changed = sRes.changed_terms || [];
      if (changed.length > 0) {
        changed.forEach(c => {
          if (!syncRules.some(r => r.old === c.old && r.new === c.new)) {
            syncRules.push({ old: c.old, new: c.new });
          }
        });
        entries.forEach(e => { e.origVal = e.val; });
        showToast(`📘 Sözlük kaydedildi (${sRes.count} terim). ${changed.length} değişiklik için "Bölümlere Uygula" açıldı!`);
        switchTab('sync');
      } else {
        modal.classList.add('hidden');
        showToast(`📘 Terim sözlüğü kaydedildi (${sRes.count} terim)!`);
      }
    } else {
      showToast((sRes && sRes.error) || 'Sözlük kaydedilemedi.', 'error');
    }
  };

  renderList();
}

function updateBottomAndHeaderReadingBars() {
  const cur = state.currentReading;
  const headerPill = document.getElementById('header-active-reading-pill');
  const headerText = document.getElementById('header-reading-text');

  if (!cur || !cur.novelTitle || !cur.novelId) {
    if (headerPill) headerPill.classList.add('hidden');
    if (headerText) headerText.textContent = '';
    return;
  }

  if (headerPill) headerPill.classList.remove('hidden');
  const chWord = _isEn() ? 'Chapter' : 'Bölüm';
  if (headerText) headerText.textContent = `${cur.novelTitle} • ${chWord} ${cur.chapterNum || 1}`;
  document.getElementById('brb-novel-title').textContent = cur.novelTitle;
  document.getElementById('brb-chapter-title').textContent = cur.chapterTitle || `${chWord} ${cur.chapterNum || 1}`;
  document.getElementById('brb-pct-label').textContent = _isEn() ? `${cur.scrollPct || 0}%` : `%${cur.scrollPct || 0}`;
  document.getElementById('brb-progress-fill').style.width = `${cur.scrollPct || 0}%`;
  document.getElementById('brb-ch-counter').textContent = `${chWord} ${cur.chapterNum || 1} / ${cur.totalChapters || 1}`;

  const npThumb = document.getElementById('np-thumb');
  if (npThumb) {
    if (cur.coverUrl) {
      npThumb.setAttribute('data-has-custom-thumb', '1');
      npThumb.src = cur.coverUrl;
    } else {
      npThumb.removeAttribute('data-has-custom-thumb');
      npThumb.src = window.getThemeLogoDataUri(state.settings.theme);
    }
  }
}

function updateSidebarContinueCard(overrideNovel = null) {
  const activeId = overrideNovel?.id || state.currentReading?.novelId || null;
  const matched = (activeId && Array.isArray(state.novels))
    ? state.novels.find(n => String(n.id) === String(activeId))
    : null;
  const topNovel = overrideNovel || matched || (state.novels && state.novels[0]);
  if (!topNovel) return;
  const isReadingThis = Boolean(state.currentReading && String(state.currentReading.novelId) === String(topNovel.id));
  const ch = Number((isReadingThis && state.currentReading.chapterNum) || topNovel.last_read_chapter || 1);
  const tot = Math.max(1, Number(topNovel.total_chapters || (Array.isArray(topNovel.chapters) ? topNovel.chapters.length : 0) || 1));
  const readPct = Number(topNovel.progress_pct || 0);
  const scrollPct = Number(
    (isReadingThis && typeof state.currentReading.scrollPct === 'number')
      ? state.currentReading.scrollPct
      : (topNovel.last_read_scroll_pct || 0)
  );
  const displayPct = readPct > 0 ? readPct : scrollPct;
  const chWord = _isEn() ? 'Chapter' : 'Bölüm';
  const pctLabel = _isEn()
    ? (readPct > 0 ? `${readPct}%` : (scrollPct > 0 ? `Reading ${scrollPct}%` : '0%'))
    : (readPct > 0 ? `%${readPct}` : (scrollPct > 0 ? `Okuma %${scrollPct}` : '%0'));
  const titleEl = document.getElementById('scc-novel-title');
  const subEl = document.getElementById('scc-chapter-label');
  const fillEl = document.getElementById('scc-progress-fill');
  if (titleEl) titleEl.textContent = topNovel.title;
  if (subEl) subEl.textContent = `${chWord} ${ch} / ${tot} • ${pctLabel}`;
  if (fillEl) fillEl.style.width = `${Math.min(100, Math.max(0, displayPct))}%`;
}

function applyReaderTypographyAndTheme() {
  const s = state.settings;
  const canvas = document.getElementById('reader-canvas-scroll');
  const paper = document.getElementById('reader-paper');
  const body = document.getElementById('reader-content-body');
  if (!canvas || !paper || !body) return;

  canvas.setAttribute('data-reader-theme', s.reader_theme || 'app-theme');
  document.getElementById('tab-okuyucu')?.setAttribute('data-reader-theme', s.reader_theme || 'app-theme');
  const isOLED = document.documentElement.getAttribute('data-theme') === 'oled' || s.reader_theme === 'oled-night';
  const rphNovel = document.getElementById('rph-novel-name');
  if (rphNovel) {
    rphNovel.style.color = isOLED ? '#E2E8F0' : 'var(--accent)';
  }
  const engineBadge = document.getElementById('reader-active-engine-badge');
  if (engineBadge) {
    if (isOLED) {
      engineBadge.style.setProperty('background', 'rgba(255, 255, 255, 0.08)', 'important');
      engineBadge.style.setProperty('border', '1px solid rgba(255, 255, 255, 0.22)', 'important');
      engineBadge.style.setProperty('color', '#FFFFFF', 'important');
    } else {
      const appTh = document.documentElement.getAttribute('data-theme') || 'purple';
      if (appTh === 'cyan') {
        engineBadge.style.setProperty('background', 'rgba(6, 182, 212, 0.12)', 'important');
        engineBadge.style.setProperty('border', '1px solid rgba(6, 182, 212, 0.35)', 'important');
        engineBadge.style.setProperty('color', '#22D3EE', 'important');
      } else if (appTh === 'emerald') {
        engineBadge.style.setProperty('background', 'rgba(16, 185, 129, 0.12)', 'important');
        engineBadge.style.setProperty('border', '1px solid rgba(16, 185, 129, 0.35)', 'important');
        engineBadge.style.setProperty('color', '#34D399', 'important');
      } else if (appTh === 'oled') {
        engineBadge.style.setProperty('background', 'rgba(255, 255, 255, 0.08)', 'important');
        engineBadge.style.setProperty('border', '1px solid rgba(255, 255, 255, 0.22)', 'important');
        engineBadge.style.setProperty('color', '#FFFFFF', 'important');
      } else {
        engineBadge.style.setProperty('background', 'rgba(168, 85, 247, 0.12)', 'important');
        engineBadge.style.setProperty('border', '1px solid rgba(168, 85, 247, 0.35)', 'important');
        engineBadge.style.setProperty('color', '#C084FC', 'important');
      }
    }
  }
  if (s.reader_theme === 'custom-bg' && s.reader_custom_bg) {
    canvas.style.backgroundColor = s.reader_custom_bg;
  } else {
    canvas.style.backgroundColor = '';
  }

  paper.style.maxWidth = `${s.reader_max_width || 780}px`;

  const fontMap = {
    georgia: 'Georgia, "Times New Roman", serif',
    palatino: '"Palatino Linotype", "Book Antiqua", Palatino, serif',
    garamond: 'Garamond, Baskerville, "Times New Roman", serif',
    cambria: 'Cambria, Constantia, Georgia, serif',
    sans: '"Segoe UI", Inter, -apple-system, BlinkMacSystemFont, Roboto, sans-serif',
    verdana: 'Verdana, Tahoma, Geneva, sans-serif',
    trebuchet: '"Trebuchet MS", "Lucida Sans Unicode", sans-serif',
    calibri: 'Calibri, "Century Gothic", sans-serif',
    comic: '"Comic Sans MS", "Comic Neue", cursive, sans-serif',
    mono: 'Consolas, "Cascadia Mono", "Courier New", monospace',
    serif: 'Georgia, "Times New Roman", serif'
  };
  body.style.fontFamily = fontMap[s.reader_font_family] || fontMap.georgia;
  body.style.fontSize = `${s.reader_font_size || 19}px`;
  body.style.lineHeight = String(s.reader_line_height || 1.85);
  const align = s.reader_text_align || 'left';
  body.className = `reader-content-body align-${align}`;
  body.style.setProperty('--reader-text-align', align);
  body.style.textAlign = align;
  body.style.setProperty('--reader-para-spacing', `${s.reader_para_spacing || 18}px`);
  body.querySelectorAll('p').forEach(p => { p.style.textAlign = align; });

  if (s.reader_text_color && s.reader_text_color !== 'auto') {
    body.style.color = s.reader_text_color;
    paper.style.color = s.reader_text_color;
  } else {
    body.style.color = '';
    paper.style.color = '';
  }

  document.getElementById('lbl-r-fontsize').textContent = `${s.reader_font_size || 19}px`;
  document.getElementById('rng-r-fontsize').value = s.reader_font_size || 19;
  document.getElementById('lbl-r-lineheight').textContent = String(s.reader_line_height || 1.85);
  document.getElementById('lbl-r-maxwidth').textContent = `${s.reader_max_width || 780}px`;
  const alignLabels = { left: 'Sola Yaslı', center: 'Ortalı', right: 'Sağa Yaslı', justify: 'İki Yana Yaslı' };
  const btnAlignToggle = document.getElementById('btn-r-align-toggle');
  if (btnAlignToggle) btnAlignToggle.textContent = alignLabels[align] || 'Sola Yaslı';

  document.querySelectorAll('.align-pill').forEach(pill => {
    pill.classList.toggle('active', pill.getAttribute('data-align') === align);
  });

  const fontSel = document.getElementById('sel-reader-font');
  if (fontSel && fontMap[s.reader_font_family]) fontSel.value = s.reader_font_family;

  const quickSel = document.getElementById('brb-quick-rtheme');
  if (quickSel && s.reader_theme !== 'custom-bg') quickSel.value = s.reader_theme || 'app-theme';

  document.querySelectorAll('.rt-swatch').forEach(sw => {
    sw.classList.toggle('active', sw.getAttribute('data-rtheme') === s.reader_theme);
  });
  document.querySelectorAll('#reader-textcolor-swatches .color-dot').forEach(dot => {
    dot.classList.toggle('active', dot.getAttribute('data-tcolor') === (s.reader_text_color || 'auto'));
  });
}

function toggleAutoScroll() {
  const btn = document.getElementById('btn-reader-autoscroll');
  if (state.autoScrollTimer) {
    stopAutoScroll();
    showToast('Otomatik kaydırma durduruldu.');
  } else {
    const canvas = document.getElementById('reader-canvas-scroll');
    state.autoScrollTimer = setInterval(() => {
      if (canvas) canvas.scrollTop += 1.4;
    }, 30);
    btn?.classList.add('active');
    showToast('Otomatik kaydırma başlatıldı.');
  }
}

function stopAutoScroll() {
  if (state.autoScrollTimer) {
    clearInterval(state.autoScrollTimer);
    state.autoScrollTimer = null;
  }
  document.getElementById('btn-reader-autoscroll')?.classList.remove('active');
}

/* ---------------- İNDİRME KUYRUĞU ---------------- */
async function pollQueue() {
  try {
    const q = await callApi('get_queue');
    if (!q) return;
    const tasks = q.tasks || [];
    const activeCount = tasks.filter(t => t.status === 'İndiriliyor' || t.status === 'Bekliyor').length;
    const badge = document.getElementById('badge-queue-count');
    if (badge) {
      badge.textContent = String(activeCount);
      badge.classList.toggle('hidden', activeCount === 0);
    }
    const toggleBtn = document.getElementById('btn-toggle-queue');
    if (toggleBtn) {
      toggleBtn.textContent = q.is_running ? _t('queue.pause') : _t('queue.resume');
    }
    const activeTab = document.querySelector('.nav-item.active')?.getAttribute('data-tab');
    if (activeTab === 'tab-kuyruk') {
      renderQueueTasks(tasks);
    }

    const isTelemetryVisible = (activeTab === 'tab-ayarlar' && document.getElementById('sub-telemetri')?.classList.contains('active'));
    if (activeCount > 0 && isTelemetryVisible) {
      loadTelemetryData();
      updateGeminiQuotaBadge();
    }
  } catch (e) {}
}

function renderQueueTasks(tasks) {
  const box = document.getElementById('queue-tasks-container');
  if (!box) return;
  if (tasks.length === 0) {
    box.innerHTML = `<div class="card" style="text-align:center;padding:30px;">${escapeHtml(_t('queue.empty'))}</div>`;
    return;
  }
  box.innerHTML = tasks.map(t => {
    const isPaused = (t.status === 'Duraklatıldı');
    const badgeClass = isPaused ? 'badge-danger' : 'badge-accent';
    const isDailyExhausted = (t.current_chapter_title || '').includes('günlük limit') || (t.current_chapter_title || '').includes('RPD') || (t.current_chapter_title || '').includes('kotaları (RPD) doldu');
    return `
    <div class="queue-card" data-task-id="${t.id}" style="${isDailyExhausted ? 'border: 1px solid rgba(239, 68, 68, 0.45); background: rgba(239, 68, 68, 0.06);' : ''}">
      <div class="qc-info">
        <div class="qc-title">${escapeHtml(t.novel_title)} <span class="${badgeClass}">${escapeHtml(t.status)}</span></div>
        <div class="qc-sub" style="${isDailyExhausted ? 'color:#FCA5A5;font-weight:600;' : ''}">${escapeHtml(t.current_chapter_title)} • ${t.completed} / ${t.total} Bölüm (%${t.progress})</div>
        <div class="qc-bar">
          <div class="qc-fill" style="width:${t.progress}%"></div>
        </div>
      </div>
      <div class="qc-actions">
        ${isPaused
          ? `<button class="btn-sm" title="Devam Et" onclick="window.controlQueueTask('${t.id}','resume')">▶️</button>`
          : `<button class="btn-sm" title="Duraklat" onclick="window.controlQueueTask('${t.id}','pause')">⏸️</button>`}
        <button class="btn btn-danger btn-sm" title="İptal Et" onclick="window.controlQueueTask('${t.id}','cancel')">✕</button>
      </div>
    </div>
  `;
  }).join('');
}

window.controlQueueTask = async function(taskId, action) {
  await callApi('control_task', taskId, action);
  pollQueue();
  loadLibrary(true);
};

/* ---------------- YER İMLERİ & İSTATİSTİKLER ---------------- */
async function loadBookmarksAndStats() {
  const stats = await callApi('get_reading_stats');
  const bmsRes = await callApi('get_bookmarks');

  if (stats && stats.success) {
    document.getElementById('stat-total-novels').textContent = String(stats.total_novels || 0);
    document.getElementById('stat-dl-chapters').textContent = String(stats.total_downloaded_chapters || 0);
    document.getElementById('stat-read-chapters').textContent = String(stats.total_read_chapters || 0);
    document.getElementById('stat-bookmarks-count').textContent = String(stats.bookmarks_count || 0);

    const histBox = document.getElementById('reading-history-container');
    const hist = stats.history || [];
    if (histBox) {
      const readBadge = _isEn() ? 'Read ➡️' : 'Oku ➡️';
      histBox.innerHTML = hist.length === 0
        ? `<div style="color:var(--text-muted);font-size:13px;">${escapeHtml(_t('bm.empty_hist'))}</div>`
        : hist.map(h => `
          <div class="compact-item" onclick="window.openChapterFromHist('${escapeHtml(h.novel_id)}', '${h.chapter_num}')">
            <div>
              <div style="font-weight:700;font-size:13px;">${escapeHtml(h.novel_title)}</div>
              <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(h.chapter_title)} • ${_isEn() ? `${h.scroll_pct || 0}%` : `%${h.scroll_pct || 0}`}</div>
            </div>
            <span class="badge-accent">${readBadge}</span>
          </div>
        `).join('');
    }
  }

  const bmBox = document.getElementById('bookmarks-list-container');
  const bms = (bmsRes && bmsRes.bookmarks) || [];
  if (bmBox) {
    const chWord = _isEn() ? 'Chapter' : 'Bölüm';
    const delWord = _t('bm.delete');
    bmBox.innerHTML = bms.length === 0
      ? `<div style="color:var(--text-muted);font-size:13px;">${escapeHtml(_t('bm.empty_bm'))}</div>`
      : bms.map(b => `
        <div class="compact-item" onclick="window.openChapterFromHist('${escapeHtml(b.novel_id)}', '${b.chapter_num}')">
          <div>
            <div style="font-weight:700;font-size:13px;">${escapeHtml(b.novel_title)} — ${chWord} ${b.chapter_num}</div>
            <div style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(b.note || b.chapter_title)}</div>
          </div>
          <button class="btn btn-danger btn-sm" onclick="event.stopPropagation();window.removeBookmarkItem('${b.id}')">${escapeHtml(delWord)}</button>
        </div>
      `).join('');
  }
}

window.openChapterFromHist = function(nid, chNum) {
  openChapterInReader(nid, chNum, true);
};

window.removeBookmarkItem = async function(bmId) {
  await callApi('delete_bookmark', bmId);
  loadBookmarksAndStats();
};

function openCustomNovelModal(mode = 'new-novel') {
  const modal = document.getElementById('modal-custom-novel');
  const titleEl = document.getElementById('modal-custom-title');
  const bodyEl = document.getElementById('modal-custom-body');
  if (!modal || !bodyEl) return;
  modal.classList.remove('hidden');

  if (mode === 'rename-novel' && state.selectedNovel) {
    const nov = state.selectedNovel;
    titleEl.textContent = `✏️ "${nov.title}" — Bilgileri Düzenle`;
    bodyEl.innerHTML = `
      <label style="font-size:12px;color:var(--text-muted);">Kitap / Novel Başlığı:</label>
      <input type="text" id="mdl-nov-title" value="${(nov.title || '').replace(/"/g, '&quot;')}" />
      <label style="font-size:12px;color:var(--text-muted);">Yazar:</label>
      <input type="text" id="mdl-nov-author" value="${(nov.author || '').replace(/"/g, '&quot;')}" />
      <label style="font-size:12px;color:var(--text-muted);">Kategori / Durum:</label>
      <input type="text" id="mdl-nov-cat" value="${(nov.category || 'Okunuyor').replace(/"/g, '&quot;')}" />
      <label style="font-size:12px;color:var(--text-muted);">Özet / Tanıtım:</label>
      <textarea id="mdl-nov-syn">${nov.synopsis || ''}</textarea>
      <button class="btn btn-primary" id="btn-mdl-save-rename">💾 Değişiklikleri Kaydet</button>
    `;
    bodyEl.querySelector('#btn-mdl-save-rename').onclick = async () => {
      const t = bodyEl.querySelector('#mdl-nov-title')?.value || '';
      const a = bodyEl.querySelector('#mdl-nov-author')?.value || '';
      const cat = bodyEl.querySelector('#mdl-nov-cat')?.value || 'Okunuyor';
      const syn = bodyEl.querySelector('#mdl-nov-syn')?.value || '';
      const res = await callApi('rename_novel', nov.id, t, a, syn, cat);
      if (res && res.success) {
        modal.classList.add('hidden');
        showToast('✅ Kitap bilgileri başarıyla güncellendi!');
        await loadLibrary(true);
        const nextId = res.new_id || nov.id;
        if (state.selectedNovel) {
          state.selectedNovel.id = nextId;
          state.selectedNovel.title = t;
        }
        openNovelDetailScreen(nextId);
      } else {
        showToast(`❌ ${res?.error || 'Güncellenemedi.'}`);
      }
    };
  } else if (mode === 'add-chapter' && state.selectedNovel) {
    const nextNum = (state.selectedNovel.total_chapters || 0) + 1;
    titleEl.textContent = `➕ ${state.selectedNovel.title} — Yeni Bölüm Ekle`;
    bodyEl.innerHTML = `
      <label style="font-size:12px;color:var(--text-muted);">Bölüm Numarası:</label>
      <input type="number" id="mdl-ch-num" value="${nextNum}" />
      <label style="font-size:12px;color:var(--text-muted);">Bölüm Başlığı:</label>
      <input type="text" id="mdl-ch-title" placeholder="Örn: Bölüm ${nextNum}: Karanlık Uyanış" />
      <label style="font-size:12px;color:var(--text-muted);">Bölüm Metni:</label>
      <textarea id="mdl-ch-content" placeholder="Bölüm metnini buraya yapıştırın..."></textarea>
      <button class="btn btn-primary" id="btn-mdl-save-chapter">💾 Bölümü Kaydet</button>
    `;
    document.getElementById('btn-mdl-save-chapter').onclick = async () => {
      const num = document.getElementById('mdl-ch-num').value;
      const t = document.getElementById('mdl-ch-title').value;
      const c = document.getElementById('mdl-ch-content').value;
      const res = await callApi('add_custom_chapter', state.selectedNovel.id, num, t, c);
      if (res && res.success) {
        modal.classList.add('hidden');
        showToast('Bölüm eklendi!');
        await loadLibrary(true);
        await openNovelDetailScreen(state.selectedNovel.id);
        updateSidebarContinueCard();
      } else {
        showToast(res?.error || 'Bölüm eklenemedi.');
      }
    };
  } else {
    titleEl.textContent = '➕ Yeni Novel Oluştur';
    bodyEl.innerHTML = `
      <label style="font-size:12px;color:var(--text-muted);">Novel Başlığı:</label>
      <input type="text" id="mdl-nov-title" placeholder="Örn: Lord of the Mysteries" />
      <label style="font-size:12px;color:var(--text-muted);">Yazar:</label>
      <input type="text" id="mdl-nov-author" placeholder="Yazar adı" />
      <label style="font-size:12px;color:var(--text-muted);">Kapak Görseli URL (İsteğe Bağlı):</label>
      <input type="text" id="mdl-nov-cover" placeholder="https://..." />
      <label style="font-size:12px;color:var(--text-muted);">Özet:</label>
      <textarea id="mdl-nov-syn" placeholder="Novel konusu..."></textarea>
      <button class="btn btn-primary" id="btn-mdl-create-novel">📚 Oluştur</button>
    `;
    document.getElementById('btn-mdl-create-novel').onclick = async () => {
      const t = document.getElementById('mdl-nov-title').value;
      const a = document.getElementById('mdl-nov-author').value;
      const cov = document.getElementById('mdl-nov-cover').value;
      const syn = document.getElementById('mdl-nov-syn').value;
      const res = await callApi('create_custom_novel', t, a, syn, 'Okunuyor', cov);
      if (res && res.success) {
        modal.classList.add('hidden');
        showToast('Novel kütüphaneye eklendi!');
        await loadLibrary(true);
        openNovelDetailScreen(res.novel_id);
      } else {
        showToast(res?.error || 'Novel oluşturulamadı.');
      }
    };
  }
}

function openExportPdfModal(novelId) {
  const modal = document.getElementById('modal-custom-novel');
  const titleEl = document.getElementById('modal-custom-title');
  const bodyEl = document.getElementById('modal-custom-body');
  if (!modal || !bodyEl || !state.selectedNovel) return;
  modal.classList.remove('hidden');
  titleEl.textContent = `📕 ${state.selectedNovel.title} — PDF Olarak Dışa Aktar`;
  bodyEl.innerHTML = `
    <p style="font-size:13px;color:var(--text-secondary);margin-bottom:12px;">
      Kitabınızı istediğiniz dil seçeneğiyle yüksek kaliteli PDF olarak dışa aktarabilirsiniz:
    </p>
    <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:16px;">
      <label style="display:flex;align-items:center;gap:10px;cursor:pointer;background:var(--bg-card);padding:10px 14px;border-radius:8px;border:1px solid var(--border-color);">
        <input type="radio" name="pdf-lang-opt" value="tr" checked />
        <div>
          <strong style="display:block;font-size:13px;">🇹🇷 Türkçe Çeviri</strong>
          <small style="color:var(--text-muted);font-size:11px;">Sadece Türkçe tercüme edilmiş metinleri içeren e-kitap.</small>
        </div>
      </label>
      <label style="display:flex;align-items:center;gap:10px;cursor:pointer;background:var(--bg-card);padding:10px 14px;border-radius:8px;border:1px solid var(--border-color);">
        <input type="radio" name="pdf-lang-opt" value="orig" />
        <div>
          <strong style="display:block;font-size:13px;">🇬🇧 Orijinal (İngilizce / Kaynak Dil)</strong>
          <small style="color:var(--text-muted);font-size:11px;">Orijinal kaynak metinleri içeren e-kitap.</small>
        </div>
      </label>
      <label style="display:flex;align-items:center;gap:10px;cursor:pointer;background:var(--bg-card);padding:10px 14px;border-radius:8px;border:1px solid var(--border-color);">
        <input type="radio" name="pdf-lang-opt" value="dual" />
        <div>
          <strong style="display:block;font-size:13px;">🌐 İki Dilli (Dual / Çift Dil)</strong>
          <small style="color:var(--text-muted);font-size:11px;">Orijinal paragraf ve hemen altında Türkçe çevirisi.</small>
        </div>
      </label>
    </div>
    <button class="btn btn-primary" id="btn-mdl-do-export-pdf" style="width:100%;">📄 PDF Olarak Dışa Aktar</button>
  `;
  bodyEl.querySelector('#btn-mdl-do-export-pdf').onclick = async () => {
    const sel = bodyEl.querySelector('input[name="pdf-lang-opt"]:checked')?.value || 'tr';
    modal.classList.add('hidden');
    showToast('📕 PDF e-kitap hazırlanıyor (bölüm sayısına göre biraz zaman alabilir)...');
    const res = await callApi('export_novel_book', novelId, 'pdf', sel);
    if (res && res.success) {
      showToast(`✅ PDF oluşturuldu: ${res.path}`);
    } else {
      showToast(`❌ ${res?.error || 'PDF oluşturulamadı.'}`);
    }
  };
}

function populateGeminiModelDatalist(modelsList, sourceText) {
  const dl = document.getElementById('gemini-model-datalist');
  if (!dl) return;
  const seen = new Set();
  const ordered = [];
  const addOpt = (val, label) => {
    const v = String(val || '').trim();
    if (!v || seen.has(v)) return;
    seen.add(v);
    ordered.push({ value: v, label: label || v });
  };
  addOpt('gemini-flash-lite-latest', 'Hareketli Alias — En Güncel Flash Lite (Önerilen)');
  addOpt('gemini-flash-latest', 'Hareketli Alias — En Güncel Flash');
  (Array.isArray(modelsList) ? modelsList : []).forEach(m => addOpt(m, m));
  addOpt('gemini-cli-oauth', 'PowerShell Gemini CLI (Google Hesabı OAuth)');
  dl.innerHTML = ordered.map(o => `<option value="${escapeHtml(o.value)}">${escapeHtml(o.label)}</option>`).join('');
  const hint = document.getElementById('gemini-models-source-hint');
  if (hint && sourceText) {
    hint.textContent = sourceText;
  }
}

function populateCliModelDatalist(modelsList) {
  const dl = document.getElementById('cli-model-datalist');
  if (!dl) return;
  const seen = new Set(['auto']);
  const opts = ['<option value="auto">Otomatik (CLI Varsayılanı)</option>'];
  (Array.isArray(modelsList) ? modelsList : []).forEach(m => {
    const v = String(m || '').trim();
    if (!v || seen.has(v)) return;
    seen.add(v);
    opts.push(`<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`);
  });
  dl.innerHTML = opts.join('');
}

function applySettingsToUI(s, options = {}) {
  if (!s || typeof s !== 'object') return;
  Object.assign(state.settings, s);

  const th = s.theme || 'purple';
  const bgStyle = s.bg_style || 'aurora';
  document.documentElement.setAttribute('data-theme', th);
  document.documentElement.setAttribute('data-bg-style', bgStyle);
  try {
    localStorage.setItem('revs_theme', th);
    localStorage.setItem('revs_bg_style', bgStyle);
  } catch (e) {}
  window.applyThemeLogos(th);
  applyBackgroundAmbiance(s);
  applyReaderTypographyAndTheme();

  document.querySelectorAll('.theme-card').forEach(card => {
    card.classList.toggle('active', card.getAttribute('data-theme-id') === th);
  });

  const libInp = document.getElementById('inp-setting-libdir');
  if (libInp) libInp.value = s.library_dir || '';
  const drvInp = document.getElementById('inp-setting-drivedir');
  if (drvInp) drvInp.value = s.desktop_drive_dir || '';
  const concSel = document.getElementById('sel-setting-concurrency');
  if (concSel) concSel.value = String(s.max_concurrent || 2);
  const chkDisc = document.getElementById('chk-discord-enabled');
  if (chkDisc) chkDisc.checked = Boolean(s.discord_enabled);
  const cidInp = document.getElementById('inp-discord-cid');
  if (cidInp) cidInp.value = s.discord_client_id || '';
  const gemKeyInp = document.getElementById('inp-gemini-apikey');
  if (gemKeyInp) gemKeyInp.value = s.gemini_api_key || '';
  const gemModSel = document.getElementById('sel-gemini-model');
  if (gemModSel) gemModSel.value = s.gemini_model || 'gemini-flash-lite-latest';
  populateGeminiModelDatalist(s.cached_gemini_models || []);
  const trModeSel = document.getElementById('sel-translation-mode');
  if (trModeSel) trModeSel.value = s.translation_mode || 'deep';
  const autoTrSel = document.getElementById('sel-auto-translate');
  if (autoTrSel) autoTrSel.value = s.auto_translate_on_download || 'none';
  const chkGloss = document.getElementById('chk-auto-glossary');
  if (chkGloss) chkGloss.checked = s.auto_learn_glossary !== false;
  const chkFb = document.getElementById('chk-allow-fallback-translate');
  if (chkFb) chkFb.checked = Boolean(s.allow_fallback_translate);
  const chkCli = document.getElementById('chk-use-gemini-cli');
  if (chkCli) chkCli.checked = Boolean(s.use_gemini_cli);
  const cliModInp = document.getElementById('inp-cli-model');
  if (cliModInp) cliModInp.value = s.cli_model || 'auto';
  const cliEffSel = document.getElementById('sel-cli-effort');
  if (cliEffSel) cliEffSel.value = s.cli_effort || '';
  populateCliModelDatalist(s.cached_cli_models || []);

  // İki Bağımsız Dil Ayarı: 1) Arayüz Dili, 2) Çeviri Hedef Dili
  const uiLangSel = document.getElementById('sel-ui-language');
  if (uiLangSel) uiLangSel.value = s.language || 'auto';
  const effLang = s.effective_language || (s.language === 'en' ? 'en' : (s.language === 'tr' ? 'tr' : null));
  if (window.RevsI18n && effLang && window.RevsI18n.getLang() !== effLang) {
    window.RevsI18n.setLang(effLang);
  } else if (window.RevsI18n) {
    window.RevsI18n.applyTranslations(document);
  }

  const targetLangVal = String(s.translation_target_lang || 'Türkçe').trim() || 'Türkçe';
  const targetLangSel = document.getElementById('sel-translation-target-lang');
  const targetLangCustom = document.getElementById('inp-translation-target-custom');
  if (targetLangSel) {
    if (PRESET_TRANSLATION_TARGET_LANGS.includes(targetLangVal)) {
      targetLangSel.value = targetLangVal;
      if (targetLangCustom) {
        targetLangCustom.classList.add('hidden');
        targetLangCustom.value = '';
      }
    } else {
      targetLangSel.value = '__custom__';
      if (targetLangCustom) {
        targetLangCustom.classList.remove('hidden');
        targetLangCustom.value = targetLangVal;
      }
    }
  }

  const lanUrlInp = document.getElementById('inp-lan-server-url');
  if (lanUrlInp && s.lan_server_url) lanUrlInp.value = s.lan_server_url;

  if (!options.skipRemoteChecks) {
    updateGeminiQuotaBadge();
  }
}

async function syncSettingsFromBackend() {
  const s = await callApi('get_settings');
  if (!s) return;
  applySettingsToUI(s, { skipRemoteChecks: false });
}

async function updateGeminiQuotaBadge() {
  const badge = document.getElementById('gemini-quota-status-badge');
  if (!badge) return;
  const key = document.getElementById('inp-gemini-apikey')?.value?.trim() || state.settings?.gemini_api_key || '';
  if (!key) {
    badge.style.display = 'none';
    return;
  }
  try {
    const res = await callApi('check_gemini_quota_status', key);
    if (!res || !res.success || !res.has_key) {
      badge.style.display = 'none';
      return;
    }
    badge.style.display = 'inline-flex';
    if (res.all_exhausted) {
      badge.style.background = 'rgba(239, 68, 68, 0.15)';
      badge.style.color = '#ef4444';
      badge.style.border = '1px solid rgba(239, 68, 68, 0.4)';
      badge.innerHTML = '⚠️ <strong>Limitler Tükendi!</strong> (Tüm modeller soğumada - sıfırlanma bekleniyor)';
    } else {
      badge.style.background = 'rgba(34, 197, 94, 0.15)';
      badge.style.color = '#22c55e';
      badge.style.border = '1px solid rgba(34, 197, 94, 0.4)';
      badge.innerHTML = `✅ <strong>API kullanılıyor</strong> (${res.ready_count || 1} model hazır)`;
    }
  } catch (e) {
    badge.style.display = 'none';
  }
}

async function loadTelemetryData(forceProbe = false) {
  try {
    const res = await callApi('get_translation_telemetry', forceProbe);
    if (!res || !res.success || !res.data) return;
    const d = res.data;
    const stats = d.stats || {};
    const modelStatus = d.model_status || [];
    const events = d.events || [];

    const avgCh = `${(stats.avg_chapter_duration_sec || 0).toFixed(1)}s`;
    const avgWait = `${(stats.avg_wait_sec || 0).toFixed(1)}s`;
    const lastCh = `${(stats.last_chapter_duration_sec || 0).toFixed(1)}s`;
    const succRate = `%${stats.success_rate_pct !== undefined ? stats.success_rate_pct : 100}`;

    const elAvgCh = document.getElementById('stat-avg-chapter-duration-sub');
    if (elAvgCh) elAvgCh.textContent = avgCh;
    const elAvgWait = document.getElementById('stat-avg-wait-sec-sub');
    if (elAvgWait) elAvgWait.textContent = avgWait;
    const elLastCh = document.getElementById('stat-last-chapter-duration-sub');
    if (elLastCh) elLastCh.textContent = lastCh;
    const elSuccRate = document.getElementById('stat-success-rate-sub');
    if (elSuccRate) elSuccRate.textContent = succRate;

    const modelRowsHtml = modelStatus.map(m => {
      let badgeClass = 'telemetry-badge-active';
      if (m.badge === 'cooldown') badgeClass = 'telemetry-badge-cooldown';
      else if (m.badge === 'exhausted') badgeClass = 'telemetry-badge-exhausted';
      const remText = m.rem_sec > 0 ? `${m.rem_sec}s` : '-';
      return `
        <tr>
          <td><strong>${escapeHtml(m.model)}</strong></td>
          <td><span class="${badgeClass}">${escapeHtml(m.status)}</span></td>
          <td>${remText}</td>
          <td style="color:#10B981;font-weight:600;">${m.ok_count || 0}</td>
          <td style="color:#EF4444;font-weight:600;">${m.fail_count || 0}</td>
        </tr>
      `;
    }).join('');

    const elModelTbl = document.getElementById('telemetry-model-table-sub');
    if (elModelTbl) elModelTbl.innerHTML = modelRowsHtml || '<tr><td colspan="5">Model kaydı bulunamadı.</td></tr>';

    const logRowsHtml = events.map(ev => {
      const timeStr = ev.time || (ev.timestamp ? ev.timestamp.split(' ')[1] : '') || ev.timestamp || '';
      const sc = ev.status_code !== undefined ? ev.status_code : (ev.final_status || '');
      let scColor = '#10B981';
      if (sc === 429 || sc === '429' || sc === 'TIMEOUT' || sc === 'FAILED') scColor = '#EF4444';
      else if (sc === 'WAIT' || sc === 'COOLDOWN' || sc === 'FALLBACK') scColor = '#F59E0B';

      const durStr = ev.http_duration_sec !== undefined ? `${ev.http_duration_sec}s` : (ev.total_duration_sec !== undefined ? `${ev.total_duration_sec}s` : '-');
      const waitStr = ev.pacer_wait_sec ? `${ev.pacer_wait_sec}s` : (ev.wait_sec ? `${ev.wait_sec}s` : '-');
      const detailStr = ev.detail || ev.error_detail || ev.reason || (ev.models_used ? `Modeller: ${ev.models_used.join(', ')}` : '-');
      const chStr = ev.chunk_idx ? `${ev.chapter_title} (${ev.chunk_idx})` : (ev.chapter_title || '-');

      return `
        <tr>
          <td style="color:var(--text-muted);">${escapeHtml(timeStr)}</td>
          <td>${escapeHtml(ev.novel_title || '')} • <strong>${escapeHtml(chStr)}</strong></td>
          <td><span class="badge-muted" style="font-size:10px;">${escapeHtml(ev.stage || ev.type || '')}</span></td>
          <td><code>${escapeHtml(ev.model || (ev.models_used ? ev.models_used[0] : '-') || '-')}</code></td>
          <td style="color:${scColor};font-weight:700;">${escapeHtml(String(sc))}</td>
          <td>${durStr}</td>
          <td>${waitStr}</td>
          <td style="max-width:240px;overflow:hidden;text-overflow:ellipsis;" title="${escapeHtml(detailStr)}">${escapeHtml(detailStr)}</td>
        </tr>
      `;
    }).join('');

    const elLogTbl = document.getElementById('telemetry-log-table-sub');
    if (elLogTbl) elLogTbl.innerHTML = logRowsHtml || '<tr><td colspan="8">Henüz çeviri logu kaydedilmedi.</td></tr>';

  } catch (e) {
    console.error('loadTelemetryData error:', e);
  }
}

let _eventsBound = false;
function bindAllEvents() {
  // Okuyucu Bölüm Seçici Arama Filtresi
  document.getElementById('inp-reader-ch-search')?.addEventListener('input', (e) => {
    const q = (e.target.value || '').trim().toLowerCase();
    const items = document.querySelectorAll('#reader-ch-dropdown-list .rch-item');
    items.forEach(it => {
      const txt = it.textContent.toLowerCase();
      it.style.display = txt.includes(q) ? 'flex' : 'none';
    });
  });
  document.getElementById('inp-reader-ch-search')?.addEventListener('click', (e) => {
    e.stopPropagation();
  });

  if (_eventsBound) return;
  _eventsBound = true;

  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-tab');
      if (target === 'tab-kutuphane') {
        document.getElementById('lib-novel-detail-screen')?.classList.remove('active');
        document.getElementById('lib-grid-screen')?.classList.add('active');
      }
      switchTab(target);
    });
  });

  document.getElementById('btn-sidebar-open-lib-folder')?.addEventListener('click', () => callApi('open_library_folder'));
  document.getElementById('btn-sidebar-sync-drive')?.addEventListener('click', async () => {
    const res = await callApi('sync_to_desktop_drive');
    showToast(res?.success ? '☁️ Tüm kütüphane ve çeviriler Masaüstü bağlı Drive klasörüne yedeklendi!' : (res?.error || 'Yedekleme hatası'));
  });
  document.getElementById('btn-sidebar-settings-gear')?.addEventListener('click', () => switchTab('tab-ayarlar'));

  document.querySelectorAll('.settings-subnav .settings-nav-btn[data-settings-sub]').forEach(btn => {
    btn.addEventListener('click', () => {
      const subId = btn.getAttribute('data-settings-sub');
      document.querySelectorAll('.settings-subnav .settings-nav-btn[data-settings-sub]').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.settings-subpage').forEach(p => p.classList.toggle('active', p.id === subId));
      if (subId === 'sub-telemetri') {
        loadTelemetryData();
      }
    });
  });

  document.getElementById('btn-model-stats-refresh')?.addEventListener('click', () => {
    loadModelDistributionTab(true);
  });
  document.getElementById('inp-model-stats-chapter-filter')?.addEventListener('input', () => {
    renderSelectedModelChapters();
  });
  document.getElementById('btn-model-stats-delete-model')?.addEventListener('click', () => {
    if (!currentModelStatsData || !selectedModelStatsName) return;
    const targetNovelId = currentModelStatsData.novel_id;
    const targetNovelTitle = currentModelStatsData.novel_title || targetNovelId;
    const modelObj = (currentModelStatsData.models || []).find(m => m.model_name === selectedModelStatsName);
    if (!targetNovelId || !modelObj) return;
    openInAppConfirmModal(
      '🗑️ Bu Modelin Çevirilerini Sil',
      `"${targetNovelTitle}" kitabında "${modelObj.model_name}" modeliyle çevrilmiş ${modelObj.count} bölüm silinecektir. Diğer modellerin çevirileri ve orijinal İngilizce bölümler korunacaktır. Devam etmek istiyor musunuz?`,
      '🗑️ Model Çevirilerini Sil',
      async () => {
        showToast('🗑️ Seçili modelin çevirileri siliniyor...');
        const delRes = await callApi('delete_chapters_by_model', targetNovelId, modelObj.model_name, 'tr');
        if (delRes && delRes.success) {
          showToast(`🗑️ "${modelObj.model_name}": ${delRes.deleted_count || 0} bölüm çevirisi silindi.`);
          selectedModelStatsName = null;
          await loadLibrary(true);
          if (state.selectedNovel && String(state.selectedNovel.id) === String(targetNovelId)) {
            openNovelDetailScreen(targetNovelId);
          }
          await fetchAndRenderNovelModelStats(targetNovelId);
        } else {
          showToast(`❌ Model çevirileri silinemedi: ${delRes?.error || 'Hata'}`);
        }
      }
    );
  });

  document.getElementById('btn-win-min')?.addEventListener('click', () => callApi('minimize_window'));
  document.getElementById('btn-win-max')?.addEventListener('click', () => callApi('maximize_window'));
  document.getElementById('btn-win-close')?.addEventListener('click', () => {
    document.body.style.display = 'none';
    callApi('close_window');
  });
  document.getElementById('header-active-reading-pill')?.addEventListener('click', () => switchTab('tab-okuyucu'));

  // Modern Command Bar Floating Dropdown Controls
  document.querySelectorAll('.dropdown-trigger').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const parent = btn.closest('.dropdown-group');
      const menu = parent?.querySelector('.dropdown-menu-floating');
      const wasOpen = parent?.classList.contains('open');

      document.querySelectorAll('.dropdown-group').forEach(g => {
        g.classList.remove('open');
        g.querySelector('.dropdown-menu-floating')?.classList.add('hidden');
      });
      document.querySelectorAll('.reader-topbar, .modern-cmd-bar').forEach(tb => tb.classList.remove('has-open-dropdown'));

      if (!wasOpen && parent && menu) {
        parent.classList.add('open');
        menu.classList.remove('hidden');
        const tb = parent.closest('.reader-topbar, .modern-cmd-bar');
        if (tb) tb.classList.add('has-open-dropdown');
      }
    });
  });

  document.addEventListener('click', (e) => {
    // Dropdown menüsü içine tıklanırsa (arama kutusu, liste kaydırma vb.) menüyü kapatma
    if (e.target && e.target.closest('.dropdown-menu-floating')) return;
    document.querySelectorAll('.dropdown-group').forEach(g => {
      g.classList.remove('open');
      g.querySelector('.dropdown-menu-floating')?.classList.add('hidden');
    });
    document.querySelectorAll('.reader-topbar, .modern-cmd-bar').forEach(tb => tb.classList.remove('has-open-dropdown'));
  });

  document.querySelectorAll('.dd-item').forEach(item => {
    item.addEventListener('click', () => {
      document.querySelectorAll('.dropdown-group').forEach(g => {
        g.classList.remove('open');
        g.querySelector('.dropdown-menu-floating')?.classList.add('hidden');
      });
      document.querySelectorAll('.reader-topbar, .modern-cmd-bar').forEach(tb => tb.classList.remove('has-open-dropdown'));
    });
  });

  // Kütüphane
  document.getElementById('btn-refresh-lib')?.addEventListener('click', async () => {
    await loadLibrary(true);
    showToast(`🔄 Kütüphane yenilendi (${state.novels.length} novel).`);
  });
  document.getElementById('btn-open-custom-novel-modal')?.addEventListener('click', () => openCustomNovelModal('new-novel'));
  document.getElementById('btn-close-custom-modal')?.addEventListener('click', () => {
    document.getElementById('modal-custom-novel')?.classList.add('hidden');
  });

  document.querySelectorAll('#lib-category-pills .filter-pill').forEach(pill => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('#lib-category-pills .filter-pill').forEach(p => p.classList.remove('active'));
      pill.classList.add('active');
      state.activeCategory = pill.getAttribute('data-cat');
      renderLibraryNovels();
    });
  });

  document.getElementById('inp-lib-search')?.addEventListener('input', (e) => {
    state.libSearchQuery = e.target.value;
    renderLibraryNovels();
  });

  document.getElementById('btn-view-grid')?.addEventListener('click', () => {
    state.libViewMode = 'grid';
    localStorage.setItem('revs_lib_view_mode', 'grid');
    document.getElementById('btn-view-grid')?.classList.add('active');
    document.getElementById('btn-view-list')?.classList.remove('active');
    renderLibraryNovels();
  });
  document.getElementById('btn-view-list')?.addEventListener('click', () => {
    state.libViewMode = 'list';
    localStorage.setItem('revs_lib_view_mode', 'list');
    document.getElementById('btn-view-list')?.classList.add('active');
    document.getElementById('btn-view-grid')?.classList.remove('active');
    renderLibraryNovels();
  });

  // Novel Detay
  document.getElementById('btn-back-to-lib')?.addEventListener('click', () => {
    document.getElementById('lib-novel-detail-screen')?.classList.remove('active');
    document.getElementById('lib-grid-screen')?.classList.add('active');
    loadLibrary(false);
  });
  document.getElementById('btn-detail-continue')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    openChapterInReader(state.selectedNovel.id, state.selectedNovel.last_read_chapter || 1, true, state.activeViewLang);
  });
  document.getElementById('btn-detail-fav')?.addEventListener('click', async (e) => {
    if (!state.selectedNovel) return;
    const btn = e.currentTarget;
    if (btn) {
      btn.classList.remove('heart-pop');
      void btn.offsetWidth;
      btn.classList.add('heart-pop');
      setTimeout(() => btn.classList.remove('heart-pop'), 420);
    }
    await callApi('toggle_favorite_novel', state.selectedNovel.id);
    openNovelDetailScreen(state.selectedNovel.id);
    loadLibrary(true);
  });
  document.getElementById('detail-category-select')?.addEventListener('change', async (e) => {
    if (!state.selectedNovel) return;
    await callApi('update_novel_metadata', state.selectedNovel.id, { category: e.target.value });
    showToast(`Kategori "${e.target.value}" olarak güncellendi.`);
    loadLibrary(true);
  });
  document.getElementById('btn-detail-check-updates')?.addEventListener('click', async () => {
    if (!state.selectedNovel) return;
    showToast('🔄 Kaynak siteden yeni bölümler kontrol ediliyor...');
    const res = await callApi('check_novel_updates', state.selectedNovel.id);
    if (res && res.success) {
      showToast(`Kontrol tamamlandı: ${res.new_or_missing_count} indirilmemiş bölüm bulundu.`);
      openNovelDetailScreen(state.selectedNovel.id);
    } else {
      showToast(res?.error || 'Güncelleme kontrolü başarısız.');
    }
  });
  document.getElementById('btn-dl-missing-chapters')?.addEventListener('click', async () => {
    if (!state.selectedNovel) return;
    const missing = (state.selectedNovel.chapters || []).filter(c => !c.downloaded);
    if (missing.length === 0) return;
    await callApi('download_novel_chapters', state.selectedNovel, missing, true, 0);
    showToast(`⬇️ ${missing.length} eksik bölüm indirme kuyruğuna eklendi!`);
    switchTab('tab-kuyruk');
  });
  document.getElementById('btn-detail-add-chapter')?.addEventListener('click', () => openCustomNovelModal('add-chapter'));
  document.getElementById('btn-detail-rename-novel')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    openCustomNovelModal('rename-novel');
  });
  document.getElementById('btn-detail-open-folder')?.addEventListener('click', () => {
    if (state.selectedNovel) callApi('open_novel_folder', state.selectedNovel.id);
  });
  document.getElementById('btn-detail-delete-fallback-translations')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    const targetId = state.selectedNovel.id;
    const targetTitle = state.selectedNovel.title;
    openInAppConfirmModal(
      '⚡ Sadece Fallback Çevirileri Sil',
      `"${targetTitle}" novelinde sadece Google Translate (Fallback) motoruyla çevrilmiş bölümler silinecektir. Normal Gemini AI çevirileri ve orijinal İngilizce bölümler kesinlikle korunacaktır. Devam etmek istiyor musunuz?`,
      '⚡ Fallback Çevirileri Sil',
      async () => {
        showToast('⚡ Fallback bölümler taranıyor ve temizleniyor...');
        const res = await callApi('delete_fallback_translations', targetId, 'tr');
        if (res && res.success) {
          showToast(`✅ ${targetTitle}: ${res.deleted_count || 0} adet Fallback çeviri temizlendi (Gemini bölümleri korundu).`);
          openNovelDetailScreen(targetId);
          loadLibrary(true);
        } else {
          showToast((res && res.error) || 'Fallback çeviriler temizlenemedi.', 'error');
        }
      }
    );
  });
  document.getElementById('btn-detail-reset-translations')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    const targetId = state.selectedNovel.id;
    const targetTitle = state.selectedNovel.title;
    openInAppConfirmModal(
      '🧹 Çevrilen Bölümleri Sil',
      `"${targetTitle}" novelinin çevrilmiş tüm Türkçe bölümleri silinecektir. Orijinal İngilizce bölümler kütüphanenizde kesinlikle korunacaktır. Devam etmek istiyor musunuz?`,
      '🧹 Çevirileri Sil',
      async () => {
        showToast('🧹 Çevrilen bölümler temizleniyor...');
        const res = await callApi('reset_novel_translations', targetId, 'tr');
        if (res && res.success) {
          showToast(`✅ ${targetTitle} çevirileri sıfırlandı (${res.deleted_count || 0} dosya silindi).`);
          openNovelDetailScreen(targetId);
          loadLibrary(true);
        } else {
          showToast((res && res.error) || 'Çeviriler silinemedi.', 'error');
        }
      }
    );
  });

  document.getElementById('btn-detail-reset-glossary')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    const targetId = state.selectedNovel.id;
    const targetTitle = state.selectedNovel.title;
    openInAppConfirmModal(
      '📘 Terim Sözlüğünü Sıfırla',
      `"${targetTitle}" novelinin tüm kavram ve terim hafızası sıfırlanacaktır. Devam etmek istiyor musunuz?`,
      '📘 Sözlüğü Sıfırla',
      async () => {
        const res = await callApi('reset_novel_glossary', targetId);
        if (res && res.success) {
          showToast('📘 Terim sözlüğü sıfırlandı.');
        } else {
          showToast((res && res.error) || 'Sözlük sıfırlanamadı.', 'error');
        }
      }
    );
  });

  document.getElementById('btn-detail-delete-novel')?.addEventListener('click', () => {
    if (!state.selectedNovel) return;
    const targetId = state.selectedNovel.id;
    const targetTitle = state.selectedNovel.title;
    openInAppConfirmModal(
      '🗑️ Noveli Sil',
      `"${targetTitle}" novelini ve indirilen tüm bölümlerini silmek istiyor musunuz?`,
      '🗑️ Evet, Sil',
      async () => {
        await callApi('delete_novel', targetId);
        showToast('🗑️ Novel silindi.');
        document.getElementById('lib-novel-detail-screen')?.classList.remove('active');
        document.getElementById('lib-grid-screen')?.classList.add('active');
        loadLibrary(true);
      }
    );
  });

  document.querySelectorAll('#detail-ch-filter-pills .filter-pill').forEach(p => {
    p.addEventListener('click', () => {
      document.querySelectorAll('#detail-ch-filter-pills .filter-pill').forEach(x => x.classList.remove('active'));
      p.classList.add('active');
      state.detailChFilter = p.getAttribute('data-filter');
      renderDetailChaptersList();
    });
  });
  document.getElementById('btn-sort-chapters')?.addEventListener('click', () => {
    state.detailChSortAsc = !state.detailChSortAsc;
    document.getElementById('btn-sort-chapters').textContent = state.detailChSortAsc ? '⇅ 1 → N' : '⇅ N → 1';
    renderDetailChaptersList();
  });
  document.getElementById('inp-detail-ch-search')?.addEventListener('input', (e) => {
    state.detailChSearch = e.target.value;
    renderDetailChaptersList();
  });

  // İndirici
  document.getElementById('btn-smart-fetch')?.addEventListener('click', () => handleSmartNovelInput());
  document.getElementById('inp-novel-url')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleSmartNovelInput();
    }
  });
  document.getElementById('btn-refresh-explore')?.addEventListener('click', () => {
    loadExploreNovels(true);
    showToast('🔄 Popüler noveller kataloğu güncellendi.');
  });

  // Sağ Üstten Aşağı Doğru Açılan Okuma Ayarları Menüsü (Dropdown Drawer)
  const drawer = document.getElementById('reader-settings-drawer');
  drawer?.addEventListener('click', (e) => {
    e.stopPropagation();
  });

  // Yeni Çeviri Oluştur & [TR] / [EN] Olarak Kaydet Butonları
  document.getElementById('btn-translate-save-tr')?.addEventListener('click', () => {
    triggerSaveNewTranslation('tr');
  });
  document.getElementById('btn-translate-save-en')?.addEventListener('click', () => {
    triggerSaveNewTranslation('en');
  });
  document.getElementById('btn-translate-from-here-tr')?.addEventListener('click', async () => {
    const cur = state.currentReading;
    if (!cur || !cur.novelId || cur.chapterNum == null) return;
    const inpKeyVal = document.getElementById('inp-gemini-apikey')?.value?.trim();
    if (inpKeyVal) {
      await callApi('save_settings', { gemini_api_key: inpKeyVal });
    }
    const res = await callApi('translate_novel_batch', cur.novelId, 'tr', cur.chapterNum);
    if (res && res.success) {
      if (res.already_complete || res.total === 0) {
        showToast(`ℹ️ ${res.message || `Bölüm ${cur.chapterNum}+ zaten [TR] olarak çevrilmiş.`}`);
      } else {
        const skipInfo = res.skipped ? ` (${res.skipped} çevrilmiş atlandı)` : '';
        showToast(`⏩ Bölüm ${cur.chapterNum}+ (${res.total} bölüm) [TR] olarak kuyruğa eklendi!${skipInfo}`);
        switchTab('tab-kuyruk');
        pollQueue();
      }
    } else {
      showToast(res?.error || 'Toplu çeviri başlatılamadı.');
    }
  });
  document.getElementById('btn-reader-delete-tr')?.addEventListener('click', () => {
    const cur = state.currentReading;
    if (!cur || !cur.novelId || cur.chapterNum == null) return;
    openInAppConfirmModal(
      '🧹 Bölüm Çevirisini Sil',
      `Bölüm ${cur.chapterNum} için kaydedilmiş Türkçe çeviri silinsin mi? Orijinal metin görünümüne dönülecektir.`,
      '🧹 Çeviriyi Sil',
      async () => {
        await callApi('delete_chapter_translation', cur.novelId, cur.chapterNum, 'tr');
        showToast(`🧹 Bölüm ${cur.chapterNum} çevirisi silindi.`);
        state.activeViewLang = 'orig';
        openChapterInReader(cur.novelId, cur.chapterNum, true, 'orig');
        loadLibrary(true);
      }
    );
  });
  document.getElementById('btn-reader-glossary')?.addEventListener('click', () => {
    openGlossaryModal(state.currentReading.novelId, state.currentReading.novelTitle);
  });

  // Novel Detay Toplu Çeviri & Sözlük & QA Modal Kontrolleri
  document.getElementById('btn-detail-glossary')?.addEventListener('click', () => {
    if (state.selectedNovel) openGlossaryModal(state.selectedNovel.id, state.selectedNovel.title);
  });
  document.getElementById('btn-qa-rescan')?.addEventListener('click', () => {
    const nid = currentQANovelId || state.selectedNovel?.id;
    const ntitle = currentQANovelTitle || state.selectedNovel?.title || 'Novel';
    if (nid) openQAScannerModal(nid, ntitle);
  });
  document.getElementById('btn-close-qa-modal')?.addEventListener('click', () => {
    document.getElementById('modal-qa-scanner')?.classList.add('hidden');
  });
  document.getElementById('btn-detail-translate-tr')?.addEventListener('click', async () => {
    if (!state.selectedNovel) return;
    const inpKeyVal = document.getElementById('inp-gemini-apikey')?.value?.trim();
    if (inpKeyVal) {
      await callApi('save_settings', { gemini_api_key: inpKeyVal });
    }
    const res = await callApi('translate_novel_batch', state.selectedNovel.id, 'tr');
    if (res && res.success) {
      if (res.already_complete || res.total === 0) {
        showToast(`ℹ️ ${res.message || 'Tüm bölümler zaten [TR] olarak çevrilmiş.'}`);
      } else {
        const skipInfo = res.skipped ? ` (${res.skipped} çevrilmiş atlandı)` : '';
        showToast(`🇹🇷 ${res.total} bölüm [TR] olarak kaydedilmek üzere kuyruğa eklendi!${skipInfo}`);
        switchTab('tab-kuyruk');
        pollQueue();
      }
    }
  });
  document.getElementById('btn-detail-translate-en')?.addEventListener('click', async () => {
    if (!state.selectedNovel) return;
    const inpKeyVal = document.getElementById('inp-gemini-apikey')?.value?.trim();
    if (inpKeyVal) {
      await callApi('save_settings', { gemini_api_key: inpKeyVal });
    }
    const res = await callApi('translate_novel_batch', state.selectedNovel.id, 'en');
    if (res && res.success) {
      if (res.already_complete || res.total === 0) {
        showToast(`ℹ️ ${res.message || 'Tüm bölümler zaten [EN] olarak çevrilmiş.'}`);
      } else {
        const skipInfo = res.skipped ? ` (${res.skipped} çevrilmiş atlandı)` : '';
        showToast(`🇬🇧 ${res.total} bölüm [EN] olarak kaydedilmek üzere kuyruğa eklendi!${skipInfo}`);
        switchTab('tab-kuyruk');
        pollQueue();
      }
    }
  });

  // Ayarlar > İki Bağımsız Dil Kontrolü (Arayüz Dili & Çeviri Hedef Dili)
  document.getElementById('sel-ui-language')?.addEventListener('change', async (e) => {
    const chosen = (e.target.value || 'auto').trim().toLowerCase();
    state.settings.language = chosen;
    const res = await callApi('save_settings', { language: chosen });
    const eff = res?.settings?.effective_language
      || (chosen === 'en' ? 'en' : (chosen === 'tr' ? 'tr' : (window.RevsI18n ? window.RevsI18n.getLang() : 'tr')));
    state.settings.effective_language = eff;
    if (window.RevsI18n) {
      window.RevsI18n.setLang(eff);
    }
    renderLibraryNovels();
    updateCategoryCounts();
    updateSidebarContinueCard();
    updateBottomAndHeaderReadingBars();
    showToast(_t('toast.ui_lang_changed', { lang: eff === 'en' ? 'English' : 'Türkçe' }));
  });

  const targetLangSelEl = document.getElementById('sel-translation-target-lang');
  const targetLangCustomEl = document.getElementById('inp-translation-target-custom');
  if (targetLangSelEl) {
    targetLangSelEl.addEventListener('change', async (e) => {
      const val = (e.target.value || 'Türkçe').trim();
      if (val === '__custom__') {
        if (targetLangCustomEl) {
          targetLangCustomEl.classList.remove('hidden');
          targetLangCustomEl.focus();
          const curCustom = targetLangCustomEl.value.trim();
          if (curCustom) {
            state.settings.translation_target_lang = curCustom;
            await callApi('save_settings', { translation_target_lang: curCustom });
            showToast(_t('toast.target_lang_changed', { lang: curCustom }));
          }
        }
      } else {
        if (targetLangCustomEl) targetLangCustomEl.classList.add('hidden');
        state.settings.translation_target_lang = val;
        await callApi('save_settings', { translation_target_lang: val });
        showToast(_t('toast.target_lang_changed', { lang: val }));
      }
    });
  }
  if (targetLangCustomEl) {
    const saveCustomTarget = async () => {
      const customVal = (targetLangCustomEl.value || '').trim();
      if (!customVal) return;
      state.settings.translation_target_lang = customVal;
      await callApi('save_settings', { translation_target_lang: customVal });
      showToast(_t('toast.target_lang_changed', { lang: customVal }));
    };
    targetLangCustomEl.addEventListener('change', saveCustomTarget);
    targetLangCustomEl.addEventListener('blur', saveCustomTarget);
    targetLangCustomEl.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        saveCustomTarget();
      }
    });
  }

  // Ayarlar > Google Gemini AI & Çeviri Modeli Ayarları
  document.getElementById('btn-toggle-apikey-vis')?.addEventListener('click', () => {
    const inp = document.getElementById('inp-gemini-apikey');
    if (inp) inp.type = (inp.type === 'password') ? 'text' : 'password';
  });
  document.getElementById('btn-test-gemini')?.addEventListener('click', async () => {
    const key = document.getElementById('inp-gemini-apikey')?.value || '';
    const model = (document.getElementById('sel-gemini-model')?.value || 'gemini-flash-lite-latest').trim() || 'gemini-flash-lite-latest';
    await callApi('save_settings', { gemini_api_key: key, gemini_model: model });
    showToast('⏳ Gemini API bağlantısı test ediliyor...');
    const res = await callApi('test_gemini_api', key, model);
    if (res?.discovered_models && Array.isArray(res.discovered_models)) {
      populateGeminiModelDatalist(res.discovered_models, `Canlı API listesi güncellendi (${res.discovered_models.length} model).`);
    }
    if (res?.success && res.active_model) {
      const mEl = document.getElementById('sel-gemini-model');
      if (mEl) mEl.value = res.active_model;
    }
    showToast(res?.success ? `✅ ${res.message}` : `❌ ${res?.error || 'Bağlantı başarısız'}`);
    updateGeminiQuotaBadge();
  });
  document.getElementById('btn-refresh-gemini-models')?.addEventListener('click', async () => {
    const btn = document.getElementById('btn-refresh-gemini-models');
    const key = document.getElementById('inp-gemini-apikey')?.value?.trim() || state.settings?.gemini_api_key || '';
    if (btn) btn.disabled = true;
    showToast('🔄 Aktif Gemini modelleri çekiliyor...');
    try {
      const res = await callApi('fetch_available_gemini_models', key, true);
      if (res && res.success) {
        const models = res.models || [];
        populateGeminiModelDatalist(models, res.message || `${models.length} model listelendi.`);
        showToast(`✅ ${res.message || `${models.length} model güncellendi`}`);
      } else {
        showToast(`❌ ${res?.error || 'Modeller alınamadı'}`);
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });
  document.getElementById('btn-reset-quota-cache')?.addEventListener('click', async () => {
    const res = await callApi('reset_model_quota_cache');
    showToast(res?.message || '✅ Model limit ve soğuma kayıtları temizlendi!');
    updateGeminiQuotaBadge();
  });
  const gemKeyInputEl = document.getElementById('inp-gemini-apikey');
  if (gemKeyInputEl) {
    let keySaveTimer = null;
    const syncKeyNow = () => {
      const val = gemKeyInputEl.value.trim();
      callApi('save_settings', { gemini_api_key: val });
    };
    gemKeyInputEl.addEventListener('change', syncKeyNow);
    gemKeyInputEl.addEventListener('blur', syncKeyNow);
    gemKeyInputEl.addEventListener('input', () => {
      if (keySaveTimer) clearTimeout(keySaveTimer);
      keySaveTimer = setTimeout(syncKeyNow, 300);
    });
  }
  const gemModEl = document.getElementById('sel-gemini-model');
  if (gemModEl) {
    const saveGemModel = () => {
      const val = (gemModEl.value || '').trim() || 'gemini-flash-lite-latest';
      gemModEl.value = val;
      state.settings.gemini_model = val;
      callApi('save_settings', { gemini_model: val });
    };
    gemModEl.addEventListener('change', saveGemModel);
    gemModEl.addEventListener('blur', saveGemModel);
  }

  document.getElementById('sel-translation-mode')?.addEventListener('change', (e) => {
    callApi('save_settings', { translation_mode: e.target.value });
    showToast(e.target.value === 'turbo' ? '🚀 Turbo Edebi Mod Aktif (10 Kat Hızlı)' : '🔍 Derin 3-Aşama Modu Aktif');
  });
  document.getElementById('sel-auto-translate')?.addEventListener('change', (e) => {
    callApi('save_settings', { auto_translate_on_download: e.target.value });
  });
  document.getElementById('chk-auto-glossary')?.addEventListener('change', (e) => {
    callApi('save_settings', { auto_learn_glossary: e.target.checked });
  });
  document.getElementById('chk-allow-fallback-translate')?.addEventListener('change', (e) => {
    callApi('save_settings', { allow_fallback_translate: e.target.checked });
  });
  document.getElementById('chk-use-gemini-cli')?.addEventListener('change', (e) => {
    callApi('save_settings', { use_gemini_cli: e.target.checked });
  });
  const cliModInpEl = document.getElementById('inp-cli-model');
  if (cliModInpEl) {
    const saveCliModel = () => {
      const val = (cliModInpEl.value || '').trim() || 'auto';
      cliModInpEl.value = val;
      state.settings.cli_model = val;
      callApi('save_settings', { cli_model: val });
    };
    cliModInpEl.addEventListener('change', saveCliModel);
    cliModInpEl.addEventListener('blur', saveCliModel);
  }
  document.getElementById('btn-cli-model-auto')?.addEventListener('click', () => {
    const el = document.getElementById('inp-cli-model');
    if (el) el.value = 'auto';
    state.settings.cli_model = 'auto';
    callApi('save_settings', { cli_model: 'auto' });
    showToast('✨ CLI modeli Otomatik (CLI Varsayılanı) olarak ayarlandı.');
  });
  document.getElementById('sel-cli-effort')?.addEventListener('change', (e) => {
    const val = (e.target.value || '').trim();
    state.settings.cli_effort = val;
    callApi('save_settings', { cli_effort: val });
  });
  document.getElementById('btn-refresh-cli-models')?.addEventListener('click', async () => {
    const btn = document.getElementById('btn-refresh-cli-models');
    if (btn) btn.disabled = true;
    showToast('🔄 CLI modelleri keşfediliyor...');
    try {
      const res = await callApi('list_cli_models', true);
      if (res && res.success && Array.isArray(res.models) && res.models.length > 0) {
        populateCliModelDatalist(res.models);
        showToast(`✅ ${res.models.length} CLI modeli keşfedildi.`);
      } else {
        showToast('ℹ️ CLI varsayılan (auto) modu hazır; ek model listesi alınamadı.');
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  });
  document.getElementById('btn-test-gemini-cli')?.addEventListener('click', async () => {
    const badge = document.getElementById('gemini-cli-status-badge');
    const cliModelVal = (document.getElementById('inp-cli-model')?.value || 'auto').trim() || 'auto';
    const cliEffortVal = (document.getElementById('sel-cli-effort')?.value || '').trim();
    showToast('⏳ Gemini CLI bağlantısı test ediliyor...');
    if (badge) {
      badge.style.display = 'inline-flex';
      badge.style.background = 'rgba(var(--accent-rgb), 0.15)';
      badge.style.color = 'var(--text-main)';
      badge.style.border = '1px solid var(--border)';
      badge.innerHTML = '⏳ CLI aranıyor ve canlı test ediliyor...';
    }
    const res = await callApi('test_gemini_cli', cliModelVal, cliEffortVal);
    if (res?.cli_models && Array.isArray(res.cli_models)) {
      populateCliModelDatalist(res.cli_models);
    }
    if (res?.cli_model) {
      const mInp = document.getElementById('inp-cli-model');
      if (mInp) mInp.value = res.cli_model;
      state.settings.cli_model = res.cli_model;
    }
    if (badge) {
      if (res?.success) {
        badge.style.background = 'rgba(34, 197, 94, 0.15)';
        badge.style.color = '#22c55e';
        badge.style.border = '1px solid rgba(34, 197, 94, 0.4)';
        const modelLabel = res.active_model || res.cli_model || 'Otomatik (CLI Varsayılanı)';
        badge.innerHTML = `✅ <strong>CLI Aktif:</strong> ${escapeHtml(modelLabel)} <span style="opacity:0.75;">(${escapeHtml(res.path || '')})</span>`;
        showToast('✅ ' + (res.message || 'CLI bağlantısı başarılı!'));
      } else {
        badge.style.background = 'rgba(239, 68, 68, 0.15)';
        badge.style.color = '#ef4444';
        badge.style.border = '1px solid rgba(239, 68, 68, 0.4)';
        badge.innerHTML = `❌ <strong>Durum:</strong> ${escapeHtml(res?.error || 'CLI bulunamadı')}`;
        showToast('❌ ' + (res?.error || 'CLI bağlantısı başarısız'));
      }
    }
  });

  // ==================== ÇEVİRİ TELEMETRİ & CANLI LOGLAR ====================
  const bindTelemetryActions = (refreshId, resetId, openId, clearId, copyId) => {
    document.getElementById(refreshId)?.addEventListener('click', () => {
      loadTelemetryData(true);
      showToast('🔄 Telemetri verileri güncellendi.');
    });
    document.getElementById(resetId)?.addEventListener('click', async () => {
      const res = await callApi('reset_model_limits');
      showToast(res?.message || '✅ Model sayaçları sıfırlandı.');
      loadTelemetryData();
    });
    document.getElementById(openId)?.addEventListener('click', async () => {
      const res = await callApi('open_translation_log_file');
      if (res?.success) showToast('📂 Log dosyası açıldı.');
      else showToast('❌ Dosya açılamadı.');
    });
    document.getElementById(clearId)?.addEventListener('click', async () => {
      await callApi('clear_translation_telemetry');
      showToast('🧹 Telemetri logları temizlendi.');
      loadTelemetryData();
    });
    document.getElementById(copyId)?.addEventListener('click', async () => {
      try {
        const res = await callApi('get_translation_telemetry');
        const events = res?.data?.events || [];
        const txt = events.map(e => `[${e.time || (e.timestamp ? e.timestamp.split(' ')[1] : '') || ''}] [${e.model || (e.models_used ? e.models_used.join(', ') : '-') || '-'}] [${e.status_code || e.final_status || '-'}] ${e.novel_title || ''} - ${e.chapter_title || ''} (${e.stage || e.type || ''}): ${e.detail || e.error_detail || e.reason || ''}`).join('\n');
        if (navigator.clipboard) {
          await navigator.clipboard.writeText(txt || 'Log yok.');
          showToast('📋 Loglar panoya kopyalandı.');
        } else {
          showToast('⚠️ Pano erişimi desteklenmiyor.');
        }
      } catch (err) {
        showToast('❌ Kopyalanamadı.');
      }
    });
  };

  bindTelemetryActions('btn-telemetry-refresh-sub', 'btn-telemetry-reset-models-sub', 'btn-telemetry-open-file-sub', 'btn-telemetry-clear-sub', 'btn-telemetry-copy-sub');

  document.getElementById('btn-probe-select-all')?.addEventListener('click', () => {
    if (!state.probedNovel) return;
    state.probedSelectedNums = new Set((state.probedNovel.chapters || []).map(c => String(c.num)));
    renderProbedChaptersList();
  });
  document.getElementById('btn-probe-select-none')?.addEventListener('click', () => {
    state.probedSelectedNums.clear();
    renderProbedChaptersList();
  });
  document.getElementById('btn-probe-invert')?.addEventListener('click', () => {
    if (!state.probedNovel) return;
    const next = new Set();
    (state.probedNovel.chapters || []).forEach(c => {
      const k = String(c.num);
      if (!state.probedSelectedNums.has(k)) next.add(k);
    });
    state.probedSelectedNums = next;
    renderProbedChaptersList();
  });
  document.getElementById('btn-apply-range')?.addEventListener('click', () => {
    if (!state.probedNovel) return;
    const s = parseFloat(document.getElementById('inp-range-start').value || '1');
    const e = parseFloat(document.getElementById('inp-range-end').value || '99999');
    state.probedSelectedNums.clear();
    (state.probedNovel.chapters || []).forEach(c => {
      const n = parseFloat(c.num);
      if (n >= s && n <= e) state.probedSelectedNums.add(String(c.num));
    });
    renderProbedChaptersList();
  });
  document.getElementById('inp-probe-ch-search')?.addEventListener('input', (e) => {
    state.probeChSearch = e.target.value;
    renderProbedChaptersList();
  });

  document.getElementById('btn-download-selected')?.addEventListener('click', async () => {
    if (!state.probedNovel) return;
    const selected = (state.probedNovel.chapters || []).filter(c => state.probedSelectedNums.has(String(c.num)));
    if (selected.length === 0) {
      showToast('Lütfen indirilecek en az 1 bölüm seçin.');
      return;
    }
    const cat = document.getElementById('probe-category-select')?.value || 'Okunuyor';
    const chainCnt = parseInt(document.getElementById('inp-chain-count')?.value || '1', 10) || 1;
    const payload = Object.assign({}, state.probedNovel, { category: cat });
    const res = await callApi('download_novel_chapters', payload, selected, true, chainCnt);
    if (res && res.success) {
      showToast(`⬇️ Bölümler indirme kuyruğuna eklendi!`);
      switchTab('tab-kuyruk');
      pollQueue();
    }
  });

  document.getElementById('btn-read-first-probed')?.addEventListener('click', async () => {
    if (!state.probedNovel) return;
    const firstCh = (state.probedNovel.chapters || [])[0];
    if (!firstCh) return;
    const cat = document.getElementById('probe-category-select')?.value || 'Okunuyor';
    const payload = Object.assign({}, state.probedNovel, { category: cat });
    const res = await callApi('download_novel_chapters', payload, [], false, 0);
    if (res && res.success) {
      openChapterInReader(res.novel_id, firstCh.num, true);
    }
  });

  // Okuyucu Navigasyon
  document.getElementById('btn-reader-to-novel')?.addEventListener('click', () => {
    switchTab('tab-kutuphane');
    openNovelDetailScreen(state.currentReading.novelId);
  });
  const goPrevCh = () => {
    if (state.currentReading.prevNum !== null) {
      openChapterInReader(state.currentReading.novelId, state.currentReading.prevNum, true, state.activeViewLang);
    }
  };
  const goNextCh = () => {
    if (state.currentReading.nextNum !== null) {
      openChapterInReader(state.currentReading.novelId, state.currentReading.nextNum, true, state.activeViewLang);
    }
  };
  document.getElementById('btn-reader-prev')?.addEventListener('click', goPrevCh);
  document.getElementById('btn-reader-next')?.addEventListener('click', goNextCh);
  document.getElementById('btn-footer-prev')?.addEventListener('click', goPrevCh);
  document.getElementById('btn-footer-next')?.addEventListener('click', goNextCh);
  document.getElementById('btn-brb-prev')?.addEventListener('click', goPrevCh);
  document.getElementById('btn-brb-next')?.addEventListener('click', goNextCh);
  document.getElementById('btn-brb-open-reader')?.addEventListener('click', () => switchTab('tab-okuyucu'));
  document.getElementById('brb-novel-click')?.addEventListener('click', () => switchTab('tab-okuyucu'));
  document.getElementById('btn-sidebar-continue')?.addEventListener('click', () => {
    if (state.novels.length > 0) {
      const n = state.novels[0];
      openChapterInReader(n.id, n.last_read_chapter || 1, true);
    }
  });

  document.getElementById('reader-chapter-select')?.addEventListener('change', (e) => {
    openChapterInReader(state.currentReading.novelId, e.target.value, true, state.activeViewLang);
  });

  document.getElementById('btn-footer-mark-read')?.addEventListener('click', async () => {
    await callApi('mark_chapter_read_state', state.currentReading.novelId, state.currentReading.chapterNum, true);
    showToast(`✅ Bölüm ${state.currentReading.chapterNum} okundu işaretlendi!`);
    if (state.currentReading.nextNum !== null) {
      openChapterInReader(state.currentReading.novelId, state.currentReading.nextNum, true, state.activeViewLang);
    }
  });

  document.getElementById('btn-reader-bookmark')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    if (btn) {
      btn.classList.remove('heart-pop');
      void btn.offsetWidth;
      btn.classList.add('heart-pop');
      setTimeout(() => btn.classList.remove('heart-pop'), 420);
    }
    await callApi(
      'add_bookmark',
      state.currentReading.novelId,
      state.currentReading.chapterNum,
      state.currentReading.scrollPct,
      state.currentReading.chapterTitle,
      ''
    );
    showToast(`🔖 "${state.currentReading.chapterTitle}" yer imlerine kaydedildi!`);
  });

  initReaderScrubber();
  document.getElementById('btn-reader-autoscroll')?.addEventListener('click', toggleAutoScroll);
  document.getElementById('btn-reader-focus')?.addEventListener('click', () => {
    document.body.classList.toggle('reader-focus-mode');
    document.getElementById('btn-reader-focus')?.classList.toggle('active');
  });

  // Font, Boyut ve Renk Kontrolleri
  document.getElementById('sel-reader-font')?.addEventListener('change', (e) => {
    state.settings.reader_font_family = e.target.value;
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_font_family: state.settings.reader_font_family });
  });

  document.getElementById('btn-fontsize-dec')?.addEventListener('click', () => {
    state.settings.reader_font_size = Math.max(12, (parseInt(state.settings.reader_font_size, 10) || 19) - 1);
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_font_size: state.settings.reader_font_size });
  });
  document.getElementById('btn-fontsize-inc')?.addEventListener('click', () => {
    state.settings.reader_font_size = Math.min(36, (parseInt(state.settings.reader_font_size, 10) || 19) + 1);
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_font_size: state.settings.reader_font_size });
  });

  document.querySelectorAll('#reader-textcolor-swatches .color-dot').forEach(dot => {
    dot.addEventListener('click', () => {
      state.settings.reader_text_color = dot.getAttribute('data-tcolor');
      applyReaderTypographyAndTheme();
      callApi('save_settings', { reader_text_color: state.settings.reader_text_color });
    });
  });
  document.getElementById('inp-r-custom-textcolor')?.addEventListener('input', (e) => {
    state.settings.reader_text_color = e.target.value;
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_text_color: state.settings.reader_text_color });
  });

  document.querySelectorAll('.rt-swatch').forEach(sw => {
    sw.addEventListener('click', () => {
      state.settings.reader_theme = sw.getAttribute('data-rtheme');
      state.settings.reader_custom_bg = '';
      applyReaderTypographyAndTheme();
      callApi('save_settings', { reader_theme: state.settings.reader_theme, reader_custom_bg: '' });
    });
  });
  document.getElementById('inp-r-custom-bgcolor')?.addEventListener('input', (e) => {
    state.settings.reader_theme = 'custom-bg';
    state.settings.reader_custom_bg = e.target.value;
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_theme: 'custom-bg', reader_custom_bg: e.target.value });
  });

  document.getElementById('brb-quick-rtheme')?.addEventListener('change', (e) => {
    state.settings.reader_theme = e.target.value;
    state.settings.reader_custom_bg = '';
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_theme: state.settings.reader_theme, reader_custom_bg: '' });
  });

  const bindRangeSetting = (id, key, parseFn) => {
    document.getElementById(id)?.addEventListener('input', (e) => {
      state.settings[key] = parseFn(e.target.value);
      applyReaderTypographyAndTheme();
      callApi('save_settings', { [key]: state.settings[key] });
    });
  };
  bindRangeSetting('rng-r-fontsize', 'reader_font_size', parseInt);
  bindRangeSetting('rng-r-lineheight', 'reader_line_height', parseFloat);
  bindRangeSetting('rng-r-maxwidth', 'reader_max_width', parseInt);
  bindRangeSetting('rng-r-paraspacing', 'reader_para_spacing', parseInt);

  // Metin Hizalama (Pill butonları: sola, ortala, sağa, iki yana)
  document.querySelectorAll('.align-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      const align = btn.getAttribute('data-align') || 'left';
      state.settings.reader_text_align = align;
      applyReaderTypographyAndTheme();
      callApi('save_settings', { reader_text_align: align });
    });
  });

  document.getElementById('btn-r-align-toggle')?.addEventListener('click', () => {
    const aligns = ['left', 'center', 'right', 'justify'];
    const curIdx = aligns.indexOf(state.settings.reader_text_align || 'left');
    const nextAlign = aligns[(curIdx + 1) % aligns.length];
    state.settings.reader_text_align = nextAlign;
    applyReaderTypographyAndTheme();
    callApi('save_settings', { reader_text_align: nextAlign });
  });

  const readerCanvas = document.getElementById('reader-canvas-scroll');
  let scrollSaveTimeout = null;
  readerCanvas?.addEventListener('scroll', () => {
    const maxScroll = Math.max(1, readerCanvas.scrollHeight - readerCanvas.clientHeight);
    const pct = Math.min(100, Math.max(0, Math.round((readerCanvas.scrollTop / maxScroll) * 100)));
    state.currentReading.scrollPct = pct;
    document.getElementById('reader-scroll-progress').style.width = `${pct}%`;
    document.getElementById('brb-pct-label').textContent = `%${pct}`;
    document.getElementById('brb-progress-fill').style.width = `${pct}%`;
    if (Array.isArray(state.novels) && state.currentReading.novelId) {
      const curNov = state.novels.find(n => String(n.id) === String(state.currentReading.novelId));
      if (curNov) curNov.last_read_scroll_pct = pct;
    }
    updateSidebarContinueCard();

    if (scrollSaveTimeout) clearTimeout(scrollSaveTimeout);
    scrollSaveTimeout = setTimeout(async () => {
      await callApi('save_reading_progress', state.currentReading.novelId, state.currentReading.chapterNum, pct, pct >= 90);
      updateSidebarContinueCard();
    }, 600);
  });

  // Kuyruk
  document.getElementById('btn-toggle-queue')?.addEventListener('click', async () => {
    await callApi('toggle_queue');
    pollQueue();
  });
  document.getElementById('btn-clear-completed')?.addEventListener('click', async () => {
    await callApi('clear_completed');
    pollQueue();
  });

  // Tema & Ambiyans Kartları
  document.querySelectorAll('.theme-card').forEach(card => {
    card.addEventListener('click', () => {
      const themeId = card.getAttribute('data-theme-id');
      state.settings.theme = themeId;
      document.querySelectorAll('.theme-card').forEach(c => c.classList.remove('active'));
      card.classList.add('active');
      document.documentElement.setAttribute('data-theme', themeId);
      try { localStorage.setItem('revs_theme', themeId); } catch (e) {}
      window.applyThemeLogos(themeId);
      renderLibraryNovels();
      callApi('save_settings', { theme: themeId });
      showToast(`🎨 Tema uygulandı: ${card.querySelector('strong').textContent}`);
    });
  });

  document.querySelectorAll('.bg-style-card').forEach(card => {
    card.addEventListener('click', () => {
      const styleId = card.getAttribute('data-bg-style');
      state.settings.bg_style = styleId;
      document.querySelectorAll('.bg-style-card').forEach(c => c.classList.remove('active'));
      card.classList.add('active');
      document.documentElement.setAttribute('data-bg-style', styleId);
      try { localStorage.setItem('revs_bg_style', styleId); } catch (e) {}
      callApi('save_settings', { bg_style: styleId });
      showToast(`🌌 Arka plan: ${card.querySelector('strong').textContent}`);
    });
  });

  document.getElementById('btn-select-bg-image')?.addEventListener('click', async () => {
    const res = await callApi('select_background_image');
    if (res && res.success && res.url) {
      state.settings.bg_style = 'custom';
      state.settings.bg_custom_url = res.url;
      state.settings.bg_custom_path = res.path;
      applyBackgroundAmbiance(state.settings);
      showToast('🖼️ Özel arka plan görseli uygulandı!');
    }
  });

  document.getElementById('btn-clear-bg-image')?.addEventListener('click', async () => {
    const res = await callApi('clear_background_image');
    if (res && res.success) {
      state.settings.bg_style = res.bg_style || 'aurora';
      state.settings.bg_custom_url = '';
      state.settings.bg_custom_path = '';
      applyBackgroundAmbiance(state.settings);
      showToast('🗑️ Özel arka plan görseli kaldırıldı.');
    }
  });

  const opSlider = document.getElementById('slider-bg-opacity');
  if (opSlider) {
    opSlider.addEventListener('input', (e) => {
      const val = parseInt(e.target.value, 10) || 22;
      document.getElementById('bg-opacity-val').textContent = `${val}%`;
      document.documentElement.style.setProperty('--bg-effect-opacity', (val / 100).toFixed(2));
    });
    opSlider.addEventListener('change', (e) => {
      const val = parseInt(e.target.value, 10) || 22;
      state.settings.bg_opacity = val;
      callApi('save_settings', { bg_opacity: val });
    });
  }

  const blSlider = document.getElementById('slider-bg-blur');
  if (blSlider) {
    blSlider.addEventListener('input', (e) => {
      const val = parseInt(e.target.value, 10) || 0;
      document.getElementById('bg-blur-val').textContent = `${val}px`;
      document.documentElement.style.setProperty('--bg-effect-blur', `${val}px`);
    });
    blSlider.addEventListener('change', (e) => {
      const val = parseInt(e.target.value, 10) || 0;
      state.settings.bg_blur = val;
      callApi('save_settings', { bg_blur: val });
    });
  }

  document.getElementById('btn-change-libdir')?.addEventListener('click', async () => {
    const res = await callApi('select_folder', 'library_dir');
    if (res && res.success) {
      document.getElementById('inp-setting-libdir').value = res.path;
      loadLibrary(true);
      showToast('Kütüphane klasörü güncellendi.');
    }
  });
  document.getElementById('btn-open-libdir')?.addEventListener('click', () => callApi('open_library_folder'));
  document.getElementById('btn-change-drivedir')?.addEventListener('click', async () => {
    const res = await callApi('select_folder', 'desktop_drive_dir');
    if (res && res.success) {
      document.getElementById('inp-setting-drivedir').value = res.path;
      showToast('Masaüstü bağlı Drive klasörü seçildi.');
    }
  });
  document.getElementById('btn-sync-desktop-drive')?.addEventListener('click', async () => {
    const res = await callApi('sync_to_desktop_drive');
    if (res && res.success) {
      showToast(`☁️ Tüm kütüphane bağlı Drive klasörüne yedeklendi: ${res.backup_zip}`);
    } else {
      showToast(res?.error || 'Yedekleme hatası.');
    }
  });

  document.getElementById('sel-setting-concurrency')?.addEventListener('change', (e) => {
    callApi('save_settings', { max_concurrent: parseInt(e.target.value, 10) });
  });
  document.getElementById('chk-discord-enabled')?.addEventListener('change', (e) => {
    callApi('save_settings', { discord_enabled: e.target.checked });
  });
  document.getElementById('btn-test-discord')?.addEventListener('click', async () => {
    const cid = document.getElementById('inp-discord-cid')?.value;
    const res = await callApi('test_discord', cid);
    showToast(res?.message || 'Test tamamlandı.');
  });
  document.getElementById('btn-reset-discord')?.addEventListener('click', async () => {
    const res = await callApi('reset_discord_client_id');
    if (res && res.client_id) {
      document.getElementById('inp-discord-cid').value = res.client_id;
      showToast('Discord Client ID sıfırlandı.');
    }
  });

  document.getElementById('btn-copy-lan-url')?.addEventListener('click', () => {
    const val = document.getElementById('inp-lan-server-url')?.value;
    if (val && navigator.clipboard) {
      navigator.clipboard.writeText(val);
      showToast('📋 Mobil senkronizasyon adresi kopyalandı!');
    }
  });

  // Pencere Boyutlandırma (Throttled via requestAnimationFrame)
  document.querySelectorAll('.win-resize-handle').forEach(handle => {
    handle.addEventListener('mousedown', (e) => {
      e.preventDefault();
      const dir = handle.getAttribute('data-dir');
      const startX = e.screenX;
      const startY = e.screenY;
      const startW = window.outerWidth;
      const startH = window.outerHeight;
      const startWinX = window.screenX;
      const startWinY = window.screenY;

      let rafId = null;
      let pendingCoords = null;

      const onMove = (ev) => {
        const dx = ev.screenX - startX;
        const dy = ev.screenY - startY;
        let newW = startW;
        let newH = startH;
        let newX = startWinX;
        let newY = startWinY;

        if (dir.includes('e')) newW = Math.max(960, startW + dx);
        if (dir.includes('s')) newH = Math.max(640, startH + dy);
        if (dir.includes('w')) {
          newW = Math.max(960, startW - dx);
          if (newW > 960) newX = startWinX + dx;
        }
        if (dir.includes('n')) {
          newH = Math.max(640, startH - dy);
          if (newH > 640) newY = startWinY + dy;
        }
        pendingCoords = { newX, newY, newW, newH };

        if (!rafId) {
          rafId = requestAnimationFrame(() => {
            rafId = null;
            if (pendingCoords) {
              callApi('resize_and_move_main_window', pendingCoords.newX, pendingCoords.newY, pendingCoords.newW, pendingCoords.newH);
            }
          });
        }
      };

      const onUp = () => {
        if (rafId) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
        if (pendingCoords) {
          callApi('resize_and_move_main_window', pendingCoords.newX, pendingCoords.newY, pendingCoords.newW, pendingCoords.newH);
        }
        window.removeEventListener('mousemove', onMove);
        window.removeEventListener('mouseup', onUp);
      };
      window.addEventListener('mousemove', onMove);
      window.addEventListener('mouseup', onUp);
    });
  });

  // Klavye Kısayolları (Gelişmiş Okuma Deneyimi)
  window.addEventListener('keydown', (e) => {
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;

    if (e.code === 'Escape') {
      document.getElementById('modal-custom-novel')?.classList.add('hidden');
      document.getElementById('reader-settings-drawer')?.classList.add('hidden');
      document.getElementById('btn-reader-dropdown-toggle')?.classList.remove('open');
      document.body.classList.remove('reader-focus-mode');
      return;
    }

    const readerActive = document.getElementById('tab-okuyucu')?.classList.contains('active');
    if (!readerActive) return;

    if (e.code === 'ArrowLeft') {
      e.preventDefault();
      goPrevCh();
    } else if (e.code === 'ArrowRight') {
      e.preventDefault();
      goNextCh();
    } else if (e.code === 'KeyF') {
      e.preventDefault();
      document.body.classList.toggle('reader-focus-mode');
    } else if (e.code === 'KeyS') {
      e.preventDefault();
      toggleAutoScroll();
    } else if (e.code === 'KeyB') {
      e.preventDefault();
      document.getElementById('btn-reader-bookmark')?.click();
    } else if (e.code === 'KeyT') {
      e.preventDefault();
      const targetLang = (state.activeViewLang === 'tr') ? 'orig' : 'tr';
      openChapterInReader(state.currentReading.novelId, state.currentReading.chapterNum, false, targetLang);
    } else if (e.code === 'Equal' || e.code === 'NumpadAdd') {
      e.preventDefault();
      document.getElementById('btn-fontsize-inc')?.click();
    } else if (e.code === 'Minus' || e.code === 'NumpadSubtract') {
      e.preventDefault();
      document.getElementById('btn-fontsize-dec')?.click();
    }
  });
}

// ==================== ÇEVİRİ KALİTE DENETÇİSİ (QA SCANNER) ====================
let currentQAReport = null;
let currentQAFilter = 'all';
let currentQANovelId = null;
let currentQANovelTitle = '';

async function openQAScannerModal(novelId, novelTitle) {
  const modal = document.getElementById('modal-qa-scanner');
  if (!modal) return;
  modal.classList.remove('hidden');

  currentQANovelId = novelId || currentQANovelId || state.selectedNovel?.id;
  currentQANovelTitle = novelTitle || currentQANovelTitle || state.selectedNovel?.title || 'Novel';

  const titleEl = document.getElementById('modal-qa-title');
  if (titleEl) {
    titleEl.textContent = `🔍 "${currentQANovelTitle}" — Çeviri Kalite Denetçisi ve Otomatik Onarım`;
  }

  const banner = document.getElementById('qa-status-banner');
  if (banner) {
    banner.classList.remove('hidden');
    banner.innerHTML = `⏳ <strong>Bölümler taranıyor...</strong> Tüm çeviriler (0 API kotasıyla) 5-katmanlı denetimden geçiriliyor...`;
  }

  const btnAutoHeal = document.getElementById('btn-qa-auto-heal');
  const btnRetranslate = document.getElementById('btn-qa-retranslate-heavy');
  const btnRepairParas = document.getElementById('btn-qa-repair-paragraphs');
  const btnRescan = document.getElementById('btn-qa-rescan');

  if (btnAutoHeal) {
    btnAutoHeal.disabled = true;
    btnAutoHeal.innerHTML = '⚡ Seviye 1 Onar (0 Kota)';
  }
  if (btnRetranslate) {
    btnRetranslate.disabled = true;
    btnRetranslate.innerHTML = '🔄 Ağır Hatalıları Yeniden Çevir (<span id="qa-heavy-count-badge">0</span>)';
  }
  if (btnRepairParas) {
    btnRepairParas.disabled = true;
    btnRepairParas.title = '';
    btnRepairParas.innerHTML = '🩹 Hatalı Paragrafları Onar (AI) (<span id="qa-repairable-count-badge">0</span>)';
  }
  if (btnRescan) {
    btnRescan.disabled = true;
    btnRescan.textContent = '⏳ Taranıyor...';
  }

  const listContainer = document.getElementById('qa-findings-list');
  if (listContainer) {
    listContainer.innerHTML = `<div style="text-align:center;padding:24px;color:var(--text-muted);font-size:13px;">⏳ Bölümler diskten canlı olarak taranıyor, lütfen bekleyin...</div>`;
  }

  try {
    const res = await callApi('scan_novel_translation_quality', currentQANovelId, 'tr');
    if (!res || !res.success) {
      if (banner) banner.innerHTML = `❌ Tarama başarısız: ${res?.error || 'Bilinmeyen hata'}`;
      return;
    }

    currentQAReport = res;
    renderQAReport(res, currentQANovelId, currentQANovelTitle);

  } catch (err) {
    if (banner) banner.innerHTML = `❌ Tarama hatası: ${err.message || err}`;
  } finally {
    if (btnRescan) {
      btnRescan.disabled = false;
      btnRescan.textContent = '🔄 Yeniden Tara';
    }
  }
}

function isChapterSurgicallyRepairable(r) {
  if (!r) return false;
  const codes = Array.isArray(r.issue_codes) ? r.issue_codes : [];
  if (codes.includes('TRUNCATED_CHAPTER') || codes.includes('CORRUPTED_JSON') ||
      codes.includes('CORRUPTED_TR_JSON') || codes.includes('EMPTY_OR_MISSING_TRANSLATION')) {
    return false;
  }
  const badParas = Array.isArray(r.bad_paragraphs) ? r.bad_paragraphs : [];
  return badParas.length > 0;
}

function renderQAReport(res, novelId, novelTitle) {
  const banner = document.getElementById('qa-status-banner');
  const btnAutoHeal = document.getElementById('btn-qa-auto-heal');
  const btnRetranslate = document.getElementById('btn-qa-retranslate-heavy');
  const btnRepairParas = document.getElementById('btn-qa-repair-paragraphs');

  document.getElementById('qa-stat-total').textContent = res.total_translated || 0;
  document.getElementById('qa-stat-clean').textContent = res.clean_chapters_count || 0;
  document.getElementById('qa-stat-level1').textContent = res.level1_auto_fixable_count || 0;
  document.getElementById('qa-stat-level2').textContent = res.level2_retranslate_count || 0;

  const allReports = res.all_reports || [];
  const l2List = res.level2_chapters || [];
  const l1List = res.level1_chapters || [];
  const cleanList = allReports.filter(r => r.is_clean);
  const repairableL2 = l2List.filter(r => isChapterSurgicallyRepairable(r));

  if (btnRetranslate) {
    btnRetranslate.innerHTML = `🔄 Ağır Hatalıları Yeniden Çevir (<span id="qa-heavy-count-badge">${res.level2_retranslate_count || 0}</span>)`;
  }
  if (btnRepairParas) {
    btnRepairParas.innerHTML = `🩹 Hatalı Paragrafları Onar (AI) (<span id="qa-repairable-count-badge">${repairableL2.length}</span>)`;
    if (l2List.length > 0 && repairableL2.length === 0) {
      btnRepairParas.title = 'Mevcut Seviye 2 bölümler yarıda kesilmiş (TRUNCATED_CHAPTER) veya bozuk JSON olduğu için tam Yeniden Çeviri gerektiriyor.';
    } else {
      btnRepairParas.title = 'TRUNCATED_CHAPTER dışındaki bölümlerde yalnızca hatalı paragrafları AI ile onarır (sağlam paragraflara dokunmaz).';
    }
  }
  if (btnAutoHeal) {
    btnAutoHeal.innerHTML = '⚡ Seviye 1 Onar (0 Kota)';
  }

  document.getElementById('qa-cnt-all').textContent = allReports.length;
  document.getElementById('qa-cnt-l2').textContent = l2List.length;
  document.getElementById('qa-cnt-l1').textContent = l1List.length;
  document.getElementById('qa-cnt-clean').textContent = cleanList.length;

  if (banner) {
    if (res.total_translated === 0) {
      banner.innerHTML = `ℹ️ Bu novelde henüz [TR] olarak kaydedilmiş çeviri bulunmuyor. Önce bölümleri çevirebilirsiniz.`;
    } else if (l2List.length === 0 && l1List.length === 0) {
      banner.innerHTML = `🎉 <strong>Mükemmel!</strong> Taranan ${res.total_translated} bölümün tamamı kusursuz. Hiçbir kodlama, eksiklik veya biçim hatası yok.`;
    } else {
      let msgParts = [];
      if (l1List.length > 0) msgParts.push(`⚡ <strong>${l1List.length} bölümde</strong> otomatik onarılabilir ek/kesme/terim hatası`);
      if (l2List.length > 0) msgParts.push(`🟠 <strong>${l2List.length} bölümde</strong> yeniden çevrilmesi gereken ağır hata (noktasız Türkçe, eksiklik vb.)`);
      banner.innerHTML = `🔍 Tarama Tamamlandı: ${msgParts.join(' ve ')} tespit edildi.`;
    }
    banner.classList.remove('hidden');
  }

  if (btnAutoHeal) {
    btnAutoHeal.disabled = (l1List.length === 0);
    btnAutoHeal.onclick = async () => {
      btnAutoHeal.disabled = true;
      btnAutoHeal.textContent = '⏳ Onarılıyor...';
      const healRes = await callApi('auto_heal_novel_translations', novelId, 'tr');
      if (healRes && healRes.success) {
        showToast(`✅ ${healRes.healed_chapters_count} bölümde toplam ${healRes.total_fixes_applied} hata anında onarıldı!`);
        openQAScannerModal(novelId, novelTitle);
      } else {
        showToast(`❌ Onarım başarısız: ${healRes?.error || 'Hata'}`);
        btnAutoHeal.disabled = false;
        btnAutoHeal.innerHTML = '⚡ Seviye 1 Onar (0 Kota)';
      }
    };
  }

  if (btnRetranslate) {
    btnRetranslate.disabled = (l2List.length === 0);
    btnRetranslate.onclick = async () => {
      if (l2List.length === 0) return;
      btnRetranslate.disabled = true;
      btnRetranslate.textContent = '⏳ Kuyruğa Ekleniyor...';
      const retransRes = await callApi('retranslate_qa_flagged_chapters', novelId, null, 'tr');
      if (retransRes && retransRes.success) {
        showToast(`🔄 ${retransRes.retranslated_count} ağır hatalı bölüm çeviri kuyruğuna eklendi!`);
        document.getElementById('modal-qa-scanner')?.classList.add('hidden');
        switchTab('tab-kuyruk');
        pollQueue();
      } else {
        showToast(`❌ Yeniden çeviri başlatılamadı: ${retransRes?.error || 'Hata'}`);
        btnRetranslate.disabled = false;
        btnRetranslate.innerHTML = `🔄 Ağır Hatalıları Yeniden Çevir (<span id="qa-heavy-count-badge">${res.level2_retranslate_count || 0}</span>)`;
      }
    };
  }

  if (btnRepairParas) {
    btnRepairParas.disabled = (repairableL2.length === 0);
    btnRepairParas.onclick = async () => {
      if (repairableL2.length === 0) return;
      btnRepairParas.disabled = true;
      btnRepairParas.innerHTML = `⏳ Hatalı Paragraflar Onarılıyor (<span id="qa-repairable-count-badge">${repairableL2.length}</span>)...`;
      if (banner) {
        banner.classList.remove('hidden');
        banner.innerHTML = `🩹 <strong>Cerrahi AI Onarım Sürüyor...</strong> ${repairableL2.length} bölümdeki yalnızca hatalı paragraflar düzeltiliyor (sağlam paragraflara dokunulmaz)...`;
      }
      try {
        const repRes = await callApi('repair_qa_paragraphs', novelId, null, 'tr');
        if (repRes && repRes.success) {
          let skipNote = (repRes.skipped_truncated && repRes.skipped_truncated.length > 0)
            ? ` (${repRes.skipped_truncated.length} kesik bölüm atlandı)`
            : '';
          showToast(`🩹 ${repRes.repaired_chapters_count} bölümde ${repRes.repaired_paragraphs_count} hatalı paragraf cerrahi olarak onarıldı!${skipNote}`);
          openQAScannerModal(novelId, novelTitle);
        } else {
          showToast(`❌ Paragraf onarımı başarısız: ${repRes?.error || 'Hata'}`);
          btnRepairParas.disabled = false;
          btnRepairParas.innerHTML = `🩹 Hatalı Paragrafları Onar (AI) (<span id="qa-repairable-count-badge">${repairableL2.length}</span>)`;
        }
      } catch (err) {
        showToast(`❌ Paragraf onarım hatası: ${err.message || err}`);
        btnRepairParas.disabled = false;
        btnRepairParas.innerHTML = `🩹 Hatalı Paragrafları Onar (AI) (<span id="qa-repairable-count-badge">${repairableL2.length}</span>)`;
      }
    };
  }

  const btnRescan = document.getElementById('btn-qa-rescan');
  if (btnRescan) {
    btnRescan.onclick = () => openQAScannerModal(novelId, novelTitle);
  }

  // Eğer mevcut filtrede (örn. level1 onarım sonrası) 0 bölüm kaldıysa 'all' sekmesine geç
  if (currentQAFilter === 'level1' && l1List.length === 0) {
    currentQAFilter = 'all';
  } else if (currentQAFilter === 'level2' && l2List.length === 0) {
    currentQAFilter = 'all';
  }

  document.querySelectorAll('.qa-tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.filter === currentQAFilter);
    btn.onclick = () => {
      document.querySelectorAll('.qa-tab-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      currentQAFilter = btn.dataset.filter || 'all';
      renderQAFindingsList(allReports, novelId);
    };
  });

  renderQAFindingsList(allReports, novelId);
}

function renderQAFindingsList(allReports, novelId) {
  const container = document.getElementById('qa-findings-list');
  if (!container) return;

  let filtered = allReports;
  if (currentQAFilter === 'level2') {
    filtered = allReports.filter(r => r.severity === 2);
  } else if (currentQAFilter === 'level1') {
    filtered = allReports.filter(r => r.severity === 1);
  } else if (currentQAFilter === 'clean') {
    filtered = allReports.filter(r => r.is_clean);
  }

  if (filtered.length === 0) {
    container.innerHTML = `<div style="text-align:center;padding:24px;color:var(--text-muted);font-size:13px;">Bu filtrede gösterilecek bölüm bulunmuyor.</div>`;
    return;
  }

  container.innerHTML = filtered.map(r => {
    let badgeHtml = '';
    let cardClass = `qa-finding-card severity-${r.severity}`;
    if (r.severity === 2) {
      badgeHtml = `<span class="qa-badge qa-badge-l2">⚠️ SEVİYE 2 — YENİDEN ÇEVİRİ</span>`;
    } else if (r.severity === 1) {
      badgeHtml = `<span class="qa-badge qa-badge-l1">⚡ SEVİYE 1 — ONARILABİLİR</span>`;
    } else {
      badgeHtml = `<span class="qa-badge qa-badge-clean">🟢 KUSURSUZ</span>`;
    }

    let issuesHtml = '';
    if (r.issues && r.issues.length > 0) {
      issuesHtml = `<ul class="qa-finding-issues">${r.issues.map(iss => `<li>• ${escapeHtml(iss)}</li>`).join('')}</ul>`;
    } else {
      issuesHtml = `<div style="font-size:12px;color:var(--success);margin:4px 0;">✓ Herhangi bir bozulma veya biçim hatası yok.</div>`;
    }

    let snippetHtml = '';
    if (r.sample_snippet) {
      snippetHtml = `<div class="qa-finding-snippet">"${escapeHtml(r.sample_snippet)}"</div>`;
    }

    const codes = Array.isArray(r.issue_codes) ? r.issue_codes : [];
    const isTruncated = codes.includes('TRUNCATED_CHAPTER');
    const badParasCount = Array.isArray(r.bad_paragraphs) ? r.bad_paragraphs.length : 0;
    const canRepairSingle = isChapterSurgicallyRepairable(r);

    let actionsHtml = `<div class="qa-finding-actions">`;
    if (r.severity === 1) {
      actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-heal-single" data-num="${r.num}">⚡ Onar</button>`;
      if (canRepairSingle) {
        actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-repair-single" data-num="${r.num}" data-bad="${badParasCount}">🩹 Sadece Hatalı Paragrafları Onar (AI) (${badParasCount})</button>`;
      }
    } else if (r.severity === 2) {
      actionsHtml += `<button class="btn btn-warning btn-sm btn-qa-retrans-single" data-num="${r.num}">🔄 Yeniden Çevir</button>`;
      if (isTruncated) {
        actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-repair-single" data-num="${r.num}" disabled title="Uyarı: Bu bölüm yarıda kesilmiş (TRUNCATED_CHAPTER). Cerrahi paragraf onarımı yerine tam Yeniden Çeviri gereklidir." style="opacity:0.55;cursor:not-allowed;">⚠️ 🩹 Sadece Hatalı Paragrafları Onar (Kesik Bölüm)</button>`;
      } else if (canRepairSingle) {
        actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-repair-single" data-num="${r.num}" data-bad="${badParasCount}" title="Yalnızca ${badParasCount} hatalı paragrafı AI ile düzeltir, sağlam paragraflara dokunmaz.">🩹 Sadece Hatalı Paragrafları Onar (AI) (${badParasCount})</button>`;
      } else {
        actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-repair-single" data-num="${r.num}" disabled title="Bu bölümde paragraf bazlı onarılabilir hata bulunmuyor (Tam Yeniden Çeviri gerektirir)." style="opacity:0.55;cursor:not-allowed;">🩹 Sadece Hatalı Paragrafları Onar (AI)</button>`;
      }
    }
    actionsHtml += `<button class="btn btn-secondary btn-sm btn-qa-open-reader" data-num="${r.num}">📖 Bölümü Aç</button>`;
    actionsHtml += `</div>`;

    return `
      <div class="${cardClass}">
        <div class="qa-finding-header">
          <div class="qa-finding-title-wrap">
            ${badgeHtml}
            <strong style="font-size:13px;color:var(--text-main);">${escapeHtml(formatChapterHeading(r.num, r.title))}</strong>
          </div>
          ${actionsHtml}
        </div>
        ${issuesHtml}
        ${snippetHtml}
      </div>
    `;
  }).join('');

  container.querySelectorAll('.btn-qa-open-reader').forEach(btn => {
    btn.onclick = () => {
      const num = btn.dataset.num;
      document.getElementById('modal-qa-scanner')?.classList.add('hidden');
      openChapterInReader(novelId, num, true, 'tr');
    };
  });

  container.querySelectorAll('.btn-qa-heal-single').forEach(btn => {
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = '⏳';
      const healRes = await callApi('auto_heal_novel_translations', novelId, 'tr');
      if (healRes && healRes.success) {
        showToast('✅ Bölüm onarıldı!');
        openQAScannerModal(novelId, state.selectedNovel?.title || '');
      } else {
        showToast('❌ Onarılamadı');
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll('.btn-qa-repair-single:not([disabled])').forEach(btn => {
    btn.onclick = async () => {
      const num = btn.dataset.num;
      const badCnt = btn.dataset.bad || '';
      const origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.textContent = '⏳ Onarılıyor...';
      try {
        const repRes = await callApi('repair_qa_paragraphs', novelId, [num], 'tr');
        if (repRes && repRes.success) {
          showToast(`🩹 Bölüm ${num}: ${repRes.repaired_paragraphs_count} hatalı paragraf onarıldı!`);
          openQAScannerModal(novelId, currentQANovelTitle || state.selectedNovel?.title || '');
        } else {
          showToast(`❌ Paragraf onarılamadı: ${repRes?.error || 'Hata'}`);
          btn.disabled = false;
          btn.innerHTML = origHtml || `🩹 Sadece Hatalı Paragrafları Onar (AI)${badCnt ? ' (' + badCnt + ')' : ''}`;
        }
      } catch (err) {
        showToast(`❌ Onarım hatası: ${err.message || err}`);
        btn.disabled = false;
        btn.innerHTML = origHtml;
      }
    };
  });

  container.querySelectorAll('.btn-qa-retrans-single').forEach(btn => {
    btn.onclick = async () => {
      const num = btn.dataset.num;
      btn.disabled = true;
      btn.textContent = '⏳';
      const retransRes = await callApi('retranslate_qa_flagged_chapters', novelId, [num], 'tr');
      if (retransRes && retransRes.success) {
        showToast(`🔄 Bölüm ${num} çeviri kuyruğuna eklendi!`);
        document.getElementById('modal-qa-scanner')?.classList.add('hidden');
        switchTab('tab-kuyruk');
        pollQueue();
      } else {
        showToast('❌ Yeniden çeviri başlatılamadı');
        btn.disabled = false;
      }
    };
  });
}

let currentModelStatsData = null;
let selectedModelStatsName = null;

async function loadModelDistributionTab(forceRefresh = false) {
  const summaryEl = document.getElementById('model-stats-summary');
  const cardsEl = document.getElementById('model-stats-cards-list');
  const detailPanel = document.getElementById('model-stats-detail-panel');
  if (!cardsEl) return;

  if (forceRefresh || !Array.isArray(state.novels) || state.novels.length === 0) {
    try {
      await loadLibrary(forceRefresh);
    } catch (e) {
      console.warn('Model dağılımı kütüphane yenileme uyarısı:', e);
    }
  }

  const novels = Array.isArray(state.novels) ? state.novels : [];
  if (novels.length === 0) {
    if (summaryEl) summaryEl.textContent = 'Kütüphanede henüz kitap bulunmuyor.';
    cardsEl.innerHTML = '';
    if (detailPanel) detailPanel.classList.add('hidden');
    currentModelStatsData = null;
    selectedModelStatsName = null;
    return;
  }

  const nid = populateToolsNovelSelector();
  const preferredId = nid || novels[0].id;
  selectedModelStatsName = null;
  const filterInp = document.getElementById('inp-model-stats-chapter-filter');
  if (filterInp) filterInp.value = '';
  await fetchAndRenderNovelModelStats(preferredId);
}

async function fetchAndRenderNovelModelStats(novelId) {
  const summaryEl = document.getElementById('model-stats-summary');
  const cardsEl = document.getElementById('model-stats-cards-list');
  const detailPanel = document.getElementById('model-stats-detail-panel');
  if (!novelId || !cardsEl) return;

  if (summaryEl) summaryEl.textContent = '⏳ Bölüm model verileri taranıyor...';
  cardsEl.innerHTML = '<div style="padding:16px;color:var(--text-muted);font-size:12.5px;">⏳ Yükleniyor...</div>';

  try {
    const res = await callApi('get_novel_model_stats', novelId, 'tr');
    if (!res || !res.success) {
      if (summaryEl) summaryEl.textContent = `❌ Veri alınamadı: ${res?.error || 'Bilinmeyen hata'}`;
      cardsEl.innerHTML = '';
      if (detailPanel) detailPanel.classList.add('hidden');
      currentModelStatsData = null;
      return;
    }

    currentModelStatsData = res;
    const models = res.models || [];
    if (summaryEl) {
      summaryEl.innerHTML = `📚 <strong>${escapeHtml(res.novel_title || novelId)}</strong>: Toplam <strong>${res.total_chapters || 0}</strong> bölümden <strong>${res.total_translated || 0}</strong> bölümü [TR] olarak çevrilmiş • <strong>${models.length}</strong> farklı model kullanılmış.`;
    }

    if (models.length === 0) {
      cardsEl.innerHTML = '<div style="padding:18px;border:1px dashed var(--border);border-radius:10px;color:var(--text-muted);font-size:13px;text-align:center;">Bu kitapta henüz çevrilmiş bölüm bulunmuyor.</div>';
      if (detailPanel) detailPanel.classList.add('hidden');
      selectedModelStatsName = null;
      return;
    }

    if (!selectedModelStatsName || !models.some(m => m.model_name === selectedModelStatsName)) {
      selectedModelStatsName = models[0].model_name;
    }

    cardsEl.innerHTML = models.map(m => {
      const isActive = m.model_name === selectedModelStatsName ? ' active' : '';
      return `
        <button type="button" class="model-stat-card${isActive}" data-model-name="${escapeHtml(m.model_name)}">
          <div class="model-stat-card-top">
            <span class="model-stat-name">🤖 ${escapeHtml(m.model_name)}</span>
            <span class="model-stat-metrics">
              <span class="model-stat-count">${m.count} bölüm</span>
              <span class="model-stat-pct">%${m.percentage}</span>
            </span>
          </div>
          <div class="model-stat-progress-track">
            <div class="model-stat-progress-fill" style="width:${Math.min(100, Math.max(0, Number(m.percentage) || 0))}%;"></div>
          </div>
        </button>
      `;
    }).join('');

    cardsEl.querySelectorAll('.model-stat-card').forEach(card => {
      card.addEventListener('click', () => {
        selectedModelStatsName = card.getAttribute('data-model-name');
        cardsEl.querySelectorAll('.model-stat-card').forEach(c => c.classList.toggle('active', c === card));
        renderSelectedModelChapters();
      });
    });

    renderSelectedModelChapters();
  } catch (err) {
    if (summaryEl) summaryEl.textContent = `❌ Hata: ${err.message || err}`;
    cardsEl.innerHTML = '';
    if (detailPanel) detailPanel.classList.add('hidden');
  }
}

function renderSelectedModelChapters() {
  const detailPanel = document.getElementById('model-stats-detail-panel');
  const titleEl = document.getElementById('model-stats-selected-title');
  const subEl = document.getElementById('model-stats-selected-subtitle');
  const listEl = document.getElementById('model-stats-chapters-list');
  const filterInp = document.getElementById('inp-model-stats-chapter-filter');
  if (!detailPanel || !listEl || !currentModelStatsData) return;

  const modelObj = (currentModelStatsData.models || []).find(m => m.model_name === selectedModelStatsName);
  if (!modelObj) {
    detailPanel.classList.add('hidden');
    return;
  }

  detailPanel.classList.remove('hidden');
  if (titleEl) titleEl.textContent = `🤖 ${modelObj.model_name}`;
  if (subEl) subEl.textContent = `${modelObj.count} bölüm • Toplam çevirilerin %${modelObj.percentage}'i`;

  const q = (filterInp?.value || '').trim().toLowerCase();
  const chapters = (modelObj.chapters || []).filter(ch => {
    if (!q) return true;
    return String(ch.chapter_num).toLowerCase().includes(q) || String(ch.title || '').toLowerCase().includes(q);
  });

  if (chapters.length === 0) {
    listEl.innerHTML = '<div style="padding:14px;color:var(--text-muted);font-size:12.5px;text-align:center;">Aramayla eşleşen bölüm bulunamadı.</div>';
    return;
  }

  const targetNovelId = currentModelStatsData.novel_id;
  listEl.innerHTML = chapters.map(ch => `
    <div class="model-stat-chapter-row" data-ch-num="${escapeHtml(String(ch.chapter_num))}">
      <span class="model-stat-ch-title"><strong>Bölüm ${escapeHtml(String(ch.chapter_num))}</strong> — ${escapeHtml(ch.title || '')}</span>
      <span style="font-size:11.5px;color:var(--accent-hover);flex-shrink:0;">📖 Oku</span>
    </div>
  `).join('');

  listEl.querySelectorAll('.model-stat-chapter-row').forEach(row => {
    row.addEventListener('click', () => {
      const chNum = row.getAttribute('data-ch-num');
      if (targetNovelId && chNum) {
        openChapterInReader(targetNovelId, chNum, true, 'tr');
      }
    });
  });
}

let _booted = false;
let _appBootstrapped = false;
let _queuePollTimeout = null;

async function pollQueueAdaptive() {
  await pollQueue();
  const isQueueTab = document.querySelector('.nav-item.active')?.getAttribute('data-tab') === 'tab-kuyruk';
  const hasActive = state.downloadQueue && state.downloadQueue.some(t => t.status === 'İndiriliyor' || t.status === 'Bekliyor');
  const delay = (isQueueTab || hasActive) ? 1200 : 4000;
  _queuePollTimeout = setTimeout(pollQueueAdaptive, delay);
}

async function bootstrapApplication() {
  if (_booted || _appBootstrapped) return;
  _booted = true;
  _appBootstrapped = true;

  const boot = (typeof window !== 'undefined' && window.__REVS_BOOT__ && typeof window.__REVS_BOOT__ === 'object')
    ? window.__REVS_BOOT__
    : null;

  const initialTheme = boot?.settings?.theme
    || document.documentElement.getAttribute('data-theme')
    || (function () { try { return localStorage.getItem('revs_theme'); } catch (e) { return null; } })()
    || 'purple';

  document.documentElement.setAttribute('data-theme', initialTheme);
  window.applyThemeLogos(initialTheme);
  if (window.RevsI18n) {
    const initLang = boot?.effective_language || document.documentElement.getAttribute('lang') || window.RevsI18n.getLang();
    window.RevsI18n.setLang(initLang);
  }
  bindAllEvents();

  if (boot) {
    // İlk karede IPC beklemeden tema, ayarlar, kütüphane ve okuma çubuğunu anında çiz
    if (boot.settings) {
      applySettingsToUI(boot.settings, { skipRemoteChecks: true });
    } else {
      applyReaderTypographyAndTheme();
    }
    if (boot.library) {
      applyLibraryData(boot.library);
    }
    if (Array.isArray(boot.reading_history) && boot.reading_history.length > 0) {
      const last = boot.reading_history[0];
      if (last && last.novel_id) {
        state.currentReading = {
          novelId: last.novel_id,
          novelTitle: last.novel_title || '',
          chapterNum: last.chapter_num || 1,
          chapterTitle: last.chapter_title || `Bölüm ${last.chapter_num || 1}`
        };
      }
    }
    updateBottomAndHeaderReadingBars();

    // Ağır / ağ çağrılarını ve canlı senkronizasyonu arka planda sessizce tazele
    setTimeout(() => {
      Promise.all([
        syncSettingsFromBackend().catch(() => {}),
        loadLibrary(false).catch(() => {}),
        callApi('get_reading_stats').then(stats => {
          if (stats && stats.history && stats.history.length > 0) {
            const last = stats.history[0];
            if (last && last.novel_id) {
              state.currentReading = {
                novelId: last.novel_id,
                novelTitle: last.novel_title || '',
                chapterNum: last.chapter_num || 1,
                chapterTitle: last.chapter_title || `Bölüm ${last.chapter_num || 1}`
              };
              updateBottomAndHeaderReadingBars();
            }
          }
        }).catch(() => {})
      ]).finally(() => {
        pollQueueAdaptive();
      });
    }, 30);
    return;
  }

  // Fallback: __REVS_BOOT__ yoksa standart paralel başlatma
  applyReaderTypographyAndTheme();
  try {
    await Promise.all([
      syncSettingsFromBackend(),
      loadLibrary(false)
    ]);
  } catch (err) {
    console.warn('Başlangıç yükleme uyarısı:', err);
  }

  try {
    const stats = await callApi('get_reading_stats');
    if (stats && stats.history && stats.history.length > 0) {
      const last = stats.history[0];
      if (last && last.novel_id) {
        state.currentReading = {
          novelId: last.novel_id,
          novelTitle: last.novel_title || '',
          chapterNum: last.chapter_num || 1,
          chapterTitle: last.chapter_title || `Bölüm ${last.chapter_num || 1}`
        };
      }
    }
  } catch (e) {
    console.warn('Geçmiş yükleme atlandı:', e);
  }
  updateBottomAndHeaderReadingBars();
  pollQueueAdaptive();
}

window.addEventListener('DOMContentLoaded', bootstrapApplication);
window.addEventListener('pywebviewready', () => {
  if (!_booted) bootstrapApplication();
});


// ---------------- TÜM NOVEL DERİN AI DENETİMİ (CLI / API) ----------------
let deepAuditPollTimer = null;
let deepAuditFilter = 'pending';
let deepAuditCachedReport = null;

function renderDeepAuditSuggestions() {
  const listEl = document.getElementById('deep-audit-suggestions-list');
  const progEl = document.getElementById('deep-audit-progress-text');
  if (!listEl || !deepAuditCachedReport) return;

  const rep = deepAuditCachedReport;
  const st = rep.state || {};
  const allSugs = rep.suggestions || [];
  const pendingCount = allSugs.filter(s => s.status === 'pending').length;
  const appliedCount = allSugs.filter(s => s.status === 'applied').length;
  const scannedCount = (rep.scanned_chapters || []).length;

  if (progEl) {
    if (st.running) {
      progEl.textContent = `⏳ ${st.message || ''} | Bulunan: ${allSugs.length} (${pendingCount} bekliyor)`;
    } else if (st.message) {
      progEl.textContent = `${st.message} | Taranan: ${scannedCount} bölüm | Bekleyen: ${pendingCount} | Uygulanan: ${appliedCount}`;
    } else {
      progEl.textContent = `Taranan: ${scannedCount} bölüm | Toplam Öneri: ${allSugs.length} (${pendingCount} bekliyor, ${appliedCount} uygulandı)`;
    }
  }

  const btnStart = document.getElementById('btn-deep-audit-start');
  const btnStop = document.getElementById('btn-deep-audit-stop');
  if (btnStart && btnStop) {
    if (st.running) {
      btnStart.disabled = true;
      btnStop.classList.remove('hidden');
    } else {
      btnStart.disabled = false;
      btnStop.classList.add('hidden');
    }
  }

  let filtered = allSugs;
  if (deepAuditFilter === 'pending') filtered = allSugs.filter(s => s.status === 'pending');
  else if (deepAuditFilter === 'applied') filtered = allSugs.filter(s => s.status === 'applied');
  else if (deepAuditFilter === 'TERİM') filtered = allSugs.filter(s => (s.category || '').includes('TERİM'));
  else if (deepAuditFilter === 'ÇEVİRİLMEMİŞ') filtered = allSugs.filter(s => (s.category || '').includes('ÇEVİRİLMEMİŞ'));

  if (!filtered.length) {
    listEl.innerHTML = `<div style="padding:16px;text-align:center;color:var(--text-muted);font-size:12.5px;">${
      st.running ? '⏳ Bölümler AI ile taranıyor, öneriler geldikçe burada görünecek...' : 'Bu filtrede gösterilecek AI önerisi bulunmuyor.'
    }</div>`;
    return;
  }

  listEl.innerHTML = filtered.slice(0, 120).map(s => {
    const isApplied = s.status === 'applied';
    const isRejected = s.status === 'rejected';
    const badgeColor = (s.category || '').includes('TERİM')
      ? '#8b5cf6'
      : (s.category || '').includes('ÇEVİRİLMEMİŞ')
      ? '#f59e0b'
      : '#3b82f6';
    return `
      <div class="card" style="padding:10px 12px;border:1px solid var(--border-color,rgba(255,255,255,0.12));opacity:${isRejected ? '0.5' : '1'};">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <strong style="font-size:12.5px;">Bölüm ${escapeHtml(String(s.chapter_num))} • Paragraf ${Number(s.para_idx) + 1}</strong>
            <span style="font-size:11px;padding:2px 7px;border-radius:999px;background:${badgeColor};color:#fff;font-weight:600;">${escapeHtml(s.category || 'ÖNERİ')}</span>
            ${isApplied ? '<span style="font-size:11px;color:#4ade80;font-weight:600;">✅ Uygulandı</span>' : ''}
            ${isRejected ? '<span style="font-size:11px;color:var(--text-muted);">❌ Reddedildi</span>' : ''}
          </div>
          <div style="display:flex;gap:6px;">
            ${!isApplied ? `<button class="btn btn-primary btn-sm btn-da-accept" data-sid="${escapeHtml(s.id)}">✅ Kabul Et ve Uygula</button>` : ''}
            ${s.status === 'pending' ? `<button class="btn btn-secondary btn-sm btn-da-reject" data-sid="${escapeHtml(s.id)}">❌ Reddet</button>` : ''}
          </div>
        </div>
        <div style="font-size:12px;color:var(--text-muted);margin-bottom:6px;">💡 ${escapeHtml(s.reason || '')}</div>
        ${s.orig_en ? `<div style="font-size:11.5px;color:var(--text-muted);background:rgba(255,255,255,0.03);padding:5px 8px;border-radius:6px;margin-bottom:5px;"><strong>EN:</strong> ${escapeHtml(s.orig_en)}</div>` : ''}
        <div style="font-size:12px;background:rgba(239,68,68,0.09);border-left:3px solid #ef4444;padding:6px 8px;border-radius:4px;margin-bottom:6px;">
          <strong style="color:#f87171;">Mevcut:</strong> ${escapeHtml(s.current_tr || '')}
        </div>
        <div>
          <label style="font-size:11px;color:#4ade80;font-weight:600;display:block;margin-bottom:3px;">AI Önerisi (kabul etmeden önce düzenleyebilirsiniz):</label>
          <textarea class="form-control da-sug-edit" data-sid="${escapeHtml(s.id)}" style="width:100%;min-height:58px;font-size:12.5px;border-left:3px solid #4ade80;" ${isApplied ? 'readonly' : ''}>${escapeHtml(s.suggested_tr || '')}</textarea>
        </div>
      </div>
    `;
  }).join('');

  listEl.querySelectorAll('.btn-da-accept').forEach(btn => {
    btn.onclick = async () => {
      const sid = btn.getAttribute('data-sid');
      const txtEl = listEl.querySelector(`.da-sug-edit[data-sid="${CSS.escape(sid)}"]`);
      const customTr = txtEl ? txtEl.value.trim() : '';
      btn.disabled = true;
      const aRes = await callApi('apply_deep_ai_audit_suggestions', currentQANovelId, [{ id: sid, action: 'accept', custom_tr: customTr }], 'tr');
      if (aRes && aRes.success) {
        showToast('✅ AI önerisi bölüme uygulandı!');
        await refreshDeepAuditReport();
      } else {
        btn.disabled = false;
        showToast((aRes && aRes.error) || 'Öneri uygulanamadı.', 'error');
      }
    };
  });

  listEl.querySelectorAll('.btn-da-reject').forEach(btn => {
    btn.onclick = async () => {
      const sid = btn.getAttribute('data-sid');
      btn.disabled = true;
      const rRes = await callApi('apply_deep_ai_audit_suggestions', currentQANovelId, [{ id: sid, action: 'reject' }], 'tr');
      if (rRes && rRes.success) {
        await refreshDeepAuditReport();
      }
    };
  });
}

async function refreshDeepAuditReport() {
  if (!currentQANovelId) return;
  const rep = await callApi('get_deep_ai_audit_report', currentQANovelId);
  if (rep && rep.success) {
    deepAuditCachedReport = rep;
    renderDeepAuditSuggestions();
    if (rep.state && rep.state.running) {
      if (!deepAuditPollTimer) {
        deepAuditPollTimer = setInterval(refreshDeepAuditReport, 3500);
      }
    } else if (deepAuditPollTimer) {
      clearInterval(deepAuditPollTimer);
      deepAuditPollTimer = null;
    }
  }
}

function initDeepAuditControls() {
  const btnOpen = document.getElementById('btn-qa-deep-ai-audit');
  const panel = document.getElementById('qa-deep-audit-panel');
  if (!btnOpen || !panel || btnOpen.dataset.daBound) return;
  btnOpen.dataset.daBound = '1';

  btnOpen.addEventListener('click', async () => {
    panel.classList.toggle('hidden');
    if (!panel.classList.contains('hidden')) {
      await refreshDeepAuditReport();
    }
  });

  document.getElementById('btn-close-deep-audit-panel')?.addEventListener('click', () => {
    panel.classList.add('hidden');
  });

  document.querySelectorAll('.deep-audit-filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      deepAuditFilter = btn.getAttribute('data-dfilter') || 'pending';
      document.querySelectorAll('.deep-audit-filter-btn').forEach(b => {
        b.classList.remove('btn-primary');
        b.classList.add('btn-secondary');
      });
      btn.classList.replace('btn-secondary', 'btn-primary');
      renderDeepAuditSuggestions();
    });
  });

  document.getElementById('btn-deep-audit-start')?.addEventListener('click', async () => {
    if (!currentQANovelId) return;
    const engineMode = document.getElementById('sel-deep-audit-engine')?.value || 'cli';
    const sVal = document.getElementById('inp-deep-audit-start')?.value || '';
    const eVal = document.getElementById('inp-deep-audit-end')?.value || '';
    const skipScanned = !!document.getElementById('chk-deep-audit-skip')?.checked;
    const sRes = await callApi(
      'start_deep_ai_novel_audit',
      currentQANovelId,
      sVal ? parseInt(sVal, 10) : null,
      eVal ? parseInt(eVal, 10) : null,
      engineMode,
      skipScanned,
      'tr'
    );
    if (sRes && sRes.success) {
      showToast(`🧠 ${sRes.message || 'Derin AI denetimi başlatıldı!'}`);
      await refreshDeepAuditReport();
    } else {
      showToast((sRes && sRes.error) || 'Derin AI denetimi başlatılamadı.', 'error');
    }
  });

  document.getElementById('btn-deep-audit-stop')?.addEventListener('click', async () => {
    if (!currentQANovelId) return;
    const sRes = await callApi('stop_deep_ai_novel_audit', currentQANovelId);
    if (sRes && sRes.success) showToast('⏹️ Durdurma isteği gönderildi.');
  });

  document.getElementById('btn-deep-audit-accept-all')?.addEventListener('click', () => {
    if (!deepAuditCachedReport || !currentQANovelId) return;
    const pending = (deepAuditCachedReport.suggestions || []).filter(s => s.status === 'pending');
    if (!pending.length) {
      showToast('Uygulanacak bekleyen öneri yok.');
      return;
    }
    openInAppConfirmModal(
      '✅ Tüm AI Önerilerini Uygula',
      `Bekleyen ${pending.length} AI düzeltme önerisi ilgili bölümlere uygulanacaktır. Devam edilsin mi?`,
      '✅ Evet, Tümünü Uygula',
      async () => {
        const actions = pending.map(s => ({ id: s.id, action: 'accept', custom_tr: s.suggested_tr }));
        const aRes = await callApi('apply_deep_ai_audit_suggestions', currentQANovelId, actions, 'tr');
        if (aRes && aRes.success) {
          showToast(`✅ ${aRes.updated_chapters} bölümde ${aRes.applied_count} AI önerisi uygulandı!`);
          await refreshDeepAuditReport();
        } else {
          showToast((aRes && aRes.error) || 'Toplu uygulama başarısız.', 'error');
        }
      }
    );
  });

  document.getElementById('btn-deep-audit-clear')?.addEventListener('click', () => {
    if (!currentQANovelId) return;
    openInAppConfirmModal(
      '🧹 AI Denetim Raporunu Sıfırla',
      'Bu novel için kaydedilmiş tüm derin AI tarama kayıtları ve öneri geçmişi temizlenecektir. Emin misiniz?',
      '🧹 Sıfırla',
      async () => {
        const cRes = await callApi('clear_deep_ai_audit_report', currentQANovelId);
        if (cRes && cRes.success) {
          showToast('🧹 AI denetim raporu sıfırlandı.');
          await refreshDeepAuditReport();
        }
      }
    );
  });
}

/* ==================== ARAÇLAR SEKMESİ (#tab-araclar) ==================== */
const toolsState = {
  novelId: null,
  analysis: null,
  selectedBloatKeys: new Set(),
  bloatCategory: 'all',
  conflictDrafts: {},
  lastReplacePreview: null,
  initialized: false,
};

function _getToolsSelectedNovel() {
  const sel = document.getElementById('sel-tools-novel');
  const nid = (sel && sel.value) || toolsState.novelId || '';
  const novelObj = (state.novels || []).find(n => n.id === nid) || null;
  return { id: nid, title: novelObj ? novelObj.title : nid };
}

function populateToolsNovelSelector(preferredId = null) {
  const sel = document.getElementById('sel-tools-novel');
  if (!sel) return '';
  const novels = state.novels || [];
  const prev = preferredId || sel.value || toolsState.novelId || state.selectedNovel?.id || state.currentReading?.novelId || '';
  if (novels.length === 0) {
    sel.innerHTML = '<option value="">Kütüphanede kitap yok</option>';
    toolsState.novelId = '';
    return '';
  }
  sel.innerHTML = novels.map(n => {
    const chCnt = n.total_chapters || n.downloaded_count || 0;
    return `<option value="${escapeHtml(n.id)}">${escapeHtml(n.title)} (${chCnt} bölüm)</option>`;
  }).join('');
  const chosen = novels.some(n => n.id === prev) ? prev : novels[0].id;
  sel.value = chosen;
  toolsState.novelId = chosen;
  const ioNameEl = document.getElementById('tools-io-selected-novel-name');
  if (ioNameEl) {
    const chosenObj = novels.find(n => n.id === chosen);
    ioNameEl.textContent = chosenObj ? chosenObj.title : chosen;
  }
  return chosen;
}

async function refreshToolsTab(forceLib = false) {
  if (forceLib || !state.novels || state.novels.length === 0) {
    await loadLibrary(forceLib);
  }
  const nid = populateToolsNovelSelector();
  if (nid) {
    await analyzeSelectedToolsGlossary();
    if (document.getElementById('tools-sub-models')?.classList.contains('active')) {
      await fetchAndRenderNovelModelStats(nid);
    }
  }
}

function _renderToolsBackups(backups) {
  const sel = document.getElementById('sel-tools-backup-list');
  const btn = document.getElementById('btn-tools-restore-backup');
  const list = Array.isArray(backups) ? backups : [];
  if (sel) {
    if (list.length === 0) {
      sel.innerHTML = '<option value="">Yedek yok</option>';
      sel.disabled = true;
    } else {
      sel.disabled = false;
      sel.innerHTML = list.map(b => {
        const tag = b.is_safety_copy ? ' [Güvenlik]' : '';
        const cnt = (b.entry_count !== null && b.entry_count !== undefined) ? ` (${b.entry_count})` : '';
        return `<option value="${escapeHtml(b.name)}">${escapeHtml(b.name)}${cnt}${tag}</option>`;
      }).join('');
      const preferredBackup = list.find(b => !b.is_safety_copy) || list[0];
      if (preferredBackup) sel.value = preferredBackup.name;
    }
  }
  if (btn) {
    btn.disabled = list.length === 0;
  }
}

function _updateToolsBloatActionState() {
  const btn = document.getElementById('btn-tools-clean-bloat');
  if (!btn) return;
  const cnt = toolsState.selectedBloatKeys.size;
  btn.disabled = cnt === 0;
  const lbl = _t('tools.clean_bloat');
  btn.textContent = cnt > 0 ? `${lbl} (${cnt})` : lbl;
}

function renderToolsBloatList() {
  const box = document.getElementById('tools-bloat-list');
  const catSel = document.getElementById('sel-tools-bloat-cat');
  if (!box) return;
  const analysis = toolsState.analysis;
  const items = (analysis && analysis.bloat_items) || [];

  if (catSel) {
    const counts = {};
    items.forEach(it => {
      counts[it.category] = (counts[it.category] || 0) + 1;
    });
    const curCat = toolsState.bloatCategory || 'all';
    const opts = [`<option value="all">Tüm Kategoriler (${items.length})</option>`];
    Object.keys(counts).sort().forEach(cat => {
      opts.push(`<option value="${escapeHtml(cat)}">${escapeHtml(cat)} (${counts[cat]})</option>`);
    });
    catSel.innerHTML = opts.join('');
    catSel.value = (curCat === 'all' || counts[curCat]) ? curCat : 'all';
    toolsState.bloatCategory = catSel.value;
  }

  const visible = toolsState.bloatCategory === 'all'
    ? items
    : items.filter(it => it.category === toolsState.bloatCategory);

  if (visible.length === 0) {
    box.innerHTML = '<div class="tools-empty-hint">✅ Bu kategoride şişkinlik / gürültü kaydı bulunamadı.</div>';
    _updateToolsBloatActionState();
    return;
  }

  box.innerHTML = visible.map((it, idx) => {
    const checked = toolsState.selectedBloatKeys.has(it.key) ? 'checked' : '';
    return `
      <div class="tools-bloat-row">
        <label class="tools-bloat-label">
          <input type="checkbox" class="tools-bloat-chk" data-bloat-idx="${idx}" data-bloat-key="${escapeHtml(it.key)}" ${checked} />
          <span class="tools-bloat-pair"><strong>${escapeHtml(it.key)}</strong> <span>⇒ ${escapeHtml(it.value)}</span></span>
        </label>
        <span class="tools-cat-badge">${escapeHtml(it.category)}</span>
      </div>
    `;
  }).join('');

  box.querySelectorAll('.tools-bloat-chk').forEach(chk => {
    chk.addEventListener('change', () => {
      const k = chk.getAttribute('data-bloat-key');
      if (!k) return;
      if (chk.checked) toolsState.selectedBloatKeys.add(k);
      else toolsState.selectedBloatKeys.delete(k);
      _updateToolsBloatActionState();
    });
  });
  _updateToolsBloatActionState();
}

function renderToolsDupesList() {
  const box = document.getElementById('tools-dupes-list');
  const btn = document.getElementById('btn-tools-dedupe-all');
  if (!box) return;
  const groups = (toolsState.analysis && toolsState.analysis.duplicate_groups) || [];
  if (btn) {
    btn.disabled = groups.length === 0;
    const lbl = _t('tools.dedupe_all');
    btn.textContent = groups.length > 0 ? `${lbl} (${groups.length})` : lbl;
  }
  if (groups.length === 0) {
    box.innerHTML = '<div class="tools-empty-hint">✅ Kök kopyası bulunamadı.</div>';
    return;
  }
  box.innerHTML = groups.map(g => `
    <div class="tools-dupe-row">
      <div class="tools-bloat-pair">
        <strong>${escapeHtml(g.keys.join(' + '))}</strong>
        <span> → </span>
        <strong>${escapeHtml(g.canonical_key)}</strong>
        <span> ⇒ ${escapeHtml(g.value)}</span>
      </div>
      <span class="tools-cat-badge">kök: ${escapeHtml(g.root)}</span>
    </div>
  `).join('');
}

function renderToolsConflictsList() {
  const box = document.getElementById('tools-conflicts-list');
  const btn = document.getElementById('btn-tools-apply-conflicts');
  const globalSync = !!document.getElementById('chk-tools-conflict-sync-all')?.checked;
  if (!box) return;
  const groups = (toolsState.analysis && toolsState.analysis.conflict_groups) || [];
  if (btn) {
    btn.disabled = groups.length === 0;
    const lbl = _t('tools.apply_conflicts');
    btn.textContent = groups.length > 0 ? `${lbl} (${groups.length})` : lbl;
  }
  if (groups.length === 0) {
    box.innerHTML = '<div class="tools-empty-hint">✅ Çelişkili kök bulunamadı.</div>';
    return;
  }

  toolsState.conflictDrafts = {};
  groups.forEach(g => {
    toolsState.conflictDrafts[g.root] = {
      root: g.root,
      keep_key: g.suggested_key,
      keep_value: g.suggested_value,
      sync_chapters: globalSync,
    };
  });

  box.innerHTML = groups.map((g, gIdx) => {
    const draft = toolsState.conflictDrafts[g.root];
    const chips = (g.entries || []).map((e, eIdx) => {
      const isAct = e.value === draft.keep_value ? 'active' : '';
      return `
        <button type="button" class="tools-variant-chip ${isAct}"
          data-conflict-root="${escapeHtml(g.root)}"
          data-variant-key="${escapeHtml(g.suggested_key)}"
          data-variant-val="${escapeHtml(e.value)}"
          data-variant-idx="${eIdx}">
          <span>${escapeHtml(e.key)}</span> ⇒ <strong>${escapeHtml(e.value)}</strong>
        </button>
      `;
    }).join('');
    return `
      <div class="tools-conflict-card" data-conflict-card-root="${escapeHtml(g.root)}">
        <div class="tools-conflict-top">
          <span class="tools-conflict-root">Kök: ${escapeHtml(g.root)} (${(g.entries || []).length} varyant)</span>
          <label class="tools-inline-check">
            <input type="checkbox" class="tools-conflict-sync-chk" data-conflict-root="${escapeHtml(g.root)}" ${draft.sync_chapters ? 'checked' : ''} />
            <span>Eski çevirilerde de güncelle</span>
          </label>
        </div>
        <div class="tools-conflict-variants">${chips}</div>
        <div class="tools-conflict-inputs">
          <input type="text" class="form-control tools-conflict-key-inp" data-conflict-root="${escapeHtml(g.root)}" value="${escapeHtml(draft.keep_key)}" placeholder="Kök Anahtar (ör. Fool)" />
          <input type="text" class="form-control tools-conflict-val-inp" data-conflict-root="${escapeHtml(g.root)}" value="${escapeHtml(draft.keep_value)}" placeholder="Kesin Türkçe Karşılık (ör. Aptal)" />
        </div>
      </div>
    `;
  }).join('');

  box.querySelectorAll('.tools-variant-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const root = chip.getAttribute('data-conflict-root');
      const val = chip.getAttribute('data-variant-val') || '';
      const card = chip.closest('.tools-conflict-card');
      if (card) {
        card.querySelectorAll('.tools-variant-chip').forEach(c => c.classList.remove('active'));
        chip.classList.add('active');
        const valInp = card.querySelector('.tools-conflict-val-inp');
        if (valInp) valInp.value = val;
      }
      if (toolsState.conflictDrafts[root]) {
        toolsState.conflictDrafts[root].keep_value = val;
      }
    });
  });

  box.querySelectorAll('.tools-conflict-key-inp').forEach(inp => {
    inp.addEventListener('input', () => {
      const root = inp.getAttribute('data-conflict-root');
      if (toolsState.conflictDrafts[root]) {
        toolsState.conflictDrafts[root].keep_key = inp.value.trim();
      }
    });
  });

  box.querySelectorAll('.tools-conflict-val-inp').forEach(inp => {
    inp.addEventListener('input', () => {
      const root = inp.getAttribute('data-conflict-root');
      if (toolsState.conflictDrafts[root]) {
        toolsState.conflictDrafts[root].keep_value = inp.value.trim();
      }
    });
  });

  box.querySelectorAll('.tools-conflict-sync-chk').forEach(chk => {
    chk.addEventListener('change', () => {
      const root = chk.getAttribute('data-conflict-root');
      if (toolsState.conflictDrafts[root]) {
        toolsState.conflictDrafts[root].sync_chapters = !!chk.checked;
      }
    });
  });
}

function renderToolsAnalysis(analysis) {
  toolsState.analysis = analysis || null;
  const setTxt = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.textContent = String(val);
  };
  if (!analysis || !analysis.success) {
    setTxt('tools-stat-total', 0);
    setTxt('tools-stat-bloat', 0);
    setTxt('tools-stat-dupes', 0);
    setTxt('tools-stat-conflicts', 0);
    setTxt('tools-glossary-meta', (analysis && analysis.error) || 'Analiz başarısız');
    _renderToolsBackups([]);
    return;
  }

  const bloatItems = analysis.bloat_items || [];
  const dupes = analysis.duplicate_groups || [];
  const conflicts = analysis.conflict_groups || [];
  const backups = analysis.backups || [];

  setTxt('tools-stat-total', analysis.total_count || 0);
  setTxt('tools-stat-bloat', bloatItems.length);
  setTxt('tools-stat-dupes', dupes.length);
  setTxt('tools-stat-conflicts', conflicts.length);
  setTxt(
    'tools-glossary-meta',
    `${analysis.total_count || 0} kayıt • ${analysis.file_size_kb || 0} KB • ${backups.length} yedek`
  );

  toolsState.selectedBloatKeys = new Set(bloatItems.map(it => it.key));
  toolsState.bloatCategory = 'all';
  _renderToolsBackups(backups);
  renderToolsBloatList();
  renderToolsDupesList();
  renderToolsConflictsList();
}

async function analyzeSelectedToolsGlossary() {
  const { id: nid } = _getToolsSelectedNovel();
  if (!nid) {
    renderToolsAnalysis({ success: false, error: 'Önce bir kitap seçin.' });
    return;
  }
  const metaEl = document.getElementById('tools-glossary-meta');
  if (metaEl) metaEl.textContent = '⏳ Analiz ediliyor...';
  const res = await callApi('analyze_novel_glossary', nid);
  renderToolsAnalysis(res);
}

function renderToolsLabResult(res) {
  const statusEl = document.getElementById('tools-lab-status');
  const box = document.getElementById('tools-lab-results');
  if (!box) return;
  if (!res || !res.success) {
    if (statusEl) statusEl.textContent = `❌ Hata: ${(res && res.error) || 'Bilinmeyen hata'}`;
    box.innerHTML = `<div class="tools-empty-hint" style="color:#f87171;">${escapeHtml((res && res.error) || 'Laboratuvar testi çalıştırılamadı.')}</div>`;
    return;
  }

  const isLive = res.mode === 'live';
  const badgeTxt = isLive
    ? `✅ Canlı AI Testi: ${res.passed}/${res.total} PASS • ${res.engine || 'Gemini AI'} (${res.duration_sec}s)`
    : `✅ Offline Kural & Filtre Testi: ${res.passed}/${res.total} PASS (0 kota • ${res.duration_sec}s)`;
  if (statusEl) statusEl.textContent = badgeTxt;

  const checksRows = (res.checks || []).map((c, idx) => `
    <tr>
      <td>${idx + 1}</td>
      <td><span class="${c.passed ? 'tools-badge-pass' : 'tools-badge-fail'}">${c.passed ? 'PASS' : 'FAIL'}</span></td>
      <td>${escapeHtml(c.rule)}</td>
      <td style="color:var(--text-muted);">${escapeHtml(c.evidence || '')}</td>
    </tr>
  `).join('');

  let htmlOut = `
    <h4 style="margin:0 0 8px 0;font-size:13.5px;">📋 Kural Karnesi (${res.passed}/${res.total} PASS)</h4>
    <div class="tools-lab-table-wrap">
      <table class="tools-lab-table">
        <thead><tr><th>#</th><th>Durum</th><th>Kural</th><th>Kanıt / Detay</th></tr></thead>
        <tbody>${checksRows}</tbody>
      </table>
    </div>
  `;

  if (isLive && Array.isArray(res.pairs) && res.pairs.length > 0) {
    const pairRows = res.pairs.map(p => `
      <tr>
        <td>${p.num}</td>
        <td>${escapeHtml(p.en)}</td>
        <td>${escapeHtml(p.tr)}</td>
      </tr>
    `).join('');
    const rawNg = res.raw_new_glossary || {};
    const filtNg = res.filtered_new_glossary || {};
    htmlOut += `
      <h4 style="margin:12px 0 8px 0;font-size:13.5px;">📖 12 Cümle Yan Yana Okuma (EN | TR)</h4>
      <div class="tools-lab-table-wrap">
        <table class="tools-lab-table">
          <thead><tr><th>#</th><th>Orijinal İngilizce (EN)</th><th>Türkçe Çeviri (TR)</th></tr></thead>
          <tbody>${pairRows}</tbody>
        </table>
      </div>
      <div style="font-size:12.5px;color:var(--text-muted);padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:rgba(0,0,0,0.14);">
        <div><strong>AI Yeni Sözlük Önerisi (Filtre Öncesi — ${Object.keys(rawNg).length}):</strong> <code>${escapeHtml(JSON.stringify(rawNg))}</code></div>
        <div style="margin-top:4px;"><strong>Filtre Sonrası Kabul Edilen (${Object.keys(filtNg).length}):</strong> <code>${escapeHtml(JSON.stringify(filtNg))}</code></div>
      </div>
    `;
  }

  box.innerHTML = htmlOut;
}

function initToolsTabControls() {
  if (toolsState.initialized) return;
  toolsState.initialized = true;

  // Alt sekme geçişleri
  document.querySelectorAll('#tools-subnav [data-tools-sub]').forEach(btn => {
    btn.addEventListener('click', () => {
      const targetId = btn.getAttribute('data-tools-sub');
      document.querySelectorAll('#tools-subnav [data-tools-sub]').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('#tab-araclar .tools-subpage').forEach(p => p.classList.toggle('active', p.id === targetId));
      if (targetId === 'tools-sub-models') {
        const { id } = _getToolsSelectedNovel();
        if (id) fetchAndRenderNovelModelStats(id);
        else loadModelDistributionTab(false);
      }
    });
  });

  // Kitap değişimi & yenileme
  document.getElementById('sel-tools-novel')?.addEventListener('change', () => {
    const sel = document.getElementById('sel-tools-novel');
    toolsState.novelId = sel ? sel.value : '';
    toolsState.lastReplacePreview = null;
    const ioNameEl = document.getElementById('tools-io-selected-novel-name');
    if (ioNameEl) {
      const { title } = _getToolsSelectedNovel();
      ioNameEl.textContent = title || 'Kitap seçilmedi';
    }
    const applyBtn = document.getElementById('btn-tools-replace-apply');
    if (applyBtn) applyBtn.disabled = true;
    const prevBox = document.getElementById('tools-replace-preview-box');
    if (prevBox) prevBox.innerHTML = '<div class="tools-empty-hint">Yeni kitap seçildi. Önizlemek için "Önizle" butonuna tıklayın.</div>';
    analyzeSelectedToolsGlossary();
    if (document.getElementById('tools-sub-models')?.classList.contains('active') && toolsState.novelId) {
      selectedModelStatsName = null;
      const filterInp = document.getElementById('inp-model-stats-chapter-filter');
      if (filterInp) filterInp.value = '';
      fetchAndRenderNovelModelStats(toolsState.novelId);
    }
  });

  document.getElementById('btn-tools-refresh')?.addEventListener('click', async () => {
    await refreshToolsTab(true);
    showToast('🔄 Araçlar verisi yenilendi.');
  });

  // Hızlı kısayollar (QA, Sözlük)
  document.getElementById('btn-tools-open-qa')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    openQAScannerModal(id, title);
  });

  document.getElementById('btn-tools-open-glossary')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    openGlossaryModal(id, title);
  });

  // İçe Aktarma (PDF, RevsPack/ZIP, TXT)
  document.getElementById('btn-tools-import-pdf')?.addEventListener('click', async () => {
    showToast('📂 Lütfen içe aktarılacak .pdf dosyasını seçin...');
    const res = await callApi('select_and_import_pdf_novel');
    if (res && res.success) {
      showToast(`✅ "${res.novel_title}" (${res.chapter_count} bölüm) PDF'ten başarıyla aktarıldı!`);
      await loadLibrary(true);
      populateToolsNovelSelector(res.novel_id || null);
      if (res.novel_id) {
        switchTab('tab-kutuphane');
        openNovelDetailScreen(res.novel_id);
      }
    } else if (res && res.error && res.error !== 'Dosya seçilmedi.') {
      showToast(`❌ ${res.error}`);
    }
  });

  document.getElementById('btn-tools-import-package')?.addEventListener('click', async () => {
    showToast('📦 Lütfen içe aktarılacak .revspack veya .zip paketini seçin...');
    const res = await callApi('select_and_import_novel_package');
    if (res && res.success) {
      showToast(`✅ "${res.novel_title}" paketi başarıyla kütüphaneye aktarıldı!`);
      await loadLibrary(true);
      populateToolsNovelSelector(res.novel_id || null);
      if (res.novel_id) {
        switchTab('tab-kutuphane');
        openNovelDetailScreen(res.novel_id);
      }
    } else if (res && res.error && res.error !== 'Dosya seçilmedi.') {
      showToast(`❌ ${res.error}`);
    }
  });

  document.getElementById('btn-tools-import-txt')?.addEventListener('click', async () => {
    showToast('📂 Lütfen içe aktarılacak .txt dosyasını seçin...');
    const res = await callApi('select_and_import_txt_novel');
    if (res && res.success) {
      showToast(`✅ "${res.novel_title}" (${res.chapter_count} bölüm) kütüphaneye eklendi!`);
      await loadLibrary(true);
      populateToolsNovelSelector(res.novel_id || null);
    } else if (res && res.error && res.error !== 'Dosya seçilmedi.') {
      showToast(`❌ ${res.error}`);
    }
  });

  // Dışa Aktarma (Seçili Hedef Kitap için RevsPack, PDF, EPUB, HTML, TXT)
  document.getElementById('btn-tools-export-package')?.addEventListener('click', async () => {
    const { id } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    showToast('📦 Novel paketi (.revspack) hazırlanıyor...');
    const res = await callApi('export_novel_package', id);
    if (res && res.success) {
      showToast(`✅ Novel paketi kaydedildi: ${res.path}`);
    } else {
      showToast(`❌ ${res?.error || 'Paket dışa aktarılamadı.'}`);
    }
  });

  document.getElementById('btn-tools-export-pdf')?.addEventListener('click', () => {
    const { id } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    openExportPdfModal(id);
  });

  document.getElementById('btn-tools-export-epub')?.addEventListener('click', async () => {
    const { id } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    showToast('📚 EPUB e-kitap hazırlanıyor...');
    const res = await callApi('export_novel_book', id, 'epub');
    showToast(res?.success ? `📚 EPUB Kitap oluşturuldu: ${res.path}` : (res?.error || 'Hata'));
  });

  document.getElementById('btn-tools-export-html')?.addEventListener('click', async () => {
    const { id } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    const res = await callApi('export_novel_book', id, 'html');
    showToast(res?.success ? `🌐 HTML Web Kitabı oluşturuldu: ${res.path}` : (res?.error || 'Hata'));
  });

  document.getElementById('btn-tools-export-txt')?.addEventListener('click', async () => {
    const { id } = _getToolsSelectedNovel();
    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    const res = await callApi('export_novel_book', id, 'txt');
    showToast(res?.success ? `📄 TXT Kitap oluşturuldu: ${res.path}` : (res?.error || 'Hata'));
  });

  // Sözlük Analizi
  document.getElementById('btn-tools-analyze-glossary')?.addEventListener('click', () => {
    analyzeSelectedToolsGlossary();
  });

  // Kategori filtresi & tümünü seç/bırak
  document.getElementById('sel-tools-bloat-cat')?.addEventListener('change', (ev) => {
    toolsState.bloatCategory = ev.target.value || 'all';
    renderToolsBloatList();
  });

  document.getElementById('btn-tools-bloat-select-all')?.addEventListener('click', () => {
    const items = (toolsState.analysis && toolsState.analysis.bloat_items) || [];
    const vis = toolsState.bloatCategory === 'all' ? items : items.filter(i => i.category === toolsState.bloatCategory);
    vis.forEach(i => toolsState.selectedBloatKeys.add(i.key));
    renderToolsBloatList();
  });

  document.getElementById('btn-tools-bloat-select-none')?.addEventListener('click', () => {
    const items = (toolsState.analysis && toolsState.analysis.bloat_items) || [];
    const vis = toolsState.bloatCategory === 'all' ? items : items.filter(i => i.category === toolsState.bloatCategory);
    vis.forEach(i => toolsState.selectedBloatKeys.delete(i.key));
    renderToolsBloatList();
  });

  // Seçili şişkinlikleri temizle
  document.getElementById('btn-tools-clean-bloat')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    const keys = Array.from(toolsState.selectedBloatKeys);
    if (!id || keys.length === 0) return;
    openInAppConfirmModal(
      '🧹 Şişkinlik Kayıtlarını Temizle',
      `"${title}" sözlüğünden ${keys.length} şişkinlik/gürültü kaydı silinecektir. İşlem öncesi otomatik yedek alınır. Devam edilsin mi?`,
      '🧹 Evet, Temizle',
      async () => {
        const res = await callApi('clean_novel_glossary', id, { remove_keys: keys });
        if (res && res.success) {
          showToast(`🧹 ${res.removed_count} şişkinlik temizlendi! (Yedek: ${res.backup_name})`);
          renderToolsAnalysis(res.analysis);
        } else {
          showToast((res && res.error) || 'Temizleme başarısız.', 'error');
        }
      }
    );
  });

  // Tüm kök kopyalarını tek köke indirge
  document.getElementById('btn-tools-dedupe-all')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    const groups = (toolsState.analysis && toolsState.analysis.duplicate_groups) || [];
    if (!id || groups.length === 0) return;
    openInAppConfirmModal(
      '🧬 Kök Kopyalarını Tek Köke İndirge',
      `"${title}" sözlüğündeki ${groups.length} kopya grubu tek yalın kök kayda indirgenecektir. İşlem öncesi otomatik yedek alınır. Devam edilsin mi?`,
      '🧬 Evet, İndirge',
      async () => {
        const dedupeRoots = groups.map(g => ({ root: g.root, canonical_key: g.canonical_key }));
        const res = await callApi('clean_novel_glossary', id, { dedupe_roots: dedupeRoots });
        if (res && res.success) {
          showToast(`🧬 ${res.deduped_roots_count} kopya grubu tek köke indirgendi! (Yedek: ${res.backup_name})`);
          renderToolsAnalysis(res.analysis);
        } else {
          showToast((res && res.error) || 'Tekilleştirme başarısız.', 'error');
        }
      }
    );
  });

  // Çelişki toplu senkronizasyon checkbox'ı
  document.getElementById('chk-tools-conflict-sync-all')?.addEventListener('change', (ev) => {
    const checked = !!ev.target.checked;
    Object.values(toolsState.conflictDrafts).forEach(d => { d.sync_chapters = checked; });
    document.querySelectorAll('#tools-conflicts-list .tools-conflict-sync-chk').forEach(chk => {
      chk.checked = checked;
    });
  });

  // Çelişkileri uygula
  document.getElementById('btn-tools-apply-conflicts')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    const decisions = Object.values(toolsState.conflictDrafts).filter(d => d.root && d.keep_key && d.keep_value);
    if (!id || decisions.length === 0) return;
    const syncCnt = decisions.filter(d => d.sync_chapters).length;
    const syncNote = syncCnt > 0 ? ` Seçili ${syncCnt} kök için eski çevrilmiş bölümlerdeki farklı karşılıklar da güncellenecektir.` : '';
    openInAppConfirmModal(
      '⚖️ Çelişkili Kökleri Uygula',
      `"${title}" sözlüğündeki ${decisions.length} çelişkili kök tek karara indirgenecektir.${syncNote} İşlem öncesi otomatik yedek alınır.`,
      '⚖️ Evet, Uygula',
      async () => {
        const res = await callApi('clean_novel_glossary', id, { resolve_conflicts: decisions });
        if (res && res.success) {
          const chInfo = res.chapters_updated > 0 ? ` • ${res.chapters_updated} bölüm güncellendi` : '';
          showToast(`⚖️ ${res.resolved_conflicts_count} çelişki çözüldü${chInfo}! (Yedek: ${res.backup_name})`);
          renderToolsAnalysis(res.analysis);
          if (res.chapters_updated > 0 && state.currentReading && state.currentReading.novelId === id && typeof loadChapterIntoReader === 'function') {
            try { await loadChapterIntoReader(id, state.currentReading.chapterNum, state.currentReading.viewLang || 'tr'); } catch (_) {}
          }
        } else {
          showToast((res && res.error) || 'Çelişki uygulama başarısız.', 'error');
        }
      }
    );
  });

  // Son yedeği geri yükle
  document.getElementById('btn-tools-restore-backup')?.addEventListener('click', () => {
    const { id, title } = _getToolsSelectedNovel();
    const sel = document.getElementById('sel-tools-backup-list');
    const chosenBackup = (sel && sel.value) || null;
    if (!id) return;
    openInAppConfirmModal(
      '↩️ Sözlük Yedeğini Geri Yükle',
      `"${title}" için ${chosenBackup ? `"${chosenBackup}"` : 'en son'} yedeği geri yüklenecektir. Mevcut sözlük de güvenlik kopyası olarak saklanır. Devam edilsin mi?`,
      '↩️ Evet, Geri Yükle',
      async () => {
        const res = await callApi('restore_glossary_backup', id, chosenBackup);
        if (res && res.success) {
          showToast(`↩️ Yedek geri yüklendi: ${res.restored_backup} (${res.total_count} kayıt)`);
          renderToolsAnalysis(res.analysis);
        } else {
          showToast((res && res.error) || 'Geri yükleme başarısız.', 'error');
        }
      }
    );
  });

  // Novel Geneli Bul & Güncelle — Önizle
  const resetReplacePreview = () => {
    toolsState.lastReplacePreview = null;
    const applyBtn = document.getElementById('btn-tools-replace-apply');
    if (applyBtn) applyBtn.disabled = true;
  };
  document.getElementById('inp-tools-find')?.addEventListener('input', resetReplacePreview);
  document.getElementById('inp-tools-replace')?.addEventListener('input', resetReplacePreview);
  document.getElementById('chk-tools-case')?.addEventListener('change', resetReplacePreview);

  document.getElementById('btn-tools-replace-preview')?.addEventListener('click', async () => {
    const { id } = _getToolsSelectedNovel();
    const findTxt = (document.getElementById('inp-tools-find')?.value || '').trim();
    const repTxt = (document.getElementById('inp-tools-replace')?.value || '').trim();
    const caseSens = !!document.getElementById('chk-tools-case')?.checked;
    const box = document.getElementById('tools-replace-preview-box');
    const applyBtn = document.getElementById('btn-tools-replace-apply');

    if (!id) { showToast('Önce bir kitap seçin.', 'error'); return; }
    if (!findTxt || !repTxt) { showToast('Eski metin ve yeni metin alanlarını doldurun.', 'error'); return; }
    if (findTxt === repTxt) { showToast('Eski ve yeni metin aynı olamaz.', 'error'); return; }

    if (box) box.innerHTML = '<div class="tools-empty-hint">⏳ Çevrilmiş bölümler taranıyor...</div>';
    const res = await callApi('preview_global_term_replace', id, findTxt, repTxt, caseSens, 'tr');
    if (!res || !res.success) {
      if (box) box.innerHTML = `<div class="tools-empty-hint" style="color:#f87171;">${escapeHtml((res && res.error) || 'Önizleme başarısız.')}</div>`;
      if (applyBtn) applyBtn.disabled = true;
      return;
    }

    toolsState.lastReplacePreview = { id, findTxt, repTxt, caseSens, res };
    if (!res.total_matches) {
      if (box) box.innerHTML = '<div class="tools-empty-hint">ℹ️ Çevrilmiş bölümlerde bu ifadeyle eşleşen kayıt bulunamadı.</div>';
      if (applyBtn) applyBtn.disabled = true;
      return;
    }

    const sampleHtml = (res.samples || []).slice(0, 5).map(s => `
      <div class="tools-sample-item">
        <div><strong>Bölüm ${escapeHtml(String(s.chapter_num))}</strong> — ${escapeHtml(s.title || '')}</div>
        <div class="tools-sample-before">− …${escapeHtml(s.before)}…</div>
        <div class="tools-sample-after">+ …${escapeHtml(s.after)}…</div>
      </div>
    `).join('');

    if (box) {
      box.innerHTML = `
        <div style="font-weight:700;margin-bottom:8px;color:var(--text-main);">
          ✅ ${res.affected_chapters} bölümde toplam ${res.total_matches} eşleşme bulundu (ilk ${Math.min(5, (res.samples || []).length)} örnek):
        </div>
        ${sampleHtml}
      `;
    }
    if (applyBtn) applyBtn.disabled = false;
  });

  // Novel Geneli Bul & Güncelle — Uygula
  document.getElementById('btn-tools-replace-apply')?.addEventListener('click', () => {
    const pv = toolsState.lastReplacePreview;
    if (!pv || !pv.res || !pv.res.total_matches) return;
    const { title } = _getToolsSelectedNovel();
    openInAppConfirmModal(
      '🔁 Tüm Bölümlerde Güncelle',
      `"${title}" kitabında ${pv.res.affected_chapters} bölümdeki ${pv.res.total_matches} eşleşme "${pv.findTxt}" → "${pv.repTxt}" olarak güncellenecektir. Devam edilsin mi?`,
      '✅ Evet, Uygula',
      async () => {
        const aRes = await callApi('apply_global_term_replace', pv.id, pv.findTxt, pv.repTxt, pv.caseSens, 'tr');
        const box = document.getElementById('tools-replace-preview-box');
        if (aRes && aRes.success) {
          showToast(`✅ ${aRes.affected_chapters} bölümde ${aRes.total_matches} eşleşme güncellendi!`);
          if (box) {
            box.innerHTML = `<div style="color:#4ade80;font-weight:700;padding:8px;">✅ ${aRes.affected_chapters} bölümde toplam ${aRes.total_matches} ifade atomik olarak güncellendi!</div>`;
          }
          resetReplacePreview();
          if (state.currentReading && state.currentReading.novelId === pv.id && typeof loadChapterIntoReader === 'function') {
            try { await loadChapterIntoReader(pv.id, state.currentReading.chapterNum, state.currentReading.viewLang || 'tr'); } catch (_) {}
          }
        } else {
          showToast((aRes && aRes.error) || 'Toplu güncelleme başarısız.', 'error');
        }
      }
    );
  });

  // Çeviri Laboratuvarı
  const runLab = async (mode) => {
    const btnOff = document.getElementById('btn-tools-lab-offline');
    const btnLive = document.getElementById('btn-tools-lab-live');
    const statusEl = document.getElementById('tools-lab-status');
    const box = document.getElementById('tools-lab-results');
    if (btnOff) btnOff.disabled = true;
    if (btnLive) btnLive.disabled = true;
    if (statusEl) statusEl.textContent = mode === 'live' ? '🚀 Canlı 12 cümlelik AI testi çalışıyor (~10-20 sn)...' : '⚡ Offline kurallar test ediliyor...';
    if (box) box.innerHTML = '<div class="tools-empty-hint">⏳ Test çalıştırılıyor...</div>';
    try {
      const res = await callApi('run_translation_lab_check', mode);
      renderToolsLabResult(res);
      if (res && res.success) {
        showToast(`🧪 Laboratuvar tamamlandı: ${res.passed}/${res.total} PASS`);
      } else {
        showToast((res && res.error) || 'Laboratuvar testi başarısız.', 'error');
      }
    } finally {
      if (btnOff) btnOff.disabled = false;
      if (btnLive) btnLive.disabled = false;
    }
  };

  document.getElementById('btn-tools-lab-offline')?.addEventListener('click', () => runLab('offline'));
  document.getElementById('btn-tools-lab-live')?.addEventListener('click', () => runLab('live'));
}

let _extraToolControlsBooted = false;
function _bootExtraToolControlsOnce() {
  if (_extraToolControlsBooted) return;
  _extraToolControlsBooted = true;
  initDeepAuditControls();
  initToolsTabControls();
}

document.addEventListener('DOMContentLoaded', _bootExtraToolControlsOnce);
if (document.readyState !== 'loading') {
  _bootExtraToolControlsOnce();
}
