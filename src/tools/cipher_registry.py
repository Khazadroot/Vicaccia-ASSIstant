from __future__ import annotations

import base64
import json
import math
import os
import re
import tempfile
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALPHABET_26 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALPHABET_21_IT = "ABCDEFGHILMNOPQRSTUVZ"

_IT_FREQ: dict[str, float] = {
    "E": 11.79, "A": 11.74, "I": 11.28, "O": 9.83, "N": 6.88,
    "L": 6.51, "R": 6.37, "T": 5.62, "S": 4.98, "C": 4.50,
    "D": 3.73, "P": 3.05, "U": 3.01, "M": 2.51, "V": 2.10,
    "G": 1.64, "H": 1.54, "F": 0.95, "B": 0.92, "Q": 0.51,
    "Z": 0.49, "J": 0.05, "K": 0.05, "W": 0.05, "X": 0.05, "Y": 0.05,
}

_IT_COMMON_WORDS = frozenset({
    "IL", "LO", "LA", "LI", "LE", "GLI", "UN", "UNO", "UNA", "DI", "DEL",
    "DELLO", "DELLA", "DEI", "DEGLI", "DELLE", "DA", "DAL", "DALLA", "IN",
    "NEL", "NELLO", "NELLA", "NELLE", "SU", "SUL", "SULLA", "PER", "CON",
    "TRA", "FRA", "CHE", "CHI", "NON", "NE", "MA", "SE", "SI", "PIU",
    "SONO", "SEI", "ERA", "SON", "COME", "DOVE", "QUANDO", "QUI", "QUA",
    "ALLA", "ALLE", "ALLO", "CERCA", "TROVA", "SOLO", "PRIMA", "DOPO",
    "INFINE", "CHIESA", "SAN", "SANTA", "VIA", "PIAZZA", "MONTE", "MARE",
    "TORRE", "SOPRA", "SOTTO", "DENTRO", "FUORI", "DESTRA", "SINISTRA",
    "NORD", "SUD", "EST", "OVEST", "NO", "AL", "AI", "CI", "VI", "MI", "TI",
})

_MORSE_MAP: dict[str, str] = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E",
    "..-.": "F", "--.": "G", "....": "H", "..": "I", ".---": "J",
    "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O",
    ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T",
    "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y",
    "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9",
    ".-.-.-": ".", "--..--": ",", "..--..": "?", "-..-.": "/", "-....-": "-",
}
_MORSE_REV = {v: k for k, v in _MORSE_MAP.items()}

_POLYBIUS_GRID = "ABCDEFGHIKLMNOPQRSTUVWXYZ"  # J -> I


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def score_italian(text: str) -> float:
    clean = strip_accents(text).upper()
    letters = [ch for ch in clean if "A" <= ch <= "Z"]
    if not letters:
        return -999.0

    freq_score = sum(_IT_FREQ.get(ch, 0.0) for ch in letters) / len(letters)
    # Penalizza eccessi di lettere rare in italiano
    rare_ratio = sum(1 for ch in letters if ch in "JKWXY") / len(letters)
    words = re.findall(r"[A-Z]+", clean)
    word_hits = sum(1 for w in words if w in _IT_COMMON_WORDS)
    word_bonus = (word_hits * 4.5) / max(1, len(words)) if words else 0.0
    # Bonus leggero per alternanza vocali ragionevole (italiano ~45-50%)
    vowels = sum(1 for ch in letters if ch in "AEIOU") / len(letters)
    vowel_penalty = abs(vowels - 0.47) * 14.0
    return round(freq_score + word_bonus - (rare_ratio * 25.0) - vowel_penalty, 2)


def _is_mostly_printable(text: str) -> bool:
    if not text:
        return False
    ok = sum(1 for ch in text if ch.isprintable() or ch in "\n\r\t")
    return (ok / len(text)) >= 0.90


def _alphabet_shift(text: str, shift: int, alphabet: str = ALPHABET_26) -> str:
    alpha = alphabet.upper()
    n = len(alpha)
    idx_map = {ch: i for i, ch in enumerate(alpha)}
    out: list[str] = []
    for ch in text:
        base = strip_accents(ch).upper()
        if base in idx_map:
            mapped = alpha[(idx_map[base] + shift) % n]
            out.append(mapped.lower() if ch.islower() else mapped)
        else:
            out.append(ch)
    return "".join(out)


def _alphabet_atbash(text: str, alphabet: str = ALPHABET_26) -> str:
    alpha = alphabet.upper()
    n = len(alpha)
    idx_map = {ch: i for i, ch in enumerate(alpha)}
    out: list[str] = []
    for ch in text:
        base = strip_accents(ch).upper()
        if base in idx_map:
            mapped = alpha[n - 1 - idx_map[base]]
            out.append(mapped.lower() if ch.islower() else mapped)
        else:
            out.append(ch)
    return "".join(out)


def _caesar_shift(text: str, shift: int = 3, alphabet: str = ALPHABET_26) -> str:
    return _alphabet_shift(text, int(shift), alphabet or ALPHABET_26)


