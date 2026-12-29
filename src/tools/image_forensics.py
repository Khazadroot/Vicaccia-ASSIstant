from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

VALID_TRANSFORMS: Final[tuple[str, ...]] = (
    "original",
    "rotate_90",
    "rotate_180",
    "rotate_270",
    "flip_h",
    "flip_v",
    "contrast",
    "invert",
    "invert_contrast",
    "threshold",
    "channel_r",
    "channel_g",
    "channel_b",
    "edges",
)

TRANSFORM_LABELS: Final[dict[str, str]] = {
    "original": "Originale",
    "rotate_90": "Ruota 90° orario",
    "rotate_180": "Ruota 180°",
    "rotate_270": "Ruota 90° antiorario",
    "flip_h": "Specchia orizzontale (testo riflesso)",
    "flip_v": "Specchia verticale",
    "contrast": "Alto contrasto + nitidezza (B/N)",
    "invert": "Negativo (colori invertiti)",
    "invert_contrast": "Negativo + alto contrasto (B/N)",
    "threshold": "Soglia netta bianco/nero (incisioni)",
    "channel_r": "Solo canale Rosso (inchiostri nascosti)",
    "channel_g": "Solo canale Verde",
    "channel_b": "Solo canale Blu",
    "edges": "Contorni / rilievi",
}


def load_image(image_bytes: bytes) -> Image.Image:
    """Apre l'immagine correggendo l'orientamento EXIF e la trasparenza."""
    with Image.open(io.BytesIO(image_bytes)) as raw:
        fixed = ImageOps.exif_transpose(raw) or raw
        if fixed.mode in ("RGBA", "LA") or (
            fixed.mode == "P" and "transparency" in fixed.info
        ):
            rgba = fixed.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        return fixed.convert("RGB")


def apply_transform(
    img: Image.Image,
    transform: str,
    *,
    threshold: int = 128,
) -> Image.Image:
    key = transform.strip().lower()
    if key == "original":
        return img.copy()
    if key == "rotate_90":
        return img.rotate(-90, expand=True)
    if key == "rotate_180":
        return img.rotate(180, expand=True)
    if key == "rotate_270":
        return img.rotate(90, expand=True)
    if key == "flip_h":
        return ImageOps.mirror(img)
    if key == "flip_v":
        return ImageOps.flip(img)
    if key == "contrast":
        gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
        gray = ImageEnhance.Contrast(gray).enhance(2.2)
        gray = ImageEnhance.Sharpness(gray).enhance(2.2)
        return gray.convert("RGB")
    if key == "invert":
        return ImageOps.invert(img.convert("RGB"))
    if key == "invert_contrast":
        gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
        inv = ImageOps.invert(gray)
        inv = ImageEnhance.Contrast(inv).enhance(2.0)
        return inv.convert("RGB")
    if key == "threshold":
        th = max(1, min(254, int(threshold)))
        gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
        bw = gray.point(lambda p: 255 if p > th else 0)
        return bw.convert("RGB")
    if key in ("channel_r", "channel_g", "channel_b"):
        idx = {"channel_r": 0, "channel_g": 1, "channel_b": 2}[key]
        ch = img.convert("RGB").split()[idx]
        ch = ImageOps.autocontrast(ch, cutoff=1)
        return ch.convert("RGB")
    if key == "edges":
        gray = ImageOps.autocontrast(img.convert("L"), cutoff=1)
        edges = ImageOps.invert(gray.filter(ImageFilter.FIND_EDGES))
        return ImageOps.autocontrast(edges, cutoff=1).convert("RGB")

    valid = ", ".join(VALID_TRANSFORMS)
    raise ValueError(f"Trasformazione `{transform}` non valida. Usa: {valid}")


