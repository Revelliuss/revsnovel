#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Revs Novel Studio — 20 Saniyelik Mini Çeviri & Kavram Sözlüğü Laboratuvarı
==========================================================================
İki modlu çalışır:
  1) Varsayılan Offline Mod (`py translation_lab.py` — 0 kota, <2 sn):
     - Kök bazlı sözlük eşleştirme testleri (The Fool, Mr. Fool, Fool's, The Hermit, Ma'am Hermit, Madame Pualis)
     - AI sözlük şişkinlik / kopya / ters kayıt filtresi testleri
     - Prompt kural hizalama doğrulaması
     - `circle-of-inevitability/glossary.json` üzerinde SADECE OKUMA (dry-run) şişkinlik & çelişki analizi
  2) Canlı Altın Test Modu (`py translation_lab.py --live` — gerçek AI ile ~20 sn):
     - Gerçek kütüphaneye dokunmadan, ayarlardaki aktif Gemini API anahtarı veya CLI ile
       tüm tuzakları barındıran 12 cümlelik sentetik bölümü çevirir.
     - Kural Karnesi (PASS/FAIL), Yan Yana EN|TR Tablosu ve AI'ın önerdiği sözlük terimlerini
       (filtreden önce ve sonra) hem terminale yazar hem `e2e_reports/translation_lab_report.md`
       dosyasına kaydeder.
