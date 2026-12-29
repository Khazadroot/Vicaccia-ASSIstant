from __future__ import annotations
from src.ui.theme import render_sidebar_brand
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from collections.abc import Callable, Sequence
from src.models import ProviderConfig
from src.context.knowledge import append_knowledge_note, list_section_titles
from src.storage.enigma_repo import EnigmaRepository

_NEW_SECTION_OPTION = "+ Nuova sezione..."


@dataclass(frozen=True)
class SidebarState:
    enigma_id: str | None
    fast_mode: bool


def _render_quick_knowledge_saver(knowledge_path: Path) -> None:
    with st.expander("Nota rapida in conoscenza_locale.md"):
        flash = st.session_state.pop("quick_note_flash", None)
        if flash:
            st.success(flash)

        existing_titles = list_section_titles(knowledge_path)
        options = [*existing_titles, _NEW_SECTION_OPTION]
        selected_section = st.selectbox(
            "Sezione",
            options=options,
            key="quick_note_section_select",
        )

        with st.form("quick_note_form", clear_on_submit=True):
            new_section = ""
            if selected_section == _NEW_SECTION_OPTION:
                new_section = st.text_input(
                    "Nome nuova sezione",
                    placeholder="Es. Chiese e santi",
                )
            note_text = st.text_area(
                "Nota da salvare",
                height=80,
                placeholder="Es. Seiano: frazione marina legata a...",
            )
            save_note = st.form_submit_button("Salva nota")

            if save_note:
                target_section = (
                    new_section.strip()
                    if selected_section == _NEW_SECTION_OPTION
                    else selected_section
                )
                try:
                    append_knowledge_note(knowledge_path, target_section, note_text)
                except ValueError as exc:
                    st.warning(str(exc))
                else:
                    st.session_state["quick_note_flash"] = (
                        f"Salvata in «{target_section}»."
                    )
                    st.rerun()


def render_sidebar(
    repo: EnigmaRepository,
    *,
    knowledge_path: Path,
    providers: Sequence[ProviderConfig],
    key_resolver: Callable[[str], str],
) -> SidebarState:
    with st.sidebar:
        render_sidebar_brand()
        st.header("Enigmi")

        summaries = repo.list_summaries()
        ids = [item.enigma_id for item in summaries]
        labels = {
            item.enigma_id: f"{item.enigma_id} — {item.title} ({item.message_count} msg)"
            for item in summaries
        }

        selected_id: str | None = None
        if ids:
            current = st.session_state.get("active_enigma_id")
            default_index = ids.index(current) if current in ids else 0
            selected_id = st.selectbox(
                "Enigma attivo",
                options=ids,
                index=default_index,
                format_func=lambda eid: labels.get(eid, eid),
            )
            st.session_state["active_enigma_id"] = selected_id
        else:
            st.session_state["active_enigma_id"] = None
            st.caption("Nessun enigma salvato. Creane uno qui sotto.")

        with st.expander("Nuovo enigma", expanded=not bool(ids)):
            with st.form("new_enigma_form", clear_on_submit=True):
                title = st.text_input("Titolo", placeholder="Es. Piazza dei Galli")
                initial_text = st.text_area(
                    "Testo iniziale (opzionale)",
                    height=100,
                    placeholder="Incolla l'indizio originale...",
                )
                submitted = st.form_submit_button("Crea enigma")
                if submitted:
                    created = repo.create(
                        title=title.strip() or "Nuovo enigma",
                        original_text=initial_text,
                    )
                    st.session_state["active_enigma_id"] = created.enigma_id
                    st.rerun()

        st.divider()
        _render_quick_knowledge_saver(knowledge_path)

        st.divider()
        fast_mode = st.toggle(
            "Modalità veloce (risparmia quota)",
            value=False,
            help="Sposta Groq e Gemini Flash-Lite in cima quando non alleghi un'immagine.",
        )

        ready_providers = [
            p
            for p in providers
            if p.enabled and (not p.requires_api_key or bool(key_resolver(p.key_slot).strip()))
        ]
        if ready_providers:
            preview = ", ".join(p.name for p in ready_providers[:3])
            suffix = "…" if len(ready_providers) > 3 else ""
            st.caption(f"Modelli pronti ({len(ready_providers)}): {preview}{suffix}")
        else:
            st.warning("Nessun modello pronto. Configura le chiavi nel tab **API e Modelli**.")

        if selected_id:
            with st.expander("Elimina enigma attivo"):
                confirm = st.checkbox(
                    "Confermo eliminazione definitiva",
                    key=f"confirm_del_{selected_id}",
                )
                if st.button("Elimina", disabled=not confirm, key=f"del_{selected_id}"):
                    repo.delete(selected_id)
                    st.session_state.pop("active_enigma_id", None)
                    st.rerun()

    return SidebarState(enigma_id=selected_id, fast_mode=fast_mode)