def crop_normalized(
    img: Image.Image,
    box: list[float] | tuple[float, float, float, float],
    *,
    upscale_min: int = 680,
    max_upscale: float = 4.0,
) -> Image.Image:
    """Ritaglia usando coordinate normalizzate [x1, y1, x2, y2] in [0.0, 1.0]."""
    if len(box) != 4:
        raise ValueError("`box` deve contenere esattamente 4 numeri: [x1, y1, x2, y2].")
    x1, y1, x2, y2 = (max(0.0, min(1.0, float(v))) for v in box)
    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1

    w, h = img.size
    px1, py1 = int(round(x1 * w)), int(round(y1 * h))
    px2, py2 = int(round(x2 * w)), int(round(y2 * h))
    if px2 - px1 < 16 or py2 - py1 < 16:
        raise ValueError("Area di ritaglio troppo piccola (minimo 16×16 pixel).")

    crop = img.crop((px1, py1, px2, py2))
    cw, ch = crop.size
    longest = max(cw, ch)
    if longest < upscale_min:
        factor = min(max_upscale, upscale_min / float(longest))
        crop = crop.resize(
            (int(round(cw * factor)), int(round(ch * factor))),
            Image.Resampling.LANCZOS,
        )
    return crop


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_grid_overlay(
    img: Image.Image,
    *,
    cols: int = 3,
    rows: int = 3,
) -> Image.Image:
    """Aggiunge una griglia con etichette coordinate 0.0–1.0 per guidare i ritagli."""
    out = img.copy()
    draw = ImageDraw.Draw(out)
    w, h = out.size
    font_size = max(14, min(30, int(min(w, h) * 0.032)))
    font = _load_font(font_size)

    def _badge(xy: tuple[int, int], text: str) -> None:
        bbox = draw.textbbox(xy, text, font=font)
        pad = 3
        draw.rectangle(
            (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad),
            fill=(0, 0, 0),
        )
        draw.text(xy, text, fill=(255, 255, 0), font=font)

    for i in range(1, cols):
        x = int(round(w * i / cols))
        draw.line([(x, 0), (x, h)], fill=(0, 0, 0), width=3)
        draw.line([(x, 0), (x, h)], fill=(255, 255, 0), width=1)
        _badge((min(w - 50, x + 4), 4), f"x={i / cols:.2f}")

    for j in range(1, rows):
        y = int(round(h * j / rows))
        draw.line([(0, y), (w, y)], fill=(0, 0, 0), width=3)
        draw.line([(0, y), (w, y)], fill=(255, 255, 0), width=1)
        _badge((4, min(h - 24, y + 4)), f"y={j / rows:.2f}")

    _badge((4, 4), "0.0")
    return out


def build_quadrants(
    img: Image.Image,
    *,
    overlap: float = 0.06,
) -> list[tuple[str, Image.Image]]:
    """Restituisce 4 quadranti ad alta risoluzione leggermente sovrapposti."""
    mid_lo = 0.5 + overlap
    mid_hi = 0.5 - overlap
    defs = (
        ("Alto-Sinistra [0.00–0.56, 0.00–0.56]", (0.0, 0.0, mid_lo, mid_lo)),
        ("Alto-Destra [0.44–1.00, 0.00–0.56]", (mid_hi, 0.0, 1.0, mid_lo)),
        ("Basso-Sinistra [0.00–0.56, 0.44–1.00]", (0.0, mid_hi, mid_lo, 1.0)),
        ("Basso-Destra [0.44–1.00, 0.44–1.00]", (mid_hi, mid_hi, 1.0, 1.0)),
    )
    return [(label, crop_normalized(img, box, upscale_min=680)) for label, box in defs]


def image_to_jpeg_bytes(
    img: Image.Image,
    *,
    max_side: int = 1600,
    quality: int = 88,
) -> bytes:
    work = img.convert("RGB")
    w, h = work.size
    longest = max(w, h)
    if longest > max_side:
        ratio = max_side / float(longest)
        work = work.resize(
            (int(round(w * ratio)), int(round(h * ratio))),
            Image.Resampling.LANCZOS,
        )
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def bytes_to_data_url(image_bytes: bytes, *, mime: str = "image/jpeg") -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{encoded}"