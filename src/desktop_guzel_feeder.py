"""
Guzelai Viral Besleme Motoru (`src/desktop_guzel_feeder.py`)
============================================================
Kullanıcı Talimatı (2026-12-02):
1. `C:\\Users\\zenci\\Desktop\\guzel` klasöründeki viral kombin görselleri ve videolarından beslenir.
2. Günde SADECE 1 viral içerik (Sabah 09:00) üretilir; Carbon ve Neon hakları maksimum verimle korunur.
3. Marka ismi YALNIZCA "Guzelai" olarak geçer; başka hiçbir marka ismi yazılmaz.
4. Çalışma prensibi aynıdır: 6 parçalı dikey (9:16) kombin kolajı + aynı kombini birebir uyumlu giyen
   tutarlı resmi `guzelai.com` mankeninin dikey (9:16) yürüyüş sahnesi.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from guzelai_brand_enforcer import CANONICAL_BRAND, enforce_guzelai_single_brand
from guzelai_official_models import (
    GUZELAI_COM_OFFICIAL_MODELS,
    enforce_guzelai_official_model_lock,
    get_official_guzelai_model_for_segment,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DESKTOP_GUZEL_DIR = Path(os.environ.get("DESKTOP_GUZEL_DIR", r"C:\Users\zenci\Desktop\guzel"))
DESKTOP_LEDGER_PATH = BASE_DIR / "output" / "desktop_guzel_ledger.json"

# C:\Users\zenci\Desktop\guzel içindeki öne çıkan viral kombin panolarının birebir Guzelai koleksiyon eşleştirmeleri
CURATED_DESKTOP_GUZEL_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "indir (16).jpg": {
        "arch_id": "guzelai_dg01_valentina_cikolata_deri_gold_kapsul",
        "asset_prefix": "guzelai_dg01_valentina",
        "gender_segment": "kadin",
        "guzelai_model_id": "valentina-cruz",
        "sku_prefix": "98010100",
        "title": "Guzelai Nişantaşı Viral Kapsül: Koyu Çikolata Kemerli Deri Tulum & Trenç Silüeti, Fötr Şapka, Gold Gözlük ve Kapitone Çanta ✨🤎",
        "spoken_hook": "Guzelai yeni sezon viral kapsülünde koyu çikolata kemerli deri tulum silüeti, fötr şapka ve gold aksesuarların kusursuz uyumu!",
        "viral_hook": "🤎 GUZELAI VİRAL SONBAHAR/KIŞ KAPSÜLÜ: Koyu çikolata kemerli geniş paça deri silüeti, şeritli fötr şapka, şampanya-gold güneş gözlüğü, kapitone gold zincirli çanta ve süet topuklu bot uyumu! 💬 Senin favorin kaç numaralı Guzelai parçası? (1-6 arası yoruma yaz 👇)",
        "badge_walk": "» GUZELAI • VALENTINA CRUZ | VİRAL KOMBİN YÜRÜYÜŞÜ «",
        "specs": {
            "outerwear": ("Deri Kemerli Uzun Yelek & Trenç", "Guzelai Koyu Çikolata Kemerli Kruvaze Deri Trenç Yelek", "4.890₺", 4890.0, "Koyu Çikolata", "women dark chocolate brown belted sleeveless tailored leather trench coat vest"),
            "cap": ("Fötr Şapka & Gold Gözlük", "Guzelai Koyu Kahve Şeritli Fötr Şapka & Gold Gözlük Seti", "1.890₺", 1890.0, "Koyu Kahve / Gold", "women dark brown wide-brim fedora hat and champagne gold aviator sunglasses"),
            "top": ("İpek Saten İç Bluz", "Guzelai Sıcak Vizon İnce Dokulu Fitilli Triko Üst", "1.690₺", 1690.0, "Sıcak Vizon", "women warm mocha taupe fine ribbed knit mock-neck sleeveless top"),
            "bottom": ("Yüksek Bel Deri Palazzo", "Guzelai Koyu Çikolata Yüksek Bel Geniş Paça Deri Palazzo Pantolon", "3.290₺", 3290.0, "Koyu Çikolata", "women dark chocolate brown high-waisted wide-leg leather palazzo trousers"),
            "bag": ("Kapitone Gold Tokalı Çanta", "Guzelai Vizon-Taupe Kapitone Gold Kilitli El & Omuz Çantası", "2.990₺", 2990.0, "Vizon / Gold", "women taupe quilted leather structured handbag with gold clasp"),
            "shoes": ("Dokulu Süet Topuklu Bot", "Guzelai Vizon-Kahve Süet Sivri Burunlu Topuklu Bilek Botu", "2.790₺", 2790.0, "Vizon Süet", "women taupe brown textured suede pointed-toe heeled ankle boots"),
        },
    },
    "Brown Knit Polo & Cream Pleated Trousers _ Old Money Summer Fit.jpg": {
        "arch_id": "guzelai_dg02_mateo_espresso_triko_krem_oldmoney",
        "asset_prefix": "guzelai_dg02_mateo",
        "gender_segment": "erkek",
        "guzelai_model_id": "mateo-silva",
        "sku_prefix": "98020100",
        "title": "Guzelai Erkek Old Money Viral Kombin: Koyu Espresso Fitilli Triko Polo, Krem Çift Pileli Pantolon, Dikdörtgen Saat & Süet Loafer 🏛️⌚",
        "spoken_hook": "Guzelai Old Money erkek koleksiyonunun en çok kaydedilen espresso triko ve krem pileli pantolon uyumu!",
        "viral_hook": "🏛️ GUZELAI OLD MONEY ERKEK KAPSÜLÜ: Koyu espresso dokulu triko polo üst, krem çift pileli İtalyan kesim pantolon, koyu kahve güneş gözlüğü, deri kayışlı dikdörtgen kol saati ve kahve süet loafer! 💬 Favori Guzelai parçan hangisi? (1-6 arası yoruma yaz 👇)",
        "badge_walk": "» GUZELAI • MATEO SILVA | OLD MONEY YÜRÜYÜŞÜ «",
        "specs": {
            "outerwear": ("İnce Süet Overshirt Ceket", "Guzelai Koyu Espresso İnce Süet Düğmeli Overshirt Ceket", "4.490₺", 4490.0, "Koyu Espresso", "men dark espresso brown fine suede collared overshirt jacket"),
            "cap": ("Koyu Havanna Gözlük", "Guzelai Koyu Havanna Çerçeveli Klasik Güneş Gözlüğü", "1.950₺", 1950.0, "Koyu Havanna", "men dark tortoise-shell classic rectangular sunglasses"),
            "top": ("Fitilli Triko Polo", "Guzelai Koyu Kahve Dikey Fitilli Kısa Fermuarlı Triko Polo Kazak", "2.190₺", 2190.0, "Koyu Kahve", "men rich dark brown vertical ribbed knit polo sweater"),
            "bottom": ("Krem Çift Pileli Pantolon", "Guzelai Sıcak Krem Yüksek Bel Çift Pileli Kumaş Pantolon", "2.490₺", 2490.0, "Sıcak Krem", "men warm cream double-pleated tailored straight-leg dress trousers"),
            "bag": ("Deri Kayışlı Klasik Saat", "Guzelai Koyu Kahve Deri Kayışlı Rose-Gold Dikdörtgen Kol Saati", "4.290₺", 4290.0, "Kahve / Rose-Gold", "masculine rose-gold rectangular tank chronograph wristwatch with dark brown leather strap"),
            "shoes": ("Koyu Kahve Süet Loafer", "Guzelai Koyu Kahve Tokalı Klasik Süet Loafer Ayakkabı", "3.190₺", 3190.0, "Koyu Kahve Süet", "men dark chocolate brown suede classic penny loafers"),
        },
    },
    "indir (14).jpg": {
        "arch_id": "guzelai_dg03_selene_parisien_noir_ipek_kapsul",
        "asset_prefix": "guzelai_dg03_selene",
        "gender_segment": "kadin",
        "guzelai_model_id": "selene-noir",
        "sku_prefix": "98030100",
        "title": "Guzelai Parisien Noir Viral Kapsül: Siyah İpek Fiyonk Yaka Kloş Elbise & Kaban, Geniş Kenarlı Şapka ve Gold Bileklikli Stiletto 🖤✨",
        "spoken_hook": "Guzelai Parisien Noir serisinden tek bakışta büyüleyen siyah saten fiyonk ve altın detayların asil uyumu!",
        "viral_hook": "🖤 GUZELAI PARISIEN NOIR VİRAL KOMBİN: Siyah ipek fiyonk yakalı kloş midi silüet, geniş kenarlı siyah fötr şapka, gold-inci çiçek küpe, kapitone gold detaylı el çantası ve bilekten altın bantlı siyah topuklu! 💬 Favori Guzelai parçan 1 mi 5 mi? 👇✨",
        "badge_walk": "» GUZELAI • SELENE NOIR | PARISIEN NOIR YÜRÜYÜŞÜ «",
        "specs": {
            "outerwear": ("Kuşaklı Siyah Kaşmir Kaban", "Guzelai Gece Siyahı Kloş Kesim Kuşaklı Yün Kaşmir Kaban", "5.790₺", 5790.0, "Gece Siyahı", "women jet-black flared A-line belted luxury wool cashmere coat"),
            "cap": ("Geniş Kenarlı Siyah Şapka", "Guzelai Siyah Yün Keçe Geniş Kenarlı Parisien Şapka", "1.790₺", 1790.0, "Siyah", "women jet-black wide-brim structured wool felt Parisian hat"),
            "top": ("İpek Fiyonk Yaka Bluz", "Guzelai Siyah İpek Saten Boyundan Fiyonklu Kolsuz Bluz", "2.150₺", 2150.0, "Siyah Saten", "women black silk satin tie-neck bow blouse"),
            "bottom": ("Saten Kloş Midi Etek", "Guzelai Siyah Yüksek Bel Pileli İpek Saten Midi Etek", "2.490₺", 2490.0, "Siyah Saten", "women black high-waisted pleated satin flared midi skirt"),
            "bag": ("Kapitone Gold Harfli Çanta", "Guzelai Siyah Kapitone Gold Charm Detaylı Deri El Çantası", "3.690₺", 3690.0, "Siyah / Gold", "women black quilted leather top-handle structured handbag with gold hardware"),
            "shoes": ("Altın Bilek Bantlı Topuklu", "Guzelai Siyah Süet Altın Bilek Kelepçeli İnce Topuklu Ayakkabı", "3.190₺", 3190.0, "Siyah / Gold", "women black suede ankle-cuff stiletto heels with gold metallic strap"),
        },
    },
    "indir (15).jpg": {
        "arch_id": "guzelai_dg04_leyla_camel_drape_zarafet",
        "asset_prefix": "guzelai_dg04_leyla",
        "gender_segment": "kadin",
        "guzelai_model_id": "guzelai-leyla-001",
        "sku_prefix": "98040100",
        "title": "Guzelai İstanbul Zarafeti Viral Kapsül: Devetüyü (Camel) Kemerli Drape Uzun Trenç Elbise, Kahve Gözlük & Taba Stiletto 🏛️✨",
        "spoken_hook": "Guzelai baş mankenimiz Leyla ile devetüyü kemerli drape silüetin zamansız Old Money zarafeti!",
        "viral_hook": "🏛️ GUZELAI DEVETÜYÜ (CAMEL) VİRAL KAPSÜL: Devetüyü kemerli asimetrik drape maksi silüet, kahve degrade güneş gözlüğü, gold tokalı dokulu omuz çantası ve taba ince bantlı topuklu! 💬 Senin favorin kaç numaralı Guzelai parçası? 👇✨",
        "badge_walk": "» GUZELAI • LEYLA | OLD MONEY CAMEL YÜRÜYÜŞÜ «",
        "specs": {
            "outerwear": ("Devetüyü Drape Trenç Kaban", "Guzelai Devetüyü (Camel) Kemerli Asimetrik Drape Uzun Trenç Kaban", "5.490₺", 5490.0, "Devetüyü / Camel", "women warm camel belted asymmetric draped maxi trench coat dress"),
            "cap": ("Kahve Degrade Gözlük", "Guzelai Sıcak Kahve Çerçeveli Degrade Camlı Güneş Gözlüğü", "1.990₺", 1990.0, "Kahve / Gold", "women warm brown tortoiseshell oversized gradient sunglasses"),
            "top": ("İpek Kaşmir İç Triko", "Guzelai Sıcak Kum Beji İnce Dokulu İpek Kaşmir Triko", "1.950₺", 1950.0, "Kum Beji", "women warm sand beige fine silk-cashmere fitted knit top"),
            "bottom": ("Camel Akışkan Palazzo", "Guzelai Devetüyü Yüksek Bel Akışkan Krep Palazzo Pantolon", "2.390₺", 2390.0, "Devetüyü", "women warm camel high-waisted flowing crepe wide-leg trousers"),
            "bag": ("Gold Tokalı Dokulu Çanta", "Guzelai Vizon-Taba Dokulu Gold Tokalı Klasik Omuz Çantası", "3.490₺", 3490.0, "Vizon / Taba", "women warm tan structured canvas and leather shoulder bag with gold clasp"),
            "shoes": ("Taba İnce Bantlı Stiletto", "Guzelai Sıcak Taba Deri Bilekten Bantlı Topuklu Sandalet & Stiletto", "2.890₺", 2890.0, "Taba Deri", "women warm cognac tan leather strappy stiletto heels"),
        },
    },
    "Look Expensive.jpg": {
        "arch_id": "guzelai_dg05_kenzo_bej_kasmir_ekru_oldmoney",
        "asset_prefix": "guzelai_dg05_kenzo",
        "gender_segment": "erkek",
        "guzelai_model_id": "kenzo-takahashi",
        "sku_prefix": "98050100",
        "title": "Guzelai Erkek 'Look Expensive' Sessiz Lüks Kapsül: Yulaf Beji Yarım Fermuarlı Kaşmir Triko, Ekru Pileli Pantolon & Kronograf Saat 🏛️⌚",
        "spoken_hook": "Guzelai erkek koleksiyonunda sessiz lüksün altın formülü: Yulaf beji kaşmir triko, ekru pantolon ve koyu kahve deri detaylar!",
        "viral_hook": "🏛️ GUZELAI SESSİZ LÜKS ERKEK KOMBİNİ: Yulaf beji yarım fermuarlı kaşmir kazak, koyu kahve yün atkı, ekru çift pileli pantolon, deri kayışlı kronograf saat ve koyu kahve deri loafer! 💬 Favori Guzelai parçan hangisi? (1-6 arası yoruma yaz 👇)",
        "badge_walk": "» GUZELAI • KENZO TAKAHASHI | SESSİZ LÜKS YÜRÜYÜŞÜ «",
        "specs": {
            "outerwear": ("Kaşmir Yün Atkı & Kaban Katmanı", "Guzelai Devetüyü Kruvaze Yün Kaşe Kaban & Koyu Kahve Kaşmir Atkı", "5.690₺", 5690.0, "Devetüyü / Kahve", "men warm camel tailored wool overcoat with dark espresso cashmere scarf"),
            "cap": ("Koyu Kahve Klasik Gözlük", "Guzelai Koyu Kahve Kemik Çerçeveli Güneş Gözlüğü", "2.050₺", 2050.0, "Koyu Kahve", "men dark brown acetate classic wayfarer sunglasses"),
            "top": ("Yulaf Beji Yarım Fermuarlı Kazak", "Guzelai Yulaf Beji (Oatmeal) Yarım Fermuarlı Saf Kaşmir Triko Kazak", "2.490₺", 2490.0, "Yulaf Beji", "men warm oatmeal beige quarter-zip cashmere knit pullover sweater"),
            "bottom": ("Ekru Çift Pileli Pantolon", "Guzelai Kırık Beyaz / Ekru Çift Pileli Yün Flanel Pantolon", "2.590₺", 2590.0, "Ekru / Kırık Beyaz", "men crisp ecru off-white double-pleated tailored wool trousers"),
            "bag": ("Kronograf Deri Kayışlı Saat", "Guzelai Koyu Kahve Kroko Deri Kayışlı Gold Bezel Kronograf Kol Saati", "5.490₺", 5490.0, "Kahve / Gold", "masculine gold-bezel white-dial automatic chronograph wristwatch with dark brown leather strap"),
            "shoes": ("Koyu Kahve Deri Loafer", "Guzelai Koyu Espresso Hakiki Deri Klasik Penny Loafer", "3.490₺", 3490.0, "Koyu Espresso Deri", "men dark espresso brown polished leather classic penny loafers"),
        },
    },
}


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def load_desktop_guzel_ledger() -> Dict[str, Any]:
    if DESKTOP_LEDGER_PATH.exists():
        try:
            return json.loads(DESKTOP_LEDGER_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"consumed_hashes": [], "consumed_files": [], "history": []}


def mark_desktop_guzel_source_consumed(file_name: str, file_hash: str, arch_id: str) -> None:
    ledger = load_desktop_guzel_ledger()
    if file_hash and file_hash not in ledger["consumed_hashes"]:
        ledger["consumed_hashes"].append(file_hash)
    if file_name and file_name not in ledger["consumed_files"]:
        ledger["consumed_files"].append(file_name)
    ledger.setdefault("history", []).append(
        {
            "date": time.strftime("%Y-%m-%d"),
            "file_name": file_name,
            "file_hash": file_hash,
            "archetype_id": arch_id,
        }
    )
    DESKTOP_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP_LEDGER_PATH.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")


def list_unique_desktop_guzel_sources() -> List[Tuple[Path, str]]:
    """
    `C:\\Users\\zenci\\Desktop\\guzel` içindeki tüm görsel/video dosyalarını tarar,
    birebir aynı (kopya) dosyaları SHA-256 ile tekilleştirir.
    """
    if not DESKTOP_GUZEL_DIR.exists():
        return []
    seen_hashes = set()
    unique_items: List[Tuple[Path, str]] = []
    valid_exts = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"}

    # Önce küratörlü yüksek-viral dosyaları başa al, ardından diğer tüm dosyaları sırala
    all_files = [p for p in sorted(DESKTOP_GUZEL_DIR.iterdir()) if p.is_file() and p.suffix.lower() in valid_exts]
    curated_first = sorted(
        all_files,
        key=lambda p: (0 if p.name in CURATED_DESKTOP_GUZEL_BLUEPRINTS else 1, p.name.lower()),
    )
    for p in curated_first:
        try:
            fhash = _file_sha256(p)
            if fhash in seen_hashes:
                continue
            seen_hashes.add(fhash)
            unique_items.append((p, fhash))
        except Exception:
            continue
    return unique_items


def _extract_dominant_color_family(img_path: Path) -> Tuple[str, str, str]:
    """
    Herhangi bir `Desktop\\guzel` görselinin merkez kıyafet bölgesini analiz ederek
    baskın renk ailesini (Türkçe ad, İngilizce prompt tanımı, önerilen cinsiyet segmenti) çıkarır.
    """
    name_low = img_path.name.lower()
    seg = "erkek" if any(w in name_low for w in ("men", "mens", "his ")) else "kadin"
    try:
        if img_path.suffix.lower() in (".mp4", ".mov"):
            import cv2
            cap = cv2.VideoCapture(str(img_path))
            cap.set(cv2.CAP_PROP_POS_FRAMES, 45)
            ok, bgr = cap.read()
            cap.release()
            if ok and bgr is not None:
                im = Image.fromarray(bgr[:, :, ::-1])
            else:
                return ("Gece Laciverti & Krem", "midnight navy and warm cream", seg)
        else:
            im = ImageOps.exif_transpose(Image.open(img_path)).convert("RGB")
        im_small = im.resize((120, 160))
        arr = np.asarray(im_small, dtype=np.float32)[25:135, 20:100]
        # Arka plan beyaz/çok açık pikselleri filtrele
        mask = ~((arr[:, :, 0] > 232) & (arr[:, :, 1] > 232) & (arr[:, :, 2] > 232))
        fg = arr[mask] if np.any(mask) else arr.reshape(-1, 3)
        r_m, g_m, b_m = float(np.median(fg[:, 0])), float(np.median(fg[:, 1])), float(np.median(fg[:, 2]))

        if r_m < 58 and g_m < 58 and b_m < 65:
            return ("Gece Siyahı & Şampanya Gold", "jet-black and champagne gold", seg)
        if b_m > r_m + 18 and b_m > g_m + 10:
            return ("Gece Laciverti & Fildişi", "midnight navy and crisp ivory", seg)
        if r_m > g_m + 35 and r_m > b_m + 35:
            return ("Koyu Bordo & Sıcak Ekru", "deep burgundy oxblood and warm ecru", seg)
        if g_m >= r_m - 10 and g_m > b_m + 16:
            return ("Zeytin Yeşili & Krem", "deep olive green and warm cream", seg)
        if r_m > 145 and g_m > 115 and b_m < 115:
            return ("Devetüyü (Camel) & Fildişi", "warm camel and ivory", seg)
        return ("Koyu Çikolata Kahve & Krem", "dark espresso chocolate brown and cream", seg)
    except Exception:
        return ("Devetüyü & Sıcak Ekru", "warm camel and ecru", seg)


def build_blueprint_from_desktop_guzel_file(src_path: Path, file_hash: str, index_hint: int = 0) -> Dict[str, Any]:
    """
    `Desktop\\guzel` içindeki bir dosyayı %100 'Guzelai' markalı 6 parçalı kombin şablonuna dönüştürür.
    """
    if src_path.name in CURATED_DESKTOP_GUZEL_BLUEPRINTS:
        bp = dict(CURATED_DESKTOP_GUZEL_BLUEPRINTS[src_path.name])
        bp["desktop_source_file"] = src_path.name
        bp["desktop_source_path"] = str(src_path)
        bp["desktop_source_hash"] = file_hash
        return bp

    palette_tr, palette_en, seg = _extract_dominant_color_family(src_path)
    official_model = get_official_guzelai_model_for_segment(seg, index_hint=index_hint)
    slug = f"guzelai_dg_{file_hash[:8]}"
    sku_prefix = str(98100000 + (int(file_hash[:6], 16) % 800000))[:8]

    if seg == "erkek":
        specs = {
            "outerwear": ("Kruvaze Yün Kaban", f"Guzelai {palette_tr.split('&')[0].strip()} İtalyan Kesim Yün Kaşe Kaban", "5.490₺", 5490.0, palette_tr, f"men {palette_en} tailored double-breasted wool overcoat"),
            "cap": ("Klasik Güneş Gözlüğü", "Guzelai Koyu Havanna & Gold Klasik Güneş Gözlüğü", "1.990₺", 1990.0, "Havanna / Gold", "men dark tortoise and gold classic sunglasses"),
            "top": ("Saf Merinos Triko", f"Guzelai {palette_tr} Dokulu Saf Merinos Yün Triko Kazak", "2.190₺", 2190.0, palette_tr, f"men {palette_en} fine merino wool knit sweater"),
            "bottom": ("Çift Pileli Pantolon", "Guzelai Sıcak Krem Yüksek Kondisyon Çift Pileli Kumaş Pantolon", "2.490₺", 2490.0, "Sıcak Krem", "men warm cream double-pleated tailored wool trousers"),
            "bag": ("Kronograf Kol Saati", "Guzelai Deri Kayışlı Otomatik Kronograf Erkek Kol Saati", "4.990₺", 4990.0, "Koyu Kahve / Çelik", "masculine automatic chronograph wristwatch with dark brown leather strap"),
            "shoes": ("Klasik Deri Loafer", "Guzelai Koyu Kahve Hakiki Deri Klasik Loafer Ayakkabı", "3.290₺", 3290.0, "Koyu Kahve", "men dark espresso leather classic penny loafers"),
        }
    else:
        specs = {
            "outerwear": ("Kuşaklı Kaşmir Kaban", f"Guzelai {palette_tr.split('&')[0].strip()} Kuşaklı Uzun Yün Kaşmir Kaban", "5.590₺", 5590.0, palette_tr, f"women {palette_en} belted long luxury cashmere wool coat"),
            "cap": ("Tasarım Güneş Gözlüğü", "Guzelai Tortoise & Gold Çerçeveli Güneş Gözlüğü", "1.990₺", 1990.0, "Gold / Tortoise", "women tortoise and gold luxury sunglasses"),
            "top": ("İpek Kaşmir Triko", f"Guzelai {palette_tr} Yumuşak Dokulu Kaşmir Triko Üst", "2.150₺", 2150.0, palette_tr, f"women {palette_en} soft ribbed cashmere turtleneck sweater"),
            "bottom": ("Yüksek Bel Palazzo", "Guzelai Yüksek Bel Akışkan Pileli Yün Palazzo Pantolon", "2.390₺", 2390.0, palette_tr, f"women {palette_en} high-waisted wide-leg tailored palazzo trousers"),
            "bag": ("Gold Kilitli Deri Çanta", f"Guzelai {palette_tr.split('&')[0].strip()} Gold Tokalı Yapısal Deri Çanta", "3.490₺", 3490.0, palette_tr, f"women {palette_en} structured leather handbag with gold clasp"),
            "shoes": ("Süet Topuklu Bot", "Guzelai Sivri Burunlu Blok Topuklu Kışlık Deri & Süet Bot", "2.990₺", 2990.0, palette_tr, f"women {palette_en} pointed-toe heeled winter ankle boots"),
        }

    return {
        "arch_id": f"{slug}_{official_model['id'].replace('-', '_')}",
        "asset_prefix": slug,
        "gender_segment": seg,
        "guzelai_model_id": official_model["id"],
        "sku_prefix": sku_prefix,
        "title": f"Guzelai Viral Koleksiyon: {palette_tr} Uyumlu 6 Parça İmza Kombin ✨",
        "spoken_hook": f"Guzelai koleksiyonundan günün en çok kaydedilen {palette_tr.lower()} uyumlu viral kombini!",
        "viral_hook": f"✨ GUZELAI GÜNLÜK VİRAL KOMBİN ({palette_tr}): Manken üzerindeki 6 parçanın kusursuz renk ve silüet uyumu! 💬 Senin favorin kaç numaralı Guzelai parçası? (1-6 arası yoruma yaz 👇)",
        "badge_walk": f"» GUZELAI • {official_model['name'].upper()} | VİRAL STİL YÜRÜYÜŞÜ «",
        "specs": specs,
        "desktop_source_file": src_path.name,
        "desktop_source_path": str(src_path),
        "desktop_source_hash": file_hash,
    }


def materialize_outfit_dict_from_blueprint(bp: Dict[str, Any]) -> Dict[str, Any]:
    """Blueprint sözlüğünü doğrudan `render_kombin_reel` ve tüm yayıncılarla %100 uyumlu outfit yapısına çevirir."""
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
            "price_val": price_val,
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
        "desktop_source_file": bp.get("desktop_source_file", ""),
        "desktop_source_path": bp.get("desktop_source_path", ""),
        "desktop_source_hash": bp.get("desktop_source_hash", ""),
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
        "video_badge_collage": "» GUZELAI • YENİ SEZON VİRAL KOMBİN «",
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
    return outfit


def ensure_desktop_guzel_assets_ready(outfit: Dict[str, Any]) -> bool:
    """
    Seçilen kombinin 3 adımlı dikey 9:16 guzelai.com manken fotoğrafları ve 6 izole dekupesi
    diskte mevcut mu kontrol eder; eksikse bulut görsel motoruyla (yalnızca günün 1 içeriği için) tamamlar.
    """
    mfs = outfit.get("model_frames") or []
    cas = list((outfit.get("cutout_assets") or {}).values())
    if len(mfs) >= 3 and len(cas) >= 6:
        if all((BASE_DIR / p).exists() for p in mfs) and all((BASE_DIR / p).exists() for p in cas):
            return True

    # Eksik varlık varsa tekil ve kota dostu modda tamamla
    from autonomous_creation_factory import cloud_fetch_ai_image, remove_white_studio_background
    from fashion_agenda_engine import build_photorealistic_human_model_prompt
    from vertical_media_guard import fit_pil_to_vertical_9x16

    seg = outfit.get("gender_segment", "kadin")
    face_prompt = outfit.get("guzelai_face_prompt_en", "official guzelai.com supermodel")
    if seg == "erkek":
        face_prompt += ", hands relaxed mid-stride with no handbag"

    it = outfit["items"]
    step_poses = [
        "right foot stepping forward mid-stride, full body head to toe showing shoes on luxury stone boulevard",
        "left foot stepping forward mid-stride, garment moving naturally, full body head to toe showing shoes",
        "confident warm editorial gaze stepping closer, full body head to toe showing shoes",
    ]
    seed_base = int(hashlib.md5(outfit["archetype_id"].encode("utf-8")).hexdigest()[:8], 16)

    for idx_s, rel_f in enumerate(mfs[:3], start=1):
        abs_f = BASE_DIR / rel_f
        if abs_f.exists() and abs_f.stat().st_size > 15000:
            continue
        prompt = build_photorealistic_human_model_prompt(
            segment=seg,
            district="Nişantaşı & Paris Luxury Boulevard",
            hair_face=face_prompt,
            outer_desc=it["outerwear"]["en_prompt"],
            top_desc=it["top"]["en_prompt"],
            bottom_desc=it["bottom"]["en_prompt"],
            cap_desc=it["cap"]["en_prompt"],
            bag_desc=it["bag"]["en_prompt"],
            shoes_desc=it["shoes"]["en_prompt"],
            pose_txt=step_poses[idx_s - 1],
        )
        raw_im = cloud_fetch_ai_image(prompt, width=768, height=1344, seed=seed_base + idx_s * 19)
        if raw_im is None:
            return False
        im_2k = fit_pil_to_vertical_9x16(raw_im, target_w=1440, target_h=2560)
        abs_f.parent.mkdir(parents=True, exist_ok=True)
        im_2k.save(abs_f, format="JPEG", quality=96, subsampling=0)

    for idx_c, (slot_k, rel_c) in enumerate(outfit["cutout_assets"].items(), start=1):
        abs_c = BASE_DIR / rel_c
        if abs_c.exists() and abs_c.stat().st_size > 5000:
            continue
        en_d = it[slot_k]["en_prompt"]
        pack_prompt = (
            f"Clean isolated luxury studio product packshot photograph of {en_d}, "
            f"centered flat-lay ghost mannequin on PURE SOLID WHITE BACKGROUND #FFFFFF, "
            f"no person, no brand logo text, no hangtags, ultra sharp"
        )
        raw_p = cloud_fetch_ai_image(pack_prompt, width=768, height=768, seed=seed_base + 200 + idx_c)
        if raw_p is None:
            return False
        cut_rgba = remove_white_studio_background(raw_p)
        abs_c.parent.mkdir(parents=True, exist_ok=True)
        cut_rgba.save(abs_c, format="PNG")

    return True


def select_next_desktop_guzel_viral_outfit() -> Optional[Dict[str, Any]]:
    """
    `C:\\Users\\zenci\\Desktop\\guzel` klasöründen henüz paylaşılmamış sıradaki TEK viral kombini seçer.
    Öncelikle 2K varlıkları hazır olan `Desktop\\guzel` kombinini döndürür; yoksa sıradakini hazırlar.
    """
    ledger = load_desktop_guzel_ledger()
    consumed_hashes = set(ledger.get("consumed_hashes", []))
    sources = list_unique_desktop_guzel_sources()
    if not sources:
        return None

    unconsumed = [(p, h) for (p, h) in sources if h not in consumed_hashes]
    if not unconsumed:
        # Tüm 60+ dosya tamamlandığında döngüyü yeni varyasyonlarla sıfırla
        unconsumed = sources

    # 1. Geçiş: Diskte hazır 2K 9:16 manken + 6 dekupe seti bulunan `Desktop\guzel` kreasyonuna öncelik ver (Sıfır Kota İsrafı!)
    for idx, (src_p, fhash) in enumerate(unconsumed):
        bp = build_blueprint_from_desktop_guzel_file(src_p, fhash, index_hint=idx)
        cand = materialize_outfit_dict_from_blueprint(bp)
        mfs = cand.get("model_frames") or []
        cas = list((cand.get("cutout_assets") or {}).values())
        if all((BASE_DIR / p).exists() for p in mfs) and all((BASE_DIR / p).exists() for p in cas):
            return cand

    # 2. Geçiş: Sıradaki ilk `Desktop\guzel` kaynağını tekil olarak sentezle
    src_p, fhash = unconsumed[0]
    bp = build_blueprint_from_desktop_guzel_file(src_p, fhash, index_hint=len(consumed_hashes))
    cand = materialize_outfit_dict_from_blueprint(bp)
    if ensure_desktop_guzel_assets_ready(cand):
        return cand
    return None
