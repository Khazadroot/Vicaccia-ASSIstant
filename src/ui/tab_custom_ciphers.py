from __future__ import annotations

import json
import re
from typing import Any

import streamlit as st

from src.llm.agent import _extract_json_objects
from src.llm.router import LLMRouter
from src.models import AllProvidersFailedError
from src.tools.cipher_registry import ALPHABET_21_IT, CipherRegistry


def _parse_map_text(raw: str) -> dict[str, str]:
    stripped = raw.strip()
    if not stripped:
        return {}
    if stripped.startswith("{"):
        data = json.loads(stripped)
        if not isinstance(data, dict):
            raise ValueError("Il JSON della mappa deve essere un oggetto {chiave: valore}.")
        return {str(k): str(v) for k, v in data.items()}

    mapping: dict[str, str] = {}
    for line in stripped.splitlines():
        row = line.strip()
        if not row or row.startswith("#"):
            continue
        for sep in ("->", "=", ":"):
            if sep in row:
                k, v = row.split(sep, 1)
                mapping[k.strip()] = v.strip()
                break
        else:
            raise ValueError(f"Riga non valida `{row}`: usa formato `simbolo=lettera`.")
    return mapping


def _draft_cipher_with_ai(
    router: LLMRouter,
    registry: CipherRegistry,
    description: str,
) -> dict[str, Any]:
    tools_desc = "\n".join(f"- {s.tool_id}" for s in registry.list_specs())
    prompt = (
        "Trasforma la descrizione del cifrario in UN SOLO oggetto JSON conforme a uno di questi schemi.\n\n"
        "Schema 1 (tabella simboli):\n"
        '{"id": "nome_snake", "label": "Nome", "description": "...", "kind": "map", '
        '"mapping": {"simbolo": "A"}, "separator": "", "join_with": ""}\n\n'
        "Schema 2 (alfabeto custom + shift o atbash):\n"
        '{"id": "nome_snake", "label": "Nome", "description": "...", "kind": "alphabet_shift", '
        '"alphabet": "ABCDEFGHILMNOPQRSTUVZ", "shift": 3, "atbash": false}\n\n'
        "Schema 3 (pipeline di strumenti esistenti):\n"
        '{"id": "nome_snake", "label": "Nome", "description": "...", "kind": "pipeline", '
        '"steps": [{"tool": "atbash", "args": {}}, {"tool": "reverse", "args": {"mode": "all"}}]}\n\n'
        f"Tool esistenti usabili in `pipeline`:\n{tools_desc}\n\n"
        f"Richiesta utente:\n{description}"
    )
    resp = router.ask_messages(
        [
            {"role": "system", "content": "Restituisci solo un oggetto JSON valido."},
            {"role": "user", "content": prompt},
        ]
    )
    objs = _extract_json_objects(resp.content)
    if not objs:
        raise ValueError(f"L'IA non ha restituito JSON valido:\n{resp.content}")
    return registry.validate_custom_config(objs[0])


