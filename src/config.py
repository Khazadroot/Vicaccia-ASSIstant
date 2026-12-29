from collections.abc import Callable, Mapping
import os
from pathlib import Path

from dotenv import load_dotenv

from src.models import ProviderConfig, ProviderPreset

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ENIGMI_DIR = DATA_DIR / "enigmi"
KNOWLEDGE_PATH = DATA_DIR / "conoscenza_locale.md"
PROVIDERS_CONFIG_PATH = DATA_DIR / "providers.json"

load_dotenv(BASE_DIR / ".env")

PROVIDER_CHAIN: tuple[ProviderConfig, ...] = (
    ProviderConfig(
        provider_id="gemini-3-5-flash-lite",
        name="Gemini 3.5 Flash-Lite (quota gratuita)",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-3.5-flash-lite",
        supports_vision=True,
        is_fast=True,
        timeout=25.0,
    ),
    ProviderConfig(
        provider_id="gemini-4-hydrogen",
        name="Gemini 4 Hydrogen",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-4-hydrogen",
        supports_vision=True,
        is_fast=False,
        timeout=45.0,
    ),
    ProviderConfig(
        provider_id="gemini-3-8-flash",
        name="Gemini 3.8 Flash",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-3.8-flash",
        supports_vision=True,
        is_fast=False,
        timeout=35.0,
    ),
    ProviderConfig(
        provider_id="openrouter-free",
        name="OpenRouter Free Router",
        env_key="OPENROUTER_API_KEY",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free",
        supports_vision=True,
        is_fast=False,
        timeout=40.0,
    ),
    ProviderConfig(
        provider_id="groq-gpt-oss-120b",
        name="Groq GPT-OSS 120B",
        env_key="GROQ_API_KEY",
        base_url="https://api.groq.com/openai/v1",
        model="openai/gpt-oss-120b",
        supports_vision=False,
        is_fast=True,
        timeout=25.0,
    ),
)

PROVIDER_PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        label="Google Gemini",
        default_name="Gemini Custom",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        env_key="GEMINI_API_KEY",
        default_model="gemini-3.8-flash",
        supports_vision=True,
        is_fast=False,
        timeout=35.0,
        hint="Chiave gratuita su Google AI Studio.",
    ),
    ProviderPreset(
        label="OpenRouter",
        default_name="OpenRouter Custom",
        base_url="https://openrouter.ai/api/v1",
        env_key="OPENROUTER_API_KEY",
        default_model="openrouter/free",
        supports_vision=True,
        is_fast=False,
        timeout=40.0,
        hint="Usa `openrouter/free` oppure un Model ID specifico dal catalogo.",
    ),
    ProviderPreset(
        label="Groq",
        default_name="Groq Custom",
        base_url="https://api.groq.com/openai/v1",
        env_key="GROQ_API_KEY",
        default_model="openai/gpt-oss-120b",
        supports_vision=False,
        is_fast=True,
        timeout=25.0,
        hint="Molto veloce sul testo; lascia disattivato Vision sui modelli solo testo.",
    ),
    ProviderPreset(
        label="OpenAI",
        default_name="OpenAI Custom",
        base_url="https://api.openai.com/v1",
        env_key="OPENAI_API_KEY",
        default_model="",
        supports_vision=True,
        is_fast=False,
        timeout=35.0,
        hint="Incolla il Model ID esatto dalla dashboard OpenAI.",
    ),
    ProviderPreset(
        label="Mistral AI",
        default_name="Mistral Custom",
        base_url="https://api.mistral.ai/v1",
        env_key="MISTRAL_API_KEY",
        default_model="mistral-large-latest",
        supports_vision=False,
        is_fast=False,
        timeout=35.0,
        hint="Abilita Vision solo se usi un modello Mistral multimodale.",
    ),
    ProviderPreset(
        label="DeepSeek",
        default_name="DeepSeek Custom",
        base_url="https://api.deepseek.com",
        env_key="DEEPSEEK_API_KEY",
        default_model="deepseek-flash",
        supports_vision=False,
        is_fast=True,
        timeout=35.0,
        hint="Endpoint OpenAI-compatible ufficiale di DeepSeek.",
    ),
    ProviderPreset(
        label="xAI (Grok)",
        default_name="xAI Custom",
        base_url="https://api.x.ai/v1",
        env_key="XAI_API_KEY",
        default_model="",
        supports_vision=True,
        is_fast=False,
        timeout=35.0,
        hint="Incolla il Model ID esatto dalla documentazione xAI.",
    ),
    ProviderPreset(
        label="Ollama (locale)",
        default_name="Ollama locale",
        base_url="http://localhost:11434/v1",
        env_key="OLLAMA_API_KEY",
        default_model="",
        supports_vision=False,
        is_fast=True,
        requires_api_key=False,
        timeout=60.0,
        hint="Non richiede chiave API. Inserisci il nome del modello installato su Ollama.",
    ),
    ProviderPreset(
        label="LM Studio (locale)",
        default_name="LM Studio locale",
        base_url="http://localhost:1234/v1",
        env_key="LM_STUDIO_API_KEY",
        default_model="",
        supports_vision=False,
        is_fast=True,
        requires_api_key=False,
        timeout=60.0,
        hint="Server locale senza chiave di default (inseriscila solo se hai attivato l'autenticazione).",
    ),
    ProviderPreset(
        label="Personalizzato (OpenAI-compatible)",
        default_name="",
        base_url="",
        env_key="CUSTOM_API_KEY",
        default_model="",
        supports_vision=True,
        is_fast=False,
        requires_api_key=True,
        timeout=35.0,
        hint="Qualsiasi API compatibile con `/chat/completions`.",
    ),
)


def get_api_key(env_key: str) -> str:
    return os.getenv(env_key, "").strip()


def make_key_resolver(
    session_keys: Mapping[str, str],
    *,
    use_env: bool = True,
) -> Callable[[str], str]:
    """
    Risolve la chiave API dando priorità alle chiavi inserite in sessione
    e ricadendo opzionalmente sul file `.env`.
    """
    normalized = {k.strip(): v.strip() for k, v in session_keys.items() if k.strip()}

    def resolve(slot: str) -> str:
        clean_slot = slot.strip()
        if not clean_slot:
            return ""
        if normalized.get(clean_slot):
            return normalized[clean_slot]
        if use_env:
            return get_api_key(clean_slot)
        return ""
    

    return resolve
CUSTOM_CIPHERS_PATH = DATA_DIR / "custom_ciphers.json"