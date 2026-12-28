from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path

from src.models import ProviderConfig


def load_providers(
    path: Path,
    fallback: Sequence[ProviderConfig],
) -> list[ProviderConfig]:
    target = Path(path)
    if not target.is_file():
        return list(fallback)

    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return list(fallback)
        parsed = [ProviderConfig.from_dict(item) for item in raw if isinstance(item, dict)]
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return list(fallback)

    return parsed if parsed else list(fallback)


def save_providers(path: Path, providers: Sequence[ProviderConfig]) -> None:
    """Salva su disco SOLO metadati endpoint/modello (mai chiavi API)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = [provider.to_dict() for provider in providers]

    fd, tmp_name = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.stem}_",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        tmp_path.replace(target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def reset_providers_file(path: Path) -> None:
    Path(path).unlink(missing_ok=True)