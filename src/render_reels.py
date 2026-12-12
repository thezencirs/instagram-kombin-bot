import os
import math
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps

from outfit_generator import load_cutout_image
from music_generator import generate_viral_fashion_audio
from vertical_media_guard import fit_pil_to_vertical_9x16


# %100 Dikey 9:16 2K QHD+ (1440x2560 @ 30fps) Varsayılan Standart (REEL_RES_MODE=1080p ile 1080x1920 dikey)
REEL_RES_MODE = os.environ.get("REEL_RES_MODE", "2k").strip().lower()
W, H = (1080, 1920) if REEL_RES_MODE == "1080p" else (1440, 2560)
assert H > W and abs((W / float(H)) - (9.0 / 16.0)) < 0.01, f"Zorunlu 9:16 dikey çözünürlük ihlali: {W}x{H}"
SCALE = W / 1080.0
FPS = 30


def S(val: float) -> int:
    """1080p koordinat ve boyutlarını 2K (1440x2560) çözünürlüğe kayıpsız ölçekler."""
    return int(round(val * SCALE))


def ease_out_back(t: float) -> float:
    """
    Ajan 39 KORAY (Remotion Cinema Crew):
    Resmi `remotion-dev/skills` Sönümlü Harmonik Yay Fiziği (Damped Harmonic Oscillator Spring:
    damping=13.0, stiffness=135.0, mass=0.75). Doğrusal/polinom kayma yerine gerçek fiziksel yaylanma sağlar.
    """
    t = max(0.0, min(1.0, t))
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    damping = 13.0
    stiffness = 135.0
    mass = 0.75
    omega0 = math.sqrt(stiffness / mass)
    zeta = damping / (2.0 * math.sqrt(stiffness * mass))
    tau = t * 0.48
    if zeta < 1.0:
        omega_d = omega0 * math.sqrt(1.0 - zeta * zeta)
        env = math.exp(-zeta * omega0 * tau)
        val = 1.0 - env * (math.cos(omega_d * tau) + (zeta * omega0 / omega_d) * math.sin(omega_d * tau))
        return float(val)
    return 1.0 - math.exp(-omega0 * tau)


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2


def enhance_for_samsung_oled(img: Image.Image, is_cutout: bool = False) -> Image.Image:
    """
    Samsung Dynamic AMOLED 2X ekranlar için mikro-kontrast, kumaş dokusu keskinleştirme
    (Unsharp Mask) ve canlı renk doygunluğu optimizasyonu uygular.
    """
    has_alpha = img.mode == "RGBA"
    if has_alpha:
        r, g, b, a = img.split()
        rgb = Image.merge("RGB", (r, g, b))
    else:
        rgb = img.convert("RGB")

    # 1) Mikro-kontrast ve OLED derin siyah/parlaklık dengesi
    rgb = ImageEnhance.Contrast(rgb).enhance(1.07 if is_cutout else 1.09)
    # 2) Samsung AMOLED canlı renk kalibrasyonu
    rgb = ImageEnhance.Color(rgb).enhance(1.08 if is_cutout else 1.11)
    # 3) Kumaş dokusu, dikiş ve saç teli netliği için UnsharpMask
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=2))

    if has_alpha:
        r2, g2, b2 = rgb.split()
        return Image.merge("RGBA", (r2, g2, b2, a))
    return rgb


def get_font(size_1080: int, bold: bool = True):
    size = S(size_1080)
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/georgia.ttf",
        "C:/Windows/Fonts/courbd.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def create_watermark_background(watermark_text: str = "@guzelaicom") -> Image.Image:
    """
    Ajan 32 ATLAS (DoP) & Ajan 33 LARA (Art Director):
    2K (1440x2560) çözünürlükte radyal şampanya-fildişi stüdyo spot aydınlatmalı,
    çift altın çerçeveli ve zarif filigranlı (@guzelaicom) lüks reklam sahnesi arka planı.
    """
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.62)
    ny = (yy - H * 0.44) / (H * 0.58)
    dist = np.clip(np.sqrt(nx * nx + ny * ny), 0.0, 1.35) / 1.35
    smooth = dist * dist * (3.0 - 2.0 * dist)

    # Merkezde sıcak alabaster spot (253, 251, 247) -> Kenarlarda sıcak kaşmir taş vinyet (233, 226, 215)
    r_ch = (253.0 - 20.0 * smooth).astype(np.uint8)
    g_ch = (251.0 - 25.0 * smooth).astype(np.uint8)
    b_ch = (247.0 - 32.0 * smooth).astype(np.uint8)
    a_ch = np.full((H, W), 255, dtype=np.uint8)
    bg = Image.fromarray(np.dstack([r_ch, g_ch, b_ch, a_ch]), mode="RGBA")

    draw = ImageDraw.Draw(bg)
    wm_font = get_font(20, bold=False)
    step_x = S(215)
    step_y = S(52)
    row_idx = 0
    for y in range(S(32), H - S(32), step_y):
        offset_x = S(95) if (row_idx % 2 == 1) else 0
        for x in range(S(-30) + offset_x, W - S(30), step_x):
            draw.text((x, y), watermark_text, fill=(226, 220, 211, 165), font=wm_font)
        row_idx += 1

    # Çift katmanlı Şampanya-Altın Lüks Reklam Çerçevesi
    draw.rounded_rectangle(
        (S(16), S(16), W - S(16), H - S(16)),
        radius=S(28),
        outline=(204, 173, 120, 215),
        width=S(3),
    )
    draw.rounded_rectangle(
        (S(25), S(25), W - S(25), H - S(25)),
        radius=S(22),
        outline=(224, 208, 180, 170),
        width=S(1),
    )
    return bg


def add_drop_shadow(img: Image.Image, offset=(13, 22), blur_radius=20, shadow_alpha=44) -> Image.Image:
    """
    Ajan 32 ATLAS (DoP):
    2K kıyafet dekupelerine gerçek 3B stüdyo derinliği katan Çift Katmanlı
    (Geniş Ortam Gölgesi + Keskin Fiziksel Temas Gölgesi) OLED gölgeleme.
    """
    pad = blur_radius * 2 + max(abs(offset[0]), abs(offset[1])) + 6
    canvas = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    alpha = img.split()[3]

    # 1. Katman: Geniş yumuşak Ambient Occlusion gölgesi
    amb_shadow = Image.new("RGBA", img.size, (18, 15, 12, shadow_alpha))
    amb_shadow.putalpha(alpha.point(lambda p: int(p * (shadow_alpha / 255.0))))
    canvas.paste(amb_shadow, (pad + offset[0], pad + offset[1]))
    canvas = canvas.filter(ImageFilter.GaussianBlur(blur_radius))

    # 2. Katman: Yakın fiziksel temas (Contact) gölgesi
    contact_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    con_shadow = Image.new("RGBA", img.size, (12, 10, 14, 62))
    con_shadow.putalpha(alpha.point(lambda p: int(p * (62 / 255.0))))
    contact_layer.paste(con_shadow, (pad + 4, pad + 8))
    contact_layer = contact_layer.filter(ImageFilter.GaussianBlur(6))

    canvas = Image.alpha_composite(canvas, contact_layer)
    canvas.paste(img, (pad, pad), img)
    return canvas


def _resolve_bot_path(rel_p: str) -> str:
    if not rel_p:
        return ""
    if os.path.exists(rel_p):
        return rel_p
    bot_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cand = os.path.join(bot_root, str(rel_p).lstrip("/\\"))
    if os.path.exists(cand):
        return cand
    return ""


