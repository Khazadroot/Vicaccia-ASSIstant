from __future__ import annotations

import base64
import html
import urllib.parse
from typing import Literal

import streamlit as st

SuitName = Literal["spade", "denari", "bastoni", "coppe"]

# Palette estratta dallo stile del logo ASSi
PALETTE = {
    "bg": "#0B0B0D",
    "surface": "#141214",
    "surface_alt": "#1D1718",
    "code_bg": "#070709",
    "red": "#B82824",
    "red_bright": "#D43530",
    "red_deep": "#6E1311",
    "gold": "#E2BE57",
    "gold_bright": "#F4D678",
    "gold_dim": "#9B7F31",
    "text": "#F5EFE2",
    "muted": "#B5AA9A",
}


def _svg_to_data_uri(svg: str) -> str:
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _suit_glyph_svg(suit: SuitName, color: str = "#E2BE57") -> str:
    """Mini icona vettoriale pulita dei 4 Assi napoletani."""
    if suit == "denari":
        inner = f"""
        <circle cx="32" cy="32" r="24" fill="none" stroke="{color}" stroke-width="3.2"/>
        <circle cx="32" cy="32" r="17" fill="none" stroke="{color}" stroke-width="1.6" stroke-dasharray="4 3"/>
        <polygon points="32,12 36.8,24.8 50,24.8 39.2,32.8 43.4,45.8 32,37.8 20.6,45.8 24.8,32.8 14,24.8 27.2,24.8"
                 fill="{color}" opacity="0.9"/>
        <circle cx="32" cy="32" r="4.5" fill="#141214" stroke="{color}" stroke-width="2"/>
        """
    elif suit == "coppe":
        inner = f"""
        <path d="M16 14 H48 L45 27 C43.5 34 38 38.5 32 39 C26 38.5 20.5 34 19 27 Z"
              fill="{color}" opacity="0.92"/>
        <path d="M22 18 H42" stroke="#141214" stroke-width="2" opacity="0.45"/>
        <rect x="29" y="38" width="6" height="10" fill="{color}"/>
        <path d="M19 52 L24 46 H40 L45 52 Z" fill="{color}"/>
        <circle cx="32" cy="11" r="2.6" fill="{color}"/>
        """
    elif suit == "spade":
        inner = f"""
        <path d="M32 6 L37 16 L35.2 41 H28.8 L27 16 Z" fill="{color}" opacity="0.95"/>
        <line x1="32" y1="12" x2="32" y2="39" stroke="#141214" stroke-width="1.8" opacity="0.45"/>
        <path d="M18 41 C24 38 40 38 46 41 L44 45 C38 43.5 26 43.5 20 45 Z" fill="{color}"/>
        <rect x="29.3" y="44" width="5.4" height="9" rx="1.5" fill="{color}"/>
        <circle cx="32" cy="55.5" r="3.4" fill="{color}"/>
        """
    else:  # bastoni
        inner = f"""
        <path d="M36 7 L43 12 L27 57 L20 53 Z" fill="{color}" opacity="0.92"/>
        <circle cx="29" cy="24" r="3" fill="#141214" opacity="0.5"/>
        <circle cx="33" cy="36" r="2.4" fill="#141214" opacity="0.5"/>
        <path d="M40 16 C45 14 48 18 44 21 Z" fill="{color}"/>
        <path d="M24 39 C18 37 16 42 21 44 Z" fill="{color}"/>
        <path d="M35 28 C41 27 42 32 37 33 Z" fill="{color}"/>
        """
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{inner}</svg>'


