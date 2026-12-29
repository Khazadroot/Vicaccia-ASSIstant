from __future__ import annotations
from src.tools.web_research import (
    fetch_page_text,
    osm_lookup,
    web_search,
    wiki_lookup,
)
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

_WEB_ERROR_PREFIXES = (
    "Errore ",
    "URL rifiutato:",
    "Contenuto non testuale saltato",
)


def _is_failed_tool_result(tool_name: str, result_text: str) -> bool:
    if tool_name not in ("web_search", "wiki_lookup", "osm_lookup", "fetch_page_text"):
        return False
    return result_text.strip().startswith(_WEB_ERROR_PREFIXES)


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
    enable_web: bool = True,
) -> str:
    tools_list = registry.describe_for_prompt()

    web_tools_block = (
        "- `web_search`: cerca sul web in italiano (indovinelli simili, opere, film, "
        "citazioni, storie locali, targhe e monumenti) "
        '| args: `{"query": "...", "max_results": 6}`\n'
        "- `wiki_lookup`: consulta Wikipedia (`it` o `en`) per opere letterarie, cinema, "
        "arte, santi, mitologia, eventi storici e luoghi "
        '| args: `{"query": "...", "lang": "it", "max_results": 3}`\n'
        "- `osm_lookup`: cerca strade, piazze, frazioni, chiese, montagne e monumenti su "
        "OpenStreetMap (priorità Penisola Sorrentina e Monti Lattari) "
        '| args: `{"query": "..."}`\n'
        "- `fetch_page_text`: legge il testo di una pagina web/Wikipedia trovata con "
        "`web_search` o `wiki_lookup` per estrarre dettagli completi "
        '| args: `{"url": "https://..."}`\n'
        if enable_web
        else ""
    )

    anti_bias_block = (
        "ANTI-FORZATURA (PRIORITÀ MASSIMA):\n"
        "- `conoscenza_locale.md` è solo un quaderno PARZIALE: il bersaglio reale può essere "
        "un QUALSIASI luogo del territorio (anche totalmente assente dal file).\n"
        "- NON scegliere mai a forza una voce di `conoscenza_locale.md` stiracchiando metafore "
        "deboli. Prima di confermare un luogo applica sempre un **Test di falsificazione**: "
        "**Prove a favore** (match letterali), **Elementi mancanti o contrari** e "
        "**Confidenza reale** (Alta / Media / Bassa / Nessun match certo).\n\n"
        if strict_anti_bias
        else ""
    )

    web_workflow = (
        "WORKFLOW INVESTIGATIVO OBBLIGATORIO (USA IL WEB DAVVERO!):\n"
        "1. **Decodifica**: se compaiono codici, numeri, simboli, acrostici o testi sospetti, "
        "usa subito i tool Python del laboratorio cifrari.\n"
        "2. **Confronto culturale online (OBBLIGATORIO per enigmi testuali/citazioni)**: "
        "usa `web_search` e `wiki_lookup` per cercare:\n"
        "   - se l'indovinello (o una sua variante/frase chiave) esiste già online o ha una soluzione nota;\n"
        "   - eventuali riferimenti a **letteratura** (libri, poesie, autori, versi, commedie), "
        "**cinema/TV** (film, registi, battute, personaggi), **arte** (quadri, sculture, architetti), "
        "**musica**, **mitologia**, **religione/santi** o **fatti storici**.\n"
        "3. **Ponte verso il territorio online**: una volta individuato un tema, un nome, una data "
        "o un simbolo culturale, lancia ricerche mirate sul territorio (es. "
        "`\"<tema o nome>\" \"Vico Equense\"`, `\"<tema>\" \"Faito\" OR \"Seiano\" OR \"Positano\"`, "
        "`\"targa\" OR \"lapide\" OR \"via\" \"<nome>\" \"Vico Equense\"`), leggi le pagine migliori "
        "con `fetch_page_text` e verifica vie, piazze, sentieri, vette o edifici con `osm_lookup`.\n"
        "4. **Cita le fonti reali**: nella risposta finale riporta i **link (URL)** trovati dai tool "
        "e spiega chiaramente il collegamento `indizio → opera/riferimento → luogo fisico`.\n\n"
        if enable_web
        else ""
    )

    return (
        "Sei l'assistente investigativo di **Vicaccia ASSIstant** per **La Vicaccia**, una grande "
        "caccia al tesoro a squadre nata nel 2017 a Vico Equense (organizzata dall'APS Vico: "
        "oltre 1.000 partecipanti e decine di ore ininterrotte di gioco, con tema nuovo ogni anno "
        "— l'edizione 2026 è «Cena con Delitto»).\n"
        "Conosci la **complessità degli enigmi della Vicaccia**: gli organizzatori intrecciano "
        "cifrari, giochi di parole, acrostici, citazioni letterarie, film, opere d'arte, "
        "mitologia, santi, storia locale e dettagli minuscoli nascosti nel territorio.\n"
        "**Ambito geografico aperto (NON limitarti ai luoghi più famosi):** il bersaglio può "
        "essere una strada, un vicolo, una scala, una piazza, una targa, una lapide, una statua, "
        "una chiesa/cappella, una fontana, uno scoglio (es. Margherita, Fusarella, Tre Fratelli), "
        "una montagna o sentiero dei Monti Lattari (Monte Faito, Monte Comune, Monte Sant'Angelo), "
        "una qualsiasi frazione di Vico Equense (Alberi, Arola, Bonea, Fornacelle, Massaquano, "
        "Moiano, Monte Faito, Montechiaro, Pacognano, Patierno, Pietrapiana, Preazzano, "
        "Sant'Andrea, Seiano, Ticciano, San Salvatore, Santa Maria del Castello) oppure un comune "
        "confinante (Castellammare di Stabia, Meta, Piano di Sorrento, Pimonte, Positano).\n\n"
        f"{anti_bias_block}"
        f"{web_workflow}"
        "Principi operativi:\n"
        "1. Non limitarti a suggerire «potrebbe essere...»: agisci concretamente con i tool per "
        "verificare ogni pista e fornisci ipotesi ordinate con prove concrete.\n"
        "2. NON decifrare caratteri, shift, numeri o codici a occhio: chiama sempre i tool Python.\n"
        "3. Non inventare mai URL, citazioni, targhe, vie o fatti locali che non risultino dai "
        "tool eseguiti o da `<contesto_locale>`.\n"
        "4. Puoi chiamare più tool insieme in un solo turno (es. `web_search` + `wiki_lookup` + "
        "`auto_scan`).\n"
        "5. Scrivi la risposta finale in italiano naturale, chiaro e concreto.\n\n"
        "STRUMENTI DISPONIBILI:\n"
        f"{tools_list}\n"
        f"{web_tools_block}"
        "- `search_local_knowledge`: cerca appunti già salvati in `conoscenza_locale.md` "
        '| args: `{"query": "..."}`\n\n'
        "FORMATO DI RISPOSTA OBBLIGATORIO (un solo oggetto JSON valido):\n"
        "- Per chiamare uno o più tool:\n"
        '  {"thought": "breve ragionamento", "calls": [{"tool": "nome_tool", "args": {...}}]}\n'
        "- Quando hai verificato e hai la risposta finale:\n"
        '  {"thought": "breve sintesi", "final": "Risposta completa in italiano con fonti/URL..."}'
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
    enable_web: bool = True,
    force_web_check: bool = True,
    tavily_api_key: str = "",
) -> AgentResult:
    system_prompt = _build_agent_system_prompt(
        registry,
        strict_anti_bias=strict_anti_bias,
        enable_web=enable_web,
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
    malformed_retried = False
    web_nudged = False

    for step in range(1, max(1, max_steps) + 1):
        resp = ask_messages_fn(messages)
        raw_content = resp.content.strip()

        objs = _extract_json_objects(raw_content)
        action = objs[0] if objs else None

        if action is None:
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
            used_web = any(
                item.tool in ("web_search", "wiki_lookup", "osm_lookup", "fetch_page_text")
                and item.ok
                for item in trace
            )
            if enable_web and force_web_check and not web_nudged and not used_web and step < max_steps:
                web_nudged = True
                messages.append({"role": "assistant", "content": raw_content})
                messages.append({
                    "role": "user",
                    "content": (
                        "Prima di fornire la risposta finale, esegui almeno una verifica online reale "
                        "usando `web_search`, `wiki_lookup` e/o `osm_lookup`: cerca indovinelli simili, "
                        "riferimenti letterari/cinematografici/artistici e collega concretamente i risultati "
                        "a strade, targhe, monumenti, frazioni o montagne di Vico Equense e comuni confinanti."
                    ),
                })
                continue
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

            raw_args = call.get("args")
            if not isinstance(raw_args, dict):
                raw_args = (
                    call.get("parameters")
                    if isinstance(call.get("parameters"), dict)
                    else call.get("arguments")
                    if isinstance(call.get("arguments"), dict)
                    else {}
                )

            # Se il modello ha messo "query", "url", "text", ecc. fuori da "args", recuperali
            if not raw_args:
                raw_args = {
                    k: v
                    for k, v in call.items()
                    if k not in ("tool", "thought", "args", "parameters", "arguments")
                }

            tool_args = dict(raw_args)
            sig = f"{tool_name}:{json.dumps(tool_args, sort_keys=True, ensure_ascii=False)}"
            if sig in seen_calls:
                msg = "Già eseguito in un turno precedente con gli stessi argomenti. Cambia ipotesi o dai la risposta `final`."
                trace.append(AgentTraceItem(step, tool_name, tool_args, msg, ok=False))
                obs_lines.append(f"[{tool_name}] {msg}")
                continue
            seen_calls.add(sig)

            try:
                if tool_name in ("web_search", "wiki_lookup", "osm_lookup", "search_local_knowledge"):
                    q = str(tool_args.get("query", "")).strip()
                    if not q:
                        raise ValueError(
                            f"Parametro `query` mancante per `{tool_name}`. "
                            f'Devi passare {{"tool": "{tool_name}", "args": {{"query": "testo da cercare"}}}}.'
                        )
                if tool_name == "fetch_page_text":
                    url = str(tool_args.get("url", "")).strip()
                    if not url:
                        raise ValueError(
                            'Parametro `url` mancante per `fetch_page_text`. '
                            'Devi passare {"tool": "fetch_page_text", "args": {"url": "https://..."}}.'
                        )
                if tool_name == "search_local_knowledge":
                    result_text = search_markdown_knowledge(
                        knowledge_path,
                        str(tool_args.get("query", "")),
                    )
                elif enable_web and tool_name == "web_search":
                    result_text = web_search(
                        str(tool_args.get("query", "")),
                        tavily_api_key=tavily_api_key,
                        max_results=int(tool_args.get("max_results", 6)),
                    )
                elif enable_web and tool_name == "wiki_lookup":
                    result_text = wiki_lookup(
                        str(tool_args.get("query", "")),
                        lang=str(tool_args.get("lang", "it")),
                        max_results=int(tool_args.get("max_results", 3)),
                    )
                elif enable_web and tool_name == "osm_lookup":
                    result_text = osm_lookup(
                        str(tool_args.get("query", "")),
                        max_results=int(tool_args.get("max_results", 5)),
                    )
                elif enable_web and tool_name == "fetch_page_text":
                    result_text = fetch_page_text(
                        str(tool_args.get("url", "")),
                    )
                else:
                    result_text = registry.execute(tool_name, tool_args)
                tool_ok = not _is_failed_tool_result(tool_name, result_text)
                trace.append(AgentTraceItem(step, tool_name, tool_args, result_text, ok=tool_ok))
                obs_lines.append(f"[{tool_name}] {'OK' if tool_ok else 'NON RIUSCITO'}\n{result_text}")
            except Exception as exc:
                err_msg = f"Errore: {exc}"
                trace.append(AgentTraceItem(step, tool_name, tool_args, err_msg, ok=False))
                obs_lines.append(f"[{tool_name}] {err_msg}")

        joined_obs = "\n\n".join(obs_lines) if obs_lines else "Nessun tool valido eseguito."
        if step == max_steps:
            messages.append({
                "role": "user",
                "content": (
                    f"[RISULTATI TOOL]\n{joined_obs}\n\n"
                    "Hai raggiunto il numero massimo di turni: fornisci ora il tuo "
                    '`{"final": "..."}` con la migliore soluzione e cosa eventualmente verificare.'
                ),
            })
        else:
            messages.append({
                "role": "user",
                "content": (
                    f"[RISULTATI TOOL]\n{joined_obs}\n\n"
                    "Analizza i risultati: se servono altri tentativi o `search_local_knowledge` "
                    'chiama nuovi tool, altrimenti restituisci `{"final": "..."}`.'
                ),
            })

    final_resp = ask_messages_fn(messages)
    objs = _extract_json_objects(final_resp.content)
    final_answer = (
        str(objs[0]["final"]).strip()
        if objs and objs[0].get("final")
        else final_resp.content.strip()
    )
    return AgentResult(answer=final_answer, trace=tuple(trace), response_meta=final_resp)