def _caesar_brute_force(text: str, top_n: int = 6, alphabet: str = ALPHABET_26) -> str:
    alpha = (alphabet or ALPHABET_26).upper()
    n = len(alpha)
    limit = max(1, min(int(top_n), n - 1))
    candidates: list[tuple[float, int, str]] = []
    for shift in range(1, n):
        decoded = _alphabet_shift(text, shift, alpha)
        candidates.append((score_italian(decoded), shift, decoded))
    candidates.sort(key=lambda item: item[0], reverse=True)
    lines = [
        f"shift +{shift} (eq. -{n - shift}) [score {sc:.2f}]: {dec}"
        for sc, shift, dec in candidates[:limit]
    ]
    return "\n".join(lines)


def _reverse(text: str, mode: str = "all") -> str:
    if mode == "words":
        return "\n".join(
            " ".join(word[::-1] for word in line.split(" "))
            for line in text.splitlines()
        )
    if mode == "lines":
        return "\n".join(text.splitlines()[::-1])
    return text[::-1]


def _rot47(text: str) -> str:
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 33 <= code <= 126:
            out.append(chr(33 + ((code - 33 + 47) % 94)))
        else:
            out.append(ch)
    return "".join(out)


def _vigenere(text: str, key: str, *, decrypt: bool = True, alphabet: str = ALPHABET_26) -> str:
    alpha = (alphabet or ALPHABET_26).upper()
    n = len(alpha)
    idx_map = {ch: i for i, ch in enumerate(alpha)}
    clean_key = [idx_map[c] for c in strip_accents(key).upper() if c in idx_map]
    if not clean_key:
        raise ValueError("La chiave Vigenère deve contenere almeno una lettera valida.")

    out: list[str] = []
    ki = 0
    for ch in text:
        base = strip_accents(ch).upper()
        if base in idx_map:
            shift = clean_key[ki % len(clean_key)]
            pos = (idx_map[base] - shift) % n if decrypt else (idx_map[base] + shift) % n
            mapped = alpha[pos]
            out.append(mapped.lower() if ch.islower() else mapped)
            ki += 1
        else:
            out.append(ch)
    return "".join(out)


def _beaufort(text: str, key: str, alphabet: str = ALPHABET_26) -> str:
    alpha = (alphabet or ALPHABET_26).upper()
    n = len(alpha)
    idx_map = {ch: i for i, ch in enumerate(alpha)}
    clean_key = [idx_map[c] for c in strip_accents(key).upper() if c in idx_map]
    if not clean_key:
        raise ValueError("La chiave Beaufort deve contenere almeno una lettera valida.")

    out: list[str] = []
    ki = 0
    for ch in text:
        base = strip_accents(ch).upper()
        if base in idx_map:
            k = clean_key[ki % len(clean_key)]
            mapped = alpha[(k - idx_map[base]) % n]
            out.append(mapped.lower() if ch.islower() else mapped)
            ki += 1
        else:
            out.append(ch)
    return "".join(out)


def _morse_decode(text: str) -> str:
    normalized = text.replace("·", ".").replace("—", "-").replace("–", "-").replace("|", "/")
    words_raw = re.split(r"\s*/\s*|\s{3,}|\n+", normalized.strip())
    decoded_words: list[str] = []
    for word in words_raw:
        if not word.strip():
            continue
        chars = [_MORSE_MAP.get(tok, "?") for tok in word.split()]
        decoded_words.append("".join(chars))
    return " ".join(decoded_words)


def _morse_encode(text: str) -> str:
    words: list[str] = []
    for word in strip_accents(text).upper().split():
        tokens = [_MORSE_REV[ch] for ch in word if ch in _MORSE_REV]
        if tokens:
            words.append(" ".join(tokens))
    return " / ".join(words)


def _a1z26_decode(text: str, alphabet: str = "26") -> str:
    alpha = ALPHABET_21_IT if str(alphabet) == "21" else (
        ALPHABET_26 if str(alphabet) == "26" else str(alphabet).upper()
    )
    normalized = text.replace("|", "/")
    words_raw = re.split(r"\s*/\s*|\s{2,}|\n+", normalized.strip())
    out_words: list[str] = []
    for w in words_raw:
        nums = re.findall(r"\d+", w)
        if not nums:
            continue
        chars = [
            alpha[int(tok) - 1] if 1 <= int(tok) <= len(alpha) else "?"
            for tok in nums
        ]
        out_words.append("".join(chars))
    return " ".join(out_words)


def _a1z26_encode(text: str, alphabet: str = "26") -> str:
    alpha = ALPHABET_21_IT if str(alphabet) == "21" else (
        ALPHABET_26 if str(alphabet) == "26" else str(alphabet).upper()
    )
    idx_map = {ch: i + 1 for i, ch in enumerate(alpha)}
    words: list[str] = []
    for w in strip_accents(text).upper().split():
        nums = [str(idx_map[ch]) for ch in w if ch in idx_map]
        if nums:
            words.append("-".join(nums))
    return " / ".join(words)