def _assi_emblem_svg() -> str:
    """Medaglione vettoriale ispirato al logo ASSi: cerchio rosso, bordo oro, ventaglio 4 Assi napoletani."""
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240">
  <defs>
    <radialGradient id="discRed" cx="50%" cy="38%" r="68%">
      <stop offset="0%" stop-color="#D63732"/>
      <stop offset="65%" stop-color="#B12420"/>
      <stop offset="100%" stop-color="#6F1311"/>
    </radialGradient>
    <linearGradient id="goldRing" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F7DF8A"/>
      <stop offset="48%" stop-color="#DFB84B"/>
      <stop offset="100%" stop-color="#9A7824"/>
    </linearGradient>
    <linearGradient id="goldText" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FAE596"/>
      <stop offset="55%" stop-color="#E5C054"/>
      <stop offset="100%" stop-color="#C4962B"/>
    </linearGradient>
    <clipPath id="medallionClip">
      <circle cx="120" cy="120" r="102"/>
    </clipPath>
  </defs>

  <!-- Base esterna scura + anello dorato -->
  <circle cx="120" cy="120" r="116" fill="#0B0B0D"/>
  <circle cx="120" cy="120" r="108" fill="none" stroke="url(#goldRing)" stroke-width="6.5"/>
  <circle cx="120" cy="120" r="102" fill="url(#discRed)"/>

  <!-- Ventaglio dei 4 Assi napoletani in filigrana scura -->
  <g clip-path="url(#medallionClip)" opacity="0.46">
    <!-- Asso di Bastoni -->
    <g transform="translate(120,170) rotate(-32)">
      <rect x="-20" y="-128" width="40" height="86" rx="4"
            fill="#6D110F" stroke="#E2BE57" stroke-width="1.3"/>
      <path d="M5 -114 L11 -110 L-4 -54 L-10 -58 Z" fill="#2B0504"/>
      <path d="M7 -104 C13 -106 14 -100 9 -98 Z" fill="#2B0504"/>
      <path d="M-7 -78 C-13 -80 -14 -74 -9 -72 Z" fill="#2B0504"/>
    </g>
    <!-- Asso di Spade -->
    <g transform="translate(120,170) rotate(-11)">
      <rect x="-20" y="-134" width="40" height="90" rx="4"
            fill="#7D1412" stroke="#E2BE57" stroke-width="1.3"/>
      <path d="M0 -122 L5 -110 L3.5 -78 H-3.5 L-5 -110 Z" fill="#2B0504"/>
      <path d="M-12 -78 C-5 -82 5 -82 12 -78 L10 -73 C4 -75 -4 -75 -10 -73 Z" fill="#2B0504"/>
      <rect x="-2.5" y="-73" width="5" height="10" fill="#2B0504"/>
      <circle cx="0" cy="-60" r="3.5" fill="#2B0504"/>
    </g>
    <!-- Asso di Denari -->
    <g transform="translate(120,170) rotate(11)">
      <rect x="-20" y="-134" width="40" height="90" rx="4"
            fill="#7D1412" stroke="#E2BE57" stroke-width="1.3"/>
      <circle cx="0" cy="-90" r="14" fill="none" stroke="#2B0504" stroke-width="3.2"/>
      <circle cx="0" cy="-90" r="7" fill="#2B0504"/>
    </g>
    <!-- Asso di Coppe -->
    <g transform="translate(120,170) rotate(32)">
      <rect x="-20" y="-128" width="40" height="86" rx="4"
            fill="#6D110F" stroke="#E2BE57" stroke-width="1.3"/>
      <path d="M-13 -114 H13 L11 -98 C9 -90 5 -86 0 -86 C-5 -86 -9 -90 -11 -98 Z" fill="#2B0504"/>
      <rect x="-3" y="-87" width="6" height="12" fill="#2B0504"/>
      <path d="M-11 -70 L-7 -76 H7 L11 -70 Z" fill="#2B0504"/>
    </g>
  </g>

  <!-- Sottile anello interno dorato -->
  <circle cx="120" cy="120" r="97.5" fill="none" stroke="#F4D678" stroke-width="1.1" opacity="0.55"/>

  <!-- Wordmark geometrica ASSi: ombra -->
  <g transform="translate(11, -1)" fill="none" stroke="#360605" stroke-width="6.8"
     stroke-linejoin="miter" stroke-miterlimit="3">
    <path d="M43 159 L62 124 L81 159" stroke-linecap="butt"/>
    <path d="M57 155.75 L83.8 155.75" stroke-linecap="butt"/>
    <path d="M125 127.25 L98.25 127.25 L98.25 141.5 L121.75 141.5 L121.75 155.75 L95 155.75" stroke-linecap="butt"/>
    <path d="M135 127.25 L161.75 127.25 L161.75 141.5 L138.25 141.5 L138.25 155.75 L165 155.75" stroke-linecap="butt"/>
    <rect x="176" y="138.25" width="7" height="20.75" fill="#360605" stroke="none"/>
    <rect x="176" y="124" width="7" height="7" fill="#360605" stroke="none"/>
  </g>

  <!-- Wordmark geometrica ASSi: oro -->
  <g transform="translate(8.5, -3.5)" fill="none" stroke="url(#goldText)" stroke-width="6.6"
     stroke-linejoin="miter" stroke-miterlimit="3">
    <path d="M43 159 L62 124 L81 159" stroke-linecap="butt"/>
    <path d="M57 155.75 L83.8 155.75" stroke-linecap="butt"/>
    <path d="M125 127.25 L98.25 127.25 L98.25 141.5 L121.75 141.5 L121.75 155.75 L95 155.75" stroke-linecap="butt"/>
    <path d="M135 127.25 L161.75 127.25 L161.75 141.5 L138.25 141.5 L138.25 155.75 L165 155.75" stroke-linecap="butt"/>
    <rect x="176" y="138.25" width="7" height="20.75" fill="url(#goldText)" stroke="none"/>
    <rect x="176" y="124" width="7" height="7" fill="url(#goldText)" stroke="none"/>
  </g>

  <!-- Sottile riflesso sui semi inferiori -->
  <g fill="#E2BE57" opacity="0.68" transform="translate(0, 4)">
    <circle cx="96" cy="176" r="2.2"/>
    <circle cx="112" cy="176" r="2.2"/>
    <circle cx="128" cy="176" r="2.2"/>
    <circle cx="144" cy="176" r="2.2"/>
  </g>
