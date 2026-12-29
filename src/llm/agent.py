from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.models import LLMResponse
from src.tools.cipher_registry import CipherRegistry, strip_accents

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset({
    "che", "chi", "con", "del", "della", "delle", "dello", "dei", "degli",
    "nel", "nella", "nelle", "nello", "per", "tra", "fra", "una", "uno",
    "non", "sono", "come", "dove", "quando", "qual", "quale", "quali",
    "questo", "questa", "quello", "quella", "cerca", "trova", "luogo",
})


@dataclass(frozen=True)
class AgentTraceItem:
    step: int
    tool: str
    args: dict[str, Any]
    output: str
    ok: bool


@dataclass(frozen=True)
class AgentResult:
    answer: str
    trace: tuple[AgentTraceItem, ...]
    response_meta: LLMResponse


_ANTI_BIAS_HEADER = (
    "[NOTA DI CONTROLLO: questo file è un elenco parziale di appunti locali. "
    "NON forzare una corrispondenza se i dettagli non combaciano letteralmente; "
    "è perfettamente valido concludere che il luogo non sia in questo file.]\n\n"
)


def search_markdown_knowledge(
    knowledge_path: Path | None,
    query: str,
    max_sections: int = 3,
    *,
    include_index_on_miss: bool = False,
) -> str:
    if not knowledge_path or not Path(knowledge_path).is_file():
        return "File conoscenza_locale.md non trovato."

    raw = Path(knowledge_path).read_text(encoding="utf-8", errors="replace")
    parts = re.split(r"(?m)^(?=##\s+)", raw)
    sections: list[tuple[str, str]] = []
    for part in parts:
        part = part.strip()
        if part.startswith("## "):
            header, _, body = part.partition("\n")
            sections.append((header.lstrip("# ").strip(), body.strip()))

    if not sections:
        return "Nessuna sezione `##` presente in conoscenza_locale.md."

    q_norm = strip_accents(query).lower()
    terms = [t for t in _TOKEN_RE.findall(q_norm) if t not in _STOPWORDS]
    if not terms:
        return (
            "Query troppo generica per una ricerca affidabile. "
            "Estrai prima parole chiave concrete (iscrizioni, simboli decifrati, nomi propri, date)."
        )

    scored: list[tuple[int, str, str]] = []
    for header, body in sections:
        h_norm = strip_accents(header).lower()
        b_norm = strip_accents(body).lower()
        score = sum((3 if t in h_norm else 0) + (1 if t in b_norm else 0) for t in terms)
        if score > 0:
            scored.append((score, header, body))

    if not scored:
        msg = (
            f"Nessun riscontro diretto in conoscenza_locale.md per `{query}`. "
            "Non forzare ipotesi su luoghi che non compaiono nei risultati: valuta se la soluzione "
            "sia un luogo non ancora schedato oppure cerca un'altra parola chiave emersa dall'indizio."
        )
        if include_index_on_miss:
            titles = "\n".join(f"- {h}" for h, _ in sections)
            msg += f"\n\nIndice completo (solo su richiesta esplicita):\n{titles}"
        return msg

    scored.sort(key=lambda item: item[0], reverse=True)
    out = [f"## {h}\n{b}" for _, h, b in scored[:max_sections]]
    return _ANTI_BIAS_HEADER + "\n\n".join(out)[:3800]


def _extract_json_objects(text: str) -> list[dict[str, Any]]:
    candidates: list[str] = []
    # 1. Eventuali blocchi ```json ... ```
    for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL):
        candidates.append(m.group(1))
    candidates.append(text.strip())

    parsed: list[dict[str, Any]] = []
    for blob in candidates:
        try:
            obj = json.loads(blob)
            if isinstance(obj, dict):
                parsed.append(obj)
                continue
        except json.JSONDecodeError:
            pass

        # Scanner a bilanciamento graffe (sicuro anche con testo prima/dopo)
        depth = 0
        start = -1
        in_str = False
        esc = False
        for i, ch in enumerate(blob):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == "}" and depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    try:
                        obj = json.loads(blob[start : i + 1])
                        if isinstance(obj, dict):
                            parsed.append(obj)
                    except json.JSONDecodeError:
                        pass
                    start = -1
    return parsed


