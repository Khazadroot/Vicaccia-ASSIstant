from __future__ import annotations

import unicodedata
from collections import Counter


def normalize_letters(text: str) -> str:
    """Rimuove accenti, spazi e punteggiatura mantenendo solo a-z."""
    ascii_text = (
        unicodedata.normalize("NFKD", text)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    return "".join(ch for ch in ascii_text if "a" <= ch <= "z")


def letter_frequencies(text: str) -> list[tuple[str, int, float]]:
    """Ritorna lista (lettera, conteggio, percentuale) ordinata per frequenza."""
    letters = normalize_letters(text).upper()
    total = len(letters)
    if total == 0:
        return []

    counts = Counter(letters)
    return sorted(
        ((char, count, (count / total) * 100.0) for char, count in counts.items()),
        key=lambda item: (-item[1], item[0]),
    )


def extract_acrostic(text: str, *, mode: str = "words") -> str:
    """
    Modalità supportate:
    - 'words': prima lettera alfanumerica di ogni parola
    - 'lines': prima lettera alfanumerica di ogni riga non vuota
    - 'last_words': ultima lettera alfanumerica di ogni parola
    """
    def _first_alnum(chunk: str) -> str:
        for ch in chunk:
            if ch.isalnum():
                return ch.upper()
        return ""

    def _last_alnum(chunk: str) -> str:
        for ch in reversed(chunk):
            if ch.isalnum():
                return ch.upper()
        return ""

    if mode == "lines":
        return "".join(_first_alnum(line.strip()) for line in text.splitlines() if line.strip())
    if mode == "last_words":
        return "".join(_last_alnum(word) for word in text.split())
    if mode == "words":
        return "".join(_first_alnum(word) for word in text.split())

    raise ValueError(f"Modalità acrostico non supportata: {mode!r}")


def check_anagram(first: str, second: str) -> tuple[bool, list[str], list[str]]:
    """
    Confronta due stringhe ignorando spazi, maiuscole e accenti.
    Ritorna (è_anagramma_esatto, lettere_in_più_nel_primo, lettere_in_più_nel_secondo).
    """
    letters_a = normalize_letters(first).upper()
    letters_b = normalize_letters(second).upper()
    counter_a = Counter(letters_a)
    counter_b = Counter(letters_b)

    extra_in_first = sorted((counter_a - counter_b).elements())
    extra_in_second = sorted((counter_b - counter_a).elements())
    is_exact = bool(letters_a or letters_b) and not extra_in_first and not extra_in_second
    return is_exact, extra_in_first, extra_in_second

# Frequenze percentuali indicative delle 21 lettere standard nella prosa italiana
ITALIAN_LETTER_FREQUENCIES: tuple[tuple[str, float], ...] = (
    ("E", 11.8),
    ("A", 11.7),
    ("I", 11.3),
    ("O", 9.8),
    ("N", 6.9),
    ("L", 6.5),
    ("R", 6.4),
    ("T", 5.6),
    ("S", 5.0),
    ("C", 4.5),
    ("D", 3.7),
    ("P", 3.1),
    ("U", 3.0),
    ("M", 2.5),
    ("V", 2.1),
    ("G", 1.6),
    ("H", 1.5),
    ("F", 1.0),
    ("B", 0.9),
    ("Q", 0.5),
    ("Z", 0.5),
)