</svg>"""


def _bg_watermark_css_uri() -> str:
    """Trama geometrica discretissima con i 4 semi napoletani per il fondo nero."""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240" viewBox="0 0 240 240">
      <g fill="none" stroke="#E2BE57" stroke-width="1.2" opacity="0.055">
        <circle cx="48" cy="48" r="16"/>
        <circle cx="48" cy="48" r="8"/>
        <path d="M178 34 H202 L199 47 C197 53 194 56 190 56 C186 56 183 53 181 47 Z"/>
        <line x1="190" y1="56" x2="190" y2="66"/>
        <line x1="181" y1="66" x2="199" y2="66"/>
        <path d="M48 166 L52 176 L50 198 H46 L44 176 Z"/>
        <line x1="36" y1="198" x2="60" y2="198"/>
        <line x1="48" y1="198" x2="48" y2="210"/>
        <path d="M196 168 L202 172 L185 212 L179 208 Z"/>
      </g>
    </svg>"""
    return f"data:image/svg+xml;utf8,{urllib.parse.quote(svg)}"


def inject_vicaccia_theme() -> None:
    """Inietta CSS globale e font (nero/rosso/giallo oro, richiami carte napoletane)."""
    bg_pattern = _bg_watermark_css_uri()
    css = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Orbitron:wght@700;800;900&display=swap');

:root {{
  --vic-bg: {PALETTE["bg"]};
  --vic-surface: {PALETTE["surface"]};
  --vic-surface-alt: {PALETTE["surface_alt"]};
  --vic-code-bg: {PALETTE["code_bg"]};
  --vic-red: {PALETTE["red"]};
  --vic-red-bright: {PALETTE["red_bright"]};
  --vic-red-deep: {PALETTE["red_deep"]};
  --vic-gold: {PALETTE["gold"]};
  --vic-gold-bright: {PALETTE["gold_bright"]};
  --vic-gold-dim: {PALETTE["gold_dim"]};
  --vic-text: {PALETTE["text"]};
  --vic-muted: {PALETTE["muted"]};
  --vic-font-display: 'Orbitron', 'Chakra Petch', 'Segoe UI', sans-serif;
  --vic-font-ui: 'Chakra Petch', 'Segoe UI', sans-serif;
  --vic-font-body: 'Inter', system-ui, -apple-system, sans-serif;
  --vic-font-mono: 'JetBrains Mono', Consolas, monospace;
}}

