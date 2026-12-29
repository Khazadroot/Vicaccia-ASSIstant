from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.llm.agent import AgentTraceItem, _extract_json_objects, run_vicaccia_agent
from src.models import LLMResponse
from src.tools.cipher_registry import CipherRegistry
from src.tools.image_forensics import (
    VALID_TRANSFORMS,
    apply_transform,
    build_quadrants,
    bytes_to_data_url,
    crop_normalized,
    image_to_jpeg_bytes,
    load_image,
    make_grid_overlay,
)


@dataclass(frozen=True)
class VisionInspectionItem:
    step: int
    label: str
    op: str
    transform: str
    box: tuple[float, float, float, float] | None
    image_bytes: bytes
    ok: bool
    note: str = ""


@dataclass(frozen=True)
class VisionAgentResult:
    answer: str
    blind_report: str
    vision_trace: tuple[VisionInspectionItem, ...]
    cipher_trace: tuple[AgentTraceItem, ...]
    vision_meta: LLMResponse
    reasoning_meta: LLMResponse


def _build_blind_vision_prompt(transforms_str: str) -> str:
    return (
        "Sei un analista forense CIECO per enigmi visivi di caccia al tesoro.\n\n"
        "REGOLE ASSOLUTE:\n"
        "1. **NON nominare luoghi, chiese, monumenti o frazioni** (nemmeno se credi di riconoscerli), "
        "a meno che il loro nome sia scritto LETTERALMENTE nell'immagine.\n"
        "2. Osserva solo fatti reali presenti nei pixel. Se un carattere, simbolo o dettaglio è poco "
        "leggibile, segnalalo con `[?]` invece di tirare a indovinare.\n"
        "3. Controlla sistematicamente:\n"
        "   - **Testo e numeri:** normali, verticali, capovolti, specchiati, nascosti nello sfondo, "
        "su targhe, bordi, ombre o watermark.\n"
        "   - **Codici grafici / simboli:** punti e linee (Morse), punti 3×2 (Braille), griglie "
        "angolari (Pigpen), bandiere/semaforo, lancette di orologi, numeri romani, note musicali, "
        "pattern ripetitivi, colori anomali.\n"
        "   - **Elementi oggettivi di scena:** forme architettoniche, numero di archi/finestre/colonne, "
        "materiali, colori, stemmi, icone, oggetti, vegetazione, posizione relativa.\n"
        "   - **Possibili rebus o doppi sensi:** elenca solo gli oggetti realmente visibili e il loro "
        "nome comune in italiano.\n\n"
        "STRUMENTI FORENSI IMMAGINE (usali appena un dettaglio è piccolo, debole, ruotato, specchiato "
        "o potrebbe essere nascosto in un canale colore):\n"
        f"- `transform` ammessi: `{transforms_str}`\n"
        "- `op`: `\"crop\"` (con `box`: `[x1, y1, x2, y2]` normalizzato 0.0–1.0 leggendo gli assi "
        "gialli della griglia sovrapposta) oppure `\"full\"` (intera immagine).\n"
        "- Puoi richiedere fino a 3 ispezioni per turno.\n\n"
        "FORMATO JSON OBBLIGATORIO (un solo oggetto JSON):\n"
        "- Se ti servono zoom o filtri per leggere meglio:\n"
        '  {"thought": "cosa voglio verificare", "inspect": [{"op": "crop", "box": [0.5, 0.6, 1.0, 1.0], '
        '"transform": "contrast", "label": "Scritta in basso a destra"}]}\n'
        "- Quando hai osservato tutto il necessario, consegna il dossier:\n"
        '  {"thought": "sintesi", "blind_report": "1) Testo/numeri trascritti...\\n'
        '2) Codici/simboli/anomalie...\\n3) Dettagli visivi oggettivi...\\n'
        '4) Rebus/ipotesi strutturali (senza nomi di luoghi)...\\n5) Dubbi residui..."}'
    )


