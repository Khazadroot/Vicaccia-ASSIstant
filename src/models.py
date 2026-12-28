from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    env_key: str
    base_url: str
    model: str
    supports_vision: bool = True
    is_fast: bool = False
    timeout: float = 35.0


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