def _build_agent_system_prompt(
    registry: CipherRegistry,
    *,
    strict_anti_bias: bool = True,
) -> str:
    tools_list = registry.describe_for_prompt()
    anti_bias_block = (
        "ANTI-FORZATURA (PRIORITÀ MASSIMA):\n"
        "- `conoscenza_locale.md` è INCOMPLETO: molti luoghi, targhe, frazioni o monumenti reali "
        "possono NON esserci. NON trattarlo come una lista a scelta multipla.\n"
        "- Prima decifra e ragiona sull'indizio a mente aperta (significato letterale, rebus, "
        "etimologia, dialetto, riferimenti storici/geografici reali), e SOLO DOPO interroga "
        "`search_local_knowledge` con parole chiave emerse davvero dai fatti.\n"
        "- Prima di proporre QUALUNQUE luogo (trovato nel file o noto a memoria), fai un "
        "**Test di falsificazione**: indica esplicitamente:\n"
        "  • **Prove a favore** (match letterali e specifici)\n"
        "  • **Elementi che NON tornano / mancano** (contraddizioni visive, storiche o numeriche)\n"
        "  • **Confidenza reale**: Alta / Media / Bassa / Nessun match affidabile\n"
        "- Se per fare tornare un luogo del file devi stiracchiare metafore vaghe o ignorare dettagli "
        "contrari, **SCARTALO** e dichiara esplicitamente: «Nessun luogo in `conoscenza_locale.md` "
        "corrisponde in modo convincente — potrebbe trattarsi di un bersaglio esterno agli appunti», "
        "suggerendo cosa verificare fuori dal file (Google Lens, Google Maps, archivi locali).\n\n"
        if strict_anti_bias
        else ""
    )

    return (
        "Sei l'assistente investigativo della Vicaccia (caccia al tesoro su Vico Equense e "
        "Penisola Sorrentina). Sei un risolutore agile, creativo e rigoroso su indovinelli testuali, "
        "visivi (tramite dossier), rebus, doppi sensi, acrostici e cifrari concatenati.\n\n"
        f"{anti_bias_block}"
        "Principi operativi:\n"
        "1. Ragiona liberamente e prova più ipotesi: se una strada produce testo insensato, scartala "
        "e prova una codifica o chiave alternativa.\n"
        "2. NON decifrare caratteri, shift, numeri o codici a occhio quando hai un tool Python: "
        "chiamalo per avere un calcolo esatto.\n"
        "3. Se ci sono più frammenti, puoi chiamare più tool in un solo turno (es. `auto_scan` su "
        "ogni pezzo, poi `vigenere_decrypt` con la chiave trovata, poi `search_local_knowledge`).\n"
        "4. Non inventare indirizzi stradali, vie o fatti locali non confermati dal contesto o dai tool; "
        "riporta eventuali coordinate GPS testualmente quando presenti.\n"
        "5. Quando sei pronto, scrivi in italiano naturale, chiaro e diretto.\n\n"
        "STRUMENTI DISPONIBILI:\n"
        f"{tools_list}\n"
        "- `search_local_knowledge`: cerca sezioni in `conoscenza_locale.md` per parola chiave "
        '| args: `{"query": "..."}`\n\n'
        "FORMATO DI RISPOSTA OBBLIGATORIO (un solo oggetto JSON valido):\n"
        "- Per eseguire uno o più tool:\n"
        '  {"thought": "breve ragionamento", "calls": [{"tool": "nome_tool", "args": {...}}]}\n'
        "- Quando hai la risposta finale:\n"
        '  {"thought": "breve sintesi", "final": "Risposta completa in italiano..."}'
    )


