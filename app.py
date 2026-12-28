from dataclasses import dataclass

import streamlit as st

from src.config import ENIGMI_DIR, KNOWLEDGE_PATH, PROVIDER_CHAIN
from src.llm.router import LLMRouter
from src.storage.enigma_repo import EnigmaRepository
from src.ui.sidebar import render_sidebar
from src.ui.tab_chat import render_chat_tab
from src.ui.tab_ciphers import render_ciphers_tab
from src.ui.tab_geo import render_geo_tab


@dataclass(frozen=True)
class AppServices:
    router: LLMRouter
    repo: EnigmaRepository


@st.cache_resource
def build_services() -> AppServices:
    """Istanzia una sola volta i servizi stateless tra un rerun e l'altro."""
    return AppServices(
        router=LLMRouter(PROVIDER_CHAIN),
        repo=EnigmaRepository(ENIGMI_DIR),
    )


def main() -> None:
    # Deve essere sempre la prima chiamata Streamlit del file
    st.set_page_config(
        page_title="Vicaccia Assistant",
        layout="wide",
    )

    services = build_services()

    st.title("Vicaccia Assistant")
    sidebar_state = render_sidebar(services.repo, knowledge_path=KNOWLEDGE_PATH)

    tab_chat, tab_ciphers, tab_geo = st.tabs(
        ["Chat IA", "Laboratorio Cifrari", "Coordinate e Mappa"]
    )

    with tab_chat:
        render_chat_tab(
            router=services.router,
            repo=services.repo,
            knowledge_path=KNOWLEDGE_PATH,
            enigma_id=sidebar_state.enigma_id,
            fast_mode=sidebar_state.fast_mode,
        )

    with tab_ciphers:
        render_ciphers_tab()

    with tab_geo:
        render_geo_tab()


if __name__ == "__main__":
    main()