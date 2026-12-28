from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import streamlit as st

from src.config import PROVIDER_PRESETS, get_api_key
from src.llm.router import LLMRouter
from src.models import AllProvidersFailedError, ProviderConfig
from src.storage.provider_repo import (
    load_providers,
    reset_providers_file,
    save_providers,
)

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(text: str) -> str:
    return _SLUG_RE.sub("-", text.lower()).strip("-") or "provider"


def _ensure_unique_ids(providers: Sequence[ProviderConfig]) -> list[ProviderConfig]:
    used: set[str] = set()
    normalized: list[ProviderConfig] = []
    for idx, prov in enumerate(providers):
        base_id = prov.provider_id.strip() or _slugify(prov.name) or f"provider-{idx}"
        candidate = base_id
        suffix = 2
        while candidate in used:
            candidate = f"{base_id}-{suffix}"
            suffix += 1
        used.add(candidate)
        normalized.append(prov if prov.provider_id == candidate else replace(prov, provider_id=candidate))
    return normalized


def ensure_provider_state(
    config_path: Path,
    default_chain: Sequence[ProviderConfig],
) -> None:
    if "providers" not in st.session_state:
        loaded = load_providers(config_path, fallback=default_chain)
        st.session_state["providers"] = _ensure_unique_ids(loaded)
    st.session_state.setdefault("session_api_keys", {})
    st.session_state.setdefault("use_env_keys", True)
    st.session_state.setdefault("keys_form_ver", 0)
    st.session_state.setdefault("add_prov_ver", 0)


def _collect_key_slots(providers: Sequence[ProviderConfig]) -> list[tuple[str, bool]]:
    """Ritorna lista unica `(slot, required_by_at_least_one_provider)`."""
    slot_required: dict[str, bool] = {}
    for prov in providers:
        slot = prov.key_slot
        if not slot:
            continue
        if slot not in slot_required:
            slot_required[slot] = prov.requires_api_key
        else:
            slot_required[slot] = slot_required[slot] or prov.requires_api_key
    return list(slot_required.items())


