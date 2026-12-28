from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError
from PIL.ExifTags import GPSTAGS, IFD, TAGS

from src.tools.geo import GeoPoint

_NOISY_INFO_KEYS = frozenset(
    {
        "exif",
        "icc_profile",
        "jfif",
        "jfif_version",
        "jfif_unit",
        "jfif_density",
        "progressive",
        "progression",
        "transparency",
        "gamma",
        "chromaticity",
        "srgb",
        "dpi",
        "adobe",
        "adobe_transform",
        "loop",
        "duration",
        "background",
        "extension",
    }
)
_MAX_VALUE_LEN = 800


@dataclass(frozen=True)
class ImageMetadataReport:
    filename: str
    file_size_bytes: int
    sha256_short: str
    format: str
    mode: str
    width: int
    height: int
    exif_tags: dict[str, str]
    text_chunks: dict[str, str]
    gps_point: GeoPoint | None
    warnings: tuple[str, ...] = ()


def _truncate(text: str, limit: int = _MAX_VALUE_LEN) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + " [...troncato]"


def _decode_bytes(raw: bytes, *, tag_name: str = "") -> str:
    if not raw:
        return ""

    payload = raw
    preferred_encodings: tuple[str, ...] = ("utf-8", "latin-1")

    if tag_name == "UserComment" and len(raw) >= 8:
        prefix = raw[:8]
        payload = raw[8:]
        if prefix.startswith(b"ASCII"):
            preferred_encodings = ("ascii", "latin-1")
        elif prefix.startswith(b"UNICODE"):
            preferred_encodings = ("utf-16-le", "utf-16-be", "utf-8")
        elif prefix.startswith(b"UTF-8"):
            preferred_encodings = ("utf-8", "latin-1")
        elif prefix == b"\x00" * 8:
            preferred_encodings = ("utf-8", "latin-1")

    for enc in preferred_encodings:
        try:
            decoded = payload.decode(enc).replace("\x00", "").strip()
        except UnicodeDecodeError:
            continue
        if not decoded:
            continue
        printable_ratio = sum(ch.isprintable() or ch in "\n\r\t" for ch in decoded) / len(decoded)
        if printable_ratio >= 0.85:
            return _truncate(decoded)

    return f"<binario: {len(raw)} byte>"


def _format_value(value: Any, *, tag_name: str = "") -> str:
    if isinstance(value, bytes):
        return _decode_bytes(value, tag_name=tag_name)
    if isinstance(value, (tuple, list)):
        if len(value) > 8:
            return f"<sequenza: {len(value)} elementi>"
        return ", ".join(_format_value(item) for item in value)
    return _truncate(str(value))


def _rational_to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _parse_gps_axis(values: Any, ref_raw: Any, neg_ref: str) -> float | None:
    if not isinstance(values, (tuple, list)) or len(values) != 3:
        return None
    deg = _rational_to_float(values[0])
    minutes = _rational_to_float(values[1])
    seconds = _rational_to_float(values[2])
    if deg is None or minutes is None or seconds is None:
        return None

    decimal = abs(deg) + minutes / 60.0 + seconds / 3600.0
    if isinstance(ref_raw, bytes):
        ref = ref_raw.decode("ascii", errors="ignore").strip().upper()
    else:
        ref = str(ref_raw or "").strip().upper()
    return -decimal if ref == neg_ref else decimal


def _extract_gps_point(gps_ifd: dict[int, Any]) -> GeoPoint | None:
    if not gps_ifd:
        return None
    lat = _parse_gps_axis(gps_ifd.get(2), gps_ifd.get(1), "S")
    lon = _parse_gps_axis(gps_ifd.get(4), gps_ifd.get(3), "W")
    if lat is None or lon is None:
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return GeoPoint(lat=lat, lon=lon)


def extract_image_metadata(image_path: str | Path) -> ImageMetadataReport:
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Immagine non trovata: {path}")

    raw_bytes = path.read_bytes()
    sha256_short = hashlib.sha256(raw_bytes).hexdigest()[:12]
    exif_tags: dict[str, str] = {}
    text_chunks: dict[str, str] = {}
    warnings: list[str] = []
    gps_point: GeoPoint | None = None

    try:
        with Image.open(path) as img:
            img_format = img.format or "Sconosciuto"
            img_mode = img.mode
            width, height = img.size

            for key, value in img.info.items():
                key_s = str(key)
                if key_s.lower() in _NOISY_INFO_KEYS:
                    continue
                if isinstance(value, (str, bytes)):
                    formatted = _format_value(value, tag_name=key_s)
                    if formatted and not formatted.startswith("<binario:"):
                        text_chunks[key_s] = formatted

            exif = img.getexif()
            for tag_id, value in exif.items():
                if tag_id in (IFD.Exif, IFD.GPSInfo):
                    continue
                tag_name = TAGS.get(tag_id, f"Tag_{tag_id}")
                formatted = _format_value(value, tag_name=tag_name)
                if formatted:
                    exif_tags[tag_name] = formatted

            try:
                sub_exif = exif.get_ifd(IFD.Exif)
            except (KeyError, ValueError, TypeError):
                sub_exif = {}
                warnings.append("Impossibile leggere il blocco Exif secondario.")

            for tag_id, value in sub_exif.items():
                tag_name = TAGS.get(tag_id, f"Exif_{tag_id}")
                formatted = _format_value(value, tag_name=tag_name)
                if formatted:
                    exif_tags[tag_name] = formatted

            try:
                gps_ifd = exif.get_ifd(IFD.GPSInfo)
            except (KeyError, ValueError, TypeError):
                gps_ifd = {}
                warnings.append("Impossibile leggere i tag GPS.")

            if gps_ifd:
                gps_point = _extract_gps_point(gps_ifd)
                for tag_id, value in gps_ifd.items():
                    tag_name = GPSTAGS.get(tag_id, f"GPS_{tag_id}")
                    exif_tags[tag_name] = _format_value(value, tag_name=tag_name)
    except UnidentifiedImageError as exc:
        raise ValueError(f"Formato immagine non valido o file danneggiato: {path.name}") from exc

    return ImageMetadataReport(
        filename=path.name,
        file_size_bytes=len(raw_bytes),
        sha256_short=sha256_short,
        format=img_format,
        mode=img_mode,
        width=width,
        height=height,
        exif_tags=exif_tags,
        text_chunks=text_chunks,
        gps_point=gps_point,
        warnings=tuple(warnings),
    )