from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

VALID_ROLES = frozenset({"user", "assistant"})
ALLOWED_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})
_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_DEFAULT_ENIGMA_NUM_RE = re.compile(r"^enigma_(\d+)$")


class EnigmaNotFoundError(FileNotFoundError):
    """Sollevata quando l'enigma richiesto non esiste su disco."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _validate_enigma_id(enigma_id: str) -> str:
    cleaned = enigma_id.strip()
    if not cleaned or not _SAFE_ID_RE.fullmatch(cleaned):
        raise ValueError(
            f"ID enigma non valido: {enigma_id!r} (ammessi solo lettere, cifre, '_' e '-')."
        )
    return cleaned


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str
    timestamp: str = ""
    provider: str = ""
    model: str = ""

    def to_llm_message(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}

    def to_dict(self) -> dict[str, str]:
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "provider": self.provider,
            "model": self.model,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChatMessage:
        role = str(data.get("role", "")).strip()
        if role not in VALID_ROLES:
            raise ValueError(f"Ruolo messaggio non valido: {role!r}")
        return cls(
            role=role,
            content=str(data.get("content", "")),
            timestamp=str(data.get("timestamp", "")),
            provider=str(data.get("provider", "")),
            model=str(data.get("model", "")),
        )


@dataclass(frozen=True)
class EnigmaSummary:
    enigma_id: str
    title: str
    message_count: int
    has_image: bool
    created_at: str
    updated_at: str


@dataclass
class EnigmaRecord:
    enigma_id: str
    title: str
    original_text: str = ""
    image_path: str | None = None
    image_transcription: str = ""
    confirmed_notes: str = ""
    messages: list[ChatMessage] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now_iso)
    updated_at: str = field(default_factory=_utc_now_iso)

    def add_message(
        self,
        role: str,
        content: str,
        *,
        provider: str = "",
        model: str = "",
    ) -> ChatMessage:
        if role not in VALID_ROLES:
            raise ValueError(f"Ruolo non valido: {role!r}")
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Il contenuto del messaggio non può essere vuoto.")

        msg = ChatMessage(
            role=role,
            content=cleaned,
            timestamp=_utc_now_iso(),
            provider=provider,
            model=model,
        )
        self.messages.append(msg)
        self.updated_at = msg.timestamp
        return msg

    def to_llm_history(self, max_messages: int = 6) -> list[dict[str, str]]:
        """Restituisce solo gli ultimi `max_messages` messaggi nel formato OpenAI-compatible."""
        if max_messages <= 0:
            return []
        return [msg.to_llm_message() for msg in self.messages[-max_messages:]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "enigma_id": self.enigma_id,
            "title": self.title,
            "original_text": self.original_text,
            "image_path": self.image_path,
            "image_transcription": self.image_transcription,
            "confirmed_notes": self.confirmed_notes,
            "messages": [msg.to_dict() for msg in self.messages],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EnigmaRecord:
        enigma_id = _validate_enigma_id(str(data["enigma_id"]))
        raw_messages = data.get("messages") or []
        image_path = data.get("image_path")
        return cls(
            enigma_id=enigma_id,
            title=str(data.get("title", enigma_id)),
            original_text=str(data.get("original_text", "")),
            image_path=str(image_path) if image_path else None,
            image_transcription=str(data.get("image_transcription", "")),
            confirmed_notes=str(data.get("confirmed_notes", "")),
            messages=[ChatMessage.from_dict(item) for item in raw_messages],
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
        )


class EnigmaRepository:
    def __init__(self, base_dir: Path) -> None:
        self._base_dir = Path(base_dir)
        self._assets_dir = self._base_dir / "assets"
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._assets_dir.mkdir(parents=True, exist_ok=True)

    def _json_path(self, enigma_id: str) -> Path:
        safe_id = _validate_enigma_id(enigma_id)
        return self._base_dir / f"{safe_id}.json"

    def _next_enigma_id(self) -> str:
        highest = 0
        for file_path in self._base_dir.glob("*.json"):
            match = _DEFAULT_ENIGMA_NUM_RE.fullmatch(file_path.stem)
            if match:
                highest = max(highest, int(match.group(1)))
        return f"enigma_{highest + 1:02d}"

    def list_summaries(self) -> list[EnigmaSummary]:
        summaries: list[EnigmaSummary] = []
        for file_path in self._base_dir.glob("*.json"):
            try:
                record = self.load(file_path.stem)
            except (ValueError, KeyError, json.JSONDecodeError, EnigmaNotFoundError):
                # Evita che un singolo JSON modificato male blocchi l'intera barra laterale
                continue
            summaries.append(
                EnigmaSummary(
                    enigma_id=record.enigma_id,
                    title=record.title,
                    message_count=len(record.messages),
                    has_image=self.resolve_image_path(record) is not None,
                    created_at=record.created_at,
                    updated_at=record.updated_at,
                )
            )
        summaries.sort(key=lambda s: (s.created_at, s.enigma_id))
        return summaries

    def create(
        self,
        title: str,
        *,
        original_text: str = "",
        enigma_id: str | None = None,
    ) -> EnigmaRecord:
        target_id = _validate_enigma_id(enigma_id) if enigma_id else self._next_enigma_id()
        if self._json_path(target_id).exists():
            raise FileExistsError(f"Esiste già un enigma con ID {target_id!r}.")

        now = _utc_now_iso()
        record = EnigmaRecord(
            enigma_id=target_id,
            title=title.strip() or target_id,
            original_text=original_text.strip(),
            created_at=now,
            updated_at=now,
        )
        return self.save(record)

    def load(self, enigma_id: str) -> EnigmaRecord:
        target = self._json_path(enigma_id)
        if not target.is_file():
            raise EnigmaNotFoundError(f"Enigma non trovato: {enigma_id!r}")
        raw = json.loads(target.read_text(encoding="utf-8"))
        return EnigmaRecord.from_dict(raw)

    def save(self, enigma: EnigmaRecord) -> EnigmaRecord:
        target = self._json_path(enigma.enigma_id)
        enigma.updated_at = _utc_now_iso()

        fd, tmp_name = tempfile.mkstemp(
            dir=self._base_dir,
            prefix=f".{enigma.enigma_id}_",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(enigma.to_dict(), handle, ensure_ascii=False, indent=2)
            tmp_path.replace(target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        return enigma

    def delete(self, enigma_id: str) -> None:
        safe_id = _validate_enigma_id(enigma_id)
        try:
            record = self.load(safe_id)
        except EnigmaNotFoundError:
            return

        image_file = self.resolve_image_path(record)
        if image_file is not None:
            image_file.unlink(missing_ok=True)

        self._json_path(safe_id).unlink(missing_ok=True)

    def save_image(self, enigma_id: str, original_filename: str, data: bytes) -> str:
        """
        Salva lo screenshot in `assets/<enigma_id>.<ext>` e restituisce
        il percorso relativo da assegnare a `enigma.image_path`.
        """
        safe_id = _validate_enigma_id(enigma_id)
        if not data:
            raise ValueError("Il file immagine è vuoto.")
        try:
            with Image.open(BytesIO(data)) as image:
                image.verify()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValueError("Il file non contiene un'immagine valida.") from exc

        suffix = Path(original_filename).suffix.lower()
        if suffix not in ALLOWED_IMAGE_SUFFIXES:
            suffix = ".png"

        # Rimuove eventuali vecchie immagini dello stesso enigma con estensione diversa
        for existing in self._assets_dir.glob(f"{safe_id}.*"):
            existing.unlink(missing_ok=True)

        target = self._assets_dir / f"{safe_id}{suffix}"
        target.write_bytes(data)
        return target.relative_to(self._base_dir).as_posix()

    def resolve_image_path(self, enigma: EnigmaRecord) -> Path | None:
        if not enigma.image_path:
            return None
        base_resolved = self._base_dir.resolve()
        candidate = (self._base_dir / enigma.image_path).resolve()
        if not candidate.is_relative_to(base_resolved) or not candidate.is_file():
            return None
        return candidate