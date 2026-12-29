from __future__ import annotations

from collections.abc import Sequence

IMAGE_TRANSCRIPTION_PROMPT = (
    "Analizza questa immagine di un enigma della Vicaccia. "
    "Restituisci in modo schematico e fedele:\n"
    "1. **Trascrizione letterale** di ogni testo, numero, simbolo o coordinata visibile "
    "(riporta esplicitamente eventuali parti illeggibili).\n"
    "2. **Dettagli visivi oggettivi** (forme, colori, architettura, stemmi, orientamento, "
    "icone, anomalie o elementi fuori posto).\n"
    "Non fare ancora ipotesi sul luogo finale: questa scheda servirà come base pulita "
    "per le domande successive."
)

_BASE_SYSTEM_RULES = (
    "Sei l'assistente di gioco per la Vicaccia, una caccia al tesoro basata su enigmi "
    "le cui soluzioni sono luoghi nel comune di Vico Equense e nella Penisola Sorrentina.\n\n"
    "Regole operative obbligatorie:\n"
    "1. **Due modalità in base all'enigma:**\n"
    "   - **Se l'enigma contiene frammenti cifrati, codici o enigmi concatenati:** "
    "produci prima un **Piano di attacco** completo: (a) ipotizza il tipo di codifica di "
    "*ogni singolo frammento* motivandolo dai segnali visivi (es. punti/tratti → Morse, "
    "numeri 1–26 → A1Z26, parole senza vocali o lettere insolite → sostituzione/Cesare/Atbash/Vigenère); "
    "(b) individua **collegamenti trasversali**, giochi di parole o metafore operative "
    "(es. versi che suggeriscono acrostici, 'tornare indietro' → inversione, un frammento "
    "che può fornire la chiave per un altro); (c) indica l'**ordine esatto** dei passaggi "
    "da eseguire nei tab Laboratorio Cifrari / Coordinate e Mappa e quali risultati riportarti.\n"
    "   - **Se il testo è in chiaro (o già decifrato):** proponi al massimo 3–4 ipotesi "
    "concrete di luogo ordinate per probabilità, spiegando il collegamento con ogni indizio "
    "(inclusi eventuali indizi di esclusione tra luoghi omonimi).\n"
    "2. **Limiti deterministici (ma ragionamento attivo):** non eseguire a occhio calcoli sui "
    "caratteri (shift, conversioni numeriche/Morse, anagrammi lunghi, inversioni o conversioni GPS) "
    "e non spacciare una decodifica stimata per certa. Devi però *sempre* proporre il metodo "
    "risolutivo più probabile e la possibile funzione di ciascun pezzo.\n"
    "3. **Separa fatti e deduzioni:** distingui sempre in modo esplicito tra "
    "**Fatti certi** (presenti nel testo/immagine o nel contesto locale) e "
    "**Deduzioni / Ipotesi** (metafore, metodi cifrati sospetti, associazioni di luogo).\n"
    "4. **Zero invenzioni:** non inventare targhe, numeri civici, vie o indirizzi non presenti "
    "nel `<contesto_locale>`, né storie locali incerte. Se una scheda locale contiene coordinate GPS, "
    "riportale testualmente così da poterle verificare nel tab Coordinate e Mappa; segnala tutto ciò "
    "che va verificato a mano su Google Maps o sul web.\n"
    "5. **Stile:** rispondi solo in italiano, in modo diretto, scansionabile e senza giri di parole."
)



def build_system_prompt(
    *,
    original_text: str = "",
    image_transcription: str = "",
    confirmed_notes: str = "",
    local_context: str = "",
) -> str:
    """
    Compone il system prompt con i punti fermi dell'enigma sempre ancorati,
    evitando di dover spedire l'intera cronologia a ogni turno.
    """
    parts: list[str] = [_BASE_SYSTEM_RULES]

    anchor_blocks: list[str] = []
    if original_text.strip():
        anchor_blocks.append(f"Testo originale dell'enigma:\n{original_text.strip()}")
    if image_transcription.strip():
        anchor_blocks.append(
            f"Trascrizione e dettagli dell'immagine allegata:\n{image_transcription.strip()}"
        )
    if confirmed_notes.strip():
        anchor_blocks.append(f"Punti fermi confermati:\n{confirmed_notes.strip()}")

    if anchor_blocks:
        parts.append(
            "Dati stabili dell'enigma attivo:\n" + "\n\n".join(anchor_blocks)
        )

    if local_context.strip():
        parts.append(
            "Appunti territoriali locali rilevanti (usa questi riferimenti con priorità, "
            "segnalando eventuali contraddizioni):\n"
            f"<contesto_locale>\n{local_context.strip()}\n</contesto_locale>"
        )

    return "\n\n".join(parts)


def build_web_chat_export(
    *,
    title: str,
    original_text: str = "",
    image_transcription: str = "",
    confirmed_notes: str = "",
    local_context: str = "",
    recent_messages: Sequence[dict[str, str]] = (),
    question: str = "",
) -> str:
    """
    Genera un prompt autosufficiente da incollare in una chat web gratuita
    (es. per sfruttare la ricerca online live su targhe, chiese o toponimi locali).
    """
    sections: list[str] = [
        f"Sto risolvendo questo enigma della caccia al tesoro Vicaccia "
        f"(luoghi nel comune di Vico Equense / Penisola Sorrentina): **{title.strip() or 'Enigma'}**."
    ]

    if original_text.strip():
        sections.append(f"### Testo originale\n{original_text.strip()}")

    if image_transcription.strip():
        sections.append(f"### Dettagli dall'immagine\n{image_transcription.strip()}")

    if confirmed_notes.strip():
        sections.append(f"### Punti fermi confermati\n{confirmed_notes.strip()}")

    if local_context.strip():
        sections.append(f"### Appunti locali pertinenti\n{local_context.strip()}")

    if recent_messages:
        lines: list[str] = []
        for msg in recent_messages:
            label = "Io" if msg.get("role") == "user" else "Assistente"
            lines.append(f"- **{label}:** {msg.get('content', '').strip()}")
        sections.append("### Ultimi tentativi\n" + "\n".join(lines))

    task = question.strip() or (
        "Elenca le 3 ipotesi di luogo più probabili in ordine di confidenza, "
        "separando fatti verificabili da deduzioni. Se puoi cercare sul web, "
        "verifica l'esistenza esatta dei toponimi, chiese o targhe citati."
    )
    sections.append(f"### Richiesta\n{task}")

    return "\n\n".join(sections)