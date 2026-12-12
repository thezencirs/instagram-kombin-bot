"""
Guzelai Tek-Marka Denetçisi (`src/guzelai_brand_enforcer.py`)
=============================================================
Kullanıcı Talimatı (2026-12-02):
- "markamız ismimiz Guzelai devam edecek başka marka yazmasın"
- Video kolaj etiketlerinde, yürüyüş alt bantlarında, kapak fotoğrafında, Pinterest/Lookbook kolajında,
  web vitrininde ve Telegram/sosyal medya metinlerinde HİÇBİR üçüncü parti mağaza veya lüks marka ismi
  (Zara, Massimo Dutti, Vakko, Beymen, İpekyol, Prada, Hermes, Trendyol, StyleGenAI, Modaza vb.) yer almaz.
- Tüm parçalar ve koleksiyon başlıkları yalnızca "Guzelai" markasıyla sunulur.
"""

import re
from typing import Any, Dict, List

CANONICAL_BRAND = "Guzelai"
CANONICAL_BRAND_UPPER = "GUZELAI"

FORBIDDEN_BRAND_PATTERNS: List[str] = [
    r"\bMASSIMO\s+DUTTI\b",
    r"\bMAX\s+MARA\b",
    r"\bSAINT\s+LAURENT(?:\s+EYEWEAR)?\b",
    r"\bLOUIS\s+VUITTON\b",
    r"\bTOM\s+FORD\b",
    r"\bNEW\s+BALANCE\b",
    r"\bLC\s+WAIKIKI(?:\s+KIDS)?\b",
    r"\bDEFACTO(?:\s+KIDS)?\b",
    r"\bBEYMEN(?:\s+COLLECTION|\s+CLUB)?\b",
    r"\bPRADA(?:\s+EYEWEAR)?\b",
    r"\bCELINE(?:\s+EYEWEAR)?\b",
    r"\bCARTIER(?:\s+EYEWEAR)?\b",
    r"\bVOGUE(?:\s+EYEWEAR)?\b",
    r"\bSEIKO(?:\s+PRESAGE)?\b",
    r"\bZARA(?:\s+MAN|\s+KIDS)?\b",
    r"\bMANGO(?:\s+KIDS)?\b",
    r"\bADIDAS(?:\s+ORIGINALS|\s+KIDS)?\b",
    r"\bPUMA(?:\s+KIDS)?\b",
    r"\bRAY-BAN\b",
    r"\bRAYBAN\b",
    r"\bPERSOL\b",
    r"\bVAKKO\b",
    r"\bİPEKYOL\b",
    r"\bIPEKYOL\b",
    r"\bNETWORK\b",
    r"\bTERGAN\b",
    r"\bTISSOT\b",
    r"\bBAGMORI\b",
    r"\bQUZU\b",
    r"\bSTRADIVARIUS\b",
    r"\bBERSHKA\b",
    r"\bPULL\s*&\s*BEAR\b",
    r"\bCALVIN\s+KLEIN\b",
    r"\bTOMMY\s+HILFIGER\b",
    r"\bCASIO\b",
    r"\bHERM[EÈ]S\b",
    r"\bCHANEL\b",
    r"\bDIOR\b",
    r"\bGUCCI\b",
    r"\bYSL\b",
    r"\bTRENDYOL\b",
    r"\bGENEL\s+MARKALAR\b",
    r"\bSTYLEGENAI\b",
    r"\bMODAZA\b",
    r"\bNOVAIRE\b",
    r"\bNON\s+OUTFITS?\b",
    r"\bMISSTEE\b",
    r"\bCHICO_CHRONICLES\b",
]

_COMPILED_BRAND_RES = [re.compile(pat, flags=re.IGNORECASE) for pat in FORBIDDEN_BRAND_PATTERNS]


def scrub_external_brands(text: str) -> str:
    """Metin içindeki tüm yabancı/üçüncü parti marka isimlerini temizler."""
    if not text:
        return ""
    out = str(text)
    for rx in _COMPILED_BRAND_RES:
        out = rx.sub("", out)
    # Fazla boşlukları ve baş/sondaki tire/ayraç kalıntılarını temizle
    out = re.sub(r"\s*[/|×x-]\s*(?=[/|×x-])", " ", out)
    out = re.sub(r"^\s*[-–—•/|:]+\s*", "", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out


def short_slot_badge_tr(slot_key: str, item_data: Dict[str, Any]) -> str:
    """Video kolaj haplarında 'GUZELAI' altında/yanında görünecek temiz kategori etiketi."""
    cat = scrub_external_brands(str(item_data.get("category_label") or "")).upper()
    name_low = str(item_data.get("name") or "").lower()
    if slot_key == "bag" and ("saat" in cat.lower() or "saat" in name_low or "kronograf" in name_low):
        return "SAAT"
    default_map = {
        "outerwear": "DIŞ GİYİM",
        "cap": "AKSESUAR",
        "top": "ÜST GİYİM",
        "bottom": "ALT GİYİM",
        "bag": "ÇANTA",
        "shoes": "AYAKKABI",
    }
    if cat and len(cat) <= 16:
        return cat
    return default_map.get(slot_key, "KOLEKSİYON")


def enforce_guzelai_single_brand(outfit: Dict[str, Any]) -> Dict[str, Any]:
    """
    Kombin sözlüğündeki tüm parça markalarını kesin olarak 'Guzelai' yapar
    ve tüm başlık/açıklama alanlarından başka marka isimlerini temizler.
    """
    if not isinstance(outfit, dict):
        return outfit

    outfit["brand_name"] = CANONICAL_BRAND
    items = outfit.get("items") or {}
    if isinstance(items, dict):
        for slot_k, it in items.items():
            if not isinstance(it, dict):
                continue
            it["brand"] = CANONICAL_BRAND
            clean_name = scrub_external_brands(str(it.get("name") or ""))
            clean_name = re.sub(r"^(?:guzelai\s+)+", "", clean_name, flags=re.IGNORECASE).strip()
            if not clean_name:
                clean_name = "Özel Koleksiyon Parçası"
            it["name"] = clean_name
            it["full_name"] = f"{CANONICAL_BRAND} {clean_name}"
            if it.get("category_label"):
                it["category_label"] = scrub_external_brands(str(it["category_label"])) or short_slot_badge_tr(slot_k, it).title()

    exact_items = outfit.get("verified_exact_items") or {}
    if isinstance(exact_items, dict):
        for slot_k, it in exact_items.items():
            if not isinstance(it, dict):
                continue
            it["brand"] = CANONICAL_BRAND
            clean_name = scrub_external_brands(str(it.get("name") or ""))
            it["name"] = clean_name or f"{CANONICAL_BRAND} Tasarım Parçası"
            it["full_name"] = f"{CANONICAL_BRAND} {it['name']}"

    text_fields = [
        "title",
        "archetype_title",
        "hook_title",
        "spoken_hook_text",
        "viral_hook",
        "pinterest_title",
        "yt_short_title",
        "tiktok_hook_title",
        "x_short_hook",
        "video_badge_collage",
        "video_badge_walk",
        "seo_note",
    ]
    for tf in text_fields:
        if outfit.get(tf):
            outfit[tf] = scrub_external_brands(str(outfit[tf]))

    outfit["seo_note"] = (
        "📌 Not: Videodaki kombin Guzelai tasarım koleksiyonu ilhamıyla hazırlanmış olup "
        "tüm parça detayları ve kodları guzelai.com/#kombinler vitrininde yer almaktadır:"
    )
    return outfit
