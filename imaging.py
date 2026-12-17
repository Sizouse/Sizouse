# -*- coding: utf-8 -*-
"""Sizouse - görsel üretimi (yalnızca Pillow; tkinter'a bağlı değil)."""
from __future__ import annotations

import hashlib
import os
from typing import Optional

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

# Steam esintili palet (arayüz renkleriyle aynı: ui.py)
BG = (27, 40, 56)
PANEL = (22, 32, 45)
ACCENT = (26, 159, 255)

PALETTES = [
    ((14, 48, 120), (5, 9, 24)),
    ((26, 63, 168), (6, 11, 31)),
    ((14, 74, 143), (4, 16, 31)),
    ((42, 47, 143), (7, 8, 28)),
    ((11, 90, 120), (4, 18, 24)),
    ((59, 42, 143), (10, 8, 24)),
]


def palette(name: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    return PALETTES[int(hashlib.md5(name.encode("utf-8")).hexdigest(), 16) % len(PALETTES)]


def load_font(size: int, bold: bool = True):
    names = ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def gradient(w: int, h: int, top, bottom) -> Image.Image:
    mask = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), bottom), Image.new("RGB", (w, h), top), mask)


def add_slashes(img: Image.Image, alpha: int = 38) -> Image.Image:
    w, h = img.size
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    sk = int(h * 0.45)
    bw = max(6, int(w * 0.07))
    for i in range(-1, 5):
        x = int(w * (0.12 + i * 0.26))
        d.polygon([(x + sk, 0), (x + sk + bw, 0), (x + bw, h), (x, h)], fill=ACCENT + (alpha,))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def fit_image(path: str, w: int, h: int) -> Optional[Image.Image]:
    try:
        with Image.open(path) as im:
            return ImageOps.fit(im.convert("RGB"), (w, h), Image.Resampling.LANCZOS)
    except Exception:  # noqa: BLE001
        return None