/* Sfondo principale nero con bagliore cremisi e trama semi napoletani */
.stApp, [data-testid="stAppViewContainer"] {{
  background-color: var(--vic-bg) !important;
  background-image:
    radial-gradient(ellipse 75% 42% at 50% -6%, rgba(184, 40, 36, 0.24), transparent 68%),
    radial-gradient(ellipse 40% 30% at 95% 95%, rgba(226, 190, 87, 0.08), transparent 70%),
    url("{bg_pattern}") !important;
  background-repeat: no-repeat, no-repeat, repeat !important;
  color: var(--vic-text) !important;
  font-family: var(--vic-font-body);
}}

/* Header trasparente (preserva il pulsante di apertura sidebar) */
header[data-testid="stHeader"] {{
  background: transparent !important;
}}

/* Sidebar stile tappeto/carta scura bordata d'oro */
section[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #161113 0%, #0D0B0D 100%) !important;
  border-right: 1px solid rgba(226, 190, 87, 0.28) !important;
  box-shadow: 4px 0 24px rgba(0, 0, 0, 0.55);
}}

section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {{
  font-family: var(--vic-font-ui) !important;
  color: var(--vic-gold) !important;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}}

/* Protezione icone Material Symbols di Streamlit */
[data-testid="stIconMaterial"],
.material-symbols-rounded,
.material-icons {{
  font-family: "Material Symbols Rounded", "Material Icons" !important;
}}

/* Tipografia globale sicura */
[data-testid="stMarkdownContainer"] h1 {{
  font-family: var(--vic-font-display) !important;
  color: var(--vic-gold-bright) !important;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}}

[data-testid="stMarkdownContainer"] h2,
[data-testid="stMarkdownContainer"] h3,
[data-testid="stMarkdownContainer"] h4 {{
  font-family: var(--vic-font-ui) !important;
  color: var(--vic-gold) !important;
  letter-spacing: 0.04em;
}}