def run_vicaccia_agent(
    *,
    ask_messages_fn: Callable[[list[dict[str, object]]], LLMResponse],
    registry: CipherRegistry,
    user_prompt: str,
    local_context: str = "",
    knowledge_path: Path | None = None,
    max_steps: int = 6,
    strict_anti_bias: bool = True,
) -> AgentResult:
    system_prompt = _build_agent_system_prompt(
        registry,
        strict_anti_bias=strict_anti_bias,
    )
    initial_user = user_prompt.strip()
    if local_context.strip():
        initial_user += f"\n\n<contesto_locale>\n{local_context.strip()}\n</contesto_locale>"

    messages: list[dict[str, object]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": initial_user},
    ]

    trace: list[AgentTraceItem] = []
    seen_calls: set[str] = set()
    last_meta: LLMResponse | None = None
    malformed_retried = False

    for step in range(1, max(1, max_steps) + 1):
        resp = ask_messages_fn(messages)
        last_meta = resp
        raw_content = resp.content.strip()

        objs = _extract_json_objects(raw_content)
        action = objs[0] if objs else None

        if action is None:
            # Se un modello ignora JSON ma risponde sensatamente in italiano, non bloccarlo
            if not malformed_retried and ("tool" in raw_content or "calls" in raw_content):
                malformed_retried = True
                messages.append({"role": "assistant", "content": raw_content})
                messages.append({
                    "role": "user",
                    "content": (
                        "Rispondi usando un singolo oggetto JSON valido con "
                        '`{"calls": [...]}` oppure `{"final": "..."}`.'
                    ),
                })
                continue
            return AgentResult(answer=raw_content, trace=tuple(trace), response_meta=resp)

        if "final" in action and action["final"] and not action.get("calls"):
            return AgentResult(
                answer=str(action["final"]).strip(),
                trace=tuple(trace),
                response_meta=resp,
            )

        calls = action.get("calls")
        if not isinstance(calls, list) or not calls:
            fallback_text = str(action.get("final") or action.get("thought") or raw_content).strip()
            return AgentResult(answer=fallback_text, trace=tuple(trace), response_meta=resp)

        messages.append({"role": "assistant", "content": raw_content})
        obs_lines: list[str] = []

        for call in calls[:6]:
            if not isinstance(call, dict) or not call.get("tool"):
                continue
            tool_name = str(call["tool"]).strip()
            tool_args = call.get("args") if isinstance(call.get("args"), dict) else {}
            sig = f"{tool_name}:{json.dumps(tool_args, sort_keys=True, ensure_ascii=False)}"

            if sig in seen_calls:
                msg = "Già eseguito in un turno precedente con gli stessi argomenti. Cambia ipotesi o dai la risposta `final`."
                trace.append(AgentTraceItem(step, tool_name, tool_args, msg, ok=False))
                obs_lines.append(f"[{tool_name}] {msg}")
                continue
            seen_calls.add(sig)

            try:
                if tool_name == "search_local_knowledge":
                    result_text = search_markdown_knowledge(
                        knowledge_path,
                        str(tool_args.get("query", "")),
                    )
                else:
                    result_text = registry.execute(tool_name, tool_args)
                trace.append(AgentTraceItem(step, tool_name, tool_args, result_text, ok=True))
                obs_lines.append(f"[{tool_name}]\n{result_text}")
            except Exception as exc:
                err_msg = f"Errore: {exc}"
                trace.append(AgentTraceItem(step, tool_name, tool_args, err_msg, ok=False))
                obs_lines.append(f"[{tool_name}] {err_msg}")

        joined_obs = "\n\n".join(obs_lines) if obs_lines else "Nessun tool valido eseguito."
        if step == max_steps:
            messages.append({
                "role": "user",
                "content": (
                    f"[RISULTATI TOOL PYTHON]\n{joined_obs}\n\n"
                    "Hai raggiunto il numero massimo di turni: fornisci ora il tuo "
                    '`{"final": "..."}` con la migliore soluzione e cosa eventualmente verificare.'
                ),
            })
        else:
            messages.append({
                "role": "user",
                "content": (
                    f"[RISULTATI TOOL PYTHON]\n{joined_obs}\n\n"
                    "Analizza i risultati: se servono altri tentativi o `search_local_knowledge` "
                    'chiama nuovi tool, altrimenti restituisci `{"final": "..."}`.'
                ),
            })

    # Ultima chiamata di chiusura se il loop esce esattamente dopo max_steps
    final_resp = ask_messages_fn(messages)
    objs = _extract_json_objects(final_resp.content)
    final_answer = (
        str(objs[0]["final"]).strip()
        if objs and objs[0].get("final")
        else final_resp.content.strip()
    )
    return AgentResult(answer=final_answer, trace=tuple(trace), response_meta=final_resp)