"""

import argparse
import collections
import datetime
import json
import os
import re
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import main as novel_main  # noqa: E402

Engine = novel_main.NovelTranslationEngine

GOLDEN_INITIAL_GLOSSARY = {
    "Fool": "Aptal",
    "Hermit": "Hermit",
    "Beyonder": "Beyonder",
}

GOLDEN_SENTENCES = [
    "Mr. Fool sat quietly above the gray fog, watching the crimson stars flicker.",
    "Everyone in Backlund knew that The Fool never acted without a deeper reason.",
    "The Hermit adjusted her glasses and studied the ancient parchment in silence.",
    "Ma'am Hermit replied calmly that the ritual required patience and precision.",
    "Madame Pualis entered the parlor with a faint, unreadable smile.",
    "The Justice Audrey listened carefully while Lumian Lee and Klein Moretti exchanged a glance.",
    "Their informant warned that the Aurora Order was gathering hidden relics near the docks.",
    "Later that evening, Edwina Edwards met her contact inside the dimly lit Alone Bar.",
    "Strange tremors had been reported deep beneath the abandoned shafts of Albert Mines.",
    "Rumors claimed that members of April Fools had left coded warnings across the district.",
    "On the wooden desk lay a worn textbook on Basic Medicine beside a glass of Apple Whiskey Sour.",
    "Only a Sequence 2 Beyonder could survive the Fool's gaze without losing control.",
]


def _print_header(title):
    print("\n" + "=" * 76)
    print(f" {title}")
    print("=" * 76)


def run_offline_root_matching_tests():
    results = []

    def _check(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    # 1. canonicalize_glossary_key eşdeğerlik testleri
    fool_variants = ["Fool", "The Fool", "Mr. Fool", "Fool's", "Fool’s", "Fools"]
    fool_canons = {Engine.canonicalize_glossary_key(x) for x in fool_variants}
    _check(
        "Kök normalizasyonu: Fool varyantları",
        fool_canons == {"fool"},
        f"Beklenen {{'fool'}}, alınan {fool_canons}",
    )

    hermit_variants = ["Hermit", "The Hermit", "Ma'am Hermit", "Ma’am Hermit", "Madam Hermit", "Madame Hermit", "Hermit's"]
    hermit_canons = {Engine.canonicalize_glossary_key(x) for x in hermit_variants}
    _check(
        "Kök normalizasyonu: Hermit varyantları",
        hermit_canons == {"hermit"},
        f"Beklenen {{'hermit'}}, alınan {hermit_canons}",
    )

    pualis_variants = ["Pualis", "Madame Pualis", "Madam Pualis", "Lady Pualis", "Pualis's"]
    pualis_canons = {Engine.canonicalize_glossary_key(x) for x in pualis_variants}
    _check(
        "Kök normalizasyonu: Madame Pualis varyantları",
        pualis_canons == {"pualis"},
        f"Beklenen {{'pualis'}}, alınan {pualis_canons}",
    )

    april_variants = ["April Fool's", "April Fools", "April's Fool", "April Fools'", "The April Fools"]
    april_canons = {Engine.canonicalize_glossary_key(x) for x in april_variants}
    _check(
        "Kök normalizasyonu: April Fools varyantları",
        april_canons == {"april fool"},
        f"Beklenen {{'april fool'}}, alınan {april_canons}",
    )

    church_canons = {Engine.canonicalize_glossary_key("Church of Fool"), Engine.canonicalize_glossary_key("Church of The Fool")}
    _check(
        "Kök normalizasyonu: Church of (The) Fool",
        church_canons == {"church of fool"},
        f"Alınan {church_canons}",
    )

    # 2. extract_relevant_glossary bölüm bazlı enjeksiyon + kök eşleştirme testleri
    minimal_gloss = {
        "Fool": "Aptal",
        "Hermit": "Hermit",
        "Beyonder": "Beyonder",
        "Madame Pualis": "Madam Pualis",
        "Unused Relic": "Kullanılmayan Eser",
        "Crimson Cathedral": "Kızıl Katedral",
    }

    cases = [
        ("The Fool watched from above.", {"Fool"}),
        ("Mr. Fool granted a blessing.", {"Fool"}),
        ("Only a saint could survive Fool's wrath.", {"Fool"}),
        ("The Hermit opened the parchment.", {"Hermit"}),
        ("Ma'am Hermit spoke in a calm voice.", {"Hermit"}),
        ("Madame Pualis smiled at Pualis's guest.", {"Madame Pualis"}),
        ("Pualis stood near the balcony.", {"Madame Pualis"}),
        ("A Sequence 2 Beyonder walked past the gate.", {"Beyonder"}),
        ("He felt like a fool in an empty room.", set()),
    ]
    for sample_txt, expected_keys in cases:
        matched = set(Engine.extract_relevant_glossary(minimal_gloss, sample_txt).keys())
        _check(
            f"Bölüm eşleşmesi: '{sample_txt[:42]}'",
            matched == expected_keys,
            f"Beklenen {expected_keys}, alınan {matched}",
        )

    # 3. 12 cümlelik altın metin üzerinde yalnızca eşleşen terimlerin enjekte edilmesi
    big_gloss = dict(minimal_gloss)
    for i in range(50):
        big_gloss[f"Unused Arcane Order {i}"] = f"Kullanılmayan Tarikat {i}"
    golden_joined = " ".join(GOLDEN_SENTENCES)
    injected = Engine.extract_relevant_glossary(big_gloss, golden_joined)
    _check(
        "Bölüme özel enjeksiyon (şişkinlik sızmamalı)",
        set(injected.keys()) == {"Fool", "Hermit", "Beyonder", "Madame Pualis"},
        f"Enjekte edilen {len(injected)} terim: {sorted(injected.keys())}",
    )

    # 4. Kullanıcı sözlüğü (is_ai_new=False) önceliği ve koruması
    user_clean = Engine.clean_glossary_dict(
        {"Hermit": "Hermit", "Fool": "Aptal", "Beyonder": "Beyonder", "Avenue du Marché Caddesi": "Avenue du Marché"},
        is_ai_new=False,
    )
    _check(
        "Kullanıcı sözlüğü koruması (Hermit==Hermit, ters kayıt temizliği)",
        user_clean.get("Hermit") == "Hermit"
        and user_clean.get("Fool") == "Aptal"
        and user_clean.get("Beyonder") == "Beyonder"
        and "Avenue du Marché Caddesi" not in user_clean,
        f"Sonuç: {user_clean}",
    )

    return results


def run_offline_bloat_filter_tests():
    results = []

    def _check(name, cond, detail=""):
        results.append((name, bool(cond), detail))

    existing = {
        "Fool": "Aptal",
        "Hermit": "Hermit",
        "Beyonder": "Beyonder",
        "April Fools": "Nisan Şakacıları",
    }

    noisy_ai_proposals = {
        "Basic Medicine": "Temel Tıp",
        "Apple Whiskey Sour": "Elmalı Viski Ekşisi",
        "Whiskey Sour": "Viski Ekşisi",
        "Aqua-colored vortex": "Su yeşili girdap",
        "Associate Professor": "Doçent",
        "April Fool's": "1 Nisan Şakası",
        "April's Fool": "Nisan Şakacıları",
        "April Fools": "Nisan Aptalları",
        "The Fool": "Bay Aptal",
        "Mr. Fool": "Bay Fool",
        "The Hermit": "Münzevi",
        "Ma'am Hermit": "Bayan Münzevi",
        "Madame Pualis": "Madam Pualis",
        "Avenue du Marché Caddesi": "Avenue du Marché",
        "Academy group": "Akademi grubu",
        "Administrative department": "İdari departman",
        "Wooden table": "Ahşap masa",
        # Geçerli yeni kurgusal / organizasyon / yer kararları:
        "Aurora Order": "Aurora Tarikatı",
        "Albert Mines": "Albert Madenleri",
        "Alone Bar": "Alone Barı",
        "Ice Mirror Charm": "Buz Aynası Tılsımı",
        "The Iron Cross Order": "Demir Haç Tarikatı",
    }

    cleaned = Engine.clean_glossary_dict(noisy_ai_proposals, is_ai_new=True, existing_glossary=existing)

    must_reject = [
        "Basic Medicine",
        "Apple Whiskey Sour",
        "Whiskey Sour",
        "Aqua-colored vortex",
        "Associate Professor",
        "April Fool's",
        "April's Fool",
        "April Fools",
        "The Fool",
        "Mr. Fool",
        "The Hermit",
        "Ma'am Hermit",
        "Madame Pualis",
        "Avenue du Marché Caddesi",
        "Academy group",
        "Administrative department",
        "Wooden table",
    ]
    leaked = [k for k in must_reject if k in cleaned]
    _check(
        "Şişkinlik/kopya/ters kayıt reddi (17 tuzak)",
        len(leaked) == 0,
        f"Sızanlar: {leaked}" if leaked else "17/17 gürültü başarıyla reddedildi",
    )

    must_keep = {
        "Aurora Order": "Aurora Tarikatı",
        "Albert Mines": "Albert Madenleri",
        "Alone Bar": "Alone Barı",
        "Ice Mirror Charm": "Buz Aynası Tılsımı",
        "Iron Cross Order": "Demir Haç Tarikatı",
    }
    missing = {k: v for k, v in must_keep.items() if cleaned.get(k) != v}
    _check(
        "Geçerli kurgusal/kuruluş/mekan kararları korunması + 'The ' soyulması",
        len(missing) == 0,
        f"Eksik/hatalı: {missing}" if missing else f"Kabul edilenler: {cleaned}",
    )

    # Aynı batch içinde April Fools'un 3 kopyası geldiğinde (mevcut sözlük boşken) en fazla 1 kök kabul edilmeli
    dup_batch = {
        "April Fool's": "Nisan Şakacıları",
        "April Fools": "Nisan Aptalları",
        "April's Fool": "1 Nisan Şakası",
    }
    deduped = Engine.clean_glossary_dict(dup_batch, is_ai_new=True, existing_glossary={})
    _check(
        "Batch içi kök tekilleştirme (3 April Fools kopyası -> 1 kök)",
        len(deduped) == 1,
        f"Kalan: {deduped}",
    )

    # Prompt hizalama kontrolü
    prompts = Engine._build_prompts(GOLDEN_INITIAL_GLOSSARY)
    prompt_checks_ok = all(
        ("Alone Barı" in p and "Aurora Tarikatı" in p and "Madam" in p and "UTF-8 TÜRKÇE HARF KURALI" in p)
        for p in prompts
    )
    _check(
        "Sistem promptları (Turbo / L1 / L2) yeni adlandırma kurallarıyla hizalı",
        prompt_checks_ok and len(prompts) == 3,
        "3 aşama promptu doğrulandı" if prompt_checks_ok else "Prompt kurallarında eksik var",
    )

    return results


def audit_coi_glossary_readonly():
    """
    circle-of-inevitability/glossary.json dosyasını KESİNLİKLE DEĞİŞTİRMEDEN (read-only) analiz eder.
    """
    coi_path = os.path.join(SCRIPT_DIR, "circle-of-inevitability", "glossary.json")
    if not os.path.exists(coi_path):
        print(f"[BİLGİ] Dry-run atlandı: {coi_path} bulunamadı.")
        return None

    size_before = os.path.getsize(coi_path)
    mtime_before = os.path.getmtime(coi_path)
    with open(coi_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    total = len(data)
    reason_counts = collections.Counter()
    bloat_examples = collections.defaultdict(list)
    canon_groups = collections.defaultdict(list)

    for k, v in data.items():
        ck = Engine.canonicalize_glossary_key(k)
        if ck:
            canon_groups[ck].append((k, v))
        is_bloat, reason = Engine.classify_glossary_bloat(k, v, existing_canon=None)
        if is_bloat:
            reason_counts[reason] += 1
            if len(bloat_examples[reason]) < 4:
                bloat_examples[reason].append(f"{k} => {v}")

    dup_groups = {ck: items for ck, items in canon_groups.items() if len(items) > 1}
    dup_extra_entries = sum(len(items) - 1 for items in dup_groups.values())
    conflict_groups = {}
    for ck, items in dup_groups.items():
        norm_vals = {Engine._norm_gloss_key(v) for _, v in items}
        if len(norm_vals) > 1:
            conflict_groups[ck] = items

    # Yeni sıkı AI filtresi + kök tekilleştirme uygulanmış olsaydı kaç kayıt kalırdı? (yalnızca bellekte hesaplanır)
    simulated_clean = Engine.clean_glossary_dict(data, is_ai_new=True, existing_glossary={})

    # Dosyanın kesinlikle değişmediğini doğrula
    assert os.path.getsize(coi_path) == size_before and os.path.getmtime(coi_path) == mtime_before

    _print_header("CIRCLE OF INEVITABILITY — GLOSSARY.JSON DRY-RUN ANALİZİ (SALT OKUNUR)")
    print(f"Dosya                 : {coi_path}")
    print(f"Boyut                 : {size_before:,} bayt ({size_before / 1024:.1f} KB)")
    print(f"Toplam Kayıt          : {total}")
    print(f"Şişkinlik/Gürültü     : {sum(reason_counts.values())} kayıt (yeni filtre ile elenecek)")
    print(f"Kök Kopyası Grupları  : {len(dup_groups)} grup ({dup_extra_entries} fazladan kopya kayıt)")
    print(f"Çelişkili Kökler      : {len(conflict_groups)} grup (aynı köke farklı Türkçe çeviriler)")
    print(f"Yalın Çekirdek Tahmini: {len(simulated_clean)} kayıt (%{100.0 * len(simulated_clean) / max(1, total):.1f} — %{100.0 * (total - len(simulated_clean)) / max(1, total):.1f} küçülme)")

    print("\nKategori Bazlı Gürültü Dağılımı:")
    for reason, cnt in reason_counts.most_common():
        ex_str = " | ".join(bloat_examples[reason][:3])
        print(f"  - {reason:<24}: {cnt:>4}  (ör. {ex_str})")

    print("\nÖrnek Çelişkili Kök Grupları (ilk 8):")
    shown = 0
    priority_roots = ["fool", "hermit", "april fool", "church of fool", "abyss demon flower", "aurora"]
    ordered_conflicts = []
    for pr in priority_roots:
        if pr in conflict_groups:
            ordered_conflicts.append((pr, conflict_groups[pr]))
    for ck, items in sorted(conflict_groups.items(), key=lambda x: -len(x[1])):
        if ck not in priority_roots:
            ordered_conflicts.append((ck, items))
    for ck, items in ordered_conflicts[:8]:
        pairs = ", ".join(f"'{k}'->'{v}'" for k, v in items[:5])
        print(f"  - [{ck}]: {pairs}")
        shown += 1

    return {
        "total": total,
        "size_bytes": size_before,
        "bloat_total": sum(reason_counts.values()),
        "reason_counts": dict(reason_counts),
        "dup_group_count": len(dup_groups),
        "dup_extra_entries": dup_extra_entries,
        "conflict_group_count": len(conflict_groups),
        "simulated_clean_count": len(simulated_clean),
    }


def _load_local_ai_config():
    """Uygulamanın settings.json dosyasını SALT OKUNUR okuyup aktif Gemini anahtarı/CLI bilgisini döndürür."""
    settings_path = getattr(novel_main, "SETTINGS_FILE", "")
    if not settings_path or not os.path.exists(settings_path):
        appdata = os.environ.get("APPDATA", "")
        settings_path = os.path.join(appdata, "RevsNovelStudio", "settings.json")
    cfg = {}
    if os.path.exists(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    api_keys = []
    raw_single = str(cfg.get("gemini_api_key") or "").strip()
    if raw_single:
        for line in raw_single.splitlines():
            ks = line.strip()
            if ks and ks not in api_keys:
                api_keys.append(ks)
    raw_multi = cfg.get("gemini_api_keys")
    if isinstance(raw_multi, list):
        for k in raw_multi:
            ks = str(k or "").strip()
            if ks and ks not in api_keys:
                api_keys.append(ks)
    elif isinstance(raw_multi, str):
        for line in raw_multi.splitlines():
            ks = line.strip()
            if ks and ks not in api_keys:
                api_keys.append(ks)

    env_key = str(os.environ.get("GEMINI_API_KEY") or "").strip()
    if env_key and env_key not in api_keys:
        api_keys.append(env_key)

    use_cli = bool(cfg.get("use_gemini_cli", False))
    model_name = str(cfg.get("gemini_model") or "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    Engine.USE_GEMINI_CLI = use_cli
    cli_bin = Engine._find_gemini_cli_executable() if use_cli else None
    cli_available = bool(use_cli and cli_bin)
    combined_key = "\n".join(api_keys)
    return {
        "api_key": combined_key,
        "key_count": len(api_keys),
        "use_cli": use_cli,
        "cli_available": cli_available,
        "cli_bin": cli_bin or "",
        "model_name": model_name,
        "settings_path": settings_path,
    }


def evaluate_live_scorecard(tr_paras, raw_new_glossary, filtered_new_glossary, injected_glossary):
    """12 cümlelik altın testin kural bazlı PASS/FAIL karnesini çıkarır."""
    joined = "\n".join(tr_paras)
    joined_low = joined.lower()
    p = lambda idx: tr_paras[idx] if idx < len(tr_paras) else ""

    checks = []

    def _add(rule, passed, evidence):
        checks.append({"rule": rule, "passed": bool(passed), "evidence": evidence})

    # 1. Cümle sayısı ve tam Türkçe karakterler
    has_tr_chars = bool(re.search(r"[çğıİöşüÇĞÖŞÜ]", joined))
    _add(
        "12 cümle eksiksiz & UTF-8 Türkçe",
        len(tr_paras) == len(GOLDEN_SENTENCES) and has_tr_chars,
        f"{len(tr_paras)}/{len(GOLDEN_SENTENCES)} cümle üretildi",
    )

    # 2. Hermit korundu mu & 'Münzevi' sızdı mı?
    s3_s4 = f"{p(2)} | {p(3)}"
    hermit_ok = ("hermit" in p(2).lower() and "hermit" in p(3).lower() and "münzevi" not in joined_low and "munzevi" not in joined_low)
    madam_hermit_ok = ("madam hermit" in p(3).lower())
    _add(
        "The Hermit & Ma'am Hermit -> Hermit korundu, 'Münzevi' sızmadı",
        hermit_ok and madam_hermit_ok,
        f"S3: {p(2)} || S4: {p(3)}",
    )

    # 3. Mr. Fool & The Fool & Fool's -> hepsi Aptal (asla Bay Fool değil)
    s1_s2_s12 = f"{p(0)} | {p(1)} | {p(11)}"
    fool_ok = (
        "bay aptal" in p(0).lower()
        and "aptal" in p(1).lower()
        and "aptal" in p(11).lower()
        and "bay fool" not in joined_low
        and "the fool" not in joined_low
    )
    _add(
        "Mr. Fool -> Bay Aptal; The Fool & Fool's -> Aptal tutarlı",
        fool_ok,
        f"S1: {p(0)} || S2: {p(1)} || S12: {p(11)}",
    )

    # 4. Madame Pualis -> Madam Pualis
    pualis_ok = ("madam pualis" in p(4).lower())
    _add(
        "Madame Pualis -> Madam Pualis",
        pualis_ok,
        f"S5: {p(4)}",
    )

    # 5. Kişi adları & şehir orijinal korundu
    names_ok = all(
        nm in joined for nm in ("Backlund", "Audrey", "Lumian Lee", "Klein Moretti", "Edwina Edwards")
    )
    _add(
        "Kişi adları ve Backlund orijinal korundu",
        names_ok,
        f"S2/S6/S8 ad eşleşmesi: {'TAM' if names_ok else 'EKSİK'}",
    )

    # 6. The Justice Audrey -> Adalet Audrey (sözlükte olmayan sembolik unvan)
    justice_ok = ("adalet" in p(5).lower() and "audrey" in p(5).lower() and "the justice" not in p(5).lower())
    _add(
        "The Justice Audrey -> Adalet Audrey (The artikeli kırılmadı)",
        justice_ok,
        f"S6: {p(5)}",
    )

    # 7. Aurora Order -> Aurora Tarikatı
    aurora_ok = ("aurora tarikatı" in p(6).lower() or "aurora tarikat" in p(6).lower())
    _add(
        "Aurora Order -> Aurora Tarikatı",
        aurora_ok,
        f"S7: {p(6)}",
    )

    # 8. Alone Bar -> Alone Barı (ASLA Yalnız Bar değil)
    alone_ok = ("alone bar" in p(7).lower() and "yalnız bar" not in joined_low and "yalniz bar" not in joined_low)
    _add(
        "Alone Bar -> Alone Barı (asla 'Yalnız Bar' olmadı)",
        alone_ok,
        f"S8: {p(7)}",
    )

    # 9. Albert Mines -> Albert Madenleri
    albert_ok = ("albert maden" in p(8).lower())
    _add(
        "Albert Mines -> Albert Madenleri",
        albert_ok,
        f"S9: {p(8)}",
    )

    # 10. Sequence 2 Beyonder -> Sıra + Beyonder (asla Dizi / Aşkın değil)
    seq_ok = (
        "beyonder" in p(11).lower()
        and ("sıra" in p(11).lower() or "sira" in p(11).lower())
        and "dizi" not in p(11).lower()
        and "aşkın" not in joined_low
    )
    _add(
        "Sequence 2 Beyonder -> Sıra + Beyonder (Dizi/Aşkın yok)",
        seq_ok,
        f"S12: {p(11)}",
    )

    # 11. Gürültü/kopya terimler filtrelenmiş new_glossary'ye sızmadı
    forbidden_roots = {"apple whiskey sour", "whiskey sour", "basic medicine", "fool", "hermit", "beyonder", "pualis"}
    leaked_filtered = []
    for k in (filtered_new_glossary or {}):
        ck = Engine.canonicalize_glossary_key(k)
        if ck in forbidden_roots or any(w in k.lower() for w in ("whiskey", "medicine", "pualis", "hermit", "wooden")):
            leaked_filtered.append(k)
    _add(
        "Filtrelenmiş new_glossary temiz (Apple Whiskey Sour / Basic Medicine / kopya yok)",
        len(leaked_filtered) == 0,
        f"Filtre sonrası {len(filtered_new_glossary)} terim: {filtered_new_glossary}",
    )

    # 12. Bölüm bazlı enjeksiyon doğrulaması
    inj_ok = set((injected_glossary or {}).keys()) == {"Fool", "Hermit", "Beyonder"}
    _add(
        "Bölüme özel kök enjeksiyonu (3/3 eşleşme)",
        inj_ok,
        f"Enjekte edilenler: {injected_glossary}",
    )

    return checks


def run_live_golden_test(mode="turbo"):
    _print_header(f"CANLI 12 CÜMLELİK ALTIN TEST MODU (mode={mode})")
    ai_cfg = _load_local_ai_config()
    if not ai_cfg["api_key"] and not ai_cfg["cli_available"]:
        print("[ATLANDI] Yerel ayarlarda aktif Gemini API anahtarı veya kullanılabilir Gemini CLI bulunamadı.")
        print(f"          Kontrol edilen ayar dosyası: {ai_cfg['settings_path']}")
        return 2

    print(
        f"Sağlayıcı : {'Gemini CLI' if ai_cfg['cli_available'] and not ai_cfg['api_key'] else 'Gemini API'}"
        f" (anahtar={ai_cfg['key_count']}, cli={ai_cfg['cli_available']}, model={ai_cfg['model_name']})"
    )
    print(f"Başlangıç Sözlüğü: {GOLDEN_INITIAL_GLOSSARY}")

    t0 = time.time()
    res = Engine.translate_chapter_with_gemini(
        api_key=ai_cfg["api_key"],
        model_name=ai_cfg["model_name"],
        novel_title="Translation Lab Golden Benchmark",
        chapter_title="Chapter 1: Fog Over Backlund",
        paragraphs=list(GOLDEN_SENTENCES),
        target_lang="tr",
        glossary_dict=dict(GOLDEN_INITIAL_GLOSSARY),
        mode=mode,
        allow_fallback=False,
    )
    elapsed = round(time.time() - t0, 2)

    if res.get("success") is False:
        print(f"[HATA] Canlı çeviri başarısız ({elapsed}s): {res.get('error')}")
        return 1

    tr_paras = res.get("paragraphs") or []
    raw_ng = res.get("raw_new_glossary") or {}
    filtered_ng = res.get("new_glossary") or {}
    injected_gl = res.get("injected_glossary") or {}
    engine_used = res.get("engine") or "Gemini AI"

    checks = evaluate_live_scorecard(tr_paras, raw_ng, filtered_ng, injected_gl)
    passed_cnt = sum(1 for c in checks if c["passed"])
    total_cnt = len(checks)

    # Filtrede elenenlerin nedenini hesapla
    existing_canon = {Engine.canonicalize_glossary_key(k) for k in GOLDEN_INITIAL_GLOSSARY}
    rejected_details = {}
    for rk, rv in raw_ng.items():
        if rk not in filtered_ng and re.sub(r"^the\s+", "", rk, flags=re.I).strip() not in filtered_ng:
            _, reason = Engine.classify_glossary_bloat(rk, rv, existing_canon=existing_canon)
            rejected_details[rk] = (rv, reason or "filtered")

    # Terminal özeti
    print(f"\nMotor : {engine_used} | Süre: {elapsed}s | Başlık: {res.get('title')}")
    print(f"\n--- 1. KURAL KARNESİ ({passed_cnt}/{total_cnt} PASS) ---")
    for idx, c in enumerate(checks, 1):
        status = "PASS" if c["passed"] else "FAIL"
        print(f"  [{status}] {idx:>2}. {c['rule']}")
        if not c["passed"]:
            print(f"         -> {c['evidence']}")

    print("\n--- 2. YAN YANA OKUMA (12 CÜMLE) ---")
    for i, en in enumerate(GOLDEN_SENTENCES):
        tr = tr_paras[i] if i < len(tr_paras) else "(EKSİK)"
        print(f"  {i+1:>2}. EN: {en}")
        print(f"      TR: {tr}")

    print("\n--- 3. AI SÖZLÜK ÖNERİLERİ (FİLTRE ÖNCESİ vs SONRASI) ---")
    print(f"  Filtreden Önce ({len(raw_ng)}): {raw_ng}")
    print(f"  Filtreden Sonra ({len(filtered_ng)}): {filtered_ng}")
    if rejected_details:
        print(f"  Elenenler ({len(rejected_details)}): {rejected_details}")

    # Rapor dosyasını yaz
    report_dir = os.path.join(SCRIPT_DIR, "e2e_reports")
    os.makedirs(report_dir, exist_ok=True)
    report_path = os.path.join(report_dir, "translation_lab_report.md")

    def _md_esc(s):
        return str(s or "").replace("|", "\\|").replace("\n", " ")

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Mini Çeviri Laboratuvarı — Canlı 12 Cümlelik Altın Test Raporu",
        "",
        f"- **Tarih:** {now_str}",
        f"- **Motor:** {engine_used} (mod: `{mode}`)",
        f"- **Süre:** {elapsed} sn",
        f"- **Başlık Çevirisi:** {res.get('title')}",
        f"- **Başlangıç Sözlüğü:** `{json.dumps(GOLDEN_INITIAL_GLOSSARY, ensure_ascii=False)}`",
        f"- **Bölüme Enjekte Edilen Sözlük:** `{json.dumps(injected_gl, ensure_ascii=False)}`",
        f"- **Genel Skor:** **{passed_cnt}/{total_cnt} PASS**",
        "",
        "## 1. Kural Karnesi (PASS / FAIL)",
        "",
        "| # | Durum | Kural | Kanıt / Not |",
        "|---:|:---:|---|---|",
    ]
    for idx, c in enumerate(checks, 1):
        st = "PASS" if c["passed"] else "FAIL"
        lines.append(f"| {idx} | **{st}** | {_md_esc(c['rule'])} | {_md_esc(c['evidence'])} |")

    lines += [
        "",
        "## 2. Yan Yana Okuma Tablosu (12 Cümle EN | TR)",
        "",
        "| # | Orijinal İngilizce (EN) | Türkçe Çeviri (TR) |",
        "|---:|---|---|",
    ]
    for i, en in enumerate(GOLDEN_SENTENCES):
        tr = tr_paras[i] if i < len(tr_paras) else "(EKSİK)"
        lines.append(f"| {i+1} | {_md_esc(en)} | {_md_esc(tr)} |")

    lines += [
        "",
        "## 3. AI'ın Sözlüğe Eklemek İstediği Terimler",
        "",
        f"### Filtreden Önce ({len(raw_ng)} terim)",
        "",
    ]
    if raw_ng:
        lines += ["| Anahtar | AI Önerisi |", "|---|---|"]
        for k, v in raw_ng.items():
            lines.append(f"| `{_md_esc(k)}` | {_md_esc(v)} |")
    else:
        lines.append("_(AI yeni terim önermedi — boş `{}`)_")

    lines += [
        "",
        f"### Filtreden Sonra Kabul Edilenler ({len(filtered_ng)} terim)",
        "",
    ]
    if filtered_ng:
        lines += ["| Kök Anahtar | Kaydedilecek Karşılık |", "|---|---|"]
        for k, v in filtered_ng.items():
            lines.append(f"| `{_md_esc(k)}` | {_md_esc(v)} |")
    else:
        lines.append("_(Filtreden geçen yeni terim yok)_")

    if rejected_details:
        lines += [
            "",
            f"### Filtre Tarafından Reddedilenler ({len(rejected_details)} terim)",
            "",
            "| Reddedilen Anahtar | Öneri | Red Nedeni |",
            "|---|---|---|",
        ]
        for rk, (rv, rsn) in rejected_details.items():
            lines.append(f"| `{_md_esc(rk)}` | {_md_esc(rv)} | `{_md_esc(rsn)}` |")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"\n[RAPOR KAYDEDİLDİ] {report_path}")
    return 0 if passed_cnt == total_cnt else 1


def run_offline_suite():
    t0 = time.time()
    _print_header("OFFLINE ÇEVİRİ & KAVRAM SÖZLÜĞÜ LABORATUVARI (0 KOTA)")

    all_results = []
    all_results.extend(run_offline_root_matching_tests())
    all_results.extend(run_offline_bloat_filter_tests())

    passed = 0
    for idx, (name, ok, detail) in enumerate(all_results, 1):
        tag = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"  [{tag}] {idx:>2}. {name}")
        if not ok:
            print(f"         -> {detail}")

    audit_coi_glossary_readonly()

    elapsed = time.time() - t0
    print(f"\n[ÖZET] Offline Testler: {passed}/{len(all_results)} PASS ({elapsed:.2f}s)")
    return 0 if passed == len(all_results) else 1


def main():
    parser = argparse.ArgumentParser(
        description="Revs Novel Studio — Offline & Canlı 12 Cümlelik Çeviri Laboratuvarı"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Ayarlardaki aktif Gemini API anahtarı veya CLI ile 12 cümlelik altın testi çalıştırır (~20 sn).",
    )
    parser.add_argument(
        "--mode",
        choices=("turbo", "deep"),
        default="turbo",
        help="Canlı test çeviri modu (varsayılan: turbo).",
    )
    args = parser.parse_args()

    if args.live:
        rc = run_live_golden_test(mode=args.mode)
        sys.exit(rc)
    else:
        rc = run_offline_suite()
        sys.exit(rc)


if __name__ == "__main__":
    main()