[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
label p {{
  font-family: var(--vic-font-body);
  color: var(--vic-text);
}}

[data-testid="stMarkdownContainer"] a {{
  color: var(--vic-gold-bright) !important;
  text-decoration: underline;
  text-decoration-color: rgba(226, 190, 87, 0.45);
}}

[data-testid="stMarkdownContainer"] a:hover {{
  color: #FFFFFF !important;
  text-decoration-color: var(--vic-red-bright);
}}

/* Blocchi codice e output cifrari */
pre, code {{
  font-family: var(--vic-font-mono) !important;
}}

[data-testid="stMarkdownContainer"] code {{
  background: rgba(184, 40, 36, 0.16) !important;
  border: 1px solid rgba(226, 190, 87, 0.28) !important;
  color: var(--vic-gold-bright) !important;
  border-radius: 4px;
  padding: 0.1em 0.35em;
}}

[data-testid="stCodeBlock"] > div,
[data-testid="stMarkdownContainer"] pre {{
  background: var(--vic-code-bg) !important;
  border: 1px solid rgba(226, 190, 87, 0.26) !important;
  border-left: 3px solid var(--vic-red) !important;
  border-radius: 8px !important;
}}

/* Tabs principali stile carte da gioco */
.stTabs [data-baseweb="tab-list"] {{
  gap: 8px;
  padding: 6px;
  background: rgba(20, 18, 20, 0.9);
  border: 1px solid rgba(226, 190, 87, 0.24);
  border-radius: 12px;
  margin-bottom: 1rem;
}}

.stTabs [data-baseweb="tab"] {{
  height: 44px;
  padding: 0 18px;
  background: transparent;
  border-radius: 8px;
  border: 1px solid transparent;
  color: var(--vic-muted) !important;
  transition: all 0.18s ease;
}}

.stTabs [data-baseweb="tab"] p {{
  font-family: var(--vic-font-ui) !important;
  font-weight: 600 !important;
  font-size: 0.92rem !important;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: inherit !important;
}}

.stTabs [data-baseweb="tab"]:hover {{
  background: rgba(184, 40, 36, 0.16);
  border-color: rgba(226, 190, 87, 0.32);
  color: var(--vic-gold-bright) !important;
}}

.stTabs [aria-selected="true"] {{
  background: linear-gradient(135deg, #B82824 0%, #781513 100%) !important;
  border: 1px solid var(--vic-gold) !important;
  color: var(--vic-gold-bright) !important;
  box-shadow: 0 0 16px rgba(184, 40, 36, 0.4);
}}

.stTabs [data-baseweb="tab-highlight"] {{
  display: none !important;
}}

/* Bottoni */
.stButton > button,
.stFormSubmitButton > button,
.stDownloadButton > button {{
  font-family: var(--vic-font-ui) !important;
  font-weight: 600 !important;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  border-radius: 8px !important;
  transition: all 0.18s ease !important;
}}

.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {{
  background: linear-gradient(135deg, var(--vic-red-bright) 0%, var(--vic-red-deep) 100%) !important;
  color: var(--vic-gold-bright) !important;
  border: 1px solid var(--vic-gold) !important;
  box-shadow: 0 4px 14px rgba(184, 40, 36, 0.35);
}}

.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover {{
  filter: brightness(1.1);
  box-shadow: 0 0 20px rgba(226, 190, 87, 0.32), 0 0 14px rgba(184, 40, 36, 0.6) !important;
  transform: translateY(-1px);
}}

.stButton > button[kind="secondary"],
.stDownloadButton > button {{
  background: var(--vic-surface-alt) !important;
  color: var(--vic-text) !important;
  border: 1px solid rgba(226, 190, 87, 0.36) !important;
}}

.stButton > button[kind="secondary"]:hover,
.stDownloadButton > button:hover {{
  border-color: var(--vic-gold-bright) !important;
  color: var(--vic-gold-bright) !important;
  background: rgba(184, 40, 36, 0.22) !important;
}}

/* Input, select, textarea */
.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stSelectbox [data-baseweb="select"] > div {{
  background-color: #110F11 !important;
  border: 1px solid rgba(226, 190, 87, 0.28) !important;
  color: var(--vic-text) !important;
  border-radius: 8px !important;
}}

.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus,
.stSelectbox [data-baseweb="select"] > div:focus-within {{
  border-color: var(--vic-gold) !important;
  box-shadow: 0 0 0 1px rgba(226, 190, 87, 0.55) !important;
}}

/* Chat messages */
[data-testid="stChatMessage"] {{
  background: rgba(20, 18, 20, 0.92) !important;
  border: 1px solid rgba(226, 190, 87, 0.16) !important;
  border-radius: 12px !important;
  padding: 0.9rem 1.1rem !important;
  margin-bottom: 0.75rem;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
}}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  border-left: 4px solid var(--vic-gold) !important;
  background: linear-gradient(90deg, rgba(226, 190, 87, 0.08), rgba(20, 18, 20, 0.95) 35%) !important;
}}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
  border-left: 4px solid var(--vic-red) !important;
  background: linear-gradient(90deg, rgba(184, 40, 36, 0.11), rgba(20, 18, 20, 0.95) 38%) !important;
}}

/* Chat input in basso */
[data-testid="stChatInput"] > div {{
  background: #121012 !important;
  border: 1px solid rgba(226, 190, 87, 0.48) !important;
  border-radius: 12px !important;
  box-shadow: 0 0 20px rgba(0, 0, 0, 0.6);
}}

[data-testid="stChatInput"] button {{
  background: var(--vic-red) !important;
  color: var(--vic-gold-bright) !important;
  border-radius: 8px !important;
}}

/* Expander stile cartella/dossier */
details[data-testid="stExpander"],
div[data-testid="stExpander"] details {{
  background: rgba(20, 18, 20, 0.88) !important;
  border: 1px solid rgba(226, 190, 87, 0.24) !important;
  border-radius: 10px !important;
  overflow: hidden;
}}

div[data-testid="stExpander"] summary p {{
  font-family: var(--vic-font-ui) !important;
  color: var(--vic-gold) !important;
  letter-spacing: 0.03em;
}}

