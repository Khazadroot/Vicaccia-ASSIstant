from __future__ import annotations
from src.llm.vision_agent import VisionInspectionItem, run_vision_pipeline
from src.tools.image_forensics import (
    TRANSFORM_LABELS,
    VALID_TRANSFORMS,
)
import hashlib
from pathlib import Path
from src.llm.agent import AgentTraceItem, run_vicaccia_agent
from src.tools.cipher_registry import CipherRegistry
import streamlit as st
from src.tools.image_meta import extract_image_metadata
from src.context.knowledge import list_section_titles, select_relevant_context
from src.llm.router import LLMRouter
from src.models import AllProvidersFailedError
from src.prompts import (
    IMAGE_TRANSCRIPTION_PROMPT,
    build_system_prompt,
    build_web_chat_export,
)
from src.storage.enigma_repo import EnigmaNotFoundError, EnigmaRepository


def render_chat_tab(
    *,
    router: LLMRouter,
    repo: EnigmaRepository,
    knowledge_path: Path,
    enigma_id: str | None,
    fast_mode: bool,
    registry: CipherRegistry | None = None,
    tavily_api_key: str = "",
) -> None:
    if not enigma_id:
        st.info("Crea un nuovo enigma nella barra laterale per iniziare.")
        return

    try:
        enigma = repo.load(enigma_id)
    except EnigmaNotFoundError:
        st.warning("L'enigma selezionato non esiste più su disco.")
        return

    img_path = repo.resolve_image_path(enigma)

    # Pannello stabile in alto: testo, appunti e screenshot non scorrono via
    with st.expander("Scheda dell'enigma (testo, foto, punti fermi)", expanded=not enigma.messages):
        col_text, col_img = st.columns([3, 2])

        with col_text:
            new_title = st.text_input("Titolo", value=enigma.title, key=f"title_{enigma.enigma_id}")
            new_orig = st.text_area(
                "Testo originale",
                value=enigma.original_text,
                height=110,
                key=f"orig_{enigma.enigma_id}",
            )
            new_notes = st.text_area(
                "Punti fermi confermati",
                value=enigma.confirmed_notes,
                height=90,
                placeholder="Date sicure, frazioni escluse, lettere già decifrate...",
                key=f"notes_{enigma.enigma_id}",
            )
            new_trans = st.text_area(
                "Trascrizione immagine (inviata al posto della foto nei follow-up)",
                value=enigma.image_transcription,
                height=100,
                key=f"trans_{enigma.enigma_id}",
            )
            if st.button("Salva scheda", key=f"save_meta_{enigma.enigma_id}"):
                enigma.title = new_title.strip() or enigma.enigma_id
                enigma.original_text = new_orig.strip()
                enigma.confirmed_notes = new_notes.strip()
                enigma.image_transcription = new_trans.strip()
                repo.save(enigma)
                st.toast("Scheda salvata.")
                st.rerun()

        with col_img:
            uploaded = st.file_uploader(
                "Carica o sostituisci screenshot",
                type=["png", "jpg", "jpeg", "webp", "gif"],
                key=f"uploader_{enigma.enigma_id}",
            )
            if img_path is not None:
                with st.expander("Metadati immagine (EXIF / chunk di testo / GPS)"):
                    _render_image_metadata(img_path)
            if uploaded is not None:
                raw_bytes = uploaded.getvalue()
                digest = hashlib.sha256(raw_bytes).hexdigest()
                last_digest_key = f"last_img_digest_{enigma.enigma_id}"
                if st.session_state.get(last_digest_key) != digest:
                    try:
                        enigma.image_path = repo.save_image(enigma.enigma_id, uploaded.name, raw_bytes)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        enigma.image_transcription = ""
                        repo.save(enigma)
                        st.session_state[last_digest_key] = digest
                        st.rerun()

            if img_path is not None:
                st.image(str(img_path), caption=img_path.name)
                if st.button(
                    "Trascrivi immagine (1 chiamata)",
                    key=f"transcribe_{enigma.enigma_id}",
                ):
                    with st.spinner("Trascrizione dell'immagine in corso..."):
                        try:
                            res = router.ask(
                                IMAGE_TRANSCRIPTION_PROMPT,
                                image_path=img_path,
                                fast_mode=False,
                            )
                            enigma.image_transcription = res.content
                            repo.save(enigma)
                            st.session_state[f"flash_info_{enigma.enigma_id}"] = (
                                f"Immagine trascritta da {res.provider_name} ({res.model})."
                            )
                            st.rerun()
                        except AllProvidersFailedError as exc:
                            st.error(str(exc))
                        except (OSError, ValueError) as exc:
                            st.error(f"Impossibile elaborare l'immagine allegata: {exc}")
            else:
                st.caption("Nessuna immagine allegata a questo enigma.")

    # Sezioni forzate dal file Markdown locale
    available_titles = list_section_titles(knowledge_path)
    forced_titles: list[str] = []
    if available_titles:
        forced_titles = st.multiselect(
            "Forza sezioni di conoscenza_locale.md (oltre al filtro automatico)",
            options=available_titles,
            key=f"forced_ctx_{enigma.enigma_id}",
        )

    # Eventuale notifica dopo rerun (es. provider usato o fallback)
    flash_key = f"flash_info_{enigma.enigma_id}"
    if flash_key in st.session_state:
        st.info(st.session_state.pop(flash_key))

    st.divider()

    # Storico chat
    for msg in enigma.messages:
        with st.chat_message(msg.role):
            st.markdown(msg.content)
            if msg.role == "assistant" and msg.provider:
                st.caption(f"{msg.provider} · {msg.model}")

    # Input strictly inside this tab (evita che st.chat_input sbordi negli altri tab)
    version_key = f"input_ver_{enigma.enigma_id}"
    input_version = st.session_state.get(version_key, 0)

    with st.form(f"chat_form_{enigma.enigma_id}"):
        question = st.text_area(
            "Domanda all'assistente",
            height=90,
            placeholder="Es. Quali frazioni o chiese corrispondono a questi indizi?",
            key=f"prompt_{enigma.enigma_id}_{input_version}",
        )
        col_opt, col_btn = st.columns([4, 1])
        with col_opt:
            attach_image = st.checkbox(
                "Allega anche l'immagine a questa chiamata (consuma più quota)",
                value=bool(img_path and not enigma.image_transcription),
                disabled=img_path is None,
            )
        c_ag1, c_ag2 = st.columns([3, 1])
        with c_ag1:
            use_agent = st.toggle(
                "Agente autonomo (usa cifrari e cerca in conoscenza_locale.md)",
                value=True,
                key="chat_use_agent",
            )
        with c_ag2:
            max_steps = st.number_input(
                "Max passaggi",
                min_value=2,
                max_value=12,
                value=8,
                step=1,
                key="chat_max_steps",
            )
        c_bias, c_vis = st.columns([2.2, 1.0])
        with c_bias:
            anti_bias = st.toggle(
                "Modalità anti-forzatura (non iniettare subito conoscenza_locale.md)",
                value=True,
                key="chat_anti_bias",
                help=(
                    "Con questa opzione attiva l'IA analizza prima l'enigma/foto alla cieca "
                    "e interroga conoscenza_locale.md solo dopo aver trovato indizi concreti."
                ),
            )
        with c_vis:
            max_vision_steps = st.number_input(
                "Max zoom/filtri AI",
                min_value=0,
                max_value=4,
                value=2,
                step=1,
                key="chat_max_vision_steps",
                help="0 = singola lettura cieca (più economica); 2–4 = l'IA può zoomare e filtrare.",
            )
        c_w1, c_w2 = st.columns([1.6, 1.4])
        with c_w1:
            enable_web = st.toggle(
                "Ricerca web reale (ddgs/Tavily + Wikipedia + OSM)",
                value=True,
                key="chat_enable_web",
            )
        with c_w2:
            force_web = st.toggle(
                "Obbliga almeno 1 verifica online",
                value=True,
                key="chat_force_web",
                disabled=not enable_web,
                help="Impedisce all'IA di rispondere solo a memoria senza cercare indizi sul web.",
            )

        with st.expander("Opzioni forensi immagine (per enigmi visivi difficili)"):
            col_f1, col_f2, col_f3 = st.columns([1.6, 1.0, 1.0])
            with col_f1:
                initial_transform = st.selectbox(
                    "Pre-filtro iniziale",
                    options=list(VALID_TRANSFORMS),
                    format_func=lambda k: TRANSFORM_LABELS[k],
                    index=0,
                    key="chat_img_transform",
                )
            with col_f2:
                send_grid = st.checkbox(
                    "Griglia coordinate AI",
                    value=True,
                    key="chat_img_grid",
                )
            with col_f3:
                send_quadrants = st.checkbox(
                    "Invia subito 4 quadranti",
                    value=False,
                    key="chat_img_quads",
                    help="Utile su foto molto dense o scritte minuscole (consuma più token Vision).",
                )
        with col_btn:
            send = st.form_submit_button("Invia")

    vision_trace_store: dict[str, dict[str, object]] = st.session_state.setdefault(
        "vision_traces", {}
    )
    trace_key = enigma_id or "__default__"
    last_vis = vision_trace_store.get(trace_key)
    if last_vis:
        with st.expander("Dossier visivo cieco e ritagli ispezionati (Fase 1)"):
            st.markdown(str(last_vis.get("blind_report", "")))
            inspections: list[VisionInspectionItem] = list(last_vis.get("trace", []))
            for item in inspections:
                if item.ok and item.image_bytes:
                    st.image(
                        item.image_bytes,
                        caption=f"Step {item.step} · {item.label} ({item.op} / {item.transform})",
                        width=420,
                    )
                else:
                    st.warning(f"Step {item.step} · {item.label}: {item.note}")

    trace_store: dict[str, list[AgentTraceItem]] = st.session_state.setdefault(
        "agent_traces", {}
    )

    last_trace = trace_store.get(trace_key, [])
    if last_trace:
        with st.expander(f"Passaggi e tool usati dall'IA ({len(last_trace)})"):
            for item in last_trace:
                stato = "OK" if item.ok else "AVVISO"
                st.markdown(f"**Step {item.step} · `{item.tool}`** ({stato})")
                st.caption(f"Args: `{item.args}`")
                st.code(item.output)

    if send:
        cleaned_q = question.strip()
        if not cleaned_q:
            st.warning("Scrivi una domanda prima di inviare.")
        else:
            query_for_ctx = f"{enigma.original_text} {enigma.image_transcription} {cleaned_q}"
            local_context = select_relevant_context(
                knowledge_path,
                query_for_ctx,
                forced_titles=forced_titles,
            )
            system_prompt = build_system_prompt(
                original_text=enigma.original_text,
                image_transcription=enigma.image_transcription,
                confirmed_notes=enigma.confirmed_notes,
                local_context=local_context,
            )
            selected_img = img_path if (attach_image and img_path is not None) else None

            with st.spinner("Interrogo la catena di modelli..."):
                try:
                    effective_local_ctx = "" if anti_bias else local_context

                    if use_agent and registry is not None and selected_img is not None:
                        v_res = run_vision_pipeline(
                            ask_vision_fn=lambda msgs: router.ask_messages(
                                msgs,
                                fast_mode=False,
                            ),
                            ask_reasoning_fn=lambda msgs: router.ask_messages(
                                msgs,
                                fast_mode=fast_mode,
                            ),
                            registry=registry,
                            image_bytes=selected_img.read_bytes(),
                            user_prompt=cleaned_q,
                            knowledge_path=knowledge_path,
                            local_context=effective_local_ctx,
                            max_vision_steps=int(max_vision_steps),
                            max_agent_steps=int(max_steps),
                            initial_transform=initial_transform,
                            send_grid=send_grid,
                            send_quadrants=send_quadrants,
                            strict_anti_bias=anti_bias,
                            enable_web=enable_web,
                            force_web_check=force_web,
                            tavily_api_key=tavily_api_key,
                        )
                        response = v_res.reasoning_meta
                        answer_text = v_res.answer
                        trace_store[trace_key] = list(v_res.cipher_trace)
                        vision_trace_store[trace_key] = {
                            "blind_report": v_res.blind_report,
                            "trace": list(v_res.vision_trace),
                        }
                    elif use_agent and registry is not None:
                        agent_result = run_vicaccia_agent(
                            ask_messages_fn=lambda msgs: router.ask_messages(
                                msgs,
                                fast_mode=fast_mode,
                            ),
                            registry=registry,
                            user_prompt=cleaned_q,
                            local_context=effective_local_ctx,
                            knowledge_path=knowledge_path,
                            max_steps=int(max_steps),
                            strict_anti_bias=anti_bias,
                            enable_web=enable_web,
                            force_web_check=force_web,
                            tavily_api_key=tavily_api_key,
                        )
                        response = agent_result.response_meta
                        answer_text = agent_result.answer
                        trace_store[trace_key] = list(agent_result.trace)
                        vision_trace_store.pop(trace_key, None)
                    else:
                        response = router.ask(
                            cleaned_q,
                            system_prompt=system_prompt,
                            history=enigma.to_llm_history(max_messages=6),
                            image_path=selected_img,
                            fast_mode=fast_mode,
                        )
                        answer_text = response.content
                        trace_store.pop(trace_key, None)
                        vision_trace_store.pop(trace_key, None)
                except AllProvidersFailedError as exc:
                    st.error(str(exc))
                else:
                    enigma.add_message("user", cleaned_q)
                    enigma.add_message(
                        "assistant",
                        answer_text,
                        provider=response.provider_name,
                        model=response.model,
                    )
                    repo.save(enigma)

                    if response.skipped:
                        skipped_str = " | ".join(
                            f"{a.provider_name}: {a.reason}" for a in response.skipped
                        )
                        st.session_state[flash_key] = (
                            f"Risposto da {response.provider_name} · Saltati: {skipped_str}"
                        )
                    st.session_state[version_key] = input_version + 1
                    st.rerun()
                    

    # Paracadute copia-incolla verso chat web gratuite con ricerca online live
    with st.expander("Esporta prompt per chat web gratuita (ricerca live)"):
        export_ctx = select_relevant_context(
            knowledge_path,
            f"{enigma.original_text} {enigma.image_transcription} {enigma.confirmed_notes}",
            forced_titles=forced_titles,
        )
        export_text = build_web_chat_export(
            title=enigma.title,
            original_text=enigma.original_text,
            image_transcription=enigma.image_transcription,
            confirmed_notes=enigma.confirmed_notes,
            local_context=export_ctx,
            recent_messages=enigma.to_llm_history(max_messages=4),
        )
        st.caption(
            f"Contesto locale incluso: {len(export_ctx)} caratteri "
            f"(letto a caldo da `{knowledge_path.name}`)."
        )
        st.code(export_text, language="markdown")