def make_cover(name: str, w: int, h: int, icon_path: str = "", border: bool = True, icon_scale: float = 0.45) -> Image.Image:
    """Kapak resmi yoksa: mavi tonlu degrade + simge veya baş harf."""
    img = add_slashes(gradient(w, h, *palette(name)))
    d = ImageDraw.Draw(img)
    icon = None
    if icon_path and os.path.exists(icon_path):
        try:
            icon = Image.open(icon_path).convert("RGBA")
        except Exception:  # noqa: BLE001
            icon = None
    if icon is not None:
        s = int(min(w, h) * icon_scale)
        icon = icon.resize((s, s), Image.Resampling.LANCZOS)
        img.paste(icon, ((w - s) // 2, (h - s) // 2), icon)
    else:
        letter = (name.strip()[:1] or "S").upper()
        d.text((w // 2, h // 2), letter, font=load_font(int(min(w, h) * 0.55)), fill=(255, 255, 255), anchor="mm")
    if border:
        d.rectangle([0, 0, w - 1, h - 1], outline=(27, 39, 66))
    return img


def make_banner(name: str, w: int, h: int, cover_path: str = "", icon_path: str = "", hero_path: str = "") -> Image.Image:
    """Detay sayfası afişi. Geniş görsel (hero) varsa onu; yalnızca dikey kapak varsa bulanık arka plan +
    sağda net kapak; hiçbiri yoksa degrade + simge kullanır. Altı panel rengine erir."""
    src = hero_path or cover_path
    base = None
    if src and os.path.exists(src):
        try:
            with Image.open(src) as im:
                im = im.convert("RGB")
            if im.width / im.height >= 1.2:
                base = Image.eval(ImageOps.fit(im, (w, h), Image.Resampling.LANCZOS), lambda v: int(v * 0.62))
            else:  # dikey kapak
                bg = ImageOps.fit(im, (w, h), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(18))
                base = Image.eval(bg, lambda v: int(v * 0.40))
                ch = int(h * 0.88)
                cw = int(im.width * ch / im.height)
                sharp = im.resize((cw, ch), Image.Resampling.LANCZOS)
                ImageDraw.Draw(sharp).rectangle([0, 0, cw - 1, ch - 1], outline=(27, 39, 66))
                base.paste(sharp, (w - cw - 48, int(h * 0.06)))
        except Exception:  # noqa: BLE001
            base = None
    if base is None:
        base = make_cover(name, w, h, icon_path, border=False, icon_scale=0.30)
    fade = Image.linear_gradient("L").resize((w, h)).point(lambda v: int(max(0, v - 100) * 1.65))
    return Image.composite(Image.new("RGB", (w, h), BG), base, fade)


def make_hero(w: int, h: int) -> Image.Image:
    """Ana sayfa üst afişi: koyu mavi degrade + ızgara + eğik şeritler."""
    img = add_slashes(gradient(w, h, (12, 40, 110), (7, 9, 15)), alpha=30)
    d = ImageDraw.Draw(img)
    for x in range(0, w, 48):
        d.line([(x, 0), (x, h)], fill=(18, 32, 66), width=1)
    for y in range(0, h, 48):
        d.line([(0, y), (w, y)], fill=(18, 32, 66), width=1)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse((-int(w * 0.05), -int(h * 0.3), int(w * 0.35), int(h * 1.3)), fill=(20, 70, 200))
    glow = glow.filter(ImageFilter.GaussianBlur(max(20, h // 4)))
    img = ImageChops.add(img, glow.point(lambda v: int(v * 0.55)))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(27, 39, 66))
    d.rectangle([0, h - 3, w, h], fill=ACCENT)
    return img


def make_icon_tile(name: str, size: int, icon_path: str = "", cover_path: str = "") -> Image.Image:
    """Liste satırı için küçük kare görsel: kapak > simge > baş harf."""
    if cover_path:
        c = fit_image(cover_path, size, size)
        if c is not None:
            return c
    if icon_path and os.path.exists(icon_path):
        try:
            ic = Image.open(icon_path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            tile = Image.new("RGBA", (size, size), PANEL + (255,))
            tile.alpha_composite(ic)
            return tile.convert("RGB")
        except Exception:  # noqa: BLE001
            pass
    return make_cover(name, size, size, border=False)


def make_round_tile(name: str, size: int, icon_path: str = "", cover_path: str = "", ring=(245, 166, 35)) -> Image.Image:
    """Oyun simgesi: yuvarlak kırpılmış, ince renkli halkalı (profil 'Oynadığı oyunlar' satırı için)."""
    ss = size * 3
    base = make_icon_tile(name, ss, icon_path, cover_path).convert("RGBA")
    mask = Image.new("L", (ss, ss), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, ss - 1, ss - 1), fill=255)
    out = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    ImageDraw.Draw(out).ellipse((0, 0, ss - 1, ss - 1), outline=tuple(ring) + (255,), width=max(3, ss // 22))
    return out.resize((size, size), Image.Resampling.LANCZOS)


def make_avatar(path: Optional[str], name: str, size: int) -> Image.Image:
    """Yuvarlak profil resmi. Resim yoksa adın baş harfiyle renkli bir daire üretir."""
    ss = size * 3  # kenar yumuşatma için büyük çiz
    im: Optional[Image.Image] = None
    if path and os.path.exists(path):
        try:
            with Image.open(path) as src:
                im = ImageOps.fit(src.convert("RGBA"), (ss, ss), Image.Resampling.LANCZOS)
        except Exception:  # noqa: BLE001
            im = None
    if im is None:
        top, bottom = palette(name or "?")
        im = gradient(ss, ss, tuple(min(255, c + 40) for c in top), bottom).convert("RGBA")
        d = ImageDraw.Draw(im)
        ch = (name.strip()[:1] or "?").upper()
        f = load_font(int(ss * 0.5))
        bb = d.textbbox((0, 0), ch, font=f)
        d.text(((ss - (bb[2] - bb[0])) / 2 - bb[0], (ss - (bb[3] - bb[1])) / 2 - bb[1]), ch, font=f, fill=(255, 255, 255, 255))
    mask = Image.new("L", (ss, ss), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, ss - 1, ss - 1), fill=255)
    out = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    ring = ImageDraw.Draw(out)
    ring.ellipse((0, 0, ss - 1, ss - 1), outline=ACCENT + (255,), width=max(3, ss // 28))
    return out.resize((size, size), Image.Resampling.LANCZOS)


def make_discord_badge(size: int) -> Image.Image:
    """Discord düğmesi için basit, kendi çizdiğimiz mor-mavi rozet (resmî logo değildir)."""
    ss = size * 4
    im = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, ss - 1, ss - 1), radius=ss // 4, fill=(88, 101, 242, 255))
    w, h = ss * 0.62, ss * 0.42
    x0, y0 = (ss - w) / 2, ss * 0.30
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=h * 0.45, fill=(255, 255, 255, 255))
    r = ss * 0.065
    for cx in (ss * 0.38, ss * 0.62):
        cy = y0 + h * 0.52
        d.ellipse((cx - r, cy - r * 1.25, cx + r, cy + r * 1.25), fill=(88, 101, 242, 255))
    return im.resize((size, size), Image.Resampling.LANCZOS)


# Çan ve megafon aynı renkte (Steam mavisi); üzerine gelince açılır. Rozet kırmızı kalır.
ICON_COLOR = (102, 192, 244)


def make_bell(size: int, count: int = 0, hover: bool = False) -> Image.Image:
    """Bildirim çanı: gri çan simgesi; okunmamış bildirim varsa sağ üstte kırmızı sayı rozeti."""
    ss = size * 4
    im = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    body = _mix(ICON_COLOR, 0.45 if hover else 0.0)
    cx = 0.45 * ss
    d.ellipse((cx - 0.05 * ss, 0.09 * ss, cx + 0.05 * ss, 0.21 * ss), fill=body)  # tepe topuzu
    d.ellipse((cx - 0.24 * ss, 0.17 * ss, cx + 0.24 * ss, 0.63 * ss), fill=body)  # kubbe
    d.rectangle((cx - 0.24 * ss, 0.40 * ss, cx + 0.24 * ss, 0.68 * ss), fill=body)
    d.polygon([(cx - 0.24 * ss, 0.60 * ss), (cx + 0.24 * ss, 0.60 * ss),
               (cx + 0.37 * ss, 0.74 * ss), (cx - 0.37 * ss, 0.74 * ss)], fill=body)
    d.rounded_rectangle((cx - 0.41 * ss, 0.68 * ss, cx + 0.41 * ss, 0.77 * ss), radius=0.045 * ss, fill=body)
    d.pieslice((cx - 0.11 * ss, 0.73 * ss, cx + 0.11 * ss, 0.93 * ss), 0, 180, fill=body)  # dil
    if count > 0:
        txt = str(count) if count < 10 else "9+"
        r = 0.27 * ss
        bx, by = 0.73 * ss, 0.27 * ss
        d.ellipse((bx - r - 0.035 * ss, by - r - 0.035 * ss, bx + r + 0.035 * ss, by + r + 0.035 * ss),
                  fill=(4, 6, 11, 255))  # koyu halka: rozet çandan ayrılsın
        d.ellipse((bx - r, by - r, bx + r, by + r), fill=(232, 32, 46, 255))
        f = load_font(int(ss * (0.36 if len(txt) == 1 else 0.27)), True)
        bb = d.textbbox((0, 0), txt, font=f)
        d.text((bx - (bb[2] - bb[0]) / 2 - bb[0], by - (bb[3] - bb[1]) / 2 - bb[1]), txt, font=f,
               fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.Resampling.LANCZOS)


def _mix(c: tuple, k: float) -> tuple:
    """Rengi beyaza doğru k oranında açar (hover için)."""
    return tuple(int(v + (255 - v) * k) for v in c[:3]) + (255,)


def _megaphone_shape() -> Optional[Image.Image]:
    """assets/megafon.png (şeffaf siluet) kırpılıp kare tuvale ortalanır; bulunamazsa None."""
    try:
        from .ui import asset
        with Image.open(asset("megafon.png")) as im:
            im = im.convert("RGBA")
    except Exception:  # noqa: BLE001
        return None
    bb = im.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    if bb:
        im = im.crop(bb)
    return im


def make_megaphone(size: int, count: int = 0, hover: bool = False) -> Image.Image:
    """Duyuru megafonu (megafon.png silueti): kırmızı arka kısım + sap, açık gri huni, koyu dış hat; görülmemiş duyuru varsa sağ üstte kırmızı sayı rozeti."""
    ss = size * 4
    red = cone = _mix(ICON_COLOR, 0.45 if hover else 0.0)  # tek renk: çanla aynı
    shape = _megaphone_shape()
    if shape is None:  # dosya yoksa eski basit çizim
        shape = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
        ImageDraw.Draw(shape).polygon([(120, 150), (300, 50), (300, 350), (120, 250)], fill=(102, 102, 102, 255))
    box = int(ss * 0.86)  # dış hat için kenarda pay bırak
    r = min(box / shape.width, box / shape.height)
    shape = shape.resize((max(1, int(shape.width * r)), max(1, int(shape.height * r))), Image.Resampling.LANCZOS)
    alpha = shape.getchannel("A")
    w, h = shape.size
    # solda (arka kısım + sap) kırmızı, sağda (huni) açık gri
    split = int(w * 0.46)
    fill = Image.new("RGBA", (w, h), cone)
    fill.paste(Image.new("RGBA", (split, h), red), (0, 0))
    part = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    part.paste(fill, (0, 0), alpha)
    layer = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    ox, oy = (ss - w) // 2, (ss - h) // 2
    layer.paste(part, (ox, oy), part)
    # koyu dış hat: şeklin alfa maskesini genişletip altına koy
    grow = max(3, int(ss * 0.06)) | 1
    mask = layer.getchannel("A").filter(ImageFilter.MaxFilter(grow))
    out = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", (ss, ss), (8, 8, 10, 255)), (0, 0), mask)
    im = Image.alpha_composite(out, layer)
    if count > 0:
        dd = ImageDraw.Draw(im)
        txt = str(count) if count < 10 else "9+"
        r = 0.27 * ss
        bx, by = 0.73 * ss, 0.27 * ss
        dd.ellipse((bx - r - 0.035 * ss, by - r - 0.035 * ss, bx + r + 0.035 * ss, by + r + 0.035 * ss),
                   fill=(4, 6, 11, 255))
        dd.ellipse((bx - r, by - r, bx + r, by + r), fill=(232, 32, 46, 255))
        f = load_font(int(ss * (0.36 if len(txt) == 1 else 0.27)), True)
        bb = dd.textbbox((0, 0), txt, font=f)
        dd.text((bx - (bb[2] - bb[0]) / 2 - bb[0], by - (bb[3] - bb[1]) / 2 - bb[1]), txt, font=f,
                fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.Resampling.LANCZOS)


# =========================================================================== Steam tarzı bileşen görselleri
# Düğme degradeleri: (sol, sağ) renkleri — normal / üzerine gelince / basılı
BTN_GRADIENTS = {
    "primary": (((6, 191, 255), (45, 115, 255)), ((70, 208, 255), (80, 142, 255)), ((4, 150, 205), (30, 85, 205))),
    "success": (((117, 176, 34), (88, 138, 27)), ((146, 214, 44), (108, 168, 34)), ((88, 138, 27), (68, 108, 20))),
}


def _hgrad(w: int, h: int, left: tuple, right: tuple) -> Image.Image:
    """Soldan sağa renk geçişi."""
    row = Image.new("RGB", (w, 1))
    row.putdata([tuple(int(left[i] + (right[i] - left[i]) * x / max(1, w - 1)) for i in range(3)) for x in range(w)])
    return row.resize((w, h), Image.Resampling.NEAREST)


def make_button(w: int, h: int, kind: str = "primary", state: int = 0) -> Image.Image:
    """Steam'in imza degradeli düğmesi (mavi = birincil, yeşil = OYNA). state: 0 normal, 1 üzerinde, 2 basılı."""
    w, h = max(8, int(w)), max(8, int(h))
    left, right = BTN_GRADIENTS.get(kind, BTN_GRADIENTS["primary"])[min(max(state, 0), 2)]
    img = _hgrad(w, h, left, right)
    # üstte ince parlak çizgi, altta ince gölge: hafif kabartma
    d = ImageDraw.Draw(img, "RGBA")
    d.line([(0, 0), (w - 1, 0)], fill=(255, 255, 255, 46))
    d.line([(0, h - 1), (w - 1, h - 1)], fill=(0, 0, 0, 60))
    if state == 2:
        d.line([(0, 0), (w - 1, 0)], fill=(0, 0, 0, 70))
    return img


def make_login_bg(w: int, h: int) -> Image.Image:
    """Giriş ekranı arka planı: koyu Steam mavisi degrade, iki yumuşak mavi parıltı, ince çapraz doku ve vinyet."""
    w, h = max(200, int(w)), max(200, int(h))
    sw, sh = max(50, w // 4), max(50, h // 4)  # parıltıyı küçük boyutta üretip büyüt: hızlı ve pürüzsüz
    base = gradient(sw, sh, (30, 46, 66), (9, 13, 19))
    glow = Image.new("RGB", (sw, sh), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-sw * 0.20, -sh * 0.45, sw * 0.55, sh * 0.70), fill=(20, 84, 140))
    gd.ellipse((sw * 0.55, sh * 0.55, sw * 1.20, sh * 1.45), fill=(14, 56, 110))
    glow = glow.filter(ImageFilter.GaussianBlur(max(8, sh // 5)))
    base = ImageChops.add(base, glow.point(lambda v: int(v * 0.42)))
    vig = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(vig).ellipse((-sw * 0.25, -sh * 0.30, sw * 1.25, sh * 1.30), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(max(8, sh // 4)))
    base = Image.composite(base, Image.new("RGB", (sw, sh), (4, 6, 9)), vig)
    img = base.resize((w, h), Image.Resampling.BICUBIC).convert("RGBA")
    tex = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    td = ImageDraw.Draw(tex)
    for x in range(-h, w, 36):
        td.line([(x, h), (x + h, 0)], fill=(102, 192, 244, 7), width=1)
    return Image.alpha_composite(img, tex).convert("RGB")


def make_search_icon(size: int = 16, color: tuple = (143, 152, 160)) -> Image.Image:
    """Arama kutusu için büyüteç simgesi (şeffaf)."""
    ss = size * 4
    im = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(3, int(ss * 0.11))
    d.ellipse((ss * 0.10, ss * 0.10, ss * 0.62, ss * 0.62), outline=color + (255,), width=lw)
    d.line([(ss * 0.56, ss * 0.56), (ss * 0.90, ss * 0.90)], fill=color + (255,), width=lw + 1)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def make_featured(it_name: str, w: int, h: int, cover_path: str = "", hero_path: str = "", icon_path: str = "") -> Image.Image:
    """Ana sayfa 'öne çıkan' kaydırıcısı için geniş afiş: görsel soldan sağa açılır, sola koyu perde iner (başlık okunsun)."""
    base = make_banner(it_name, w, h, cover_path, icon_path, hero_path).convert("RGB")
    shade = Image.linear_gradient("L").rotate(90).resize((w, h)).point(lambda v: int((255 - v) * 0.78))  # sol: koyu perde, sağ: açık
    left_dark = Image.new("RGB", (w, h), (10, 16, 24))
    out = Image.composite(left_dark, base, shade)
    d = ImageDraw.Draw(out)
    d.rectangle([0, h - 3, w, h], fill=ACCENT)
    return out
