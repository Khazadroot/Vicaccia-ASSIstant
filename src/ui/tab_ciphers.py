from __future__ import annotations

import hashlib
from src.llm.router import LLMRouter
from src.tools.cipher_registry import CipherRegistry
from src.ui.tab_custom_ciphers import render_dynamic_ciphers_section
import streamlit as st

from src.tools.ciphers import (
    apply_substitution,
    atbash,
    caesar_bruteforce,
    decode_a1z26,
    decode_morse,
    find_substitution_conflicts,
    reverse_text,
    vigenere,
)
from src.tools.text_analysis import (
    ITALIAN_LETTER_FREQUENCIES,
    check_anagram,
    extract_acrostic,
    letter_frequencies,
)


def render_ciphers_tab(
    *,
    router: LLMRouter | None = None,
    registry: CipherRegistry | None = None,
) -> None:
    raw_text = st.text_area(
        "Testo cifrato, stringa numerica o frase da analizzare",
        height=110,
        placeholder="Incolla qui cifrari, Morse, A1Z26 (es. 22-9-3-15) o versi...",
        key="ciphers_input",

    )

    if raw_text.strip():
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**Atbash**")
            st.code(atbash(raw_text), language=None)
            st.markdown("**Decodifica Morse**")
            st.code(decode_morse(raw_text) or "—", language=None)
        with col_b:
            st.markdown("**Testo invertito**")
            st.code(reverse_text(raw_text), language=None)
            st.markdown("**Decodifica A1Z26**")
            st.code(decode_a1z26(raw_text) or "—", language=None)

        with st.expander("Brute-force Cesare (tutti i 25 shift)", expanded=True):
            lines = [f"+{shift:02d} | {decoded}" for shift, decoded in caesar_bruteforce(raw_text)]
            st.code("\n".join(lines), language=None)

        with st.expander("Vigenère (con chiave)"):
            col_k, col_m = st.columns([3, 1])
            with col_k:
                key = st.text_input("Chiave", key="vigenere_key", placeholder="Es. VICO")
            with col_m:
                decrypt = st.radio(
                    "Operazione",
                    options=[True, False],
                    format_func=lambda d: "Decifra" if d else "Cifra",
                    horizontal=True,
                )
            if key.strip():
                try:
                    st.code(vigenere(raw_text, key, decrypt=decrypt), language=None)
                except ValueError as exc:
                    st.warning(str(exc))

        with st.expander("Acrostici e frequenza lettere"):
            col_ac, col_fr = st.columns(2)
            with col_ac:
                st.caption("Iniziali parole")
                st.code(extract_acrostic(raw_text, mode="words") or "—", language=None)
                st.caption("Iniziali righe")
                st.code(extract_acrostic(raw_text, mode="lines") or "—", language=None)
                st.caption("Ultime lettere parole")
                st.code(extract_acrostic(raw_text, mode="last_words") or "—", language=None)
            with col_fr:
                freqs = letter_frequencies(raw_text)
                if freqs:
                    freq_lines = [
                        f"{ch}: {count:2d} ({pct:4.1f}%)" for ch, count, pct in freqs[:15]
                    ]
                    st.caption("Top 15 lettere (accenti normalizzati)")
                    st.code("\n".join(freq_lines), language=None)
            with st.expander("Cifrario a sostituzione manuale"):
             _render_substitution_section(raw_text)

    st.divider()
    st.subheader("Verifica anagrammi")
    col_1, col_2 = st.columns(2)
    with col_1:
        first = st.text_input("Prima parola / frase", key="anagram_a")
    with col_2:
        second = st.text_input("Seconda parola / frase", key="anagram_b")

    if first.strip() or second.strip():
        is_exact, extra_a, extra_b = check_anagram(first, second)
        if is_exact:
            st.success("Anagramma esatto.")
        else:
            st.info(
                f"Non esatto. Extra nel primo: `{''.join(extra_a) or 'nessuna'}` · "
                f"Extra nel secondo: `{''.join(extra_b) or 'nessuna'}`."
            )
    if registry is not None:
        st.divider()
        render_dynamic_ciphers_section(registry, router=router)

def _render_substitution_section(raw_text: str) -> None:
    freqs = letter_frequencies(raw_text)
    if not freqs:
        st.caption("Nessuna lettera alfabetica presente nel testo.")
        return

    sig = hashlib.sha1(
        "".join(sorted(ch for ch, _, _ in freqs)).encode("ascii")
    ).hexdigest()[:8]
    reset_key = "sub_reset_ver"
    reset_ver = st.session_state.get(reset_key, 0)

    st.caption(
        "La colonna `Rif. IT` affianca le frequenze tipiche dell'italiano per rango "
        "(1ª più frequente del testo accanto alla 1ª italiana, ecc.). "
        "Modifica solo la colonna `Chiaro`."
    )

    rows = [
        {
            "Cifrata": ch,
            "Occ.": count,
            "%": round(pct, 1),
            "Rif. IT": (
                f"{ITALIAN_LETTER_FREQUENCIES[idx][0]} "
                f"({ITALIAN_LETTER_FREQUENCIES[idx][1]:.1f}%)"
                if idx < len(ITALIAN_LETTER_FREQUENCIES)
                else "—"
            ),
            "Chiaro": "",
        }
        for idx, (ch, count, pct) in enumerate(freqs)
    ]

    edited_rows = st.data_editor(
        rows,
        disabled=["Cifrata", "Occ.", "%", "Rif. IT"],
        hide_index=True,
        use_container_width=True,
        column_config={
            "Cifrata": st.column_config.TextColumn("Cifrata", width="small"),
            "Occ.": st.column_config.NumberColumn("Occ.", width="small"),
            "%": st.column_config.NumberColumn("%", format="%.1f%%", width="small"),
            "Rif. IT": st.column_config.TextColumn("Rif. IT", width="small"),
            "Chiaro": st.column_config.TextColumn("Chiaro", max_chars=1, width="small"),
        },
        key=f"sub_editor_{sig}_{reset_ver}",
    )

    mapping: dict[str, str] = {}
    for row in edited_rows:
        cipher_ch = str(row.get("Cifrata") or "").strip().upper()
        plain_ch = str(row.get("Chiaro") or "").strip().upper()
        if len(cipher_ch) == 1 and len(plain_ch) == 1 and plain_ch.isascii() and plain_ch.isalpha():
            mapping[cipher_ch] = plain_ch

    conflicts = find_substitution_conflicts(mapping)
    if conflicts:
        details = ", ".join(f"{p} ← {'/'.join(cs)}" for p, cs in sorted(conflicts.items()))
        st.warning(f"Collisioni nella mappatura: {details}")

    col_mode, col_rst = st.columns([4, 1])
    with col_mode:
        display_mode = st.radio(
            "Visualizzazione",
            options=["Evidenzia (MAIUSC = decifrate)", "Nascondi residue (_)"],
            horizontal=True,
            key="sub_display_mode",
        )
    with col_rst:
        if st.button("Azzera", key="sub_reset_btn"):
            st.session_state[reset_key] = reset_ver + 1
            st.rerun()

    if display_mode.startswith("Nascondi"):
        preview = apply_substitution(raw_text, mapping, unmapped_char="_")
    else:
        preview = apply_substitution(raw_text, mapping, lowercase_unmapped=True)

    st.code(preview, language=None)
    if mapping:
        summary = ", ".join(f"{c}→{p}" for c, p in sorted(mapping.items()))
        st.caption(f"Mappatura attiva (copiabile in Punti fermi): `{summary}`")