/* Alert coerenti col tema scuro */
[data-testid="stAlert"] {{
  background: #171214 !important;
  border: 1px solid rgba(226, 190, 87, 0.3) !important;
  border-left: 4px solid var(--vic-red) !important;
  border-radius: 10px !important;
}}

/* Metriche */
[data-testid="stMetric"] {{
  background: linear-gradient(180deg, #191315 0%, #120F11 100%);
  border: 1px solid rgba(226, 190, 87, 0.24);
  border-radius: 10px;
  padding: 12px 14px;
}}

[data-testid="stMetricValue"] {{
  font-family: var(--vic-font-display) !important;
  color: var(--vic-gold-bright) !important;
}}

/* Divisore dorato */
hr {{
  border: none !important;
  height: 1px !important;
  background: linear-gradient(90deg, transparent, rgba(226, 190, 87, 0.55), var(--vic-red), rgba(226, 190, 87, 0.55), transparent) !important;
}}

/* Scrollbar personalizzata */
::-webkit-scrollbar {{
  width: 8px;
  height: 8px;
}}
::-webkit-scrollbar-track {{
  background: #0B0B0D;
}}
::-webkit-scrollbar-thumb {{
  background: linear-gradient(180deg, #B82824, #9B7F31);
  border-radius: 8px;
}}

/* Componenti custom hero & intestazioni scheda */
.vic-hero {{
  position: relative;
  display: flex;
  align-items: center;
  gap: 1.4rem;
  padding: 1.25rem 1.6rem;
  margin-bottom: 1.2rem;
  background:
    radial-gradient(circle at 90% 50%, rgba(184, 40, 36, 0.22), transparent 48%),
    linear-gradient(135deg, #1B1113 0%, #100D0F 62%, #19120D 100%);
  border: 1px solid rgba(226, 190, 87, 0.55);
  border-radius: 16px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55), inset 0 0 0 1px rgba(184, 40, 36, 0.35);
  overflow: hidden;
}}

.vic-hero::after {{
  content: "";
  position: absolute;
  inset: 5px;
  border: 1px dashed rgba(226, 190, 87, 0.18);
  border-radius: 12px;
  pointer-events: none;
}}

.vic-hero-emblem {{
  width: 96px;
  height: 96px;
  flex-shrink: 0;
  filter: drop-shadow(0 6px 14px rgba(0, 0, 0, 0.65));
}}

.vic-hero-kicker {{
  font-family: var(--vic-font-ui);
  font-size: 0.78rem;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: var(--vic-red-bright);
  margin-bottom: 0.2rem;
}}

.vic-hero-title {{
  font-family: var(--vic-font-display);
  font-size: clamp(1.55rem, 3vw, 2.3rem);
  font-weight: 900;
  letter-spacing: 0.08em;
  line-height: 1.05;
  margin: 0;
  background: linear-gradient(180deg, #FAE596 0%, #E2BE57 60%, #B88D2A 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}}

.vic-hero-sub {{
  font-family: var(--vic-font-body);
  font-size: 0.94rem;
  color: var(--vic-muted);
  margin: 0.4rem 0 0.65rem 0;
}}

.vic-suit-strip {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}}

.vic-suit-pill {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(184, 40, 36, 0.22);
  border: 1px solid rgba(226, 190, 87, 0.38);
  font-family: var(--vic-font-ui);
  font-size: 0.74rem;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--vic-gold-bright);
}}

.vic-suit-pill img {{
  width: 14px;
  height: 14px;
}}

.vic-sidebar-brand {{
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 0.4rem 0 0.9rem 0;
  margin-bottom: 0.6rem;
  border-bottom: 1px solid rgba(226, 190, 87, 0.25);
}}

.vic-sidebar-brand img {{
  width: 84px;
  height: 84px;
  margin-bottom: 0.4rem;
  filter: drop-shadow(0 4px 10px rgba(0, 0, 0, 0.6));
}}

.vic-sidebar-name {{
  font-family: var(--vic-font-display);
  font-size: 1rem;
  letter-spacing: 0.1em;
  color: var(--vic-gold-bright);
}}

.vic-sidebar-tag {{
  font-family: var(--vic-font-ui);
  font-size: 0.72rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--vic-red-bright);
}}

.vic-card-header {{
  display: flex;
  align-items: center;
  gap: 0.85rem;
  padding: 0.75rem 1rem;
  margin-bottom: 0.9rem;
  background: linear-gradient(90deg, rgba(184, 40, 36, 0.2) 0%, rgba(20, 18, 20, 0.85) 70%);
  border: 1px solid rgba(226, 190, 87, 0.28);
  border-left: 4px solid var(--vic-gold);
  border-radius: 10px;
}}

.vic-card-header-icon {{
  width: 40px;
  height: 40px;
  padding: 6px;
  border-radius: 9px;
  background: #0E0B0C;
  border: 1px solid rgba(226, 190, 87, 0.45);
  flex-shrink: 0;
}}

.vic-card-header-title {{
  font-family: var(--vic-font-ui);
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--vic-gold-bright);
  line-height: 1.15;
}}

