from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
import os
import tempfile

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_TOKEN_RE = re.compile(r"[a-z0-9]+")

_ITALIAN_STOPWORDS = frozenset(
    {
        "all",
        "alla",
        "alle",
        "allo",
        "anche",
        "che",
        "chi",
        "come",
        "con",
        "cosa",
        "cui",
        "dal",
        "dalla",
        "dalle",
        "dallo",
        "degli",
        "dei",
        "del",
        "della",
        "delle",
        "dello",
        "dove",
        "fra",
        "gli",
        "loro",
        "mia",
        "mio",
        "nei",
        "nel",
        "nella",
        "nelle",
        "nello",
        "non",
        "per",
        "piu",
        "quale",
        "quali",
        "quando",
        "quella",
        "quelle",
        "quello",
        "questa",
        "queste",
        "questi",
        "questo",
        "senza",
        "sono",
        "sua",
        "sue",
        "sui",
        "sul",
        "sulla",
        "sulle",
        "sullo",
        "suo",
        "tra",
        "una",
        "uno",
        "verso",
    }
)


@dataclass(frozen=True)
class KnowledgeSection:
    title: str
    content: str
    level: int = 2

    @property
    def rendered(self) -> str:
        prefix = "#" * max(1, min(self.level, 3))
        if not self.content:
            return f"{prefix} {self.title}"
        return f"{prefix} {self.title}\n{self.content}"


def _tokenize(text: str) -> set[str]:
    ascii_text = (
        unicodedata.normalize("NFKD", text)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    return {
        token
        for token in _TOKEN_RE.findall(ascii_text)
        if len(token) >= 3 and token not in _ITALIAN_STOPWORDS
    }


def load_sections(path: Path) -> list[KnowledgeSection]:
    target = Path(path)
    if not target.is_file():
        return []

    raw_lines = target.read_text(encoding="utf-8").splitlines()
    sections: list[KnowledgeSection] = []

    current_title = "Generale"
    current_level = 2
    buffer: list[str] = []
    in_code_fence = False

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            sections.append(
                KnowledgeSection(
                    title=current_title,
                    content=body,
                    level=current_level,
                )
            )
        buffer.clear()

    for line in raw_lines:
        if line.lstrip().startswith("```"):
            in_code_fence = not in_code_fence
            buffer.append(line)
            continue

        if not in_code_fence:
            match = _HEADING_RE.match(line)
            if match:
                flush()
                current_level = len(match.group(1))
                current_title = match.group(2).strip()
                continue

        buffer.append(line)

    flush()
    return sections


def list_section_titles(path: Path) -> list[str]:
    return [section.title for section in load_sections(path)]


def _truncate_block(text: str, max_chars: int) -> str:
    marker = "\n[...troncato...]"
    if len(text) <= max_chars:
        return text
    cutoff = max(0, max_chars - len(marker))
    return text[:cutoff].rstrip() + marker


def select_relevant_context(
    path: Path,
    query_text: str,
    *,
    forced_titles: Sequence[str] = (),
    max_chars: int = 3500,
    max_sections: int = 4,
) -> str:
    """
    Ritorna il sottoinsieme di sezioni rilevanti di `conoscenza_locale.md`.
    Se non ci sono match keyword ma l'intero file sta dentro `max_chars`,
    lo restituisce per intero (comodo finché gli appunti sono ancora brevi).
    """
    sections = load_sections(path)
    if not sections or max_chars <= 0:
        return ""

    forced_norm = {title.strip().lower() for title in forced_titles if title.strip()}
    forced: list[KnowledgeSection] = []
    remaining: list[tuple[int, KnowledgeSection]] = []

    for index, section in enumerate(sections):
        if section.title.strip().lower() in forced_norm:
            forced.append(section)
        else:
            remaining.append((index, section))

    query_tokens = _tokenize(query_text)
    scored: list[tuple[int, int, KnowledgeSection]] = []

    if query_tokens:
        for index, section in remaining:
            title_hits = len(query_tokens & _tokenize(section.title))
            body_hits = len(query_tokens & _tokenize(section.content))
            score = title_hits * 3 + body_hits
            if score > 0:
                scored.append((score, index, section))

    # Più punti = prima; a parità, mantiene l'ordine nel file Markdown
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen_scored = [item[2] for item in scored[: max(0, max_sections)]]

    selected: list[KnowledgeSection] = forced + chosen_scored

    if not selected:
        full_text = "\n\n".join(section.rendered for section in sections)
        return full_text if len(full_text) <= max_chars else ""

    chunks: list[str] = []
    used = 0
    for section in selected:
        block = section.rendered
        separator = 2 if chunks else 0
        if used + separator + len(block) <= max_chars:
            chunks.append(block)
            used += separator + len(block)
        elif not chunks:
            # Garantisce di non restituire stringa vuota se la sola sezione migliore è molto lunga
            chunks.append(_truncate_block(block, max_chars))
            break
        else:
            break

    return "\n\n".join(chunks)

def append_knowledge_note(path: Path, section_title: str, note: str) -> None:
    """
    Aggiunge una nota puntata alla sezione `section_title` (match case-insensitive).
    Se il file o la sezione non esistono ancora, li crea. Scrittura atomica.
    """
    clean_section = section_title.strip()
    clean_note = note.strip()
    if not clean_section:
        raise ValueError("Inserisci il nome della sezione.")
    if not clean_note:
        raise ValueError("Scrivi una nota prima di salvare.")

    note_lines = clean_note.splitlines()
    first = note_lines[0].strip()
    bullet_first = first if first.startswith(("- ", "* ")) else f"- {first}"
    indented_rest = [f"  {line.rstrip()}" for line in note_lines[1:] if line.strip()]
    formatted_lines = [bullet_first, *indented_rest]

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.is_file():
        lines = target.read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    target_norm = clean_section.lower()
    in_code_fence = False
    section_start: int | None = None
    insert_at: int | None = None

    for idx, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue

        match = _HEADING_RE.match(line)
        if not match:
            continue

        if section_start is not None:
            insert_at = idx
            break
        if match.group(2).strip().lower() == target_norm:
            section_start = idx

    if section_start is None:
        new_lines = list(lines)
        if new_lines and new_lines[-1].strip():
            new_lines.append("")
        new_lines.append(f"## {clean_section}")
        new_lines.extend(formatted_lines)
    else:
        end_idx = insert_at if insert_at is not None else len(lines)
        while end_idx > section_start + 1 and not lines[end_idx - 1].strip():
            end_idx -= 1
        new_lines = lines[:end_idx] + formatted_lines + lines[end_idx:]

    final_content = "\n".join(new_lines) + "\n"

    fd, tmp_name = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.stem}_",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(final_content)
        tmp_path.replace(target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise