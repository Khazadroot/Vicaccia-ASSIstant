import streamlit as st
from src.ui.theme import (
    inject_vicaccia_theme,
    render_ace_section_header,
    render_hero_banner,
    render_sidebar_brand,
)
from src.config import (
    CUSTOM_CIPHERS_PATH,
    ENIGMI_DIR,
    KNOWLEDGE_PATH,
    PROVIDER_CHAIN,
    PROVIDERS_CONFIG_PATH,
    make_key_resolver,
)
from src.llm.router import LLMRouter
from src.storage.enigma_repo import EnigmaRepository
from src.tools.cipher_registry import CipherRegistry
from src.ui.sidebar import render_sidebar
from src.ui.tab_chat import render_chat_tab
from src.ui.tab_ciphers import render_ciphers_tab
from src.ui.tab_geo import render_geo_tab
from src.ui.tab_providers import ensure_provider_state, render_providers_tab


def main() -> None:
    st.set_page_config(
        page_title="Vicaccia ASSIstant",
        layout="wide",
    )
    inject_vicaccia_theme()

    if "enigma_repository" not in st.session_state:
        st.session_state["enigma_repository"] = EnigmaRepository(ENIGMI_DIR)
    repo = st.session_state["enigma_repository"]
    ensure_provider_state(PROVIDERS_CONFIG_PATH, PROVIDER_CHAIN)

    active_providers = st.session_state["providers"]
    session_keys = st.session_state["session_api_keys"]
    use_env_keys = bool(st.session_state["use_env_keys"])

    key_resolver = make_key_resolver(session_keys, use_env=use_env_keys)
    session_router = LLMRouter(active_providers, key_resolver=key_resolver)
    cipher_registry = CipherRegistry(CUSTOM_CIPHERS_PATH)

    render_hero_banner()
    sidebar_state = render_sidebar(
        repo,
        knowledge_path=KNOWLEDGE_PATH,
        providers=active_providers,
        key_resolver=key_resolver,
    )

    tab_chat, tab_ciphers, tab_geo, tab_providers = st.tabs(
        ["Chat IA", "Laboratorio Cifrari", "Coordinate e Mappa", "API e Modelli"]
    )

    with tab_chat:
        render_ace_section_header("spade", "Chat IA & Indagine", "Agente multi-step, visione forense e ricerca web")
        render_chat_tab(
        router=session_router,
        repo=repo,
        knowledge_path=KNOWLEDGE_PATH,
        enigma_id=sidebar_state.enigma_id,
        fast_mode=sidebar_state.fast_mode,
        registry=cipher_registry,
        tavily_api_key=key_resolver("TAVILY_API_KEY"),
    )

    with tab_ciphers:
        render_ace_section_header("denari", "Laboratorio Cifrari", "Decrittazione deterministica in Python (anche offline)")
        render_ciphers_tab(
            router=session_router,
            registry=cipher_registry,
        )

    with tab_geo:
        render_ace_section_header("bastoni", "Coordinate e Mappa", "Territorio di Vico Equense, frazioni e Monti Lattari")
        render_geo_tab()

    with tab_providers:
        render_ace_section_header("coppe", "API e Modelli", "Catena BYOK multi-provider e fallback")
        render_providers_tab(
            config_path=PROVIDERS_CONFIG_PATH,
            default_chain=PROVIDER_CHAIN,
            key_resolver=key_resolver,
        )


if __name__ == "__main__":
    main()