def _render_image_metadata(img_path: Path) -> None:
    st.caption(
        "Nota: gli screenshot (`Win+Shift+S`) e le foto passate da Discord/WhatsApp "
        "spesso perdono i metadati EXIF; per ispezionarli carica il file originale."
    )
    try:
        report = extract_image_metadata(img_path)
    except (FileNotFoundError, ValueError) as exc:
        st.warning(str(exc))
        return

    st.markdown(
        f"**File:** `{report.filename}` · **Formato:** `{report.format}` · "
        f"**Dimensioni:** `{report.width}×{report.height}` · **Mode:** `{report.mode}` · "
        f"**Peso:** `{report.file_size_bytes / 1024:.1f} KB` · "
        f"**SHA-256:** `{report.sha256_short}`"
    )

    for warn in report.warnings:
        st.warning(warn)

    if report.gps_point is not None:
        pt = report.gps_point
        st.success(f"Coordinate GPS trovate: `{pt.to_decimal_str()}` ({pt.to_dms_str()})")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.link_button("Google Maps", pt.google_maps_url)
        with c2:
            st.link_button("Street View", pt.street_view_url)
        with c3:
            st.link_button("OpenStreetMap", pt.openstreetmap_url)

    if report.text_chunks:
        st.markdown("**Chunk di testo / commenti incorporati**")
        st.dataframe(
            [{"Chiave": k, "Valore": v} for k, v in report.text_chunks.items()],
            hide_index=True,
            use_container_width=True,
        )

    if report.exif_tags:
        st.markdown("**Tag EXIF rilevati**")
        st.dataframe(
            [{"Tag": k, "Valore": v} for k, v in sorted(report.exif_tags.items())],
            hide_index=True,
            use_container_width=True,
        )
    elif not report.text_chunks and report.gps_point is None:
        st.info("Nessun metadato EXIF, commento testuale o coordinata GPS presente nel file.")