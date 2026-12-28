from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    env_key: str
    base_url: str
    model: str
    supports_vision: bool = True
    is_fast: bool = False
    timeout: float = 35.0
    enabled: bool = True
    requires_api_key: bool = True
    provider_id: str = ""

    @property
    def key_slot(self) -> str:
        """Identificatore dello slot in cui cercare la chiave API (sessione o .env)."""
        return self.env_key.strip() or self.provider_id.strip() or self.name.strip()

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id or self.name,
            "name": self.name,
            "env_key": self.env_key,
            "base_url": self.base_url,
            "model": self.model,
            "supports_vision": self.supports_vision,
            "is_fast": self.is_fast,
            "timeout": self.timeout,
            "enabled": self.enabled,
            "requires_api_key": self.requires_api_key,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProviderConfig:
        return cls(
            provider_id=str(data.get("provider_id", "")).strip(),
            name=str(data["name"]).strip(),
            env_key=str(data.get("env_key", "")).strip(),
            base_url=str(data["base_url"]).strip(),
            model=str(data["model"]).strip(),
            supports_vision=bool(data.get("supports_vision", True)),
            is_fast=bool(data.get("is_fast", False)),
            timeout=max(1.0, float(data.get("timeout", 35.0))),
            enabled=bool(data.get("enabled", True)),
            requires_api_key=bool(data.get("requires_api_key", True)),
        )


@dataclass(frozen=True)
class ProviderPreset:
    label: str
    default_name: str
    base_url: str
    env_key: str
    default_model: str = ""
    supports_vision: bool = True
    is_fast: bool = False
    requires_api_key: bool = True
    timeout: float = 35.0
    hint: str = ""


@dataclass(frozen=True)
class ProviderAttempt:
    provider_name: str
    reason: str


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider_name: str
    model: str
    skipped: tuple[ProviderAttempt, ...] = ()


class ProviderCallError(Exception):
    """Errore normalizzato di un singolo provider (disaccoppia il router dall'SDK)."""


class AllProvidersFailedError(RuntimeError):
    def __init__(self, attempts: list[ProviderAttempt]) -> None:
        self.attempts = attempts
        details = "\n- ".join(f"{a.provider_name}: {a.reason}" for a in attempts)
        message = (
            f"Tutti i provider hanno fallito:\n- {details}"
            if details
            else "Nessun provider configurato."
        )
        super().__init__(message)