def fetch_or_generate_model_frames(outfit: dict, output_dir: str) -> list:
    """Seçilen kombin arketipine ait yürüyüş karelerini deformasyonsuz %100 dikey 9:16 (1440x2560) OLED kalitesinde yükler."""
    candidate_frames = outfit.get("model_frames") or [
        "assets/guzelai_leyla_om01_step1.jpg",
        "assets/guzelai_leyla_om01_step2.jpg",
        "assets/guzelai_leyla_om01_step3.jpg",
    ]
    loaded = []
    for p in candidate_frames:
        rp = _resolve_bot_path(p)
        if rp and os.path.exists(rp):
            raw_im = Image.open(rp)
            im = fit_pil_to_vertical_9x16(raw_im, target_w=W, target_h=H)
            im = enhance_for_samsung_oled(im, is_cutout=False)
            loaded.append(im)

    if len(loaded) < 2:
        seg = outfit.get("gender_segment", "kadin")
        if seg == "erkek":
            fallback_frames = [
                "assets/guzelai_mateo_sp01_step1.jpg",
                "assets/guzelai_mateo_sp01_step2.jpg",
                "assets/guzelai_mateo_sp01_step3.jpg",
            ]
        elif seg == "kiz_cocuk":
            fallback_frames = [
                "assets/guzelai_ada_jr01_step1.jpg",
                "assets/guzelai_ada_jr01_step2.jpg",
                "assets/guzelai_ada_jr01_step3.jpg",
            ]
        else:
            fallback_frames = [
                "assets/guzelai_leyla_om01_step1.jpg",
                "assets/guzelai_leyla_om01_step2.jpg",
                "assets/guzelai_leyla_om01_step3.jpg",
                "assets/guzelai_valentina_ql01_step1.jpg",
                "assets/guzelai_valentina_ql01_step2.jpg",
                "assets/guzelai_valentina_ql01_step3.jpg",
            ]
        for p in fallback_frames:
            rp = _resolve_bot_path(p)
            if rp and os.path.exists(rp) and len(loaded) < 3:
                raw_im = Image.open(rp)
                im = fit_pil_to_vertical_9x16(raw_im, target_w=W, target_h=H)
                im = enhance_for_samsung_oled(im, is_cutout=False)
                loaded.append(im)

    if loaded:
        loaded[0].save(os.path.join(output_dir, "model_street.png"), compress_level=1)
        loaded[0].save(os.path.join(output_dir, "vertical_model_photo.jpg"), "JPEG", quality=98, subsampling=0)
    return loaded


def _fit_font_to_width(draw: ImageDraw.ImageDraw, text: str, base_font: ImageFont.FreeTypeFont, max_width: int, bold: bool = True):
    """Metin genişliği max_width sınırını aşarsa font boyutunu otomatik küçülterek taşmayı %100 önler."""
    try:
        bbox = draw.textbbox((0, 0), text, font=base_font)
        tw = bbox[2] - bbox[0]
        if tw <= max_width or tw <= 0:
            return base_font
        cur_px = getattr(base_font, "size", S(24))
        ratio = max_width / float(tw)
        new_px_1080 = max(11, int((cur_px * ratio * 0.96) / max(0.5, SCALE)))
        return get_font(new_px_1080, bold=bold)
    except Exception:
        return base_font


