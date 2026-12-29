from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

from src.models import ProviderCallError, ProviderConfig


def call_openai_compatible(
    provider: ProviderConfig,
    api_key: str,
    messages: list[dict],
) -> str:
    client = OpenAI(
        api_key=api_key,
        base_url=provider.base_url,
        timeout=provider.timeout,
        max_retries=0,
    )
    try:
        response = client.chat.completions.create(
            model=provider.model,
            messages=messages,
        )
    except RateLimitError as exc:
        raise ProviderCallError("limite raggiunto (429)") from exc
    except APITimeoutError as exc:
        raise ProviderCallError(f"timeout ({provider.timeout}s)") from exc
    except APIConnectionError as exc:
        raise ProviderCallError("errore di connessione") from exc
    except APIStatusError as exc:
        raise ProviderCallError(f"errore HTTP {exc.status_code}") from exc
    except APIError as exc:
        raise ProviderCallError(f"errore API: {exc}") from exc

    if not response.choices:
        raise ProviderCallError("risposta senza choices")

    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise ProviderCallError("risposta vuota")

    return content