def render_dynamic_ciphers_section(
    registry: CipherRegistry,
    *,
    router: LLMRouter | None = None,
) -> None:
    st.subheader("Cifrari personalizzati e creazione al volo")
    st.caption(
        "Ogni cifrario salvato qui viene ricaricato subito sia nel Laboratorio Cifrari "
        "sia nella lista degli strumenti autonomi della Chat IA."
    )

    flash = st.session_state.pop("custom_cipher_flash", None)
    if flash:
        level, msg = flash
        getattr(st, level)(msg)

    # 1. Elenco cifrari custom attivi + test rapido
    customs = registry.load_custom_configs()
    if customs:
        st.markdown("**Cifrari custom attivi:**")
        for cfg in customs:
            cid = cfg["id"]
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.markdown(f"**{cfg.get('label', cid)}** (`{cid}` · `{cfg.get('kind')}`)")
                    st.caption(cfg.get("description", ""))
                with c2:
                    if st.button("Elimina", key=f"del_cc_{cid}"):
                        registry.delete_custom_cipher(cid)
                        st.session_state["custom_cipher_flash"] = ("info", f"Rimosso `{cid}`.")
                        st.rerun()

                sample_in = st.text_input("Test rapido", key=f"test_in_{cid}", placeholder="Inserisci testo di prova...")
                if sample_in:
                    try:
                        st.code(registry.execute(cid, {"text": sample_in}))
                    except Exception as exc:
                        st.error(str(exc))

    # 2. Assistente bozza JSON con IA (opzionale)
    if router is not None:
        with st.expander("Genera la definizione con IA (descrivi il cifrario a parole)"):
            ai_desc = st.text_area(
                "Cosa deve fare il nuovo cifrario?",
                placeholder="Es: Prima decodifica Base64, poi applica Atbash, poi inverte il testo.",
                key="cc_ai_desc",
            )
            if st.button("Genera bozza JSON", key="cc_ai_btn") and ai_desc.strip():
                try:
                    draft = _draft_cipher_with_ai(router, registry, ai_desc.strip())
                    st.session_state["cc_ai_draft"] = json.dumps(draft, ensure_ascii=False, indent=2)
                    st.success("Bozza pronta! Controllala nel riquadro JSON qui sotto e salvala.")
                except (AllProvidersFailedError, ValueError) as exc:
                    st.error(str(exc))

            if st.session_state.get("cc_ai_draft"):
                draft_edited = st.text_area(
                    "Bozza JSON (modificabile)",
                    value=st.session_state["cc_ai_draft"],
                    height=180,
                    key="cc_ai_draft_edit",
                )
                if st.button("Salva bozza JSON", key="cc_ai_save"):
                    try:
                        parsed = json.loads(draft_edited)
                        saved = registry.save_custom_cipher(parsed)
                        st.session_state.pop("cc_ai_draft", None)
                        st.session_state["custom_cipher_flash"] = (
                            "success",
                            f"Salvato `{saved['id']}`! Ora è utilizzabile anche dall'IA.",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    # 3. Form manuale
    st.markdown("**Aggiungi manualmente un cifrario:**")
    kind_label = st.radio(
        "Tipo",
        options=[
            "Catena / Pipeline (combina cifrari esistenti)",
            "Tabella simboli / sostituzione",
            "Alfabeto personalizzato (shift o Atbash)",
        ],
        horizontal=True,
        key="cc_kind_radio",
    )

    col_a, col_b = st.columns(2)
    with col_a:
        label = st.text_input("Nome", placeholder="Es. Atbash invertito", key="cc_label")
    with col_b:
        raw_id = st.text_input("ID tecnico (opzionale)", placeholder="Es. atbash_invertito", key="cc_id")
    desc = st.text_input("Descrizione (aiuta l'IA a capire quando usarlo)", key="cc_desc")
    cid = re.sub(r"[^a-z0-9_]+", "_", (raw_id or label).strip().lower()).strip("_")

    if kind_label.startswith("Catena"):
        all_tools = [s.tool_id for s in registry.list_specs() if s.tool_id != "run_pipeline"]
        st.caption(f"Tool disponibili: `{', '.join(all_tools)}`")
        steps_json = st.text_area(
            "Passi in JSON",
            value='[\n  {"tool": "atbash", "args": {}},\n  {"tool": "reverse", "args": {"mode": "all"}}\n]',
            height=130,
            key="cc_steps_json",
        )
        if st.button("Salva pipeline", key="cc_save_pipe"):
            try:
                saved = registry.save_custom_cipher({
                    "id": cid, "label": label or cid, "description": desc,
                    "kind": "pipeline", "steps": json.loads(steps_json),
                })
                st.session_state["custom_cipher_flash"] = ("success", f"Salvato `{saved['id']}`.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    elif kind_label.startswith("Tabella"):
        map_raw = st.text_area(
            "Mappa (una riga `simbolo=lettera`, oppure JSON)",
            value="★=A\n●=E\n▲=O",
            height=130,
            key="cc_map_raw",
        )
        c1, c2 = st.columns(2)
        with c1:
            sep = st.text_input("Separatore token input (vuoto = caratteri attaccati)", value="", key="cc_sep")
        with c2:
            join_w = st.text_input("Separatore output", value="", key="cc_join")
        if st.button("Salva tabella", key="cc_save_map"):
            try:
                saved = registry.save_custom_cipher({
                    "id": cid, "label": label or cid, "description": desc,
                    "kind": "map", "mapping": _parse_map_text(map_raw),
                    "separator": sep, "join_with": join_w,
                })
                st.session_state["custom_cipher_flash"] = ("success", f"Salvato `{saved['id']}`.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    else:
        alpha = st.text_input("Alfabeto personalizzato", value=ALPHABET_21_IT, key="cc_alpha")
        c1, c2 = st.columns(2)
        with c1:
            shift = st.number_input("Shift predefinito", value=3, step=1, key="cc_shift")
        with c2:
            is_atbash = st.checkbox("Modalità Atbash (invece di shift)", value=False, key="cc_atbash")
        if st.button("Salva alfabeto", key="cc_save_alpha"):
            try:
                saved = registry.save_custom_cipher({
                    "id": cid, "label": label or cid, "description": desc,
                    "kind": "alphabet_shift", "alphabet": alpha,
                    "shift": int(shift), "atbash": is_atbash,
                })
                st.session_state["custom_cipher_flash"] = ("success", f"Salvato `{saved['id']}`.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))