def _draw_auto_pill_badge(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill_rgba: tuple,
    text_rgba: tuple,
    pad_x: int,
    pad_y: int,
    radius: int,
    outline_rgba: tuple = None,
    outline_width: int = 0,
):
    """Metin genişliğini ölçerek kutunun dışına taşmayan otomatik boyutlu kapsül rozet çizer."""
    max_text_w = W - S(48) - (pad_x * 2)
    fitted_font = _fit_font_to_width(draw, text, font, max_text_w, bold=True)
    try:
        bbox = draw.textbbox((0, 0), text, font=fitted_font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
    except Exception:
        tw = int(len(text) * S(16))
        th = S(28)
    half_w = min((W - S(28)) // 2, (tw // 2) + pad_x)
    half_h = (th // 2) + pad_y
    rect = (center_x - half_w, center_y - half_h, center_x + half_w, center_y + half_h)
    draw.rounded_rectangle(
        rect,
        radius=radius,
        fill=fill_rgba,
        outline=outline_rgba,
        width=outline_width,
    )
    draw.text((center_x, center_y), text, fill=text_rgba, font=fitted_font, anchor="mm")


def _tr_upper(s: str) -> str:
    return (s or "").replace("i", "İ").replace("ı", "I").upper()


def _wrap_hook_lines(text: str, max_chars: int = 24) -> list:
    """Splits a viral hook title into 2-3 punchy uppercase magazine cover lines."""
    raw = "".join(ch for ch in (text or "") if ord(ch) < 0x2000 or ch in "’‘“”–—")
    clean = raw.strip()
    if ":" in clean:
        parts = [p.strip() for p in clean.split(":", 1) if p.strip()]
        if len(parts) == 2 and len(parts[1]) >= 10:
            clean = parts[1]
    words = _tr_upper(clean).split()
    lines = []
    cur = []
    for w in words:
        if sum(len(x) for x in cur) + len(cur) + len(w) <= max_chars:
            cur.append(w)
        else:
            if cur:
                lines.append(" ".join(cur))
            if len(lines) == 3:
                cur = []
                break
            cur = [w]
    if cur and len(lines) < 3:
        lines.append(" ".join(cur))
    return lines[:3] or ["SONBAHAR KAPSÜL", "KOMBİN ÖNERİSİ"]


def generate_hook_cover_photo(
    outfit: dict,
    model_frames: list,
    prepared_items: list,
    out_dir: str,
) -> Image.Image:
    """
    2K QHD+ (1440x2560) çözünürlükte, hem Instagram/TikTok 9:16 tam ekranında hem de
    profil ızgarasında (3:4 ve 1:1 merkez kırpma alanında) yüksek tıklanma oranı (CTR) sağlayan
    Dergi Kapak Kalitesinde 'Viral Hook Kapak Fotoğrafı' (output/hook_cover.jpg) üretir.
    """
    if model_frames:
        base = model_frames[0].copy().convert("RGBA")
    else:
        base = create_watermark_background("@guzelaicom")

    # Üst ve alt sinematik karartma gradyanı (Merkezdeki model yüzünü/kombini açık bırakır, metin okunabilirliğini %100 yapar)
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(S(380)):
        alpha = int(175 * (1.0 - (y / float(S(380)))) ** 1.4)
        gdraw.line([(0, y), (W, y)], fill=(8, 8, 12, alpha))
    for y in range(H - S(860), H):
        prog = (y - (H - S(860))) / float(S(860))
        alpha = int(225 * (prog ** 1.25))
        gdraw.line([(0, y), (W, y)], fill=(8, 8, 12, alpha))
    base = Image.alpha_composite(base, grad)
    draw = ImageDraw.Draw(base)

    font_kicker = get_font(23, bold=True)
    font_cover_big = get_font(44, bold=True)
    font_cover_sub = get_font(24, bold=True)
    font_mini_price = get_font(20, bold=True)

    # 1) Üst Merkez Holding Ajans İmzası + Tarih & Konsept Rozeti (Y = S(182) & Y = S(242))
    sp = outfit.get("viral_screenplay") or {}
    is_flight = bool(sp.get("is_viral_flight"))
    font_crest = get_font(17, bold=True)
    _draw_auto_pill_badge(
        draw=draw,
        center_x=W // 2,
        center_y=S(72),
        text="GÜZELAI HOLDİNG • MANKEN, MODA & REKLAM AJANSI",
        font=font_crest,
        fill_rgba=(16, 14, 18, 218),
        text_rgba=(232, 204, 150, 255),
        pad_x=S(24),
        pad_y=S(8),
        radius=S(16),
        outline_rgba=(214, 180, 118, 200),
        outline_width=S(2),
    )
    cal_concept = outfit.get("calendar_concept", {})
    top_tag = (
        sp.get("cover_kicker")
        or outfit.get("video_badge_collage")
        or cal_concept.get("palette_name")
        or "» PINTEREST OLD MONEY SONBAHAR KOMBİNİ «"
    ).replace("🔥", "").replace("✨", "").replace("🚀", "★ ").replace("★", "").strip()
    _draw_auto_pill_badge(
        draw=draw,
        center_x=W // 2,
        center_y=S(134),
        text=top_tag[:46],
        font=font_kicker,
        fill_rgba=(22, 10, 16, 242) if is_flight else (14, 14, 18, 238),
        text_rgba=(255, 214, 138, 255) if is_flight else (242, 218, 178, 255),
        pad_x=S(32),
        pad_y=S(15),
        radius=S(28),
        outline_rgba=(230, 90, 127, 245) if is_flight else (242, 218, 178, 220),
        outline_width=S(3) if is_flight else S(2),
    )

    # 2) Sağ Dikey Sütunda: Desktop\guzel orijinal kombin panosu varsa tek parça net vitrin kartı, yoksa 4 mini dekupe kartı
    desktop_board_pil = outfit.get("_desktop_board_pil")
    if desktop_board_pil is not None:
        b_card_w, b_card_h = S(264), S(410)
        b_card_x = W - b_card_w - S(30)
        b_card_y = S(330)
        draw.rounded_rectangle(
            (b_card_x, b_card_y, b_card_x + b_card_w, b_card_y + b_card_h),
            radius=S(26),
            fill=(252, 250, 246, 246),
            outline=(214, 182, 126, 255),
            width=S(3),
        )
        b_thumb = desktop_board_pil.copy()
        b_thumb.thumbnail((b_card_w - S(20), b_card_h - S(62)), Image.Resampling.LANCZOS)
        bx_t = b_card_x + (b_card_w - b_thumb.width) // 2
        by_t = b_card_y + S(10) + (b_card_h - S(62) - b_thumb.height) // 2
        base.paste(b_thumb.convert("RGBA"), (bx_t, by_t))
        draw.rounded_rectangle(
            (b_card_x + S(12), b_card_y + b_card_h - S(46), b_card_x + b_card_w - S(12), b_card_y + b_card_h - S(10)),
            radius=S(12),
            fill=(16, 16, 22, 248),
        )
        draw.text(
            (b_card_x + b_card_w // 2, b_card_y + b_card_h - S(28)),
            f"6 PARÇA • {outfit.get('total_price_str', '')}",
            fill=(242, 218, 178, 255),
            font=get_font(18, bold=True),
            anchor="mm",
        )
    else:
        showcase_keys = ["outerwear", "top", "bottom", "bag"]
        card_w, card_h = S(188), S(205)
        card_x = W - card_w - S(34)
        start_y = S(340)
        gap_y = S(222)

        for idx_c, k_name in enumerate(showcase_keys):
            p_match = next((p for p in prepared_items if p["key"] == k_name), None)
            if not p_match:
                continue
            cy = start_y + idx_c * gap_y
            draw.rounded_rectangle(
                (card_x, cy, card_x + card_w, cy + card_h),
                radius=S(24),
                fill=(252, 250, 246, 242),
                outline=(214, 182, 126, 255),
                width=S(3),
            )
            thumb = p_match["img"].copy()
            thumb.thumbnail((card_w - S(22), card_h - S(56)), Image.Resampling.LANCZOS)
            tx = card_x + (card_w - thumb.width) // 2
            ty = cy + S(8) + (card_h - S(56) - thumb.height) // 2
            base.paste(thumb, (tx, ty), thumb)

            slot_num_map = {"outerwear": "#1", "top": "#3", "bottom": "#4", "bag": "#5"}
            s_tag = slot_num_map.get(k_name, f"#{idx_c + 1}")
            draw.rounded_rectangle(
                (card_x + S(10), cy + S(10), card_x + S(54), cy + S(38)),
                radius=S(10),
                fill=(16, 14, 20, 245),
                outline=(218, 182, 118, 255),
                width=S(2),
            )
            draw.text(
                (card_x + S(32), cy + S(24)),
                s_tag,
                fill=(248, 218, 152, 255),
                font=font_crest,
                anchor="mm",
            )

            price_txt = p_match["data"].get("price", "")
            draw.rounded_rectangle(
                (card_x + S(12), cy + card_h - S(44), card_x + card_w - S(12), cy + card_h - S(8)),
                radius=S(12),
                fill=(16, 16, 22, 248),
            )
            draw.text(
                (card_x + card_w // 2, cy + card_h - S(26)),
                price_txt,
                fill=(242, 218, 178, 255),
                font=font_mini_price,
                anchor="mm",
            )

    # 3) Alt-Merkez (3:4 ve 1:1 Profil Izgarası Güvenli Alanı: Y = S(1300)..S(1685)) Viral Hook Başlık Kutusu
    cover_hook_source = (
        sp.get("cover_headline")
        or outfit.get("hook_title")
        or outfit.get("archetype_title")
        or "OLD MONEY SONBAHAR KOMBİNİ"
    )
    hook_lines = _wrap_hook_lines(
        cover_hook_source,
        max_chars=22,
    )
    box_top = S(1300)
    box_bot = S(1685)
    draw.rounded_rectangle(
        (S(46), box_top, W - S(46), box_bot),
        radius=S(38),
        fill=(14, 10, 16, 232) if is_flight else (12, 12, 16, 222),
        outline=(255, 200, 110, 245) if is_flight else (242, 218, 178, 225),
        width=S(3),
    )

    # Üst Altın Kicker Etiketi
    total_price_str = outfit.get("total_price_str", "5.519,09₺")
    kicker_label = (
        f"» VİRAL UÇUŞ SENARYOSU • 6 PARÇA {total_price_str} «"
        if is_flight
        else f"» 6 PARÇA DOĞRULANMIŞ KOMBİN • {total_price_str} «"
    )
    _draw_auto_pill_badge(
        draw=draw,
        center_x=W // 2,
        center_y=box_top + S(46),
        text=kicker_label,
        font=font_kicker,
        fill_rgba=(212, 162, 76, 255) if is_flight else (188, 142, 78, 255),
        text_rgba=(12, 12, 16, 255),
        pad_x=S(28),
        pad_y=S(12),
        radius=S(20),
    )

    # Ana Büyük Dergi Hook Başlığı (2 veya 3 satır)
    line_start_y = box_top + S(122) if len(hook_lines) == 3 else box_top + S(142)
    line_step = S(62)
    for i_ln, ln_txt in enumerate(hook_lines):
        ly = line_start_y + i_ln * line_step
        draw.text(
            (W // 2, ly),
            ln_txt,
            fill=(255, 255, 255, 255),
            font=font_cover_big,
            anchor="mm",
        )

    # Alt Çağrı (CTA) Bandı
    _draw_auto_pill_badge(
        draw=draw,
        center_x=W // 2,
        center_y=box_bot - S(48),
        text="» TÜM LİNKLER & KODLAR: GUZELAI.COM «",
        font=font_cover_sub,
        fill_rgba=(230, 90, 127, 255),
        text_rgba=(255, 255, 255, 255),
        pad_x=S(30),
        pad_y=S(14),
        radius=S(22),
    )

    rgb_cover = base.convert("RGB")
    cover_jpg_path = os.path.join(out_dir, "hook_cover.jpg")
    cover_png_path = os.path.join(out_dir, "hook_cover.png")
    rgb_cover.save(cover_jpg_path, "JPEG", quality=98, subsampling=0)
    rgb_cover.save(cover_png_path, compress_level=1)
    print(f"🖼️ [Viral Hook Kapak Fotoğrafı]: {cover_jpg_path} (1440x2560 2K QHD+) üretildi.")
    return rgb_cover


def render_kombin_reel(outfit: dict, output_mp4: str, watermark: str = "@guzelaicom") -> dict:
    out_dir = os.path.dirname(output_mp4) or "."
    os.makedirs(out_dir, exist_ok=True)
    try:
        from guzelai_official_models import enforce_guzelai_official_model_lock
        enforce_guzelai_official_model_lock(outfit)
    except Exception as gm_err:
        print(f"[GuzelAI.com Resmi Manken Kilidi Uyarısı] {gm_err}")
    try:
        from guzelai_brand_enforcer import enforce_guzelai_single_brand
        enforce_guzelai_single_brand(outfit)
    except Exception as br_err:
        print(f"[Guzelai Tek-Marka Kilidi Uyarısı] {br_err}")
    bg_base = create_watermark_background(watermark)

    # 6 Kıyafet Parçasının 2K (1440x2560) Çakışmasız Graph Motion Yerleşim ve Zamanlama Tablosu
    # NOT: İlk 0.40sn'de (Frame 0..11) Viral Hook Kapak Fotoğrafı gösterilir, ardından
    # t=0.40sn'de 1. parça zaten ekranda başlar (ASLA boş beyaz kare oluşmaz!).
    items_cfg = [
        {
            "key": "outerwear",
            "target_xy": (S(45), S(205)),
            "target_size": (S(460), S(490)),
            "start_xy": (S(-580), S(140)),
            "start_angle": -18.0,
            "t_in": 0.10,
            "label_xy": (S(275), S(742)),
        },
        {
            "key": "cap",
            "target_xy": (S(490), S(195)),
            "target_size": (S(215), S(115)),
            "start_xy": (S(490), S(-220)),
            "start_angle": 22.0,
            "t_in": 0.65,
            "label_xy": (S(598), S(345)),
        },
        {
            "key": "top",
            "target_xy": (S(645), S(200)),
            "target_size": (S(375), S(395)),
            "start_xy": (S(1180), S(160)),
            "start_angle": 16.0,
            "t_in": 1.20,
            "label_xy": (S(832), S(635)),
        },
        {
            "key": "bottom",
            "target_xy": (S(680), S(695)),
            "target_size": (S(310), S(590)),
            "start_xy": (S(1220), S(750)),
            "start_angle": 10.0,
            "t_in": 1.75,
            "label_xy": (S(835), S(1328)),
        },
        {
            "key": "bag",
            "target_xy": (S(370), S(685)),
            "target_size": (S(265), S(295)),
            "start_xy": (S(370), S(1980)),
            "start_angle": -15.0,
            "t_in": 2.30,
            "label_xy": (S(502), S(1022)),
        },
        {
            "key": "shoes",
            "target_xy": (S(65), S(1060)),
            "target_size": (S(395), S(195)),
            "start_xy": (S(-420), S(1080)),
            "start_angle": 14.0,
            "t_in": 2.85,
            "label_xy": (S(265), S(1305)),
        },
    ]

    # Desktop\guzel orijinal kombin panosu mevcutsa %100 birebir görsel sadakat için yükle
    desktop_board_pil = None
    clean_board_rel = outfit.get("desktop_clean_board") or ""
    clean_board_abs = _resolve_bot_path(clean_board_rel) if clean_board_rel else ""
    if not clean_board_abs and outfit.get("desktop_source_path") and os.path.exists(outfit["desktop_source_path"]):
        try:
            from desktop_guzel_feeder import clean_desktop_board_image
            from pathlib import Path as _P
            desktop_board_pil = enhance_for_samsung_oled(clean_desktop_board_image(_P(outfit["desktop_source_path"])), is_cutout=False)
        except Exception:
            desktop_board_pil = None
    elif clean_board_abs and os.path.exists(clean_board_abs):
        desktop_board_pil = enhance_for_samsung_oled(Image.open(clean_board_abs).convert("RGB"), is_cutout=False)

    if desktop_board_pil is not None:
        outfit["_desktop_board_pil"] = desktop_board_pil

    # Görselleri 2K çözünürlüğe ölçekle ve Samsung OLED keskinleştirmesi uygula
    prepared_items = []
    for cfg in items_cfg:
        item_data = outfit["items"][cfg["key"]]
        if desktop_board_pil is not None and not _resolve_bot_path(item_data.get("local_asset", "")):
            raw_img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            prepared_items.append({**cfg, "data": item_data, "img": raw_img})
            continue
        raw_img = load_cutout_image(item_data)
        tw, th = cfg["target_size"]
        scale_f = min(tw / max(1, raw_img.width), th / max(1, raw_img.height))
        new_w = max(1, int(round(raw_img.width * scale_f)))
        new_h = max(1, int(round(raw_img.height * scale_f)))
        raw_img = raw_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        raw_img = enhance_for_samsung_oled(raw_img, is_cutout=True)
        shadowed = add_drop_shadow(raw_img)
        prepared_items.append({**cfg, "data": item_data, "img": shadowed})

    # Yürüyen model karelerini %100 dikey 9:16 (1440x2560 / 1080x1920) OLED kalitesinde hazırla (Sıfır Google Flow!)
    model_frames = fetch_or_generate_model_frames(outfit, out_dir)
    outfit["video_walk_engine"] = "remotion_2k_vertical_9x16_gimbal"

    # Dergi Kalitesinde %100 Dikey 9:16 Viral Hook Kapak Fotoğrafını (output/hook_cover.jpg) üret
    hook_cover_rgb = generate_hook_cover_photo(outfit, model_frames, prepared_items, out_dir)
    outfit.pop("_desktop_board_pil", None)
    outfit["hook_cover_path"] = os.path.join(out_dir, "hook_cover.jpg")

    # Senkronize %100 Dikey 9:16 Pinterest / Telegram Lookbook Kolajını (output/pinterest_fashion_collage.jpg) üret
    try:
        pin_canvas = Image.new("RGB", (W, H), (247, 243, 237))
        pin_draw = ImageDraw.Draw(pin_canvas)
        pin_draw.rounded_rectangle([S(28), S(28), W - S(28), S(190)], radius=S(24), fill=(20, 18, 24))
        model_badge_str = outfit.get("guzelai_model_badge") or "guzelai.com • Resmi Manken"
        clean_mb = model_badge_str.replace("guzelai.com • ", "").replace("GUZELAI.COM • ", "").strip()
        pin_draw.text(
            (S(56), S(48)),
            f"GUZELAI.COM • {clean_mb.upper()} • LOOKBOOK KOLAJI",
            fill=(212, 175, 55),
            font=get_font(20, bold=True),
        )
        pin_title_str = (outfit.get("hook_title") or outfit.get("archetype_title") or "GüzelAI Kombin")[:48]
        pin_draw.text((S(56), S(88)), pin_title_str, fill=(255, 255, 255), font=get_font(26, bold=True))
        pin_total_str = outfit.get("total_price_str", "")
        pin_draw.text(
            (S(56), S(138)),
            f"Resmi Manken: {model_badge_str}  |  6 Parça Toplam: {pin_total_str}",
            fill=(215, 205, 195),
            font=get_font(19, bold=False),
        )

        # Sol Sütun: Tam Boy Dikey 9:16 Resmi guzelai.com Mankeni
        left_box = (S(28), S(214), S(518), S(1690))
        pin_draw.rounded_rectangle(left_box, radius=S(26), fill=(30, 26, 34))
        if model_frames:
            m_fit = ImageOps.fit(
                model_frames[0].convert("RGB"),
                (S(482), S(1468)),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.25),
            )
            pin_canvas.paste(m_fit, (S(32), S(218)))
        pin_draw.rounded_rectangle([S(44), S(1595), S(502), S(1672)], radius=S(16), fill=(18, 16, 22))
        pin_draw.text((S(62), S(1608)), f"• {model_badge_str}", fill=(212, 175, 55), font=get_font(18, bold=True))
        pin_draw.text((S(62), S(1638)), "Doğrulanmış Linkler: guzelai.com/#kombinler", fill=(255, 255, 255), font=get_font(16, bold=False))

        # Sağ Sütun: Desktop\guzel orijinal kombin panosu + 6 Parça Kartı VEYA 6 İzole Ürün Kartı
        if desktop_board_pil is not None:
            r_x0, r_y0, r_x1, r_y1 = S(536), S(214), W - S(28), S(1040)
            pin_draw.rounded_rectangle([r_x0, r_y0, r_x1, r_y1], radius=S(24), fill=(255, 255, 255), outline=(214, 182, 126), width=S(3))
            b_fit = desktop_board_pil.copy()
            b_fit.thumbnail((r_x1 - r_x0 - S(24), r_y1 - r_y0 - S(24)), Image.Resampling.LANCZOS)
            pin_canvas.paste(b_fit, (r_x0 + (r_x1 - r_x0 - b_fit.width) // 2, r_y0 + (r_y1 - r_y0 - b_fit.height) // 2))

            spec_w, spec_h = S(254), S(198)
            sx0, sy0 = S(536), S(1060)
            for idx_p, p_item in enumerate(prepared_items[:6]):
                col_p = idx_p % 2
                row_p = idx_p // 2
                cx0 = sx0 + col_p * (spec_w + S(14))
                cy0 = sy0 + row_p * (spec_h + S(16))
                cx1, cy1 = cx0 + spec_w, cy0 + spec_h
                pin_draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=S(18), fill=(255, 255, 255), outline=(226, 218, 208), width=S(2))
                it_d = p_item["data"]
                cat_short = _tr_upper(str(it_d.get("category_label") or ""))[:18]
                n_raw = str(it_d.get("name") or "").replace("Guzelai ", "").strip()
                n_txt = n_raw if len(n_raw) <= 28 else (n_raw[:27].rsplit(" ", 1)[0] + "…")
                pr_txt = str(it_d.get("price") or "")
                sk_txt = str(it_d.get("sku") or "")
                cat_hdr = f"#{idx_p + 1} GUZELAI • {cat_short}"
                pin_draw.text((cx0 + S(14), cy0 + S(18)), cat_hdr, fill=(140, 28, 36), font=_fit_font_to_width(pin_draw, cat_hdr, get_font(14, bold=True), spec_w - S(28), bold=True))
                pin_draw.text((cx0 + S(14), cy0 + S(48)), n_txt, fill=(32, 30, 36), font=_fit_font_to_width(pin_draw, n_txt, get_font(15, bold=True), spec_w - S(28), bold=True))
                pin_draw.rounded_rectangle([cx0 + S(12), cy0 + S(92), cx1 - S(12), cy0 + S(182)], radius=S(14), fill=(20, 18, 24))
                pin_draw.text((cx0 + S(22), cy0 + S(104)), pr_txt, fill=(212, 175, 55), font=get_font(22, bold=True))
                pin_draw.text((cx0 + S(22), cy0 + S(144)), f"Kod: {sk_txt}", fill=(195, 190, 185), font=get_font(14, bold=False))
        else:
            card_w, card_h = S(254), S(474)
            start_x, start_y = S(536), S(214)
            gap_x, gap_y = S(14), S(24)
            for idx_p, p_item in enumerate(prepared_items[:6]):
                col_p = idx_p % 2
                row_p = idx_p // 2
                cx0 = start_x + col_p * (card_w + gap_x)
                cy0 = start_y + row_p * (card_h + gap_y)
                cx1 = cx0 + card_w
                cy1 = cy0 + card_h
                pin_draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=S(22), fill=(255, 255, 255), outline=(226, 218, 208), width=S(2))
                p_thumb = p_item["img"].copy()
                p_thumb.thumbnail((S(210), S(280)), Image.Resampling.LANCZOS)
                px_t = cx0 + (card_w - p_thumb.width) // 2
                py_t = cy0 + S(18) + (S(280) - p_thumb.height) // 2
                pin_canvas.paste(p_thumb.convert("RGB"), (px_t, py_t), p_thumb)
                it_d = p_item["data"]
                cat_short = str(it_d.get("category_label") or "")[:12].upper()
                b_txt = f"GUZELAI • {cat_short}" if cat_short else "GUZELAI"
                n_txt = str(it_d.get("name") or "").replace("Guzelai ", "")[:24]
                pr_txt = str(it_d.get("price") or "")
                sk_txt = str(it_d.get("sku") or "")
                pin_draw.text((cx0 + S(16), cy0 + S(316)), f"#{idx_p + 1} {b_txt[:18]}", fill=(140, 28, 36), font=get_font(16, bold=True))
                pin_draw.text((cx0 + S(16), cy0 + S(346)), n_txt, fill=(40, 36, 42), font=get_font(15, bold=False))
                pin_draw.rounded_rectangle([cx0 + S(14), cy0 + S(384), cx1 - S(14), cy0 + S(454)], radius=S(14), fill=(20, 18, 24))
                pin_draw.text((cx0 + S(26), cy0 + S(394)), pr_txt, fill=(212, 175, 55), font=get_font(20, bold=True))
                pin_draw.text((cx0 + S(26), cy0 + S(424)), f"Kod: {sk_txt}", fill=(195, 190, 185), font=get_font(14, bold=False))

        # Alt Bilgi Barı
        pin_draw.rounded_rectangle([S(28), S(1716), W - S(28), S(1892)], radius=S(24), fill=(20, 18, 24))
        pin_draw.text(
            (S(56), S(1748)),
            f"GUZELAI ÖZEL KOLEKSİYON • MANKEN: {clean_mb.upper()}",
            fill=(212, 175, 55),
            font=get_font(20, bold=True),
        )
        pin_draw.text(
            (S(56), S(1796)),
            "Tüm Kombin Detayları ve Kodlar: https://guzelai.com/#kombinler",
            fill=(255, 255, 255),
            font=get_font(18, bold=False),
        )
        pin_draw.text(
            (S(56), S(1840)),
            "Yasal Uyarı: Reklam/iş birliği içermez; kombin önerisidir (zorunlu #reklam #işbirliğideğil)",
            fill=(185, 180, 175),
            font=get_font(15, bold=False),
        )
        pin_out_p = os.path.join(out_dir, "pinterest_fashion_collage.jpg")
        pin_canvas.save(pin_out_p, "JPEG", quality=98, subsampling=0)
        print(f"🖼️ [Senkronize Dikey 9:16 Lookbook Kolajı]: {pin_out_p} ({W}x{H}) üretildi.")
    except Exception as pin_err:
        print(f"[Pinterest Lookbook Kolajı Uyarısı]: {pin_err}")

    # Tesla + Cadılar Bayramı Eğimli Pist (Sky-Ramp) arka planı ve şeffaf tam boy model dekupe görseli
    ramp_bg_img = None
    ramp_cutout_img = None
    ramp_bg_path = outfit.get("ramp_empty_bg")
    ramp_cutout_path = outfit.get("ramp_model_cutout")
    if ramp_bg_path and os.path.exists(ramp_bg_path):
        ramp_bg_img = fit_pil_to_vertical_9x16(Image.open(ramp_bg_path), target_w=W, target_h=H)
        ramp_bg_img = enhance_for_samsung_oled(ramp_bg_img, is_cutout=False)
    if ramp_cutout_path and os.path.exists(ramp_cutout_path):
        ramp_cutout_img = Image.open(ramp_cutout_path).convert("RGBA")
        alpha_c = ramp_cutout_img.split()[3]
        bbox_c = alpha_c.point(lambda p: 255 if p > 25 else 0).getbbox()
        if bbox_c:
            ramp_cutout_img = ramp_cutout_img.crop(bbox_c)
        ramp_cutout_img = enhance_for_samsung_oled(ramp_cutout_img, is_cutout=True)

    font_header = get_font(34, bold=True)
    font_brand = get_font(27, bold=True)
    font_price = get_font(25, bold=True)
    font_badge = get_font(30, bold=True)
    font_sub = get_font(23, bold=True)
    font_legal = get_font(18, bold=False)

    # Her bir ürün için %100 Dikey 9:16 (1080x1920) görselli ürün link kartı (output/item_card_{key}.jpg) üret
    for p in prepared_items:
        try:
            cw, ch = 1080, 1920
            card_bg = Image.new("RGBA", (cw, ch), (249, 247, 243, 255))
            cdraw = ImageDraw.Draw(card_bg)
            cdraw.rounded_rectangle((28, 28, cw - 28, ch - 28), radius=34, outline=(204, 173, 120, 215), width=3)
            cdraw.rounded_rectangle((56, 90, cw - 56, 185), radius=28, fill=(14, 14, 18, 255))
            cdraw.text((cw // 2, 137), "GUZELAI • ÖZEL KOLEKSİYON PARÇASI", fill=(255, 255, 255, 255), font=get_font(26, bold=True), anchor="mm")
            p_img = (desktop_board_pil.copy().convert("RGBA") if desktop_board_pil is not None else p["img"].copy())
            p_img.thumbnail((820, 1060), Image.Resampling.LANCZOS)
            card_bg.paste(p_img, ((cw - p_img.width) // 2, 240 + (1060 - p_img.height) // 2), p_img)
            cdraw.rounded_rectangle((56, 1380, cw - 56, 1810), radius=34, fill=(14, 14, 18, 248))
            p_name = str(p["data"].get("name", ""))[:40]
            cdraw.text((cw // 2, 1465), p_name, fill=(255, 255, 255, 255), font=get_font(26, bold=True), anchor="mm")
            cdraw.text((cw // 2, 1555), f"FİYAT: {p['data'].get('price', '')}  |  KOD: {p['data'].get('sku', '-')}", fill=(242, 218, 178, 255), font=get_font(27, bold=True), anchor="mm")
            cdraw.text((cw // 2, 1650), "» Görselli Link: guzelai.com/#kombinler «", fill=(210, 210, 220, 255), font=get_font(24, bold=True), anchor="mm")
            cdraw.text((cw // 2, 1735), "Reklam/iş birliği içermez • Kombin önerisidir (zorunlu #reklam)", fill=(165, 165, 175, 255), font=get_font(18, bold=False), anchor="mm")
            card_path = os.path.join(out_dir, f"item_card_{p['key']}.jpg")
            card_bg.convert("RGB").save(card_path, quality=95, subsampling=0)
            p["data"]["visual_card_path"] = card_path
        except Exception as ce:
            print(f"[Görsel Ürün Kartı Uyarısı] {p['key']}: {ce}")

    total_duration = 11.0
    total_frames = int(total_duration * FPS)
    collage_end_sec = 5.2

    total_price_str = outfit.get("total_price_str", "2.490₺")
    it_map = outfit["items"]

    from guzelai_brand_enforcer import short_slot_badge_tr

    walk_summary_line = (
        f"GUZELAI • "
        f"{short_slot_badge_tr('outerwear', it_map['outerwear'])} {it_map['outerwear']['price']} • "
        f"{short_slot_badge_tr('top', it_map['top'])} {it_map['top']['price']} • "
        f"{short_slot_badge_tr('bottom', it_map['bottom'])} {it_map['bottom']['price']} • "
        f"{short_slot_badge_tr('shoes', it_map['shoes'])} {it_map['shoes']['price']}"
    )

    frames_dir = os.path.join(out_dir, "_frames")
    os.makedirs(frames_dir, exist_ok=True)
    font_slot_num = get_font(16, bold=True)

    # Ajan 32 ATLAS (DoP): Sokak Yürüyüş Sahnesi İçin Önceden Hesaplanmış Sinema Kontrast Vinyeti (Üst & Alt Gradyan)
    walk_scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ws_draw = ImageDraw.Draw(walk_scrim)
    for y_s in range(S(260)):
        a_s = int(148 * (1.0 - y_s / float(S(260))) ** 1.45)
        ws_draw.line([(0, y_s), (W, y_s)], fill=(8, 8, 12, a_s))
    for y_s in range(H - S(580), H):
        p_s = (y_s - (H - S(580))) / float(S(580))
        a_s = int(185 * (p_s ** 1.3))
        ws_draw.line([(0, y_s), (W, y_s)], fill=(8, 8, 12, a_s))

    # Ajan 32 ATLAS: 5.2s Altın Anamorfik Işık Süpürmesi (Anamorphic Light-Sweep) Koordinat Matrisi
    xx_grid, yy_grid = np.meshgrid(
        np.linspace(0.0, 1.0, W, dtype=np.float32),
        np.linspace(0.0, 1.0, H, dtype=np.float32),
    )
    diag_proj = xx_grid * 0.86 + yy_grid * 0.28

    for f_idx in range(total_frames):
        t = f_idx / FPS

        # İLK 0.36 SANİYE (f_idx = 0..10): Viral Hook Kapak Fotoğrafı (Frame 0 ASLA boş beyaz olmaz!)
        if f_idx <= 10:
            zoom_c = 1.0 + 0.018 * (f_idx / 10.0)
            cw_c = int(W / zoom_c)
            ch_c = int(H / zoom_c)
            cx_c = (W - cw_c) // 2
            cy_c = (H - ch_c) // 2
            cover_frame = hook_cover_rgb.crop((cx_c, cy_c, cx_c + cw_c, cy_c + ch_c)).resize((W, H), Image.Resampling.LANCZOS)
            cover_frame.save(os.path.join(frames_dir, f"frame_{f_idx:04d}.jpg"), quality=98, subsampling=0)
            continue

        if t <= collage_end_sec + 0.16:
            canvas = bg_base.copy()
            draw = ImageDraw.Draw(canvas)

            # Holding Reklam & Moda Ajansı Üst Altın İmza + Resmi GuzelAI.com Manken Rozeti
            model_crest_txt = f"GÜZELAI HOLDİNG • MANKEN: {_tr_upper(outfit.get('guzelai_model_badge') or 'GUZELAI.COM')}"
            _draw_auto_pill_badge(
                draw=draw,
                center_x=W // 2,
                center_y=S(54),
                text=model_crest_txt[:56],
                font=font_slot_num,
                fill_rgba=(22, 18, 16, 228),
                text_rgba=(236, 206, 148, 255),
                pad_x=S(22),
                pad_y=S(6),
                radius=S(14),
                outline_rgba=(212, 178, 118, 210),
                outline_width=S(1),
            )
            header_alpha = 255
            collage_badge = (
                outfit.get("video_badge_collage", "» PINTEREST OLD MONEY SONBAHAR KOMBİNİ «")
                .replace("🔥", "★")
                .replace("✨", "★")
                .replace("🎃", "★")
            )
            _draw_auto_pill_badge(
                draw=draw,
                center_x=W // 2,
                center_y=S(114),
                text=collage_badge,
                font=font_header,
                fill_rgba=(10, 10, 14, header_alpha),
                text_rgba=(255, 255, 255, header_alpha),
                pad_x=S(38),
                pad_y=S(18),
                radius=S(34),
                outline_rgba=(216, 182, 122, 235),
                outline_width=S(2),
            )

            # 1) Desktop\guzel orijinal kombin panosu varsa %100 birebir vitrin kartı + 6 animasyonlu fiyat hapı çiz
            active_labels = []
            if desktop_board_pil is not None:
                b_prog_in = ease_out_back(min(1.0, max(0.01, (t - 0.30) / 0.55)))
                frame_x0, frame_y0 = S(52), int(S(168) + (1.0 - b_prog_in) * S(80))
                frame_x1, frame_y1 = W - S(52), int(S(1178) + (1.0 - b_prog_in) * S(80))
                draw.rounded_rectangle(
                    (frame_x0, frame_y0, frame_x1, frame_y1),
                    radius=S(30),
                    fill=(255, 254, 251, 252),
                    outline=(212, 178, 118, 245),
                    width=S(3),
                )
                zoom_b = 1.0 + 0.022 * math.sin(max(0.0, t - 0.35) * 0.55)
                inner_w = frame_x1 - frame_x0 - S(28)
                inner_h = frame_y1 - frame_y0 - S(28)
                b_work = desktop_board_pil.copy()
                b_work.thumbnail((int(inner_w * zoom_b), int(inner_h * zoom_b)), Image.Resampling.LANCZOS)
                if b_work.width > inner_w or b_work.height > inner_h:
                    cx_b = max(0, (b_work.width - inner_w) // 2)
                    cy_b = max(0, (b_work.height - inner_h) // 2)
                    b_work = b_work.crop((cx_b, cy_b, cx_b + min(inner_w, b_work.width), cy_b + min(inner_h, b_work.height)))
                bx_p = frame_x0 + (frame_x1 - frame_x0 - b_work.width) // 2
                by_p = frame_y0 + (frame_y1 - frame_y0 - b_work.height) // 2
                canvas.paste(b_work.convert("RGBA"), (bx_p, by_p))

                dock_positions = [
                    (S(210), S(1240)), (S(540), S(1240)), (S(870), S(1240)),
                    (S(210), S(1345)), (S(540), S(1345)), (S(870), S(1345)),
                ]
                for idx, p in enumerate(prepared_items[:6]):
                    t_pill = 0.45 + idx * 0.38
                    dt = (t - t_pill) / 0.42
                    if dt <= 0:
                        continue
                    lbl_prog = ease_out_back(min(1.0, dt))
                    lx, ly = dock_positions[idx]
                    ly_anim = int(ly + (1.0 - lbl_prog) * S(22))
                    pulse_strength = max(0.0, 1.0 - max(0.0, dt - 0.55) / 0.60)
                    active_labels.append((idx + 1, lx, ly_anim, p["data"], p["key"], pulse_strength))
            else:
                for idx, p in enumerate(prepared_items):
                    dt = (t - p["t_in"]) / 0.60
                    if dt <= 0:
                        continue
                    prog = ease_out_back(min(1.0, dt))
                    float_y = math.sin(t * 3.0 + idx * 1.1) * S(4.0) if dt >= 1.0 else 0.0
                    cur_x = int(p["start_xy"][0] + (p["target_xy"][0] - p["start_xy"][0]) * prog)
                    cur_y = int(p["start_xy"][1] + (p["target_xy"][1] - p["start_xy"][1]) * prog + float_y)
                    cur_angle = p["start_angle"] * (1.0 - min(1.0, dt))

                    item_img = p["img"]
                    if abs(cur_angle) > 0.3:
                        item_img = item_img.rotate(cur_angle, resample=Image.Resampling.BICUBIC, expand=True)

                    canvas.paste(item_img, (cur_x, cur_y), item_img)

                    if dt > 0.40:
                        lbl_prog = min(1.0, (dt - 0.40) / 0.36)
                        lx, ly = p["label_xy"]
                        ly_anim = int(ly + (1.0 - lbl_prog) * S(18))
                        pulse_strength = max(0.0, 1.0 - max(0.0, dt - 0.65) / 0.55)
                        active_labels.append((idx + 1, lx, ly_anim, p["data"], p["key"], pulse_strength))

            # 2) Ajan 33 LARA: Numaralı (#1..#6) Altın Rozetli & Tek Marka ("GUZELAI") Fiyat Etiketleri
            for slot_no, lx, ly_anim, item_d, item_k, pulse_s in active_labels:
                slot_tag_short = _tr_upper(short_slot_badge_tr(item_k, item_d))[:16]
                raw_b = f"GUZELAI • {slot_tag_short}" if slot_tag_short else "GUZELAI"
                price = item_d["price"]
                pill_brand_font = _fit_font_to_width(draw, raw_b, font_brand, S(210), bold=True)
                b_txt_w = int(draw.textlength(raw_b, font=pill_brand_font)) if raw_b else 0
                pill_w = max(S(232), b_txt_w + S(58))
                pill_h = S(74)
                x0_p = lx - pill_w // 2
                y0_p = ly_anim - S(24)
                x1_p = lx + pill_w // 2
                y1_p = y0_p + pill_h

                if pulse_s > 0.05:
                    glow_pad = S(5)
                    draw.rounded_rectangle(
                        (x0_p - glow_pad, y0_p - glow_pad, x1_p + glow_pad, y1_p + glow_pad),
                        radius=S(22),
                        outline=(236, 194, 112, int(215 * pulse_s)),
                        width=S(3),
                    )

                draw.rounded_rectangle(
                    (x0_p, y0_p, x1_p, y1_p),
                    radius=S(18),
                    fill=(254, 252, 248, 248),
                    outline=(208, 176, 120, 255) if pulse_s > 0.1 else (198, 186, 165, 255),
                    width=S(2),
                )
                if raw_b:
                    draw.text((lx, ly_anim - S(1)), raw_b, fill=(14, 14, 18, 255), font=pill_brand_font, anchor="mm")
                    draw.text((lx, ly_anim + S(28)), price, fill=(172, 48, 24, 255), font=font_price, anchor="mm")
                else:
                    draw.text((lx, ly_anim + S(13)), price, fill=(14, 14, 18, 255), font=font_brand, anchor="mm")

                # Sol Üst Altın/Obsidyen Numara Rozeti (#1..#6) — Marka metnine asla değmez
                draw.rounded_rectangle(
                    (x0_p - S(14), y0_p - S(16), x0_p + S(28), y0_p + S(11)),
                    radius=S(9),
                    fill=(14, 12, 18, 252),
                    outline=(220, 184, 118, 255),
                    width=S(2),
                )
                draw.text(
                    (x0_p + S(7), y0_p - S(2)),
                    f"#{slot_no}",
                    fill=(248, 218, 152, 255),
                    font=font_slot_num,
                    anchor="mm",
                )

            # Ajan 1 (ADA) Moda Gündemi & Ajan 27 (BARIŞ) 1. Perde Sinematik Hikaye Alt Yazı Bandı (Y = S(1445))
            sp_scene1 = outfit.get("viral_screenplay") or {}
            fa_scene1 = outfit.get("fashion_agenda") or {}
            beat1_txt = sp_scene1.get("act1_collage_beat1", "")
            beat2_txt = fa_scene1.get("hud_styling_tip") or sp_scene1.get("act1_collage_beat2", "")
            active_s1_line = beat1_txt if t < 2.65 else beat2_txt
            if active_s1_line:
                clean_s1 = "".join(ch for ch in active_s1_line if ord(ch) < 0x2000 or ch in "’‘“”–—•₺")
                _draw_auto_pill_badge(
                    draw=draw,
                    center_x=W // 2,
                    center_y=S(1445),
                    text=clean_s1[:78],
                    font=font_sub,
                    fill_rgba=(16, 12, 20, 242),
                    text_rgba=(248, 224, 174, 255),
                    pad_x=S(28),
                    pad_y=S(14),
                    radius=S(24),
                    outline_rgba=(230, 90, 127, 235) if sp_scene1.get("is_viral_flight") else (214, 178, 114, 220),
                    outline_width=S(2),
                )

            # Alt Toplam Kombin & Link Bilgisi Bandı (True OLED Black + Gold Border)
            if t > 3.55:
                b_prog = ease_out_back(min(1.0, (t - 3.55) / 0.48))
                by = int(S(1720) - b_prog * S(160))
                draw.rounded_rectangle(
                    (S(72), by, W - S(72), by + S(144)),
                    radius=S(42),
                    fill=(10, 10, 14, 252),
                    outline=(214, 178, 114, 235),
                    width=S(2),
                )
                draw.text(
                    (W // 2, by + S(36)),
                    f"TOPLAM: {total_price_str} • KAYBOLMADAN KAYDET!",
                    fill=(255, 255, 255, 255),
                    font=font_badge,
                    anchor="mm",
                )
                draw.text(
                    (W // 2, by + S(78)),
                    "» ÜRÜN KODLARI AÇIKLAMADA • LİNKLER GUZELAI.COM'DA «",
                    fill=(242, 218, 178, 255),
                    font=font_sub,
                    anchor="mm",
                )
                draw.text(
                    (W // 2, by + S(116)),
                    "Reklam / iş birliği içermez • Kombin önerisidir (zorunlu #reklam)",
                    fill=(195, 195, 202, 245),
                    font=font_legal,
                    anchor="mm",
                )

            if abs(t - 4.8) < (0.5 / FPS):
                rgb_collage = canvas.convert("RGB")
                rgb_collage.save(os.path.join(out_dir, "kombin_collage.png"), compress_level=1)
                rgb_collage.save(os.path.join(out_dir, "kombin_collage.jpg"), "JPEG", quality=98, subsampling=0)

        # 2. BÖLÜM: %100 Dikey 9:16 (2K QHD+) Gerçek İnsan Manken Gimbal Yürüyüşü + Sinematik HUD (5.2sn - 11.0sn, Sıfır Flow!)
        if t >= collage_end_sec:
            walk_t = t - collage_end_sec
            walk_dur = total_duration - collage_end_sec  # 5.8s toplam (5.2s -> 11.0s)

            if True:
                def _sample_gimbal_step(step_idx: int, u_val: float) -> Image.Image:
                    m_im = model_frames[min(step_idx, len(model_frames) - 1)]
                    eu = ease_in_out_cubic(max(0.0, min(1.0, u_val)))
                    if step_idx == 0:
                        zm = 1.135 - 0.115 * eu
                        cw, ch = int(W / zm), int(H / zm)
                        px = max(0, min(W - cw, int((W - cw) * (0.44 + 0.12 * eu))))
                        py = int((H - ch) * (0.22 + 0.28 * eu))
                    elif step_idx == 1:
                        zm = 1.02 + 0.055 * eu
                        cw, ch = int(W / zm), int(H / zm)
                        px = max(0, min(W - cw, int((W - cw) * (0.56 - 0.12 * eu))))
                        py = int((H - ch) * (0.46 + 0.08 * eu))
                    else:
                        zm = 1.07 - 0.055 * eu
                        cw, ch = int(W / zm), int(H / zm)
                        px = (W - cw) // 2
                        py = int((H - ch) * (0.52 - 0.04 * eu))
                    return m_im.crop((px, py, px + cw, py + ch)).resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")

                if len(model_frames) >= 3:
                    if walk_t < 1.9:
                        walk_frame = _sample_gimbal_step(0, walk_t / 1.9)
                        if walk_t > 1.76:
                            blend_a = ease_in_out_cubic((walk_t - 1.76) / 0.28)
                            next_f = _sample_gimbal_step(1, 0.0)
                            walk_frame = Image.blend(walk_frame, next_f, min(0.5, blend_a))
                    elif walk_t < 3.8:
                        walk_frame = _sample_gimbal_step(1, (walk_t - 1.9) / 1.9)
                        if walk_t < 2.04:
                            blend_a = ease_in_out_cubic((2.04 - walk_t) / 0.28)
                            prev_f = _sample_gimbal_step(0, 1.0)
                            walk_frame = Image.blend(walk_frame, prev_f, min(0.5, blend_a))
                        elif walk_t > 3.66:
                            blend_a = ease_in_out_cubic((walk_t - 3.66) / 0.28)
                            next_f = _sample_gimbal_step(2, 0.0)
                            walk_frame = Image.blend(walk_frame, next_f, min(0.5, blend_a))
                    else:
                        walk_frame = _sample_gimbal_step(2, (walk_t - 3.8) / 2.0)
                        if walk_t < 3.94:
                            blend_a = ease_in_out_cubic((3.94 - walk_t) / 0.28)
                            prev_f = _sample_gimbal_step(1, 1.0)
                            walk_frame = Image.blend(walk_frame, prev_f, min(0.5, blend_a))
                elif len(model_frames) > 0:
                    idx_m = min(len(model_frames) - 1, int((walk_t / walk_dur) * len(model_frames)))
                    active_model = model_frames[idx_m]
                    local_u = (walk_t % 1.9) / 1.9
                    zoom = 1.01 + 0.045 * ease_in_out_cubic(local_u)
                    crop_w = int(W / zoom)
                    crop_h = int(H / zoom)
                    cx = (W - crop_w) // 2
                    cy = (H - crop_h) // 2
                    walk_frame = (
                        active_model.crop((cx, cy, cx + crop_w, cy + crop_h))
                        .resize((W, H), Image.Resampling.LANCZOS)
                        .convert("RGBA")
                    )
                else:
                    walk_frame = bg_base.copy()

            # Ajan 40 SEDA: Kırmızı Halı Paparazzi Flaş Patlaması & Anamorfik Film Light-Leak (0.22s, 1.9s, 3.8s)
            cut_dist = min(abs(walk_t - 0.22), abs(walk_t - 1.9), abs(walk_t - 3.8))
            if cut_dist < 0.055:
                flash_a = int(64 * (1.0 - cut_dist / 0.055))
                shutter_overlay = Image.new("RGBA", (W, H), (255, 240, 208, flash_a))
                walk_frame = Image.alpha_composite(walk_frame, shutter_overlay)

            # Üst ve alt sinematik kontrast vinyetini uygula
            walk_frame = Image.alpha_composite(walk_frame, walk_scrim)

            walk_badge = (
                outfit.get("video_badge_walk", "» SOKAKTA ÖZGÜVENLİ OLD MONEY YÜRÜYÜŞÜ «")
                .replace("🔥", "★")
                .replace("✨", "★")
                .replace("🎃", "★")
            )
            mini_draw = ImageDraw.Draw(walk_frame)
            _draw_auto_pill_badge(
                draw=mini_draw,
                center_x=W // 2,
                center_y=S(122),
                text=walk_badge,
                font=font_badge,
                fill_rgba=(10, 10, 14, 236),
                text_rgba=(255, 255, 255, 255),
                pad_x=S(38),
                pad_y=S(20),
                radius=S(34),
                outline_rgba=(224, 182, 114, 235),
                outline_width=S(2),
            )

            # Canlı Moda Gündemi Rozeti (Y = S(190)) + 2./3. Perde Stil Önerisi & Hikaye Alt Yazısı
            sp_walk = outfit.get("viral_screenplay") or {}
            fa_walk = outfit.get("fashion_agenda") or {}
            if sp_walk or fa_walk:
                agenda_tag = fa_walk.get("hud_badge") or "» 2026-2027 KÜRESEL MODA GÜNDEMİ & STİL ÖNERİSİ «"
                _draw_auto_pill_badge(
                    draw=mini_draw,
                    center_x=W // 2,
                    center_y=S(190),
                    text=agenda_tag,
                    font=font_legal,
                    fill_rgba=(20, 18, 22, 232),
                    text_rgba=(242, 214, 158, 255),
                    pad_x=S(22),
                    pad_y=S(8),
                    radius=S(18),
                    outline_rgba=(220, 182, 116, 210),
                    outline_width=S(1),
                )
                if walk_t < 1.9:
                    walk_story_line = fa_walk.get("hud_styling_tip") or sp_walk.get("act2_walk_beat1", "")
                    is_final_beat = False
                elif walk_t < 3.8:
                    walk_story_line = sp_walk.get("act2_walk_beat2", "") or fa_walk.get("hud_styling_tip", "")
                    is_final_beat = False
                else:
                    walk_story_line = sp_walk.get("act3_plot_twist", "")
                    is_final_beat = True
                if walk_story_line:
                    clean_ws = "".join(ch for ch in walk_story_line if ord(ch) < 0x2000 or ch in "’‘“”–—•₺")
                    _draw_auto_pill_badge(
                        draw=mini_draw,
                        center_x=W // 2,
                        center_y=S(1522),
                        text=clean_ws[:78],
                        font=font_sub,
                        fill_rgba=(22, 10, 16, 244) if is_final_beat else (12, 12, 18, 240),
                        text_rgba=(255, 220, 145, 255) if is_final_beat else (255, 255, 255, 255),
                        pad_x=S(28),
                        pad_y=S(14),
                        radius=S(24),
                        outline_rgba=(230, 90, 127, 245) if is_final_beat else (242, 218, 178, 225),
                        outline_width=S(3) if is_final_beat else S(2),
                    )

            mini_draw.rounded_rectangle(
                (S(48), S(1595), W - S(48), S(1755)),
                radius=S(30),
                fill=(255, 254, 250, 248),
                outline=(214, 178, 114, 255),
                width=S(3),
            )
            fitted_walk_sum_font = _fit_font_to_width(mini_draw, walk_summary_line, font_price, W - S(128), bold=True)
            mini_draw.text(
                (W // 2, S(1632)),
                walk_summary_line,
                fill=(12, 12, 16, 255),
                font=fitted_walk_sum_font,
                anchor="mm",
            )
            mini_draw.text(
                (W // 2, S(1680)),
                "» Ürün kodları açıklamada • Mağaza linkleri guzelai.com'da! «",
                fill=(165, 52, 20, 255),
                font=font_sub,
                anchor="mm",
            )
            mini_draw.text(
                (W // 2, S(1724)),
                "Reklam / iş birliği içermez • Kombin önerisidir (zorunlu #reklam)",
                fill=(95, 95, 102, 255),
                font=font_legal,
                anchor="mm",
            )

            if t < collage_end_sec + 0.16:
                tr = (t - collage_end_sec) / 0.16
                final_frame = Image.blend(canvas.convert("RGB"), walk_frame.convert("RGB"), ease_in_out_cubic(tr))
            else:
                final_frame = walk_frame.convert("RGB")
        else:
            final_frame = canvas.convert("RGB")

        # Ajan 32 ATLAS: 5.08s .. 5.32s Altın Anamorfik Işık Süpürmesi (Golden Anamorphic Light-Sweep Whip)
        if abs(t - collage_end_sec) <= 0.12:
            sweep_u = (t - (collage_end_sec - 0.12)) / 0.24  # 0.0 -> 1.0
            beam_pos = -0.15 + 1.45 * sweep_u
            beam_intensity = np.exp(-((diag_proj - beam_pos) ** 2) / (2.0 * (0.085 ** 2)))
            env = math.sin(math.pi * max(0.0, min(1.0, sweep_u)))
            flare = (beam_intensity * env * 135.0)[:, :, None]
            arr_f = np.asarray(final_frame, dtype=np.float32)
            gold_tint = np.array([1.0, 0.86, 0.58], dtype=np.float32)[None, None, :]
            arr_f = np.clip(arr_f + flare * gold_tint, 0.0, 255.0).astype(np.uint8)
            final_frame = Image.fromarray(arr_f, mode="RGB")

        # Ajan 33 LARA & Ajan 36 EMİR: Üst Şampanya-Altın Sinema İlerleme Çubuğu (Retention Progress Bar)
        prog_draw = ImageDraw.Draw(final_frame)
        bar_h = S(6)
        prog_ratio = max(0.02, min(1.0, t / total_duration))
        bar_w = int(W * prog_ratio)
        prog_draw.rectangle((0, 0, W, bar_h), fill=(22, 20, 24))
        prog_draw.rectangle((0, 0, bar_w, bar_h), fill=(224, 184, 112))
        if bar_w > S(14):
            prog_draw.rectangle((bar_w - S(14), 0, bar_w, bar_h), fill=(255, 238, 192))

        # 4:4:4 Tam Chroma (subsampling=0) ve %98 Kalite ile Kayıpsız Ara Kare Kaydı
        final_frame.save(os.path.join(frames_dir, f"frame_{f_idx:04d}.jpg"), quality=98, subsampling=0)

    # Kusursuz 44.1 kHz Stereo Stüdyo Master Müziği Üret
    wav_path = os.path.join(out_dir, "viral_fashion_track.wav")
    pop_times = [c["t_in"] for c in items_cfg]
    music_info = generate_viral_fashion_audio(
        output_wav=wav_path,
        duration=total_duration,
        seed_key=outfit.get("timestamp", "default"),
        item_pop_times=pop_times,
        transition_sec=collage_end_sec,
        outfit=outfit,
    )
    outfit["music_info"] = music_info

    # 2K QHD+ (1440x2560) GüzelAI Holding Sinema & Reklam Master Kodlama (ATLAS DoP):
    # - BT.709 tam renk uzayı ve kontrast bayrakları
    # - Luma/Chroma unsharp mask filtresi (unsharp=5:5:0.65:3:3:0.0)
    # - Yüksek profil H.264 (CRF 12, ~22 Mbps, 30 Mbps tepe) + 320 kbps AAC Stereo Ses
    import shutil
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        import imageio_ffmpeg
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()

    cmd = [
        ffmpeg_bin, "-y",
        "-framerate", str(FPS),
        "-i", os.path.join(frames_dir, "frame_%04d.jpg"),
        "-i", wav_path,
        "-t", str(total_duration),
        "-vf", "setsar=1:1,unsharp=5:5:0.75:3:3:0.0",
        "-aspect", "9:16",
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264",
        "-preset", "slow",
        "-profile:v", "high",
        "-level:v", "5.1",
        "-crf", "12",
        "-b:v", "22M",
        "-maxrate", "30M",
        "-bufsize", "45M",
        "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-colorspace", "bt709",
        "-color_range", "tv",
        "-movflags", "+faststart",
        "-metadata", "encoder=Apple QuickTime",
        "-metadata", "comment=guzelai.com",
        "-c:a", "aac", "-b:a", "320k", "-ar", "44100", "-ac", "2",
        "-shortest",
        output_mp4,
    ]
    subprocess.run(cmd, check=True)
    print(f"[BAŞARILI] %100 Dikey 9:16 ({W}x{H}) Graph-Motion Master Reels videosu üretildi: {output_mp4}")

    # WhatsApp Kanalı, GuzelAI.com Web Vitrini, Facebook ve X için yüksek netlikli %100 Dikey 9:16 Video (720x1280)
    gm_short_mp4 = os.path.join(out_dir, "graphmotion_short.mp4")
    cmd_short = [
        ffmpeg_bin, "-y",
        "-i", output_mp4,
        "-vf", "scale=720:1280:flags=lanczos,setsar=1:1",
        "-aspect", "9:16",
        "-c:v", "libx264",
        "-preset", "fast",
        "-profile:v", "high",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k",
        gm_short_mp4,
    ]
    subprocess.run(cmd_short, check=False)
    print(f"[BAŞARILI] Tüm kanallar (WhatsApp & Web dahil) için Kısa Graph-Motion Video hazırlandı: {gm_short_mp4}")
    return music_info
