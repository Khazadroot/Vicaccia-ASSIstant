from __future__ import annotations

import re
from dataclasses import dataclass

_DMS_RE = re.compile(
    r"([NSEW])?\s*(?<![.,\d])([+-]?\d{1,3})\s*°\s*(\d{1,2})\s*'\s*(\d{1,2}(?:[.,]\d+)?)\s*\"?\s*([NSEW])?",
    re.IGNORECASE,
)
_DDM_RE = re.compile(
    r"([NSEW])?\s*(?<![.,\d])([+-]?\d{1,3})\s*°\s*(\d{1,2}(?:[.,]\d+)?)\s*'?\s*([NSEW])?",
    re.IGNORECASE,
)
_DMS_PLAIN_RE = re.compile(
    r"([NSEW])?\s*([+-]?\d{1,3})\s+(\d{1,2})\s+(\d{1,2}(?:[.,]\d+)?)\s*([NSEW])?",
    re.IGNORECASE,
)
_DEC_RE = re.compile(
    r"([NSEW])?\s*([+-]?\d{1,3}(?:\.\d+)?)\s*°?\s*([NSEW])?",
    re.IGNORECASE,
)
_DEC_WITH_DEG_RE = re.compile(r"\d+[.,]\d+\s*°")


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lon: float

    def to_decimal_str(self) -> str:
        return f"{self.lat:.6f}, {self.lon:.6f}"

    @staticmethod
    def _format_dms_axis(value: float, pos: str, neg: str) -> str:
        hemi = pos if value >= 0 else neg
        abs_val = abs(value)
        deg = int(abs_val)
        rem_min = (abs_val - deg) * 60.0
        minutes = int(rem_min)
        seconds = round((rem_min - minutes) * 60.0, 2)

        if seconds >= 60.0:
            seconds = 0.0
            minutes += 1
        if minutes >= 60:
            minutes = 0
            deg += 1

        return f"{deg}°{minutes:02d}'{seconds:05.2f}\"{hemi}"

    def to_dms_str(self) -> str:
        lat_s = self._format_dms_axis(self.lat, "N", "S")
        lon_s = self._format_dms_axis(self.lon, "E", "W")
        return f"{lat_s} {lon_s}"

    @property
    def google_maps_url(self) -> str:
        return f"https://www.google.com/maps?q={self.lat:.6f},{self.lon:.6f}"

    @property
    def street_view_url(self) -> str:
        return (
            "https://www.google.com/maps/@?api=1&map_action=pano"
            f"&viewpoint={self.lat:.6f},{self.lon:.6f}"
        )

    @property
    def openstreetmap_url(self) -> str:
        return (
            f"https://www.openstreetmap.org/?mlat={self.lat:.6f}"
            f"&mlon={self.lon:.6f}#map=17/{self.lat:.6f}/{self.lon:.6f}"
        )


def _normalize_symbols(raw: str) -> str:
    return (
        raw.replace("º", "°")
        .replace("′", "'")
        .replace("’", "'")
        .replace("″", '"')
        .replace("”", '"')
        .replace("−", "-")
        .strip()
    )


def _apply_hemisphere(value: float, pre: str | None, post: str | None) -> tuple[float, str | None]:
    p1 = pre.upper() if pre else None
    p2 = post.upper() if post else None
    if p1 and p2 and p1 != p2:
        raise ValueError(f"Emisferi in conflitto: {p1} e {p2}.")
    hemi = p1 or p2
    if hemi in {"S", "W"}:
        return -abs(value), hemi
    if hemi in {"N", "E"}:
        return abs(value), hemi
    return value, None


def _build_point(
    first_val: float,
    first_hemi: str | None,
    second_val: float,
    second_hemi: str | None,
) -> GeoPoint:
    lat_hemis = {"N", "S"}
    lon_hemis = {"E", "W"}

    if first_hemi in lat_hemis and second_hemi in lat_hemis:
        raise ValueError("Entrambe le coordinate sono indicate come latitudine (N/S).")
    if first_hemi in lon_hemis and second_hemi in lon_hemis:
        raise ValueError("Entrambe le coordinate sono indicate come longitudine (E/W).")

    if first_hemi in lon_hemis or second_hemi in lat_hemis:
        lat, lon = second_val, first_val
    else:
        lat, lon = first_val, second_val

    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitudine fuori intervallo (-90..90): {lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Longitudine fuori intervallo (-180..180): {lon}")

    return GeoPoint(lat=lat, lon=lon)


def _dms_to_decimal(deg_s: str, min_s: str, sec_s: str) -> float:
    deg = float(deg_s)
    minutes = float(min_s)
    seconds = float(sec_s.replace(",", "."))
    if not (0.0 <= minutes < 60.0 and 0.0 <= seconds < 60.0):
        raise ValueError("Primi e secondi devono essere compresi tra 0 e 59.99.")
    sign = -1.0 if deg < 0 or deg_s.startswith("-") else 1.0
    return sign * (abs(deg) + minutes / 60.0 + seconds / 3600.0)


def parse_coordinates(raw: str) -> GeoPoint:
    text = _normalize_symbols(raw)
    if not text:
        raise ValueError("Inserisci una coppia di coordinate.")

    if not _DEC_WITH_DEG_RE.search(text):
        dms_matches = list(_DMS_RE.finditer(text))
        if len(dms_matches) == 2:
            vals = [
                _apply_hemisphere(
                    _dms_to_decimal(m.group(2), m.group(3), m.group(4)),
                    m.group(1),
                    m.group(5),
                )
                for m in dms_matches
            ]
            return _build_point(vals[0][0], vals[0][1], vals[1][0], vals[1][1])

        ddm_matches = list(_DDM_RE.finditer(text))
        if len(ddm_matches) == 2:
            vals = [
                _apply_hemisphere(
                    _dms_to_decimal(m.group(2), m.group(3).replace(",", "."), "0"),
                    m.group(1),
                    m.group(4),
                )
                for m in ddm_matches
            ]
            return _build_point(vals[0][0], vals[0][1], vals[1][0], vals[1][1])

        plain_matches = list(_DMS_PLAIN_RE.finditer(text))
        if len(plain_matches) == 2:
            vals = [
                _apply_hemisphere(
                    _dms_to_decimal(m.group(2), m.group(3), m.group(4)),
                    m.group(1),
                    m.group(5),
                )
                for m in plain_matches
            ]
            return _build_point(vals[0][0], vals[0][1], vals[1][0], vals[1][1])

    dec_text = text.replace(";", " ")
    if ";" in text or ("." not in dec_text and dec_text.count(",") == 2):
        dec_text = dec_text.replace(",", ".")
    else:
        dec_text = dec_text.replace(",", " ")

    dec_matches = list(_DEC_RE.finditer(dec_text))
    if len(dec_matches) == 2:
        vals = [
            _apply_hemisphere(float(m.group(2)), m.group(1), m.group(3))
            for m in dec_matches
        ]
        return _build_point(vals[0][0], vals[0][1], vals[1][0], vals[1][1])

    raise ValueError(
        "Formato non riconosciuto. Esempi validi: "
        "40°39'45\"N 14°25'36\"E oppure 40.6625, 14.4267."
    )