def render_providers_tab(
    *,
    config_path: Path,
    default_chain: Sequence[ProviderConfig],
    key_resolver: Callable[[str], str],
) -> None:
    flash = st.session_state.pop("providers_flash", None)
    if flash:
        level, msg = flash
        getattr(st, level)(msg)

    providers: list[ProviderConfig] = list(st.session_state["providers"])
    session_keys: dict[str, str] = dict(st.session_state["session_api_keys"])
    keys_ver: int = st.session_state["keys_form_ver"]
    add_ver: int = st.session_state["add_prov_ver"]

    # 1. Chiavi API della sessione (solo RAM)
    st.subheader("Chiavi API della sessione")
    st.caption(
        "Le chiavi inserite qui restano **solo in memoria per questa sessione**: "
        "non vengono salvate su disco né condivise con altri utenti."
    )

    st.toggle(
        "Usa anche le chiavi del file `.env` locale come fallback",
        key="use_env_keys",
        help="Disattivalo se vuoi usare esclusivamente le chiavi incollate in questa pagina.",
    )
    use_env_now = bool(st.session_state["use_env_keys"])

    slots = _collect_key_slots(providers)
    if slots:
        with st.form("session_keys_form"):
            draft_keys: dict[str, str] = {}
            for slot, is_required in slots:
                if session_keys.get(slot):
                    status = "in sessione"
                elif use_env_now and get_api_key(slot):
                    status = "da .env"
                elif not is_required:
                    status = "opzionale (locale)"
                else:
                    status = "mancante"

                draft_keys[slot] = st.text_input(
                    f"`{slot}` — {status}",
                    value=session_keys.get(slot, ""),
                    type="password",
                    placeholder="Incolla la chiave API (vuoto = usa fallback .env se attivo)",
                    key=f"key_input_{slot}_{keys_ver}",
                )

            submitted_keys = st.form_submit_button("Applica chiavi alla sessione")
            if submitted_keys:
                new_keys = {slot: val.strip() for slot, val in draft_keys.items() if val.strip()}
                st.session_state["session_api_keys"] = new_keys
                st.session_state["providers_flash"] = (
                    "success",
                    f"Chiavi aggiornate ({len(new_keys)} attive in sessione).",
                )
                st.rerun()

        if session_keys:
            if st.button("Svuota tutte le chiavi della sessione", key="clear_session_keys"):
                st.session_state["session_api_keys"] = {}
                st.session_state["keys_form_ver"] = keys_ver + 1
                st.session_state["providers_flash"] = ("info", "Chiavi della sessione rimosse.")
                st.rerun()
    else:
        st.info("Aggiungi un provider qui sotto per configurare le sue chiavi API.")

    st.divider()

    # 2. Catena di fallback attiva
    st.subheader("Catena di fallback attiva")
    if not providers:
        st.warning("Nessun provider in lista. Aggiungine uno qui sotto o ripristina i default.")
    else:
        for idx, prov in enumerate(providers):
            raw_key = key_resolver(prov.key_slot).strip()
            has_creds = (not prov.requires_api_key) or bool(raw_key)
            badges = [
                "Vision" if prov.supports_vision else "Solo testo",
                "Veloce" if prov.is_fast else "Standard",
                "Locale / no-key" if not prov.requires_api_key else f"Slot: {prov.key_slot}",
                "Pronto" if (prov.enabled and has_creds) else ("Disabilitato" if not prov.enabled else "Chiave mancante"),
            ]

            with st.container(border=True):
                col_info, col_on, col_up, col_down, col_test, col_del = st.columns(
                    [4.2, 1.0, 0.6, 0.6, 0.9, 0.9]
                )
                with col_info:
                    st.markdown(f"**{idx + 1}. {prov.name}** (`{prov.model}`)")
                    st.caption(f"{prov.base_url}  ·  " + "  ·  ".join(badges))

                with col_on:
                    new_enabled = st.toggle(
                        "Attivo",
                        value=prov.enabled,
                        key=f"prov_en_{prov.provider_id}",
                        label_visibility="collapsed",
                    )
                    if new_enabled != prov.enabled:
                        providers[idx] = replace(prov, enabled=new_enabled)
                        st.session_state["providers"] = providers
                        st.rerun()

                with col_up:
                    if st.button("↑", disabled=(idx == 0), key=f"prov_up_{prov.provider_id}"):
                        providers[idx - 1], providers[idx] = providers[idx], providers[idx - 1]
                        st.session_state["providers"] = providers
                        st.rerun()

                with col_down:
                    if st.button(
                        "↓",
                        disabled=(idx == len(providers) - 1),
                        key=f"prov_down_{prov.provider_id}",
                    ):
                        providers[idx + 1], providers[idx] = providers[idx], providers[idx + 1]
                        st.session_state["providers"] = providers
                        st.rerun()

                with col_test:
                    test_clicked = st.button("Testa", key=f"prov_test_{prov.provider_id}")

                with col_del:
                    if st.button("Elimina", key=f"prov_del_{prov.provider_id}"):
                        providers.pop(idx)
                        st.session_state["providers"] = providers
                        st.rerun()

                if test_clicked:
                    single_router = LLMRouter(
                        [replace(prov, enabled=True)],
                        key_resolver=key_resolver,
                    )
                    with st.spinner(f"Test di {prov.name}..."):
                        try:
                            res = single_router.ask("Rispondi solo con: OK")
                        except AllProvidersFailedError as exc:
                            st.error(str(exc))
                        else:
                            st.success(f"Risposta ricevuta: `{res.content[:120]}`")

    st.divider()

    # 3. Aggiunta nuovo provider / modello (preset fuori dal form così aggiorna i default)
    st.subheader("Aggiungi provider o modello")
    preset_map = {preset.label: preset for preset in PROVIDER_PRESETS}
    selected_label = st.selectbox(
        "Preset rapido",
        options=list(preset_map.keys()),
        key="add_prov_preset",
    )
    preset = preset_map[selected_label]
    if preset.hint:
        st.caption(preset.hint)

    suffix = f"{_slugify(preset.label)}_{add_ver}"
    with st.form("add_provider_form"):
        col_a, col_b = st.columns(2)
        with col_a:
            name = st.text_input(
                "Nome visualizzato",
                value=preset.default_name,
                placeholder="Es. Il mio GPT / Ollama Qwen",
                key=f"add_name_{suffix}",
            )
            base_url = st.text_input(
                "Base URL (OpenAI-compatible)",
                value=preset.base_url,
                placeholder="https://...",
                key=f"add_url_{suffix}",
            )
            model = st.text_input(
                "Model ID",
                value=preset.default_model,
                placeholder="Copia l'ID esatto dalla documentazione del provider",
                key=f"add_model_{suffix}",
            )
        with col_b:
            env_slot = st.text_input(
                "Nome slot chiave API",
                value=preset.env_key,
                placeholder="Es. OPENAI_API_KEY",
                key=f"add_slot_{suffix}",
            )
            inline_key = st.text_input(
                "Chiave API (opzionale, salvata solo in sessione)",
                value="",
                type="password",
                placeholder="Lascia vuoto se usi già .env o un modello locale",
                key=f"add_key_{suffix}",
            )
            timeout = st.number_input(
                "Timeout (secondi)",
                min_value=5.0,
                max_value=180.0,
                value=float(preset.timeout),
                step=5.0,
                key=f"add_timeout_{suffix}",
            )

        c1, c2, c3 = st.columns(3)
        with c1:
            supports_vision = st.checkbox(
                "Supporta immagini (Vision)",
                value=preset.supports_vision,
                key=f"add_vision_{suffix}",
            )
        with c2:
            is_fast = st.checkbox(
                "Veloce (priorità in Modalità veloce)",
                value=preset.is_fast,
                key=f"add_fast_{suffix}",
            )
        with c3:
            requires_api_key = st.checkbox(
                "Richiede chiave API",
                value=preset.requires_api_key,
                key=f"add_reqkey_{suffix}",
            )

        add_submitted = st.form_submit_button("Aggiungi alla catena")
        if add_submitted:
            clean_name = name.strip()
            clean_url = base_url.strip()
            clean_model = model.strip()
            clean_slot = env_slot.strip()

            if not clean_name or not clean_model:
                st.warning("Compila sia **Nome visualizzato** sia **Model ID**.")
            elif not clean_url.startswith(("http://", "https://")):
                st.warning("Il **Base URL** deve iniziare con `http://` o `https://`.")
            elif requires_api_key and not clean_slot:
                st.warning("Specifica un **Nome slot chiave API** (es. `OPENAI_API_KEY`).")
            else:
                new_id = f"{_slugify(clean_name)}-{uuid.uuid4().hex[:6]}"
                new_provider = ProviderConfig(
                    provider_id=new_id,
                    name=clean_name,
                    env_key=clean_slot,
                    base_url=clean_url,
                    model=clean_model,
                    supports_vision=supports_vision,
                    is_fast=is_fast,
                    timeout=float(timeout),
                    enabled=True,
                    requires_api_key=requires_api_key,
                )
                providers.append(new_provider)
                st.session_state["providers"] = _ensure_unique_ids(providers)

                if inline_key.strip() and clean_slot:
                    session_keys[clean_slot] = inline_key.strip()
                    st.session_state["session_api_keys"] = session_keys
                    st.session_state["keys_form_ver"] = keys_ver + 1

                st.session_state["add_prov_ver"] = add_ver + 1
                st.session_state["providers_flash"] = (
                    "success",
                    f"Aggiunto «{clean_name}» alla catena.",
                )
                st.rerun()

    st.divider()

    # 4. Persistenza locale opzionale della sola lista provider (zero segreti)
    with st.expander("Configurazione locale (solo PC, senza chiavi API)"):
        st.caption(
            f"Salva nomi, URL, modelli e flag in `{config_path.name}` così non devi reinserirli "
            "al prossimo avvio. **Nessuna chiave API viene scritta su file.** "
            "Evita il salvataggio su disco se condividi la stessa istanza online con altri utenti."
        )
        col_s, col_r = st.columns(2)
        with col_s:
            if st.button("Salva lista provider (senza chiavi)", key="save_providers_disk"):
                save_providers(config_path, providers)
                st.session_state["providers_flash"] = (
                    "success",
                    f"Lista salvata in `{config_path.name}` (senza chiavi API).",
                )
                st.rerun()
        with col_r:
            if st.button("Ripristina catena di default", key="reset_providers_default"):
                reset_providers_file(config_path)
                st.session_state["providers"] = _ensure_unique_ids(default_chain)
                st.session_state["keys_form_ver"] = keys_ver + 1
                st.session_state["providers_flash"] = (
                    "info",
                    "Catena di default ripristinata.",
                )
                st.rerun()