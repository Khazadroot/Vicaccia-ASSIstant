from collections.abc import Callable, Sequence
from pathlib import Path

from src.config import get_api_key
from src.llm.adapter import call_openai_compatible
from src.llm.payload import build_messages
from src.models import (
    AllProvidersFailedError,
    LLMResponse,
    ProviderAttempt,
    ProviderCallError,
    ProviderConfig,
)

KeyResolver = Callable[[str], str]
ProviderCaller = Callable[[ProviderConfig, str, list[dict]], str]


class LLMRouter:
    def __init__(
        self,
        providers: Sequence[ProviderConfig],
        key_resolver: KeyResolver = get_api_key,
        caller: ProviderCaller = call_openai_compatible,
    ) -> None:
        self._providers = tuple(providers)
        self._key_resolver = key_resolver
        self._caller = caller

    def _select_order(self, *, fast_mode: bool, has_image: bool) -> list[ProviderConfig]:
        if fast_mode and not has_image:
            # Sort stabile: sposta in cima i provider veloci preservando la priorità interna
            return sorted(self._providers, key=lambda p: 0 if p.is_fast else 1)
        return list(self._providers)

    def ask(
        self,
        user_text: str,
        *,
        system_prompt: str = "",
        history: list[dict] | None = None,
        image_path: str | Path | None = None,
        fast_mode: bool = False,
    ) -> LLMResponse:
        has_image = image_path is not None
        # Fail-fast: valida e codifica l'immagine prima di iniziare le chiamate
        messages = build_messages(user_text, system_prompt, history, image_path)
        candidates = self._select_order(fast_mode=fast_mode, has_image=has_image)
        skipped: list[ProviderAttempt] = []

        for provider in candidates:
            if not provider.enabled:
                skipped.append(ProviderAttempt(provider.name, "disabilitato"))
                continue

            raw_key = self._key_resolver(provider.key_slot).strip()
            if provider.requires_api_key and not raw_key:
                skipped.append(
                    ProviderAttempt(provider.name, f"chiave {provider.key_slot} mancante")
                )
                continue

            if has_image and not provider.supports_vision:
                skipped.append(ProviderAttempt(provider.name, "non supporta immagini"))
                continue

            api_key = raw_key if raw_key else "local-no-key"

            try:
                content = self._caller(provider, api_key, messages)
            except ProviderCallError as exc:
                skipped.append(ProviderAttempt(provider.name, str(exc)))
                continue

            return LLMResponse(
                content=content,
                provider_name=provider.name,
                model=provider.model,
                skipped=tuple(skipped),
            )

        raise AllProvidersFailedError(skipped)
    def ask_messages(
        self,
        messages: list[dict[str, object]],
        *,
        fast_mode: bool = False,
    ) -> LLMResponse:
        candidates = list(self._providers)
        if fast_mode:
            candidates.sort(key=lambda p: (not p.is_fast,))

        has_image = any(
            isinstance(msg.get("content"), list)
            and any(
                isinstance(part, dict) and part.get("type") == "image_url"
                for part in msg["content"]
            )
            for msg in messages
        )

        skipped: list[ProviderAttempt] = []
        for provider in candidates:
            if not provider.enabled:
                skipped.append(ProviderAttempt(provider.name, "disabilitato"))
                continue

            raw_key = self._key_resolver(provider.key_slot).strip()
            if provider.requires_api_key and not raw_key:
                skipped.append(
                    ProviderAttempt(provider.name, f"chiave {provider.key_slot} mancante")
                )
                continue

            if has_image and not provider.supports_vision:
                skipped.append(ProviderAttempt(provider.name, "non supporta immagini"))
                continue

            api_key = raw_key if raw_key else "local-no-key"
            try:
                content = self._caller(provider, api_key, messages)
            except ProviderCallError as exc:
                skipped.append(ProviderAttempt(provider.name, str(exc)))
                continue

            return LLMResponse(
                content=content,
                provider_name=provider.name,
                model=provider.model,
                skipped=tuple(skipped),
            )

        raise AllProvidersFailedError(skipped)