def _format_part_text(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def _format_part_image(jpeg_bytes: bytes) -> dict[str, Any]:
    return {
        "type": "image_url",
        "image_url": {"url": bytes_to_data_url(jpeg_bytes)},
    }


def _run_blind_vision_phase(
    *,
    ask_vision_fn: Callable[[list[dict[str, object]]], LLMResponse],
    image_bytes: bytes,
    user_prompt: str,
    max_vision_steps: int,
    initial_transform: str = "original",
    send_grid: bool = True,
    send_quadrants: bool = False,
) -> tuple[str, list[VisionInspectionItem], LLMResponse]:
    base_img = load_image(image_bytes)
    if initial_transform and initial_transform != "original":
        base_img = apply_transform(base_img, initial_transform)

    orig_jpeg = image_to_jpeg_bytes(base_img, max_side=1600, quality=88)
    grid_jpeg = image_to_jpeg_bytes(make_grid_overlay(base_img, cols=3, rows=3), max_side=1280, quality=84)

    quadrant_bytes: list[tuple[str, bytes]] = []
    if send_quadrants:
        for q_label, q_img in build_quadrants(base_img):
            quadrant_bytes.append((q_label, image_to_jpeg_bytes(q_img, max_side=1100, quality=85)))

    system_msg = {
        "role": "system",
        "content": _build_blind_vision_prompt(", ".join(VALID_TRANSFORMS)),
    }

    trace: list[VisionInspectionItem] = []
    seen_ops: set[str] = set()
    # Storico puramente testuale tra un giro e l'altro per evitare payload enormi
    text_notes: list[str] = []
    latest_crops: list[tuple[str, bytes]] = []
    last_resp: LLMResponse | None = None

    total_rounds = max(1, max_vision_steps + 1)
    for round_idx in range(1, total_rounds + 1):
        allow_inspect = round_idx <= max_vision_steps

        user_parts: list[dict[str, Any]] = []
        prompt_head = f"Richiesta/indizio dell'utente:\n{user_prompt.strip() or '(nessun testo aggiuntivo)'}"
        if not allow_inspect:
            prompt_head += (
                "\n\nHai raggiunto il limite di ispezioni forensi: NON chiedere altri `inspect`, "
                'consegna subito `{"blind_report": "..."}` con tutti i fatti certi e i dubbi `[?]`.'
            )
        user_parts.append(_format_part_text(prompt_head))
        user_parts.append(_format_part_text("Immagine principale:"))
        user_parts.append(_format_part_image(orig_jpeg))

        if send_grid:
            user_parts.append(
                _format_part_text("Riferimento con griglia normalizzata (x, y da 0.0 a 1.0):")
            )
            user_parts.append(_format_part_image(grid_jpeg))

        if round_idx == 1 and quadrant_bytes:
            for q_label, q_bytes in quadrant_bytes:
                user_parts.append(_format_part_text(f"Quadrante ingrandito — {q_label}:"))
                user_parts.append(_format_part_image(q_bytes))

        if text_notes:
            user_parts.append(
                _format_part_text("Riepilogo delle ispezioni precedenti:\n" + "\n".join(text_notes))
            )

        if latest_crops:
            for c_label, c_bytes in latest_crops:
                user_parts.append(_format_part_text(f"Vista forense appena generata — {c_label}:"))
                user_parts.append(_format_part_image(c_bytes))

        resp = ask_vision_fn([system_msg, {"role": "user", "content": user_parts}])
        last_resp = resp
        raw = resp.content.strip()

        objs = _extract_json_objects(raw)
        action = objs[0] if objs else None

        if action is None:
            return raw, trace, resp

        if action.get("blind_report") and (not action.get("inspect") or not allow_inspect):
            return str(action["blind_report"]).strip(), trace, resp

        requests = action.get("inspect")
        if not allow_inspect or not isinstance(requests, list) or not requests:
            fallback = str(action.get("blind_report") or action.get("thought") or raw).strip()
            return fallback, trace, resp

        latest_crops = []
        round_summary: list[str] = []
        thought = str(action.get("thought", "")).strip()
        if thought:
            round_summary.append(f"- Passo {round_idx} (ipotesi visiva): {thought}")

        for req in requests[:3]:
            if not isinstance(req, dict):
                continue
            op = str(req.get("op", "full")).strip().lower()
            transform = str(req.get("transform", "original")).strip().lower()
            label = str(req.get("label", f"{op} ({transform})")).strip()
            raw_box = req.get("box")
            sig = f"{op}:{transform}:{raw_box}"

            if sig in seen_ops:
                note = "Ispezione già eseguita in precedenza."
                trace.append(VisionInspectionItem(round_idx, label, op, transform, None, b"", False, note))
                round_summary.append(f"  · [{label}] saltata: {note}")
                continue
            seen_ops.add(sig)

            try:
                if op == "crop":
                    if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
                        raise ValueError("Per `op: \"crop\"` serve `box: [x1, y1, x2, y2]`.")
                    box_tuple = tuple(float(v) for v in raw_box)
                    work_img = crop_normalized(base_img, box_tuple)
                elif op == "full":
                    box_tuple = None
                    work_img = base_img.copy()
                else:
                    raise ValueError(f"`op` non valido: `{op}` (usa `crop` o `full`).")

                work_img = apply_transform(work_img, transform)
                crop_jpeg = image_to_jpeg_bytes(work_img, max_side=1200, quality=90)
                trace.append(
                    VisionInspectionItem(round_idx, label, op, transform, box_tuple, crop_jpeg, True)
                )
                latest_crops.append((label, crop_jpeg))
                round_summary.append(f"  · [{label}] generata ({op}, {transform}, box={box_tuple}).")
            except Exception as exc:
                err = str(exc)
                trace.append(VisionInspectionItem(round_idx, label, op, transform, None, b"", False, err))
                round_summary.append(f"  · [{label}] errore: {err}")

        text_notes.extend(round_summary)
        if not latest_crops:
            # Nessuna nuova immagine valida: chiedi un report finale nel giro successivo
            text_notes.append("  · Nessun nuovo ritaglio valido prodotto; usa i dati già osservati.")

    assert last_resp is not None
    return last_resp.content.strip(), trace, last_resp


def run_vision_pipeline(
    *,
    ask_vision_fn: Callable[[list[dict[str, object]]], LLMResponse],
    ask_reasoning_fn: Callable[[list[dict[str, object]]], LLMResponse],
    registry: CipherRegistry,
    image_bytes: bytes,
    user_prompt: str,
    knowledge_path: Path | None = None,
    local_context: str = "",
    max_vision_steps: int = 2,
    max_agent_steps: int = 6,
    initial_transform: str = "original",
    send_grid: bool = True,
    send_quadrants: bool = False,
    strict_anti_bias: bool = True,
    enable_web: bool = True,
    force_web_check: bool = True,
    tavily_api_key: str = "",
) -> VisionAgentResult:
    # Fase 1: visione completamente cieca (zero accesso a conoscenza_locale.md)
    blind_report, vision_trace, vision_meta = _run_blind_vision_phase(
        ask_vision_fn=ask_vision_fn,
        image_bytes=image_bytes,
        user_prompt=user_prompt,
        max_vision_steps=max_vision_steps,
        initial_transform=initial_transform,
        send_grid=send_grid,
        send_quadrants=send_quadrants,
    )

    # Fase 2: ragionamento testuale + cifrari autonomi + verifica anti-forzatura
    phase2_prompt = (
        f"Richiesta/enigma originale dell'utente:\n{user_prompt.strip() or '(solo immagine)'}\n\n"
        "<dossier_visivo_cieco>\n"
        f"{blind_report}\n"
        "</dossier_visivo_cieco>\n\n"
        "Istruzioni per il passaggio 2:\n"
        "- Tratta il dossier visivo come trascrizione primaria (tieni conto dei `[?]` come dubbi, "
        "non inventare caratteri o dettagli non riportati).\n"
        "- Se nel dossier compaiono testi codificati, numeri, punti/linee o parole sospette, usa "
        "subito i tool Python (`auto_scan`, `caesar_brute_force`, `vigenere_decrypt`, ecc.).\n"
        "- Prima di fare ipotesi sul luogo finale, valuta il significato letterale e le possibili "
        "chiavi reali. Se interroghi `search_local_knowledge`, applica sempre il **Test di "
        "falsificazione** e non forzare corrispondenze deboli."
    )

    agent_res = run_vicaccia_agent(
        ask_messages_fn=ask_reasoning_fn,
        registry=registry,
        user_prompt=phase2_prompt,
        local_context=local_context,
        knowledge_path=knowledge_path,
        max_steps=max_agent_steps,
        strict_anti_bias=strict_anti_bias,
        enable_web=enable_web,
        force_web_check=force_web_check,
        tavily_api_key=tavily_api_key,
    )

    return VisionAgentResult(
        answer=agent_res.answer,
        blind_report=blind_report,
        vision_trace=tuple(vision_trace),
        cipher_trace=agent_res.trace,
        vision_meta=vision_meta,
        reasoning_meta=agent_res.response_meta,
    )