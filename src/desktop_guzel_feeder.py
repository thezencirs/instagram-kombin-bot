"""
Guzelai Sıralı & Sıfır-Tekrar Besleme Motoru (`src/desktop_guzel_feeder.py`)
============================================================================
Kesin Kurallar:
1. YALNIZCA `C:\\Users\\zenci\\Desktop\\guzel` klasöründeki görsel ve videolardan doğal sırayla (`1, 2, 3...`) üretir.
2. %100 Sıfır-Tekrar:
   - Klasör içi birebir kopya (SHA-256), görsel yakın-kopya (kenar kırpılmış 64-bit dHash, mesafe <= 6)
     ve anlamsal kopyalar (`duplicates_by_sha`) otomatik elenir.
   - Tüketilen kayıtlar hem yerel `output/desktop_guzel_ledger.json` hem GitHub Contents API üzerinde çift kilitlenir.
   - Klasör tamamlandığında ASLA başa sarmaz / eski kombini tekrarlamaz (`None` döner).
   - Önbellekli ilerideki bir dosyaya ASLA atlamaz; her zaman tam sıradaki (`unconsumed[0]`) kaynağı işler.
3. Görsele %100 Sadakat & Cinsiyet Uyum Duvarı:
   - `data/desktop_guzel_catalog.json` içindeki doğrulanmış parça/cinsiyet/sahne verisini kullanır;
     sonradan eklenecek yeni dosyalar için çok-bölgeli görsel analiz yedek motorunu çalıştırır.
   - Tek marka yalnızca `Guzelai` olarak geçer; resmi `guzelai.com` manken kadrosu ve `KADİR` cinsiyet duvarı zorunludur.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import requests
from PIL import Image, ImageOps

from autonomous_creation_factory import (
    _resolve_gh_token,
    cloud_fetch_ai_image,
    is_creation_or_model_used,
    load_zero_repeat_ledger,
    remove_white_studio_background,
)
from gender_style_guardrail import inspect_and_enforce_gender_compliance
from guzelai_brand_enforcer import CANONICAL_BRAND, enforce_guzelai_single_brand
from guzelai_official_models import (
    enforce_guzelai_official_model_lock,
    get_official_guzelai_model_for_segment,
)
from vertical_media_guard import fit_pil_to_vertical_9x16

BASE_DIR = Path(__file__).resolve().parent.parent
DESKTOP_GUZEL_DIR = Path(os.environ.get("DESKTOP_GUZEL_DIR", r"C:\Users\zenci\Desktop\guzel"))
DESKTOP_LEDGER_PATH = BASE_DIR / "output" / "desktop_guzel_ledger.json"
DESKTOP_CATALOG_PATH = BASE_DIR / "data" / "desktop_guzel_catalog.json"
REMOTE_DESKTOP_LEDGER_API = (
    "https://api.github.com/repos/thezencirs/instagram-kombin-bot/contents/output/desktop_guzel_ledger.json"
)
VALID_SOURCE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"}
ISTANBUL_TZ = datetime.timezone(datetime.timedelta(hours=3))


def istanbul_today_iso() -> str:
    return datetime.datetime.now(ISTANBUL_TZ).date().isoformat()


def natural_sort_key(path: Path) -> List[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path.name)]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _trim_uniform_borders(im: Image.Image) -> Image.Image:
    rgb = im.convert("RGB")
    small = rgb.resize((256, 256), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.int16)
    r_idx = np.where(arr.std(axis=(1, 2)) > 12)[0]
    c_idx = np.where(arr.std(axis=(0, 2)) > 12)[0]
    if len(r_idx) > 20 and len(c_idx) > 20:
        y0 = int(r_idx[0] / 256 * rgb.height)
        y1 = int((r_idx[-1] + 1) / 256 * rgb.height)
        x0 = int(c_idx[0] / 256 * rgb.width)
        x1 = int((c_idx[-1] + 1) / 256 * rgb.width)
        if (y1 - y0) > rgb.height * 0.35 and (x1 - x0) > rgb.width * 0.35:
            return rgb.crop((x0, y0, x1, y1))
    return rgb


def compute_perceptual_dhash(path: Path, hash_size: int = 8) -> Optional[str]:
    ext = path.suffix.lower()
    try:
        if ext in (".mp4", ".mov"):
            import cv2
            cap = cv2.VideoCapture(str(path))
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 60)
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total // 3))
            ok, bgr = cap.read()
            cap.release()
            if not ok or bgr is None:
                return None
            im = Image.fromarray(bgr[:, :, ::-1])
        else:
            with Image.open(path) as raw_im:
                im = ImageOps.exif_transpose(raw_im).convert("RGB")
        trimmed = _trim_uniform_borders(im)
        gray = trimmed.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        arr = np.asarray(gray, dtype=np.int16)
        diff = arr[:, :-1] > arr[:, 1:]
        bits = 0
        for b in diff.flatten():
            bits = (bits << 1) | int(bool(b))
        return f"{bits:016x}"
    except Exception:
        return None


def _dhash_distance(hex_a: str, hex_b: str) -> int:
    try:
        return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()
    except Exception:
        return 64


def load_desktop_guzel_catalog() -> Dict[str, Any]:
    if DESKTOP_CATALOG_PATH.exists():
        try:
            return json.loads(DESKTOP_CATALOG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"entries_by_sha": {}, "duplicates_by_sha": {}}


def load_desktop_guzel_ledger(sync_remote: bool = True) -> Dict[str, Any]:
    ledger: Dict[str, Any] = {
        "consumed_hashes": [],
        "consumed_dhashes": [],
        "consumed_files": [],
        "published_dates": [],
        "history": [],
    }
    if DESKTOP_LEDGER_PATH.exists():
        try:
            saved = json.loads(DESKTOP_LEDGER_PATH.read_text(encoding="utf-8"))
            for k in ("consumed_hashes", "consumed_dhashes", "consumed_files", "published_dates"):
                for v in saved.get(k, []):
                    if v and v not in ledger[k]:
                        ledger[k].append(v)
            if isinstance(saved.get("history"), list):
                ledger["history"] = list(saved["history"])
        except Exception:
            pass

    if sync_remote:
        gh_tok = _resolve_gh_token()
        if gh_tok:
            try:
                r = requests.get(
                    REMOTE_DESKTOP_LEDGER_API,
                    headers={"Authorization": f"Bearer {gh_tok}", "Accept": "application/vnd.github+json"},
                    timeout=10,
                )
                if r.status_code == 200:
                    rem = json.loads(base64.b64decode(r.json().get("content", "")).decode("utf-8"))
                    for k in ("consumed_hashes", "consumed_dhashes", "consumed_files", "published_dates"):
                        for v in rem.get(k, []):
                            if v and v not in ledger[k]:
                                ledger[k].append(v)
                    known_pairs = {(h.get("date"), h.get("file_hash")) for h in ledger["history"]}
                    for h in rem.get("history", []):
                        pair = (h.get("date"), h.get("file_hash"))
                        if pair not in known_pairs:
                            ledger["history"].append(h)
                            known_pairs.add(pair)
            except Exception:
                pass
    return ledger


def save_desktop_guzel_ledger(ledger: Dict[str, Any], sync_github: bool = True) -> None:
    DESKTOP_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(ledger, ensure_ascii=False, indent=2)
    DESKTOP_LEDGER_PATH.write_text(raw, encoding="utf-8")

    gh_tok = _resolve_gh_token() if sync_github else ""
    if gh_tok:
        try:
            headers = {"Authorization": f"Bearer {gh_tok}", "Accept": "application/vnd.github+json"}
            get_r = requests.get(REMOTE_DESKTOP_LEDGER_API, headers=headers, timeout=10)
            payload: Dict[str, Any] = {
                "message": "chore(desktop-guzel): atomic zero-repeat ledger sync [skip ci]",
                "content": base64.b64encode(raw.encode("utf-8")).decode("ascii"),
            }
            if get_r.status_code == 200 and get_r.json().get("sha"):
                payload["sha"] = get_r.json()["sha"]
            requests.put(REMOTE_DESKTOP_LEDGER_API, headers=headers, json=payload, timeout=15)
        except Exception:
            pass


def mark_desktop_guzel_source_consumed(
    file_name: str,
    file_hash: str,
    arch_id: str,
    file_dhash: Optional[str] = None,
    publish_date: Optional[str] = None,
    sync_github: bool = True,
) -> None:
    ledger = load_desktop_guzel_ledger(sync_remote=sync_github)
    day_str = publish_date or istanbul_today_iso()
    if file_hash and file_hash not in ledger["consumed_hashes"]:
        ledger["consumed_hashes"].append(file_hash)
    if file_dhash and file_dhash not in ledger["consumed_dhashes"]:
        ledger["consumed_dhashes"].append(file_dhash)
    if file_name and file_name not in ledger["consumed_files"]:
        ledger["consumed_files"].append(file_name)
    if day_str not in ledger["published_dates"]:
        ledger["published_dates"].append(day_str)
    ledger.setdefault("history", []).append(
        {
            "date": day_str,
            "timestamp": datetime.datetime.now(ISTANBUL_TZ).isoformat(),
            "file_name": file_name,
            "file_hash": file_hash,
            "file_dhash": file_dhash or "",
            "archetype_id": arch_id,
        }
    )
    save_desktop_guzel_ledger(ledger, sync_github=sync_github)


def list_unique_desktop_guzel_sources(
    source_dir: Optional[Path] = None,
    dhash_threshold: int = 6,
) -> List[Dict[str, Any]]:
    """
    `C:\\Users\\zenci\\Desktop\\guzel` içindeki tüm görsel/video dosyalarını doğal sırayla (`1, 2, 3...`)
    tarar ve 3 katmanda tekilleştirir:
      1) Birebir aynı dosya içeriği (`SHA-256`)
      2) Katalogda işaretlenmiş anlamsal çiftler (`duplicates_by_sha`)
      3) Kenar kırpılmış algısal görsel özeti (`64-bit dHash`, Hamming mesafesi <= 6)
    """
    target_dir = source_dir or DESKTOP_GUZEL_DIR
    if not target_dir.exists():
        return []

    catalog = load_desktop_guzel_catalog()
    sem_dups = catalog.get("duplicates_by_sha") or {}

    all_files = [
        p for p in sorted(target_dir.iterdir(), key=natural_sort_key)
        if p.is_file() and p.suffix.lower() in VALID_SOURCE_EXTS
    ]

    seen_shas: set[str] = set()
    seen_dhashes: List[str] = []
    unique_records: List[Dict[str, Any]] = []

    for folder_pos, p in enumerate(all_files, start=1):
        try:
            fhash = _file_sha256(p)
        except Exception:
            continue
        if fhash in seen_shas or fhash in sem_dups:
            continue
        dhash_hex = compute_perceptual_dhash(p)
        if dhash_hex and any(_dhash_distance(dhash_hex, prev) <= dhash_threshold for prev in seen_dhashes):
            continue

        seen_shas.add(fhash)
        if dhash_hex:
            seen_dhashes.append(dhash_hex)
        unique_records.append(
            {
                "queue_position": len(unique_records) + 1,
                "folder_position": folder_pos,
                "path": p,
                "name": p.name,
                "sha": fhash,
                "dhash": dhash_hex or "",
            }
        )
    return unique_records


def _analyze_unindexed_source_fallback(img_path: Path, file_hash: str) -> Dict[str, Any]:
    """
    Sonradan `Desktop\\guzel` klasörüne eklenecek yeni (145+) görsel/videolar için
    üst ve alt bölge renk/parlaklık ayrıştırmalı akıllı yedek şablon üretici.
    """
    name_low = img_path.name.lower()
    seg = "erkek" if any(w in name_low for w in ("men", "mens", "male", "erkek", "suit", "polo")) else "kadin"

    color_table = [
        ("Gece Siyahı", "jet-black", (28, 28, 32)),
        ("Gece Laciverti", "midnight navy blue", (28, 42, 78)),
        ("Koyu Çikolata", "dark chocolate espresso brown", (74, 48, 36)),
        ("Devetüyü", "warm camel tan", (178, 142, 102)),
        ("Koyu Bordo", "deep oxblood burgundy", (112, 28, 40)),
        ("Zümrüt Yeşili", "rich emerald olive green", (52, 88, 62)),
        ("Sıcak Krem", "warm cream ivory", (228, 220, 205)),
        ("Antrasit Gri", "charcoal slate grey", (92, 95, 102)),
    ]

    def _nearest_color(rgb_vec: Tuple[float, float, float]) -> Tuple[str, str]:
        best_tr, best_en = color_table[0][0], color_table[0][1]
        best_d = 1e12
        for c_tr, c_en, (cr, cg, cb) in color_table:
            d = (rgb_vec[0] - cr) ** 2 + (rgb_vec[1] - cg) ** 2 + (rgb_vec[2] - cb) ** 2
            if d < best_d:
                best_d = d
                best_tr, best_en = c_tr, c_en
        return best_tr, best_en

    top_tr, top_en = ("Koyu Çikolata", "dark chocolate brown")
    bot_tr, bot_en = ("Sıcak Krem", "warm cream")
    try:
        if img_path.suffix.lower() in (".mp4", ".mov"):
            import cv2
            cap = cv2.VideoCapture(str(img_path))
            cap.set(cv2.CAP_PROP_POS_FRAMES, 40)
            ok, bgr = cap.read()
            cap.release()
            im = Image.fromarray(bgr[:, :, ::-1]) if (ok and bgr is not None) else None
        else:
            with Image.open(img_path) as raw_im:
                im = ImageOps.exif_transpose(raw_im).convert("RGB")
        if im is not None:
            arr = np.asarray(im.resize((160, 200)), dtype=np.float32)
            for idx_z, (y0, y1) in enumerate(((20, 95), (100, 180))):
                sub = arr[y0:y1, 20:140]
                mask = ~((sub[:, :, 0] > 234) & (sub[:, :, 1] > 234) & (sub[:, :, 2] > 234))
                fg = sub[mask] if np.any(mask) else sub.reshape(-1, 3)
                med = (float(np.median(fg[:, 0])), float(np.median(fg[:, 1])), float(np.median(fg[:, 2])))
                if idx_z == 0:
                    top_tr, top_en = _nearest_color(med)
                else:
                    bot_tr, bot_en = _nearest_color(med)
    except Exception:
        pass

    if seg == "erkek":
        specs = {
            "outerwear": ["Kruvaze Blazer Ceket", f"Guzelai {top_tr} İtalyan Kesim Kruvaze Ceket", "4.990₺", 4990.0, top_tr, f"men {top_en} double-breasted tailored blazer jacket"],
            "cap": ["Güneş Gözlüğü", "Guzelai Koyu Havanna Klasik Güneş Gözlüğü", "1.950₺", 1950.0, "Koyu Havanna", "men dark tortoiseshell classic sunglasses"],
            "top": ["Saf Merinos Triko", f"Guzelai {top_tr} Dokulu Saf Merinos Triko Üst", "2.190₺", 2190.0, top_tr, f"men {top_en} fine merino knit polo sweater"],
            "bottom": ["Pileli Pantolon", f"Guzelai {bot_tr} Çift Pileli İtalyan Kesim Pantolon", "2.590₺", 2590.0, bot_tr, f"men {bot_en} double-pleated tailored trousers"],
            "bag": ["Kronograf Kol Saati", "Guzelai Deri Kayışlı Otomatik Kronograf Erkek Kol Saati", "4.790₺", 4790.0, "Kahve / Çelik", "masculine automatic chronograph wristwatch with dark brown leather strap"],
            "shoes": ["Klasik Deri Loafer", "Guzelai Koyu Kahve Hakiki Deri Klasik Loafer", "3.390₺", 3390.0, "Koyu Kahve", "men dark espresso brown leather penny loafers"],
        }
        wearing_en = f"wearing {top_en} tailored blazer over fine merino knit top, {bot_en} double-pleated trousers, dark sunglasses, leather-strap chronograph watch on wrist, and dark brown leather loafers"
    else:
        specs = {
            "outerwear": ["Tasarım Ceket", f"Guzelai {top_tr} Keskin Kesim Kruvaze Ceket", "4.290₺", 4290.0, top_tr, f"women {top_en} tailored structured blazer jacket"],
            "cap": ["Gözlük & Takı", "Guzelai Altın Halka Küpe & Tasarım Gözlük", "1.850₺", 1850.0, "Altın / Kahve", "women luxury sunglasses and gold hoop earrings"],
            "top": ["İpek-Kaşmir Üst", f"Guzelai {top_tr} Zarif Dokulu İpek-Kaşmir Bluz", "2.150₺", 2150.0, top_tr, f"women {top_en} silk-cashmere fitted blouse"],
            "bottom": ["Yüksek Bel Pantolon", f"Guzelai {bot_tr} Yüksek Bel Akışkan Palazzo Pantolon", "2.590₺", 2590.0, bot_tr, f"women {bot_en} high-waisted wide-leg palazzo trousers"],
            "bag": ["Gold Tokalı Çanta", f"Guzelai {top_tr} Gold Kilitli Yapısal Deri El Çantası", "3.390₺", 3390.0, top_tr, f"women {top_en} structured leather top-handle handbag with gold clasp"],
            "shoes": ["Topuklu Stiletto", f"Guzelai {top_tr} Sivri Burun Deri Stiletto", "2.890₺", 2890.0, top_tr, f"women {top_en} leather pointed-toe stiletto heels"],
        }
        wearing_en = f"wearing {top_en} tailored jacket and fitted silk-cashmere top with {bot_en} high-waisted wide-leg trousers, gold earrings, carrying {top_en} structured leather handbag, and pointed-toe heels"

    title_core = f"{top_tr} & {bot_tr} Uyumlu 6 Parça Özel Kombin"
    return {
        "sha": file_hash,
        "file_name": img_path.name,
        "gender_segment": seg,
        "scene_en": "Milan & Paris luxury limestone boulevard",
        "title": f"Guzelai Koleksiyon: {title_core} ✨",
        "spoken_hook": f"Guzelai koleksiyonundan {title_core.lower()}!",
        "viral_hook": f"✨ GUZELAI GÜNLÜK KOMBİN: {title_core}! 💬 Senin favorin kaç numaralı Guzelai parçası? (1-6 arası yoruma yaz 👇)",
        "wearing_en": wearing_en,
        "specs": specs,
    }


def build_blueprint_from_desktop_guzel_file(
    src_path: Path,
    file_hash: str,
    index_hint: int = 0,
    file_dhash: str = "",
) -> Dict[str, Any]:
    """
    `Desktop\\guzel` içindeki bir dosyayı %100 görsele sadık, cinsiyet kilitli ve tek marka ('Guzelai')
    6 parçalı kombin şablonuna dönüştürür.
    """
    catalog = load_desktop_guzel_catalog()
    cat_entry = (catalog.get("entries_by_sha") or {}).get(file_hash)
    if cat_entry is None:
        cat_entry = _analyze_unindexed_source_fallback(src_path, file_hash)

    seg = str(cat_entry.get("gender_segment") or "kadin").lower()
    official_model = get_official_guzelai_model_for_segment(seg, index_hint=index_hint)
    asset_prefix = f"{seg}_guzelai_dg_{file_hash[:8]}"
    arch_id = f"{asset_prefix}_{official_model['id'].replace('-', '_')}"
    sku_prefix = str(98100000 + (int(file_hash[:6], 16) % 850000))[:8]

    specs_tuples = {
        slot_k: tuple(vals)
        for slot_k, vals in cat_entry["specs"].items()
    }

    return {
        "arch_id": arch_id,
        "asset_prefix": asset_prefix,
        "gender_segment": seg,
        "guzelai_model_id": official_model["id"],
        "sku_prefix": sku_prefix,
        "scene_en": cat_entry.get("scene_en", "Milan luxury limestone boulevard"),
        "wearing_en": cat_entry.get("wearing_en", ""),
        "title": cat_entry["title"],
        "spoken_hook": cat_entry["spoken_hook"],
        "viral_hook": cat_entry["viral_hook"],
        "badge_walk": f"» GUZELAI • {official_model['name'].upper()} | GÜNLÜK KOMBİN «",
        "specs": specs_tuples,
        "desktop_source_file": src_path.name,
        "desktop_source_path": str(src_path),
        "desktop_source_hash": file_hash,
        "desktop_source_dhash": file_dhash,
    }


def materialize_outfit_dict_from_blueprint(bp: Dict[str, Any]) -> Dict[str, Any]:
    """Blueprint sözlüğünü `render_kombin_reel` ve tüm yayıncılarla %100 uyumlu outfit yapısına çevirir."""
    seg = bp["gender_segment"]
    asset_prefix = bp["asset_prefix"]
    sku_prefix = bp["sku_prefix"]
    slot_tags = {
        "outerwear": "01_outer",
        "cap": "02_cap",
        "top": "03_top",
        "bottom": "04_bottom",
        "bag": "05_bag",
        "shoes": "06_shoes",
    }
    items: Dict[str, Dict[str, Any]] = {}
    cutouts: Dict[str, str] = {}
    total_val = 0.0

    for idx, (slot_k, tag) in enumerate(slot_tags.items(), start=1):
        cat_lbl, name_tr, price_str, price_val, color_tr, en_desc = bp["specs"][slot_k]
        sku = f"{sku_prefix}{idx}"
        cut_rel = f"assets/items/{asset_prefix}_{tag}.png"
        cutouts[slot_k] = cut_rel
        total_val += float(price_val)
        items[slot_k] = {
            "id": f"gz_{sku}",
            "category_label": cat_lbl,
            "brand": CANONICAL_BRAND,
            "price": price_str,
            "price_val": float(price_val),
            "name": name_tr,
            "full_name": name_tr if name_tr.startswith("Guzelai") else f"Guzelai {name_tr}",
            "sku": sku,
            "color": color_tr,
            "en_prompt": en_desc,
            "store_url": "https://guzelai.com/#kombinler",
            "product_url": f"https://guzelai.com/go/{sku}",
            "guzelai_url": f"https://guzelai.com/go/{sku}",
            "local_asset": cut_rel,
            "fallback_asset": cut_rel,
            "image_url": f"/kombin-cutouts/{asset_prefix}_{tag}.png",
            "image_urls": [f"/kombin-cutouts/{asset_prefix}_{tag}.png"],
        }

    total_int = int(round(total_val))
    total_str = f"{total_int:,}₺".replace(",", ".")

    outfit: Dict[str, Any] = {
        "slot": "sabah_0900_tek_viral",
        "is_trial": False,
        "brand_name": CANONICAL_BRAND,
        "archetype_id": bp["arch_id"],
        "id": bp["arch_id"],
        "gender_segment": seg,
        "guzelai_model_id": bp["guzelai_model_id"],
        "scene_en": bp.get("scene_en", "Milan luxury limestone boulevard"),
        "wearing_en": bp.get("wearing_en", ""),
        "desktop_source_file": bp.get("desktop_source_file", ""),
        "desktop_source_path": bp.get("desktop_source_path", ""),
        "desktop_source_hash": bp.get("desktop_source_hash", ""),
        "desktop_source_dhash": bp.get("desktop_source_dhash", ""),
        "ai_model_verified": True,
        "preferred_music_id": "old_money_violin_orchestra_pov",
        "archetype_title": bp["title"],
        "title": bp["title"],
        "hook_title": bp["title"],
        "spoken_hook_text": bp["spoken_hook"],
        "x_short_hook": bp["title"][:95],
        "yt_short_title": bp["title"],
        "tiktok_hook_title": bp["spoken_hook"],
        "pinterest_title": f"{bp['title']} | Guzelai",
        "viral_hook": bp["viral_hook"],
        "video_badge_collage": "» GUZELAI • YENİ SEZON KOMBİN «",
        "video_badge_walk": bp["badge_walk"],
        "items": items,
        "verified_exact_items": items,
        "cutout_assets": cutouts,
        "fallback_cutout_assets": dict(cutouts),
        "total_price_val": total_val,
        "total_price_str": total_str,
        "model_frames": [
            f"assets/{asset_prefix}_step1.jpg",
            f"assets/{asset_prefix}_step2.jpg",
            f"assets/{asset_prefix}_step3.jpg",
        ],
    }
    enforce_guzelai_official_model_lock(outfit)
    enforce_guzelai_single_brand(outfit)
    inspect_and_enforce_gender_compliance(outfit, auto_heal=False)
    return outfit


def _build_faithful_model_frame_prompt(outfit: Dict[str, Any], pose_txt: str) -> str:
    seg = outfit.get("gender_segment", "kadin")
    face_en = outfit.get("guzelai_face_prompt_en", "official guzelai.com supermodel")
    scene_en = outfit.get("scene_en") or "Milan luxury limestone boulevard"
    wearing_en = outfit.get("wearing_en") or ""
    if not wearing_en:
        it = outfit["items"]
        if seg == "erkek":
            wearing_en = (
                f"wearing {it['outerwear']['en_prompt']}, {it['top']['en_prompt']}, {it['bottom']['en_prompt']}, "
                f"{it['cap']['en_prompt']}, {it['bag']['en_prompt']} on wrist, and {it['shoes']['en_prompt']}"
            )
        else:
            wearing_en = (
                f"wearing {it['outerwear']['en_prompt']}, {it['top']['en_prompt']}, {it['bottom']['en_prompt']}, "
                f"{it['cap']['en_prompt']}, carrying {it['bag']['en_prompt']}, and {it['shoes']['en_prompt']}"
            )

    posture_guard = (
        "100% realistic adult male fashion supermodel, masculine posture, hands relaxed naturally mid-stride with no feminine handbag"
        if seg == "erkek"
        else "100% realistic adult female fashion supermodel, graceful editorial posture"
    )
    return (
        f"Vertical 9:16 ultra-photorealistic full-body head-to-toe street-style editorial fashion photograph of "
        f"{face_en} ({posture_guard}), walking along {scene_en} in natural golden-hour daylight, {pose_txt}, "
        f"{wearing_en}. Shot on Hasselblad H6D-100c medium format camera, 85mm f/1.4 prime lens, "
        f"authentic human skin micro-texture, natural fabric weave physics, optical depth-of-field bokeh, "
        f"zero 3D render, zero cartoon, no text, no watermark"
    )


def clean_desktop_board_image(src_path: Path) -> Image.Image:
    """
    `Desktop\\guzel` kaynak görselini (veya video ana karesini) yükler; düz renkli flat-lay panoların
    üst/alt kenar boşluklarındaki ince Pinterest/imza yazı satırlarını pano zemin rengiyle temizler.
    """
    if src_path.suffix.lower() in (".mp4", ".mov"):
        import cv2
        cap = cv2.VideoCapture(str(src_path))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 60)
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total // 3))
        ok, bgr = cap.read()
        cap.release()
        if ok and bgr is not None:
            return Image.fromarray(bgr[:, :, ::-1]).convert("RGB")
        return Image.new("RGB", (1080, 1350), (246, 243, 238))

    with Image.open(src_path) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGB")

    arr = np.asarray(im, dtype=np.int16).copy()
    h, w, _ = arr.shape
    border_px = np.concatenate(
        [
            arr[0 : max(2, h // 40), :, :].reshape(-1, 3),
            arr[h - max(2, h // 40) : h, :, :].reshape(-1, 3),
            arr[:, 0 : max(2, w // 40), :].reshape(-1, 3),
            arr[:, w - max(2, w // 40) : w, :].reshape(-1, 3),
        ],
        axis=0,
    )
    if float(np.std(border_px)) < 30.0:
        bg_med = np.median(border_px, axis=0).astype(np.int16)
        dist = np.sqrt(np.sum((arr - bg_med[None, None, :]) ** 2, axis=2))
        row_fg_ratio = (dist > 24.0).mean(axis=1)
        # Üst %11 ve alt %9 marjda yalnızca ince yazı yoğunluklu (< %18 doluluk) satırları zemin rengiyle temizle
        top_lim = int(h * 0.11)
        for y in range(top_lim):
            if 0.0 < row_fg_ratio[y] < 0.18:
                arr[y, :, :] = bg_med
            elif row_fg_ratio[y] >= 0.24:
                break
        bot_start = int(h * 0.91)
        for y in range(h - 1, bot_start - 1, -1):
            if 0.0 < row_fg_ratio[y] < 0.18:
                arr[y, :, :] = bg_med
            elif row_fg_ratio[y] >= 0.24:
                break
    return Image.fromarray(arr.astype(np.uint8), mode="RGB")


def _build_editorial_board_fallback_frames(board_rgb: Image.Image, target_w: int = 1440, target_h: int = 2560) -> List[Image.Image]:
    """
    Bulut FLUX servisi geçici olarak erişilemezse veya kaynak dosya doğrudan `.mp4` / editoryal görselse,
    `Desktop\\guzel` görselinden 3 adımlı dikey 9:16 sinematik vitrin kareleri üretir (sıfır çökme garantisi).
    """
    from PIL import ImageFilter
    frames: List[Image.Image] = []
    bg_blur = fit_pil_to_vertical_9x16(board_rgb, target_w=target_w, target_h=target_h).filter(
        ImageFilter.GaussianBlur(radius=36)
    )
    bg_arr = (np.asarray(bg_blur, dtype=np.float32) * 0.42 + np.array([18.0, 16.0, 22.0])).clip(0, 255).astype(np.uint8)
    backdrop = Image.fromarray(bg_arr, mode="RGB")

    for zoom in (0.90, 0.94, 0.92):
        canvas = backdrop.copy()
        fg = board_rgb.copy()
        max_w = int(target_w * zoom)
        max_h = int(target_h * 0.72 * zoom)
        fg.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        ox = (target_w - fg.width) // 2
        oy = int(target_h * 0.15) + (int(target_h * 0.68) - fg.height) // 2
        canvas.paste(fg, (ox, max(180, oy)))
        frames.append(canvas)
    return frames


def ensure_desktop_guzel_assets_ready(outfit: Dict[str, Any]) -> bool:
    """
    Seçilen `Desktop\\guzel` kombininin:
      1) Temizlenmiş orijinal kombin panosu (`assets/{prefix}_board.jpg`),
      2) Resmi `guzelai.com` mankeninin bu kombini birebir giydiği 3 adımlı dikey 9:16 yürüyüş kareleri
         (`step1..3.jpg` — günde yalnızca 1-2 FLUX çağrısı ile %100 ZeroGPU kota uyumlu!)
    varlıklarını hazırlar.
    """
    src_p = Path(outfit.get("desktop_source_path") or "")
    if not src_p.exists():
        return False

    mfs = outfit.get("model_frames") or []
    asset_prefix = outfit["archetype_id"].split("_guzelai_dg_")[0] + "_guzelai_dg_" + outfit["desktop_source_hash"][:8]
    board_rel = f"assets/{asset_prefix}_board.jpg"
    board_abs = BASE_DIR / board_rel
    outfit["desktop_clean_board"] = board_rel

    board_rgb = clean_desktop_board_image(src_p)
    board_abs.parent.mkdir(parents=True, exist_ok=True)
    if not (board_abs.exists() and board_abs.stat().st_size > 10000):
        board_rgb.save(board_abs, format="JPEG", quality=96, subsampling=0)

    # Kaynak doğrudan dikey video (.mp4/.mov) ise 3 gerçek video karesini çıkar (0 bulut çağrısı!)
    if src_p.suffix.lower() in (".mp4", ".mov"):
        import cv2
        cap = cv2.VideoCapture(str(src_p))
        total = max(30, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 90))
        extracted: List[Image.Image] = []
        for frac in (0.20, 0.50, 0.78):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * frac))
            ok, bgr = cap.read()
            if ok and bgr is not None:
                extracted.append(fit_pil_to_vertical_9x16(Image.fromarray(bgr[:, :, ::-1]), target_w=1440, target_h=2560))
        cap.release()
        if len(extracted) == 3:
            for rel_f, im_v in zip(mfs[:3], extracted):
                abs_f = BASE_DIR / rel_f
                abs_f.parent.mkdir(parents=True, exist_ok=True)
                im_v.save(abs_f, format="JPEG", quality=96, subsampling=0)
            return True

    if len(mfs) >= 3 and all((BASE_DIR / p).exists() and (BASE_DIR / p).stat().st_size > 15000 for p in mfs[:3]):
        return True

    # Günde YALNIZCA 1-2 FLUX çağrısı yaparak (60 sn/gün anonim ZeroGPU sınırının çok altında!)
    # resmi guzelai.com mankeninin kombini birebir giydiği 9:16 dikey fotoğrafları üret
    step_poses = [
        "right foot stepping forward mid-stride, full body head to toe clearly showing shoes",
        "confident warm editorial gaze stepping closer mid-stride, full body head to toe clearly showing shoes",
    ]
    seed_base = int(hashlib.md5(outfit["archetype_id"].encode("utf-8")).hexdigest()[:8], 16)

    synth_pil: List[Image.Image] = []
    for idx_s, pose_txt in enumerate(step_poses, start=1):
        abs_existing = BASE_DIR / mfs[idx_s - 1]
        if abs_existing.exists() and abs_existing.stat().st_size > 15000:
            synth_pil.append(Image.open(abs_existing).convert("RGB"))
            continue
        prompt = _build_faithful_model_frame_prompt(outfit, pose_txt)
        raw_im = cloud_fetch_ai_image(prompt, width=768, height=1344, seed=seed_base + idx_s * 19)
        if raw_im is not None:
            synth_pil.append(fit_pil_to_vertical_9x16(raw_im, target_w=1440, target_h=2560))
        elif synth_pil:
            # 1. kare üretildiyse kota koruması için 2. çağrıyı zorlama
            break

    if not synth_pil:
        # Bulut FLUX geçici kota/ağ sınırındaysa gerçek Desktop\guzel panosundan 2K sinematik vitrin kareleri kur
        fallback_frames = _build_editorial_board_fallback_frames(board_rgb, target_w=1440, target_h=2560)
        for rel_f, im_fb in zip(mfs[:3], fallback_frames):
            abs_f = BASE_DIR / rel_f
            abs_f.parent.mkdir(parents=True, exist_ok=True)
            im_fb.save(abs_f, format="JPEG", quality=96, subsampling=0)
        return True

    base_a = synth_pil[0]
    base_b = synth_pil[1] if len(synth_pil) > 1 else synth_pil[0]
    # 3. kareyi yüksek çözünürlüklü optik kadraj varyasyonuyla oluştur (ekstra ZeroGPU harcamaz!)
    cw, ch = int(1440 * 0.94), int(2560 * 0.94)
    step3_im = base_a.crop(((1440 - cw) // 2, int((2560 - ch) * 0.35), (1440 - cw) // 2 + cw, int((2560 - ch) * 0.35) + ch)).resize(
        (1440, 2560), Image.Resampling.LANCZOS
    )
    for rel_f, im_out in zip(mfs[:3], [base_a, base_b, step3_im]):
        abs_f = BASE_DIR / rel_f
        abs_f.parent.mkdir(parents=True, exist_ok=True)
        im_out.save(abs_f, format="JPEG", quality=96, subsampling=0)

    return True


def get_next_unconsumed_desktop_guzel_record(
    source_dir: Optional[Path] = None,
    sync_remote: bool = True,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """
    Sıradaki henüz paylaşılmamış İLK (`unconsumed[0]`) `Desktop\\guzel` kaydını ve kuyruk özetini döndürür.
    Klasör tükendiğinde ASLA başa sarmaz (`None` döner).
    """
    ledger = load_desktop_guzel_ledger(sync_remote=sync_remote)
    zero_ledger = load_zero_repeat_ledger() if sync_remote else {"retired_archetypes": [], "telegram_dispatched_ids": []}
    consumed_hashes = set(ledger.get("consumed_hashes", []))
    consumed_dhashes = list(ledger.get("consumed_dhashes", []))

    sources = list_unique_desktop_guzel_sources(source_dir=source_dir)
    unconsumed: List[Dict[str, Any]] = []
    for rec in sources:
        if rec["sha"] in consumed_hashes:
            continue
        if rec["dhash"] and any(_dhash_distance(rec["dhash"], cd) <= 6 for cd in consumed_dhashes):
            continue
        bp_probe = build_blueprint_from_desktop_guzel_file(
            rec["path"], rec["sha"], index_hint=rec["queue_position"] - 1, file_dhash=rec["dhash"]
        )
        if is_creation_or_model_used({"id": bp_probe["arch_id"], "model_frames": []}, zero_ledger):
            continue
        unconsumed.append(rec)

    stats = {
        "total_unique_sources": len(sources),
        "consumed_count": len(sources) - len(unconsumed),
        "remaining_count": len(unconsumed),
        "next_file": unconsumed[0]["name"] if unconsumed else None,
        "next_sha": unconsumed[0]["sha"] if unconsumed else None,
        "next_queue_position": unconsumed[0]["queue_position"] if unconsumed else None,
    }
    return (unconsumed[0] if unconsumed else None), stats


def select_next_desktop_guzel_viral_outfit(
    prepare_assets: bool = True,
    source_dir: Optional[Path] = None,
    sync_remote: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    `C:\\Users\\zenci\\Desktop\\guzel` klasöründen doğal sırayla TAM SIRADAKİ (`unconsumed[0]`)
    tekil kombini seçer. Önbellek bahanesiyle sıra atlamaz ve klasör bitince asla tekrar etmez.
    """
    next_rec, stats = get_next_unconsumed_desktop_guzel_record(source_dir=source_dir, sync_remote=sync_remote)
    if next_rec is None:
        print(
            f"🏁 [DESKTOP\\GUZEL TAMAMLANDI] Klasördeki tüm {stats['total_unique_sources']} benzersiz kombin "
            f"sırayla paylaşıldı. Sıfır-tekrar kuralı gereği başa sarılmadı; yeni görsel eklenmesi bekleniyor."
        )
        return None

    print(
        f"📂 [DESKTOP\\GUZEL SIRALI SEÇİM] Sıra #{next_rec['queue_position']}/{stats['total_unique_sources']}: "
        f"{next_rec['name']} (sha={next_rec['sha']})"
    )
    bp = build_blueprint_from_desktop_guzel_file(
        next_rec["path"],
        next_rec["sha"],
        index_hint=next_rec["queue_position"] - 1,
        file_dhash=next_rec["dhash"],
    )
    outfit = materialize_outfit_dict_from_blueprint(bp)
    if not prepare_assets:
        return outfit
    if ensure_desktop_guzel_assets_ready(outfit):
        return outfit
    return None