def _base64_decode(text: str) -> str:
    compact = re.sub(r"\s+", "", text)
    compact += "=" * ((-len(compact)) % 4)
    raw = base64.b64decode(compact.encode("ascii"), validate=False)
    return raw.decode("utf-8", errors="replace")


def _base64_encode(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _hex_decode(text: str) -> str:
    cleaned = re.sub(r"0x", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"[\s:,\-]+", "", cleaned)
    raw = bytes.fromhex(cleaned)
    return raw.decode("utf-8", errors="replace")


def _binary_decode(text: str) -> str:
    bits = re.sub(r"[^01]", "", text)
    if not bits or len(bits) % 8 != 0:
        raise ValueError("Il binario deve contenere un multiplo di 8 bit (0 e 1).")
    raw = bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    return raw.decode("utf-8", errors="replace")


def _rail_fence_pattern(length: int, rails: int) -> list[int]:
    pattern: list[int] = []
    row, step = 0, 1
    for _ in range(length):
        pattern.append(row)
        if row == 0:
            step = 1
        elif row == rails - 1:
            step = -1
        row += step
    return pattern


def _rail_fence_encrypt(text: str, rails: int = 3) -> str:
    r = int(rails)
    if r < 2 or r >= len(text):
        return text
    buckets: list[list[str]] = [[] for _ in range(r)]
    for ch, row in zip(text, _rail_fence_pattern(len(text), r)):
        buckets[row].append(ch)
    return "".join("".join(b) for b in buckets)


def _rail_fence_decrypt(text: str, rails: int = 3) -> str:
    r = int(rails)
    if r < 2 or r >= len(text):
        return text
    pattern = _rail_fence_pattern(len(text), r)
    counts = [pattern.count(i) for i in range(r)]
    rails_data: list[list[str]] = []
    pos = 0
    for c in counts:
        rails_data.append(list(text[pos : pos + c]))
        pos += c
    cursors = [0] * r
    out: list[str] = []
    for row in pattern:
        out.append(rails_data[row][cursors[row]])
        cursors[row] += 1
    return "".join(out)


def _affine(
    text: str,
    a: int = 5,
    b: int = 8,
    *,
    decrypt: bool = True,
    alphabet: str = ALPHABET_26,
) -> str:
    alpha = (alphabet or ALPHABET_26).upper()
    n = len(alpha)
    a_int, b_int = int(a), int(b)
    if math.gcd(a_int, n) != 1:
        raise ValueError(f"'a' ({a_int}) deve essere coprimo con la lunghezza alfabeto ({n}).")
    inv_a = pow(a_int, -1, n)
    idx_map = {ch: i for i, ch in enumerate(alpha)}
    out: list[str] = []
    for ch in text:
        base = strip_accents(ch).upper()
        if base in idx_map:
            y = idx_map[base]
            x = (inv_a * (y - b_int)) % n if decrypt else (a_int * y + b_int) % n
            mapped = alpha[x]
            out.append(mapped.lower() if ch.islower() else mapped)
        else:
            out.append(ch)
    return "".join(out)


def _polybius_decode(text: str) -> str:
    normalized = text.replace("|", "/")
    words_raw = re.split(r"\s*/\s*|\s{2,}|\n+", normalized.strip())
    out_words: list[str] = []
    for w in words_raw:
        digits = re.sub(r"[^1-5]", "", w)
        if not digits:
            continue
        chars: list[str] = []
        for i in range(0, len(digits), 2):
            if i + 1 >= len(digits):
                chars.append("?")
                break
            row, col = int(digits[i]) - 1, int(digits[i + 1]) - 1
            chars.append(_POLYBIUS_GRID[row * 5 + col])
        out_words.append("".join(chars))
    return " ".join(out_words)


def _bacon_decode(text: str, variant: str = "24") -> str:
    clean = strip_accents(text).upper().replace("0", "A").replace("1", "B")
    groups = re.findall(r"[AB]{5}", clean)
    if not groups:
        raise ValueError("Nessun gruppo Baconiano da 5 caratteri A/B (o 0/1) trovato.")
    alpha = "ABCDEFGHIKLMNOPQRSTUWXYZ" if str(variant) == "24" else ALPHABET_26
    out: list[str] = []
    for g in groups:
        val = int(g.replace("A", "0").replace("B", "1"), 2)
        out.append(alpha[val] if 0 <= val < len(alpha) else "?")
    return "".join(out)


def _extract_letters(text: str, mode: str = "first_line", n: int = 1) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    idx = max(0, int(n) - 1)
    if mode == "first_line":
        picked = "".join(ln[0] for ln in lines if ln)
        return f"{picked} (inverso: {picked[::-1]})"
    if mode == "last_line":
        picked = "".join(re.findall(r"[A-Za-zÀ-ÿ0-9]", ln)[-1] for ln in lines if re.findall(r"[A-Za-zÀ-ÿ0-9]", ln))
        return f"{picked} (inverso: {picked[::-1]})"
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    if mode == "first_word":
        picked = "".join(w[0] for w in words if w)
        return f"{picked} (inverso: {picked[::-1]})"
    if mode == "last_word":
        picked = "".join(w[-1] for w in words if w)
        return f"{picked} (inverso: {picked[::-1]})"
    if mode == "nth_word_letter":
        return "".join(w[idx] for w in words if idx < len(w))
    if mode == "nth_line_letter":
        return "".join(ln[idx] for ln in lines if idx < len(ln))
    raise ValueError(f"Modalità estrazione sconosciuta: {mode}")


def _anagram_info(text: str) -> str:
    letters = "".join(ch for ch in strip_accents(text).upper() if "A" <= ch <= "Z")
    vowels = "".join(ch for ch in letters if ch in "AEIOU")
    consonants = "".join(ch for ch in letters if ch not in "AEIOU")
    sorted_letters = "".join(sorted(letters))
    return (
        f"Lettere ({len(letters)}): {sorted_letters} | "
        f"Vocali ({len(vowels)}): {vowels} | "
        f"Consonanti ({len(consonants)}): {consonants}"
    )


def _apply_mapping(
    text: str,
    mapping: Mapping[str, str],
    *,
    separator: str = "",
    join_with: str = "",
    reverse_map: bool = False,
    case_insensitive: bool = True,
) -> str:
    if not mapping:
        raise ValueError("Tabella di sostituzione vuota.")
    active_map: dict[str, str] = (
        {str(v): str(k) for k, v in mapping.items()}
        if reverse_map
        else {str(k): str(v) for k, v in mapping.items()}
    )
    lookup = (
        {k.upper(): v for k, v in active_map.items()}
        if case_insensitive
        else dict(active_map)
    )

    if separator:
        lines_out: list[str] = []
        for line in text.splitlines():
            tokens = line.split(separator)
            mapped_tokens: list[str] = []
            for tok in tokens:
                key = tok.upper() if case_insensitive else tok
                if key in lookup:
                    mapped_tokens.append(lookup[key])
                else:
                    mapped_tokens.append(tok)
            lines_out.append(join_with.join(mapped_tokens))
        return "\n".join(lines_out)

    # Scansione longest-match: evita doppie sostituzioni accidentali
    keys_sorted = sorted(active_map.keys(), key=len, reverse=True)
    out: list[str] = []
    i = 0
    while i < len(text):
        matched = False
        for k in keys_sorted:
            if not k:
                continue
            chunk = text[i : i + len(k)]
            cmp_chunk = chunk.upper() if case_insensitive else chunk
            cmp_k = k.upper() if case_insensitive else k
            if cmp_chunk == cmp_k:
                val = active_map[k]
                if len(k) == 1 and len(val) == 1 and chunk.islower():
                    out.append(val.lower())
                else:
                    out.append(val)
                i += len(k)
                matched = True
                break
        if not matched:
            out.append(text[i])
            i += 1
    return "".join(out)


def _substitute(
    text: str,
    mapping: Mapping[str, str] | None = None,
    from_alphabet: str = "",
    to_alphabet: str = "",
    separator: str = "",
    join_with: str = "",
    reverse_map: bool = False,
) -> str:
    if mapping:
        return _apply_mapping(
            text,
            mapping,
            separator=separator,
            join_with=join_with,
            reverse_map=bool(reverse_map),
        )
    if from_alphabet and to_alphabet:
        if len(from_alphabet) != len(to_alphabet):
            raise ValueError("from_alphabet e to_alphabet devono avere la stessa lunghezza.")
        pair_map = dict(zip(from_alphabet, to_alphabet))
        return _apply_mapping(
            text,
            pair_map,
            separator=separator,
            join_with=join_with,
            reverse_map=bool(reverse_map),
        )
    raise ValueError("Fornisci `mapping` oppure sia `from_alphabet` sia `to_alphabet`.")


def _auto_scan(text: str) -> str:
    findings: list[str] = []
    stripped = text.strip()
    if not stripped:
        return "Testo vuoto."

    # Morse
    if re.fullmatch(r"[\.\-·—–/\|\s]+", stripped) and any(c in stripped for c in ".-·—–"):
        findings.append(f"[Morse] {_morse_decode(stripped)}")

    # Binario
    bits = re.sub(r"\s+", "", stripped)
    if re.fullmatch(r"[01]{8,}", bits) and len(bits) % 8 == 0:
        try:
            dec = _binary_decode(bits)
            if _is_mostly_printable(dec):
                findings.append(f"[Binario] {dec}")
        except ValueError:
            pass

    # Baconiano
    clean_b = strip_accents(stripped).upper().replace("0", "A").replace("1", "B")
    if re.fullmatch(r"[AB\s/\-|]+", clean_b) and len(re.findall(r"[AB]{5}", clean_b)) >= 2:
        try:
            findings.append(f"[Bacon 24] {_bacon_decode(stripped, '24')}")
            findings.append(f"[Bacon 26] {_bacon_decode(stripped, '26')}")
        except ValueError:
            pass

    # A1Z26
    if re.fullmatch(r"[\d\s\-,\./|]+", stripped) and re.search(r"\d", stripped):
        nums = [int(n) for n in re.findall(r"\d+", stripped)]
        if nums and all(1 <= n <= 26 for n in nums):
            findings.append(f"[A1Z26 (26)] {_a1z26_decode(stripped, '26')}")
            if all(n <= 21 for n in nums):
                findings.append(f"[A1Z26 (21 IT)] {_a1z26_decode(stripped, '21')}")

    # Polibio
    digits = re.sub(r"[\s/\-|]+", "", stripped)
    if re.fullmatch(r"[1-5]{4,}", digits) and len(digits) % 2 == 0:
        findings.append(f"[Polibio 5x5] {_polybius_decode(stripped)}")

    # Hex
    hex_clean = re.sub(r"0x", "", stripped, flags=re.IGNORECASE)
    hex_clean = re.sub(r"[\s:,\-]+", "", hex_clean)
    if re.fullmatch(r"[0-9a-fA-F]{6,}", hex_clean) and len(hex_clean) % 2 == 0:
        try:
            dec = _hex_decode(stripped)
            if _is_mostly_printable(dec):
                findings.append(f"[Hex] {dec}")
        except ValueError:
            pass

    # Base64 (solo se plausibile e leggibile)
    b64_clean = re.sub(r"\s+", "", stripped)
    if len(b64_clean) >= 8 and re.fullmatch(r"[A-Za-z0-9+/=]+", b64_clean):
        try:
            dec = _base64_decode(b64_clean)
            if _is_mostly_printable(dec) and len(dec) >= 3:
                findings.append(f"[Base64] {dec}")
        except Exception:
            pass

    # Analisi testuale (Atbash, Inversione, Cesare, Acrostici)
    if re.search(r"[A-Za-z]", stripped):
        rev = _reverse(stripped, "all")
        atb = _alphabet_atbash(stripped, ALPHABET_26)
        atb_rev = _reverse(atb, "all")
        findings.append(f"[Inverso] {rev} (score {score_italian(rev):.2f})")
        findings.append(f"[Atbash] {atb} (score {score_italian(atb):.2f})")
        findings.append(f"[Atbash + Inverso] {atb_rev} (score {score_italian(atb_rev):.2f})")
        findings.append("[Cesare top 3]\n" + _caesar_brute_force(stripped, top_n=3))

        lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
        if len(lines) >= 3:
            findings.append(f"[Acrostico iniziali riga] {_extract_letters(stripped, 'first_line')}")
            findings.append(f"[Acrostico finali riga] {_extract_letters(stripped, 'last_line')}")

    return "\n".join(findings) if findings else "Nessun pattern ovvio rilevato."


@dataclass(frozen=True)
class CipherSpec:
    tool_id: str
    label: str
    description: str
    args_hint: str
    is_custom: bool = False
    raw_config: dict[str, Any] | None = None


_MAX_PIPELINE_DEPTH = 6


class CipherRegistry:
    def __init__(self, custom_path: Path | None = None) -> None:
        self.custom_path = Path(custom_path) if custom_path else None
        self._builtins: dict[str, tuple[CipherSpec, Callable[..., str]]] = {}
        self._register_builtins()

    def _register(
        self,
        tool_id: str,
        label: str,
        description: str,
        args_hint: str,
        fn: Callable[..., str],
    ) -> None:
        self._builtins[tool_id] = (
            CipherSpec(tool_id, label, description, args_hint, is_custom=False),
            fn,
        )

    def _register_builtins(self) -> None:
        self._register(
            "auto_scan", "Auto-scanner cifrari",
            "Testa gratis Morse, Binario, Hex, Base64, A1Z26 (26/21), Polibio, Bacon, Inversione, Atbash, Atbash+Inverso, top 3 Cesare e acrostici.",
            '{"text": "..."}',
            lambda text: _auto_scan(text),
        )
        self._register(
            "caesar_shift", "Cesare (shift)",
            "Sposta in avanti le lettere di `shift` posizioni (negativo per tornare indietro).",
            '{"text": "...", "shift": 7, "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, shift=3, alphabet=ALPHABET_26: _caesar_shift(text, shift, alphabet),
        )
        self._register(
            "caesar_brute_force", "Cesare (brute force IT)",
            "Prova tutti gli shift e ordina i risultati per verosimiglianza in italiano.",
            '{"text": "...", "top_n": 6, "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, top_n=6, alphabet=ALPHABET_26: _caesar_brute_force(text, top_n, alphabet),
        )
        self._register(
            "atbash", "Atbash",
            "Inverte l'alfabeto (A<->Z oppure alfabeto personalizzato).",
            '{"text": "...", "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, alphabet=ALPHABET_26: _alphabet_atbash(text, alphabet),
        )
        self._register(
            "reverse", "Inversione testo",
            "Inverte l'intero testo (`all`), ogni singola parola (`words`) o l'ordine delle righe (`lines`).",
            '{"text": "...", "mode": "all"}',
            lambda text, mode="all": _reverse(text, mode),
        )
        self._register(
            "vigenere_decrypt", "Vigenère (decifra)",
            "Decifra Vigenère con una chiave alfabetica.",
            '{"text": "...", "key": "VENTO", "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, key="", alphabet=ALPHABET_26: _vigenere(text, key, decrypt=True, alphabet=alphabet),
        )
        self._register(
            "vigenere_encrypt", "Vigenère (cifra)",
            "Cifra Vigenère con una chiave alfabetica.",
            '{"text": "...", "key": "VENTO", "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, key="", alphabet=ALPHABET_26: _vigenere(text, key, decrypt=False, alphabet=alphabet),
        )
        self._register(
            "beaufort", "Beaufort",
            "Cifrario Beaufort reciproco (cifra e decifra con la stessa operazione).",
            '{"text": "...", "key": "CHIAVE"}',
            lambda text, key="", alphabet=ALPHABET_26: _beaufort(text, key, alphabet),
        )
        self._register(
            "rot47", "ROT47",
            "Ruota caratteri ASCII stampabili (numeri, lettere, simboli).",
            '{"text": "..."}',
            lambda text: _rot47(text),
        )
        self._register(
            "morse_decode", "Morse (decifra)",
            "Converte punti/linee in testo (usa `/` tra parole).",
            '{"text": "..."}',
            lambda text: _morse_decode(text),
        )
        self._register(
            "morse_encode", "Morse (cifra)",
            "Converte testo in codice Morse.",
            '{"text": "..."}',
            lambda text: _morse_encode(text),
        )
        self._register(
            "a1z26_decode", "A1Z26 (decifra)",
            "Converte numeri in lettere. Usa `alphabet: \"21\"` per alfabeto italiano senza J,K,W,X,Y.",
            '{"text": "...", "alphabet": "26"}',
            lambda text, alphabet="26": _a1z26_decode(text, alphabet),
        )
        self._register(
            "a1z26_encode", "A1Z26 (cifra)",
            "Converte lettere in numeri 1-26 (o 1-21).",
            '{"text": "...", "alphabet": "26"}',
            lambda text, alphabet="26": _a1z26_encode(text, alphabet),
        )
        self._register(
            "base64_decode", "Base64 (decifra)",
            "Decodifica stringhe Base64 in testo UTF-8.",
            '{"text": "..."}',
            lambda text: _base64_decode(text),
        )
        self._register(
            "base64_encode", "Base64 (cifra)",
            "Codifica testo UTF-8 in Base64.",
            '{"text": "..."}',
            lambda text: _base64_encode(text),
        )
        self._register(
            "hex_decode", "Hex (decifra)",
            "Converte byte esadecimali in testo UTF-8.",
            '{"text": "..."}',
            lambda text: _hex_decode(text),
        )
        self._register(
            "binary_decode", "Binario (decifra)",
            "Converte gruppi da 8 bit (0/1) in testo UTF-8.",
            '{"text": "..."}',
            lambda text: _binary_decode(text),
        )
        self._register(
            "rail_fence_decrypt", "Rail Fence (decifra)",
            "Decifra trasposizione a zig-zag con `rails` binari.",
            '{"text": "...", "rails": 3}',
            lambda text, rails=3: _rail_fence_decrypt(text, rails),
        )
        self._register(
            "rail_fence_encrypt", "Rail Fence (cifra)",
            "Cifra con trasposizione a zig-zag.",
            '{"text": "...", "rails": 3}',
            lambda text, rails=3: _rail_fence_encrypt(text, rails),
        )
        self._register(
            "affine_decrypt", "Affine (decifra)",
            "Decifra `(a*x + b) mod N` (a coprimo con N).",
            '{"text": "...", "a": 5, "b": 8, "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}',
            lambda text, a=5, b=8, alphabet=ALPHABET_26: _affine(text, a, b, decrypt=True, alphabet=alphabet),
        )
        self._register(
            "polybius_decode", "Polibio 5x5 (decifra)",
            "Converte coppie riga/colonna 1-5 (I/J unite) in lettere.",
            '{"text": "..."}',
            lambda text: _polybius_decode(text),
        )
        self._register(
            "bacon_decode", "Baconiano (decifra)",
            "Converte quintine A/B (o 0/1) in testo (`variant`: \"24\" o \"26\").",
            '{"text": "...", "variant": "24"}',
            lambda text, variant="24": _bacon_decode(text, variant),
        )
        self._register(
            "extract_letters", "Estrattore lettere / acrostici",
            "Modi: `first_line`, `last_line`, `first_word`, `last_word`, `nth_word_letter`, `nth_line_letter`.",
            '{"text": "...", "mode": "first_line", "n": 1}',
            lambda text, mode="first_line", n=1: _extract_letters(text, mode, n),
        )
        self._register(
            "anagram_info", "Analisi anagrammi",
            "Restituisce lettere ordinate, conteggio, vocali e consonanti.",
            '{"text": "..."}',
            lambda text: _anagram_info(text),
        )
        self._register(
            "substitute", "Sostituzione / simboli al volo",
            "Applica una mappa temporanea (`mapping`) o coppia `from_alphabet`/`to_alphabet`.",
            '{"text": "...", "mapping": {"A": "E"}, "separator": "", "join_with": "", "reverse_map": false}',
            lambda text, mapping=None, from_alphabet="", to_alphabet="", separator="", join_with="", reverse_map=False: _substitute(
                text,
                mapping=mapping,
                from_alphabet=from_alphabet,
                to_alphabet=to_alphabet,
                separator=separator,
                join_with=join_with,
                reverse_map=reverse_map,
            ),
        )

    def load_custom_configs(self) -> list[dict[str, Any]]:
        if not self.custom_path or not self.custom_path.is_file():
            return []
        try:
            data = json.loads(self.custom_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict) and item.get("id")]

    def _save_custom_configs(self, configs: list[dict[str, Any]]) -> None:
        if not self.custom_path:
            raise ValueError("Percorso custom_ciphers.json non configurato.")
        self.custom_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=self.custom_path.parent,
            prefix=".custom_ciphers_",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(configs, handle, ensure_ascii=False, indent=2)
            tmp_path.replace(self.custom_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def validate_custom_config(
        self,
        cfg: dict[str, Any],
        *,
        existing: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        cid = re.sub(r"[^a-z0-9_]+", "_", str(cfg.get("id", "")).strip().lower()).strip("_")
        if not cid:
            raise ValueError("L'ID del cifrario è obbligatorio (es. `atbash_invertito`).")
        if cid in self._builtins or cid == "run_pipeline":
            raise ValueError(f"L'ID `{cid}` è riservato a uno strumento di sistema.")

        label = str(cfg.get("label", cid)).strip() or cid
        description = str(cfg.get("description", "")).strip()
        kind = str(cfg.get("kind", "")).strip()

        if kind == "map":
            raw_map = cfg.get("mapping")
            if not isinstance(raw_map, dict) or not raw_map:
                raise ValueError("Un cifrario di tipo `map` richiede un dizionario `mapping` non vuoto.")
            return {
                "id": cid,
                "label": label,
                "description": description or "Tabella di sostituzione personalizzata.",
                "kind": "map",
                "mapping": {str(k): str(v) for k, v in raw_map.items()},
                "separator": str(cfg.get("separator", "")),
                "join_with": str(cfg.get("join_with", "")),
            }

        if kind == "alphabet_shift":
            alphabet = str(cfg.get("alphabet", "")).strip().upper()
            if len(alphabet) < 2 or len(set(alphabet)) != len(alphabet):
                raise ValueError("L'alfabeto personalizzato deve avere almeno 2 caratteri unici.")
            return {
                "id": cid,
                "label": label,
                "description": description or f"Spostamento/Atbash su alfabeto personalizzato ({len(alphabet)} caratteri).",
                "kind": "alphabet_shift",
                "alphabet": alphabet,
                "shift": int(cfg.get("shift", 3)),
                "atbash": bool(cfg.get("atbash", False)),
            }

        if kind == "pipeline":
            steps = cfg.get("steps")
            if not isinstance(steps, list) or not steps:
                raise ValueError("Una `pipeline` richiede una lista `steps` non vuota.")
            known_ids = set(self._builtins.keys()) | {"run_pipeline"}
            all_custom = {c["id"]: c for c in (existing if existing is not None else self.load_custom_configs())}
            known_ids |= set(all_custom.keys())

            cleaned_steps: list[dict[str, Any]] = []
            for idx, step in enumerate(steps, start=1):
                if not isinstance(step, dict) or not step.get("tool"):
                    raise ValueError(f"Passo {idx} non valido: serve la chiave `tool`.")
                t_name = str(step["tool"]).strip()
                if t_name == cid:
                    raise ValueError(f"Ciclo rilevato: `{cid}` non può richiamare se stesso.")
                if t_name not in known_ids:
                    raise ValueError(f"Passo {idx}: strumento `{t_name}` non riconosciuto.")
                args = step.get("args", {})
                if not isinstance(args, dict):
                    raise ValueError(f"Passo {idx}: `args` deve essere un oggetto JSON.")
                cleaned_steps.append({"tool": t_name, "args": args})

            # Verifica cicli indiretti
            temp_custom = dict(all_custom)
            temp_custom[cid] = {"id": cid, "kind": "pipeline", "steps": cleaned_steps}

            def _has_cycle(node: str, visiting: set[str]) -> bool:
                if node in visiting:
                    return True
                item = temp_custom.get(node)
                if not item or item.get("kind") != "pipeline":
                    return False
                visiting.add(node)
                for stp in item.get("steps", []):
                    if _has_cycle(stp["tool"], visiting):
                        return True
                visiting.remove(node)
                return False

            if _has_cycle(cid, set()):
                raise ValueError(f"La pipeline `{cid}` creerebbe un ciclo infinito.")

            return {
                "id": cid,
                "label": label,
                "description": description or "Catena riutilizzabile di cifrari.",
                "kind": "pipeline",
                "steps": cleaned_steps,
            }

        raise ValueError("Il campo `kind` deve essere `map`, `alphabet_shift` oppure `pipeline`.")

    def save_custom_cipher(self, cfg: dict[str, Any]) -> dict[str, Any]:
        configs = self.load_custom_configs()
        validated = self.validate_custom_config(cfg, existing=configs)
        updated = [c for c in configs if c["id"] != validated["id"]]
        updated.append(validated)
        self._save_custom_configs(updated)
        return validated

    def delete_custom_cipher(self, cipher_id: str) -> None:
        configs = self.load_custom_configs()
        updated = [c for c in configs if c["id"] != cipher_id]
        self._save_custom_configs(updated)

    def list_specs(self) -> list[CipherSpec]:
        specs = [spec for spec, _ in self._builtins.values()]
        specs.append(
            CipherSpec(
                "run_pipeline",
                "Catena di cifrari (al volo)",
                "Esegue più cifrari in sequenza passando l'output del passo precedente al successivo.",
                '{"text": "...", "steps": [{"tool": "atbash", "args": {}}, {"tool": "reverse", "args": {"mode": "all"}}]}',
                is_custom=False,
            )
        )
        for cfg in self.load_custom_configs():
            kind = cfg.get("kind", "custom")
            hint = '{"text": "..."}'
            if kind == "map":
                hint = '{"text": "...", "reverse_map": false}'
            elif kind == "alphabet_shift":
                hint = f'{{"text": "...", "shift": {cfg.get("shift", 3)}}}'
            specs.append(
                CipherSpec(
                    tool_id=cfg["id"],
                    label=cfg.get("label", cfg["id"]),
                    description=cfg.get("description", f"Cifrario custom ({kind})"),
                    args_hint=hint,
                    is_custom=True,
                    raw_config=cfg,
                )
            )
        return specs

    def describe_for_prompt(self) -> str:
        lines = []
        for spec in self.list_specs():
            tag = " [CUSTOM]" if spec.is_custom else ""
            lines.append(f"- `{spec.tool_id}`{tag}: {spec.description} | args: `{spec.args_hint}`")
        return "\n".join(lines)

    def execute(
        self,
        tool_id: str,
        args: Mapping[str, Any],
        *,
        _depth: int = 0,
    ) -> str:
        if _depth > _MAX_PIPELINE_DEPTH:
            raise ValueError("Profondità massima della pipeline superata (possibile ciclo).")

        text = str(args.get("text", ""))

        if tool_id == "run_pipeline":
            steps = args.get("steps", [])
            if not isinstance(steps, list) or not steps:
                raise ValueError("`steps` deve essere una lista non vuota di passi.")
            current = text
            trace_lines: list[str] = []
            for idx, step in enumerate(steps, start=1):
                if not isinstance(step, dict) or not step.get("tool"):
                    raise ValueError(f"Passo {idx} non valido.")
                sub_tool = str(step["tool"])
                sub_args = dict(step.get("args") or {})
                sub_args["text"] = current
                current = self.execute(sub_tool, sub_args, _depth=_depth + 1)
                trace_lines.append(f"{idx}. {sub_tool} -> {current}")
            return current if _depth > 0 else "\n".join(trace_lines)

        if tool_id in self._builtins:
            _, fn = self._builtins[tool_id]
            call_kwargs = {k: v for k, v in args.items()}
            return fn(**call_kwargs)

        custom_map = {c["id"]: c for c in self.load_custom_configs()}
        if tool_id in custom_map:
            cfg = custom_map[tool_id]
            kind = cfg.get("kind")
            if kind == "map":
                return _apply_mapping(
                    text,
                    cfg.get("mapping", {}),
                    separator=str(cfg.get("separator", "")),
                    join_with=str(cfg.get("join_with", "")),
                    reverse_map=bool(args.get("reverse_map", False)),
                )
            if kind == "alphabet_shift":
                alpha = str(cfg.get("alphabet", ALPHABET_26))
                if cfg.get("atbash", False):
                    return _alphabet_atbash(text, alpha)
                shift = int(args.get("shift", cfg.get("shift", 3)))
                return _alphabet_shift(text, shift, alpha)
            if kind == "pipeline":
                return self.execute(
                    "run_pipeline",
                    {"text": text, "steps": cfg.get("steps", [])},
                    _depth=_depth + 1,
                )

        valid = ", ".join(spec.tool_id for spec in self.list_specs())
        raise ValueError(f"Strumento `{tool_id}` non trovato. Disponibili: {valid}")