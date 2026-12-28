from __future__ import annotations

import re

_MORSE_TO_CHAR: dict[str, str] = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E",
    "..-.": "F", "--.": "G", "....": "H", "..": "I", ".---": "J",
    "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O",
    ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T",
    "..-": "U", "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y",
    "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9",
    ".-.-.-": ".", "--..--": ",", "..--..": "?",
}

_WORD_SPLIT_RE = re.compile(r"\s*[/|\n]\s*|\s{2,}")
_TOKEN_SPLIT_RE = re.compile(r"[-,\s.]+")


def _shift_ascii_char(char: str, shift: int) -> str:
    code = ord(char)
    if 65 <= code <= 90:
        return chr((code - 65 + shift) % 26 + 65)
    if 97 <= code <= 122:
        return chr((code - 97 + shift) % 26 + 97)
    return char


def caesar_shift(text: str, shift: int) -> str:
    """Applica uno shift di Cesare sulle sole lettere ASCII A-Z/a-z."""
    return "".join(_shift_ascii_char(ch, shift) for ch in text)


def caesar_bruteforce(text: str) -> list[tuple[int, str]]:
    """Restituisce tutti i 25 shift (1..25) per l'ispezione immediata."""
    return [(shift, caesar_shift(text, shift)) for shift in range(1, 26)]


def atbash(text: str) -> str:
    result: list[str] = []
    for ch in text:
        code = ord(ch)
        if 65 <= code <= 90:
            result.append(chr(90 - (code - 65)))
        elif 97 <= code <= 122:
            result.append(chr(122 - (code - 97)))
        else:
            result.append(ch)
    return "".join(result)


def reverse_text(text: str) -> str:
    return text[::-1]


def vigenere(text: str, key: str, *, decrypt: bool = True) -> str:
    clean_key = [ord(ch.upper()) - 65 for ch in key if ch.isascii() and ch.isalpha()]
    if not clean_key:
        raise ValueError("La chiave Vigenère deve contenere almeno una lettera A-Z.")

    sign = -1 if decrypt else 1
    out: list[str] = []
    key_idx = 0

    for ch in text:
        if ch.isascii() and ch.isalpha():
            shift = sign * clean_key[key_idx % len(clean_key)]
            out.append(_shift_ascii_char(ch, shift))
            key_idx += 1
        else:
            out.append(ch)

    return "".join(out)


def decode_morse(text: str) -> str:
    normalized = (
        text.replace("·", ".")
        .replace("•", ".")
        .replace("–", "-")
        .replace("—", "-")
        .replace("−", "-")
        .strip()
    )
    if not normalized:
        return ""

    words_out: list[str] = []
    for raw_word in _WORD_SPLIT_RE.split(normalized):
        tokens = [tok for tok in raw_word.strip().split() if tok]
        if not tokens:
            continue
        decoded_word = "".join(_MORSE_TO_CHAR.get(tok, "?") for tok in tokens)
        words_out.append(decoded_word)

    return " ".join(words_out)


def decode_a1z26(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""

    words_out: list[str] = []
    for raw_word in _WORD_SPLIT_RE.split(cleaned):
        tokens = [tok for tok in _TOKEN_SPLIT_RE.split(raw_word.strip()) if tok]
        if not tokens:
            continue
        chars: list[str] = []
        for tok in tokens:
            if tok.isdigit():
                num = int(tok)
                if 1 <= num <= 26:
                    chars.append(chr(64 + num))
                else:
                    chars.append(f"[{tok}]")
            else:
                chars.append(f"[{tok}]")
        words_out.append("".join(chars))

    return " ".join(words_out)

def _normalize_sub_map(mapping: dict[str, str]) -> dict[str, str]:
    clean: dict[str, str] = {}
    for cipher_ch, plain_ch in mapping.items():
        c = cipher_ch.strip().upper()
        p = plain_ch.strip().upper()
        if len(c) == 1 and len(p) == 1 and c.isascii() and c.isalpha() and p.isascii() and p.isalpha():
            clean[c] = p
    return clean


def apply_substitution(
    text: str,
    mapping: dict[str, str],
    *,
    unmapped_char: str | None = None,
    lowercase_unmapped: bool = False,
) -> str:
    """
    Applica una sostituzione monoalfabetica manuale sulle lettere ASCII.
    - Se `unmapped_char` è impostato (es. '_'), nasconde le lettere non ancora mappate.
    - Con `lowercase_unmapped=True`, stampa le decifrate in MAIUSCOLO e le residue in minuscolo.
    """
    clean_map = _normalize_sub_map(mapping)
    out: list[str] = []
    for ch in text:
        if ch.isascii() and ch.isalpha():
            mapped = clean_map.get(ch.upper())
            if mapped is not None:
                out.append(mapped if (lowercase_unmapped or ch.isupper()) else mapped.lower())
            elif unmapped_char is not None:
                out.append(unmapped_char)
            else:
                out.append(ch.lower() if lowercase_unmapped else ch)
        else:
            out.append(ch)
    return "".join(out)


def find_substitution_conflicts(mapping: dict[str, str]) -> dict[str, list[str]]:
    """Segnala lettere in chiaro assegnate a più lettere cifrate diverse."""
    reverse: dict[str, set[str]] = {}
    for cipher_ch, plain_ch in _normalize_sub_map(mapping).items():
        reverse.setdefault(plain_ch, set()).add(cipher_ch)
    return {
        plain: sorted(ciphers)
        for plain, ciphers in reverse.items()
        if len(ciphers) > 1
    }