.vic-card-header-sub {{
  font-family: var(--vic-font-body);
  font-size: 0.83rem;
  color: var(--vic-muted);
}}

/* Responsive mobile */
@media (max-width: 768px) {{
  .vic-hero {{
    flex-direction: column;
    text-align: center;
    padding: 1.1rem 1rem;
  }}
  .vic-suit-strip {{
    justify-content: center;
  }}
}}
</style>
"""
    st.markdown(css, unsafe_allow_html=True)


def render_hero_banner(
    title: str = "VICACCIA ASSISTANT",
    subtitle: str = "Archivio cifrari, visione forense e ricerca online · Vico Equense",
) -> None:
    """Header principale con il medaglione vettoriale ASSi e i 4 Assi napoletani."""
    emblem_uri = _svg_to_data_uri(_assi_emblem_svg())
    pills = "".join(
        f'<span class="vic-suit-pill">'
        f'<img src="{_svg_to_data_uri(_suit_glyph_svg(suit))}" alt="{suit}"/>'
        f"{label}</span>"
        for suit, label in (
            ("spade", "Spade · IA"),
            ("denari", "Denari · Cifrari"),
            ("bastoni", "Bastoni · Mappa"),
            ("coppe", "Coppe · API"),
        )
    )
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    st.markdown(
        f"""
<div class="vic-hero">
  <img class="vic-hero-emblem" src="{emblem_uri}" alt="Emblema ASSi" />
  <div style="position: relative; z-index: 1;">
    <div class="vic-hero-kicker">Squadra ASSi · La Vicaccia</div>
    <h1 class="vic-hero-title">{safe_title}</h1>
    <p class="vic-hero-sub">{safe_sub}</p>
    <div class="vic-suit-strip">{pills}</div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )


def render_sidebar_brand() -> None:
    """Mini medaglione ASSi in cima alla sidebar."""
    emblem_uri = _svg_to_data_uri(_assi_emblem_svg())
    st.markdown(
        f"""
<div class="vic-sidebar-brand">
  <img src="{emblem_uri}" alt="ASSi" />
  <div class="vic-sidebar-name">ASSi</div>
  <div class="vic-sidebar-tag">Vico Equense · Vicaccia</div>
</div>
""",
        unsafe_allow_html=True,
    )


def render_ace_section_header(suit: SuitName, title: str, subtitle: str = "") -> None:
    """Intestazione a tema carta napoletana da mettere in cima a ogni scheda."""
    icon_uri = _svg_to_data_uri(_suit_glyph_svg(suit))
    safe_title = html.escape(title)
    sub_html = (
        f'<div class="vic-card-header-sub">{html.escape(subtitle)}</div>'
        if subtitle
        else ""
    )
    st.markdown(
        f"""
<div class="vic-card-header">
  <img class="vic-card-header-icon" src="{icon_uri}" alt="Asso di {suit}" />
  <div>
    <div class="vic-card-header-title">{safe_title}</div>
    {sub_html}
  </div>
</div>
""",
        unsafe_allow_html=True,
    )