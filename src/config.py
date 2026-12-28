import os
from pathlib import Path

from dotenv import load_dotenv

from src.models import ProviderConfig

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ENIGMI_DIR = DATA_DIR / "enigmi"
KNOWLEDGE_PATH = DATA_DIR / "conoscenza_locale.md"

load_dotenv(BASE_DIR / ".env")

PROVIDER_CHAIN: tuple[ProviderConfig, ...] = (
    ProviderConfig(
        name="Gemini 4 Hydrogen",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-4-hydrogen",
        supports_vision=True,
        is_fast=False,
        timeout=45.0,
    ),
    ProviderConfig(
        name="Gemini 3.8 Flash",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-3.8-flash",
        supports_vision=True,
        is_fast=False,
        timeout=35.0,
    ),
    ProviderConfig(
        name="Gemini 3.5 Flash-Lite",
        env_key="GEMINI_API_KEY",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-3.5-flash-lite",
        supports_vision=True,
        is_fast=True,
        timeout=25.0,
    ),
    ProviderConfig(
        name="OpenRouter Free Router",
        env_key="OPENROUTER_API_KEY",
        base_url="https://openrouter.ai/api/v1",
        model="openrouter/free",
        supports_vision=True,
        is_fast=False,
        timeout=40.0,
    ),
    ProviderConfig(
        name="Groq GPT-OSS 120B",
        env_key="GROQ_API_KEY",
        base_url="https://api.groq.com/openai/v1",
        model="openai/gpt-oss-120b",
        supports_vision=False,
        is_fast=True,
        timeout=25.0,
    ),
)


def get_api_key(env_key: str) -> str:
    return os.getenv(env_key, "").strip()