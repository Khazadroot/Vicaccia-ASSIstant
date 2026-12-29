# Vicaccia ASSIstant

Un'app fatta in Streamlit per aiutarmi (e aiutare la squadra) durante **La Vicaccia**, la caccia al tesoro a squadre che si tiene a Vico Equense dal 2017 (organizzata da APS Vico, oltre mille partecipanti e decine di ore di fila in giro per centro, frazioni, Monti Lattari, costa e comuni vicini come Castellammare, Meta, Piano di Sorrento, Pimonte e Positano).

L'ho costruita perché usare una chat AI normale su questi enigmi fa perdere tempo: sbaglia i cifrari fatti a occhio, inventa targhe o strade pur di dare una risposta e spesso non va davvero a cercare online i riferimenti a film, libri, quadri o fatti storici. Qui i calcoli crittografici li fa Python, le immagini passano dai filtri Pillow prima di essere lette, le ricerche escono sul web sul serio e le chiamate AI girano su una catena di modelli con fallback automatico. Si può usare sul proprio PC (volendo anche offline) oppure da browser su Streamlit Community Cloud.

## Cosa c'è dentro

L'app è divisa in quattro schede.

**Chat IA**
È la parte che usa l'agente vero e proprio (`run_vicaccia_agent`). Ragiona a passaggi, chiama i tool in JSON e ti fa vedere cosa ha fatto davvero nell'expander `Passaggi e tool usati dall'IA`.
* Se carichi una foto passa da una pipeline in due fasi (`run_vision_pipeline`): prima osserva e ritaglia l'immagine con Pillow (contrasto, zoom, griglia di coordinate `x, y` da `0.0` a `1.0` e volendo i 4 quadranti) per tirare fuori scritte piccole o dettagli nascosti; poi passa il dossier testuale all'agente che fa i calcoli e le ricerche online.
* Per cercare su Internet ha quattro tool separati: `web_search` (usa Tavily se hai la chiave, altrimenti ripiega gratis su `ddgs`, e avvisa l'agente quando i risultati sono solo pagine generiche su cos'è la Vicaccia), `wiki_lookup` (API di Wikipedia in `it`, `en`, `fr`, `es`, `de`, `la`, senza chiavi), `osm_lookup` (OpenStreetMap Nominatim con priorità su Penisola Sorrentina e Monti Lattari, limitato a 1 richiesta/secondo con cache) e `fetch_page_text` (legge il testo pulito di una pagina trovata, bloccando schemi diversi da http/https e IP locali/privati).
* Prima di dare per buono un luogo fisico fa un controllo per evitare di forzare collegamenti deboli (prove a favore, cosa manca, confidenza reale). Con il toggle **Obbliga almeno 1 verifica online** evita di rispondere solo a memoria.
* C'è un piccolo layer di tolleranza sui JSON rotti che ogni tanto sputano fuori i modelli gratuiti (recupera gli argomenti anche se messi fuori da `args` e prova a estrarre `final` se l'escape è storto).
* Quando finisci le quote API, sotto trovi **Esporta prompt per chat web gratuita (ricerca live)** per copiare tutto e passarlo a una chat web normale.

**Laboratorio Cifrari**
Funziona anche offline e senza nessuna chiave API. Raccoglie i tool deterministici del `CipherRegistry` (tra cui `auto_scan`, `morse_decode`, A1Z26, Polibio 5x5 e gli eventuali cifrari custom salvati in `data/custom_ciphers.json`). L'agente è istruito a chiamare sempre questi tool invece di improvvisare.

**Coordinate e Mappa**
Anche questa scheda gira senza chiavi API e serve a verificare coordinate e punti sul territorio.

**API e Modelli**
Gestisce la catena ordinabile dei provider compatibili OpenAI (`LLMRouter`). È tutto BYOK: le chiavi incollate nel browser stanno solo in `st.session_state` (RAM) e il pulsante **Salva lista provider senza chiavi** salva su disco solo nomi, URL e impostazioni. Puoi provare ogni riga al volo con **Testa** e decidere `Vision`, `Veloce` e timeout per singolo modello.

## Com'è fatto il progetto

```text
vicaccia-assistant/
├── app.py                     # Entry point Streamlit
├── ASSIstant.bat                  # Avvio rapido Windows
├── installa.bat               # Setup venv e dipendenze Windows
├── requirements.txt           # Dipendenze Python
├── .env.example               # Template delle chiavi (copialo in .env)
├── .gitignore
├── CONTRIBUTING.md
├── LICENSE
├── data/
│   ├── conoscenza_locale.md   # Appunti locali opzionali (solo un punto di partenza parziale)
│   ├── custom_ciphers.json    # Cifrari personalizzati creati da UI
│   ├── enigmi/                # Enigmi salvati in locale
│   └── providers.json         # Catena provider senza chiavi (non committare)
└── src/
    ├── config.py              # Configurazione e catena iniziale
    ├── llm/
    │   ├── router.py          # Fallback multi-provider e gestione errori HTTP
    │   ├── agent.py           # Ciclo agente, prompt anti-forzatura e parser JSON
    │   └── vision_agent.py    # Pipeline visiva in 2 fasi
    ├── tools/
    │   ├── image_forensics.py # Filtri Pillow, crop, griglia e quadranti
    │   └── web_research.py    # Tavily/ddgs, Wikipedia, Nominatim e lettura pagine
    └── ui/
        └── tab_chat.py        # UI della Chat IA e toggle dell'agente
        # (più i moduli per cifrari, mappa, provider e salvataggio enigmi)
```

Controlla sempre di non committare `.env`, `.venv/` e `data/providers.json`.

## Requisiti e avvio sul PC

Serve Python **3.12** (lo stesso usato su Streamlit Community Cloud). Le dipendenze in `requirements.txt` sono `streamlit`, `openai`, `python-dotenv`, `pillow` e `ddgs` (il nuovo pacchetto ufficiale al posto del vecchio `duckduckgo-search`). Se vuoi usare solo il Laboratorio Cifrari, la mappa o Ollama in locale non ti serve nessuna chiave API cloud.

Su **Windows**, il modo più rapido è:
1. Clona il repo (`git clone https://github.com/<TUO-USERNAME>/vicaccia-assistant.git` e `cd vicaccia-assistant`).
2. Lancia `installa.bat` per creare `.venv` e installare i pacchetti.
3. Copia `.env.example` in `.env` e metti le chiavi che hai.
4. Lancia `avvia.bat`.

A mano (Windows, macOS o Linux):

```bash
git clone [https://github.com/](https://github.com/)<TUO-USERNAME>/vicaccia-assistant.git
cd vicaccia-assistant

python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Windows (CMD):        .venv\Scripts\activate.bat
# macOS / Linux:        source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env    # su Windows: copy .env.example .env
streamlit run app.py
```

Di default Streamlit si apre su `http://localhost:8501`.

## Chiavi API (`.env`)

Tutte opzionali: se preferisci non creare un `.env` puoi anche incollarle nella scheda **API e Modelli** per la singola sessione.

| Variabile | A cosa serve |
| :--- | :--- |
| `GEMINI_API_KEY` | Chiave gratuita di Google AI Studio (`aistudio.google.com`). |
| `GROQ_API_KEY` | Chiave gratuita di Groq (`console.groq.com`). |
| `OPENROUTER_API_KEY` | Chiave di OpenRouter (`openrouter.ai`) per i modelli `:free` o a pagamento (es. Claude). |
| `ANTHROPIC_API_KEY` | Solo se vuoi chiamare Anthropic direttamente (a pagamento). |
| `TAVILY_API_KEY` | Opzionale: piano free da 1.000 crediti/mese senza carta, più stabile di `ddgs`. |
| `VICACCIA_USER_AGENT` | `User-Agent` personalizzato (meglio con un'email) per Wikipedia e OpenStreetMap Nominatim. |

Se usi **Ollama** in locale su Windows, imposta `OLLAMA_CONTEXT_LENGTH=16384` prima di avviare `ollama serve`: il contesto standard da 4K si satura subito con i modelli che fanno *thinking*. Lascialo in ascolto solo su `127.0.0.1:11434` (niente `OLLAMA_HOST=0.0.0.0`, visto che l'API locale non ha autenticazione).

## Quali modelli mettere in catena (e cosa evitare)

Stato verificato a **dicembre 2026**. Siccome limiti e nomi cambiano spesso, controlla sempre gli ID esatti nelle rispettive console prima di salvarli.

Conviene **alternare i provider** invece di impilare quattro Gemini di fila: tutti i Gemini condividono la quota del progetto Google AI Studio, quindi se va in `429` uno vanno in `429` anche gli altri.

| Ordine | Provider | Model ID | Base URL | Vision | Veloce | Timeout | Nota pratica |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | Google Gemini | `gemini-helium` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Sì | No | `60s` | Miglior punto di partenza gratuito (1M di contesto). |
| 2 | Groq | `qwen/qwen3.8-27b` | `https://api.groq.com/openai/v1` | Sì* | Sì | `35s` | *Max 3 immagini per chiamata: non usarlo coi 4 quadranti. |
| 3 | OpenRouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | `https://openrouter.ai/api/v1` | No | No | `60-90s` | Solo testo, ma sbaglia pochissime chiamate tool e inventa poco. |
| 4 | Google Gemini | `gemma-4-31b-it` | `https://generativelanguage.googleapis.com/v1beta/openai/` | No* | No | `60-90s` | *Tieni Vision spento: via Gemini API dà `400 INVALID_ARGUMENT` sulle immagini. |
| 5 | Google Gemini | `gemini-4-hydrogen` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Sì | No | `60s` | Solido come backup multimodale (stessa quota progetto Gemini). |
| 6 | Google Gemini | `gemini-3.8-flash` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Sì | No | `45-60s` | Ulteriore riserva multimodale. |
| 7 | Groq | `openai/gpt-oss-120b` | `https://api.groq.com/openai/v1` | No | No | `45-60s` | Solo testo su quota Groq. |
| 8 | Google Gemini | `gemini-3.5-flash-lite` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Sì | Sì | `25-35s` | Tienilo in fondo: è veloce, ma su enigmi tosti si arrende subito. |
| 9 | OpenRouter | `openrouter/free` | `https://openrouter.ai/api/v1` | Opz. | No | `60s` | Ultimo paracadute. |

Altre opzioni che hanno senso come scorta:
* **OpenRouter (`:free`):** `nvidia/nemotron-3.5-super-vl:free` (Vision ON, `60-90s`), `google/gemma-4-26b-a4b-it:free` (Vision ON, `45-60s`), `z-ai/glm-5.3:free` (solo testo, `60-90s`), `nvidia/nemotron-3.5-lightning:free` (solo testo, Veloce ON, `35s`).
* **Google Gemini extra:** `gemini-3.6-flash` (Vision ON), `gemini-3.1-flash-lite` (Veloce ON).
* **Cohere Trial API** (`https://api.cohere.com/compatibility/v1`): Command A Reasoning e Command A Vision (20 RPM, 1.000 richieste/mese gratis; prendi il Model ID dalla dashboard Cohere e considera che Vision non fa tool use).
* **Z.ai diretta** (`https://api.z.ai/api/paas/v4/`): `GLM-4.7-Flash`, `GLM-4.5-Flash`, `GLM-4.6V-Flash` (Vision).
* **Claude:** non ha un piano gratuito API. Se vuoi tenerlo per gli enigmi bloccati, la strada più comoda è via OpenRouter (ID `anthropic/...` usando la stessa `OPENROUTER_API_KEY`) oppure API diretta su `https://api.anthropic.com/v1/` con `ANTHROPIC_API_KEY`. Tienilo disattivato di default o in fondo alla catena per non bruciare credito con le chiamate multi-step.

Evita invece sui nuovi setup free `gemini-4-carbon`, `gemini-4-neon` e `gemini-3.1-pro-preview` (solo a pagamento), così come `gemini-4-argon`, `gemini-2.5-pro` e `gemini-2.5-flash` (deprecati o reindirizzati).

Per girare in **locale** con Ollama (`http://localhost:11434/v1`) o LM Studio (`http://localhost:1234/v1`): su una GPU da 8 GB VRAM il migliore è `qwen3.5:9b` (~6,6 GB in Q4, testo + Vision + tool). Se vuoi più margine per il contesto c'è `qwen3.5:4b` (~3,3 GB); `gemma4:e4b` (~6,6 GB) gestisce anche audio e immagini ma su ragionamento e JSON resta dietro. Ovviamente i modelli su `localhost` non vanno se pubblichi l'app online.

## Quote gratuite e orari di reset (ora italiana, CET)

| Provider | Limite indicativo | Reset al minuto | Reset giornaliero | Dove controllare |
| :--- | :--- | :--- | :--- | :--- |
| Google AI Studio | Dipende dal progetto | Finestra mobile di 60s | **09:00** (00:00 PT) | `aistudio.google.com/usage` (clicca l'icona Charts) |
| Groq (Free) | 10 RPM, 100 RPD, 8K TPM, 200K TPD | Header `x-ratelimit-reset-tokens` | `x-ratelimit-reset-requests` | `console.groq.com/settings/limits` |
| OpenRouter (`:free`) | 20 RPM, 50 RPD (1.000 con $10 caricati) | Finestra al minuto | **01:00** (00:00 UTC) | Dashboard Activity o endpoint `/api/v1/key` |

Per vedere al volo quante chiamate free ti restano oggi su OpenRouter:

```powershell
curl.exe -s [https://openrouter.ai/api/v1/key](https://openrouter.ai/api/v1/key) -H "Authorization: Bearer LA_TUA_CHIAVE_OPENROUTER"
```

## Come usarlo bene (senza bruciare token)

* **Tieni spenta `Modalità veloce`** quando stai lavorando su un enigma serio, altrimenti salta subito sui modelli Lite e ti risponde in modo svogliato.
* **Cerca prima l'enigma, poi il posto:** il prompt dell'agente è già impostato su due fasi. Prima cerca l'oggetto, il codice, la scena di un film o la citazione in italiano e inglese *senza* scrivere `Vicaccia` o `Vico Equense` (se li metti subito escono solo articoli su cos'è la caccia al tesoro); solo dopo che salta fuori un nome o un'opera si incrociano frazioni, targhe, strade e monti del territorio.
* **Nei follow-up sulle foto ripeti i dettagli chiave:** nei turni successivi la cronologia manda solo il testo riassunto, non l'immagine originale. Se scrivi "prova a decodificarlo", aggiungi anche i numeri, l'ordine dei colori o il titolo a cui stai pensando.
* **Se vedi troppi `429`:** scendi con **Max passaggi** a `4` o `5` invece di `8`, tieni **Max zoom/filtri AI** a `0` o `1` sulle foto già nitide, e togli **Invia subito 4 quadranti** se usi Groq Vision. Quando finisci i token API usa i cifrari + filtri Pillow offline e incolla il prompt esportato in una chat web gratuita.

## Metterlo online su Streamlit Community Cloud

Se vuoi girare un link agli amici senza fargli installare Python:

1. Controlla che su GitHub ci siano `app.py`, `src/` e `requirements.txt`, ma **non** `.env`, `.venv/` o `data/providers.json`. (Se passi il repo da privato a pubblico, ricordati che si vede tutta la cronologia dei commit e anche `data/conoscenza_locale.md`: se una chiave API è finita per sbaglio anche in un vecchio commit, rigenerala prima.)
2. Vai su `share.streamlit.io`, collega GitHub (per repo privati abilita l'accesso in *Settings -> Linked accounts*).
3. Clicca **Create app**, scegli repo, branch `main`, file `app.py` e sottodominio.
4. In **Advanced settings** lascia Python `3.12` e lascia **vuoto** il campo **Secrets** (altrimenti eventuali chiavi lì dentro verrebbero usate da chiunque apra il link).
5. Premi **Deploy**.

Cose da tenere a mente sulla versione browser: il disco del container è **condiviso tra tutti e temporaneo** (al riavvio si resetta), quindi vale per `data/enigmi/`, `data/custom_ciphers.json` e `data/providers.json` (meglio non cliccare *Salva lista provider* online). Sul piano gratuito c'è 1 sola app privata per workspace e va in standby dopo 12 ore senza visite. Chi apre il link usa subito Cifrari e Mappa; per la Chat IA deve inserire la propria chiave gratuita in **API e Modelli**.

## Problemi comuni

* **`HTTP 400` fisso su Groq Qwen:** di solito stai mandando più di 3 immagini (griglia + ritagli o 4 quadranti), c'è un refuso nel `Model ID` oppure mancano i termini accettati in console. Premi **Testa** in **API e Modelli**: se lì risponde OK è il payload immagini (disattiva i 4 quadranti e metti `Max zoom/filtri AI = 0`, oppure togli *Vision* da Groq). Per leggere la causa precisa conviene far stampare il body dell'errore HTTP in `src/llm/router.py`.
* **`HTTP 429` su tutti i Gemini:** hai finito il limite al minuto (aspetta circa un minuto) o quello giornaliero (reset alle **09:00**). Alterna con Groq/OpenRouter/Cohere e abbassa **Max passaggi**.
* **`HTTP 503` o `504`:** server Google momentaneamente sovraccarichi o timeout dei modelli `:free` su OpenRouter. Alza il timeout a `60-90s` o riprova dopo un po'.
* **`Query web vuota` / `Args: {}`:** il modello ha chiamato il tool dimenticando `query` dentro `args`. Succede più spesso coi modelli deboli; assicurati che in `src/llm/agent.py` ci sia il blocco che recupera gli argomenti fuori da `args` e manda i modelli scarsi in fondo alla catena.
* **JSON crudo ```` ```json { "thought": ... } ``` ```` in chat:** un carattere di escape sbagliato ha fatto fallire il parsing. Con `_fallback_extract_final` in `agent.py` si recupera il testo pulito (e conviene cancellare dalla chat il vecchio turno rotto).
* **Risposte troppo prudenti firmate `gemini-3.5-flash-lite`:** controlla che **Modalità veloce** sia spenta e sposta Flash-Lite in fondo alla catena.
* **La ricerca web tira fuori solo cos'è la Vicaccia:** il modello ha infilato `Vicaccia` o `Vico Equense` nella prima query. Chiedi di cercare solo l'oggetto, il codice o l'opera in italiano e inglese.
* **`GROQ_API_KEY mancante`:** metti `GROQ_API_KEY=gsk_...` in `.env` (e riavvia) o incollala in **API e Modelli**.

## Privacy e sicurezza

* Non committare mai chiavi API e tieni `.env` nel `.gitignore`.
* Sui piani API gratuiti (Google AI Studio Free, diversi endpoint `:free` di OpenRouter) prompt e risposte possono essere registrati o usati per addestramento: non incollarci roba sensibile o password.
* `fetch_page_text` blocca già redirect e indirizzi privati/locali per evitare richieste SSRF.
* `ddgs` dopo tante ricerche ravvicinate può beccare un blocco temporaneo (`202 Ratelimit`): in quel caso passa a `TAVILY_API_KEY` oppure appoggiati a `wiki_lookup` e `osm_lookup`.

## Idee per il futuro

* Variabile `CLOUD_MODE=1` per isolare per sessione browser enigmi, cifrari custom e lista provider quando gira su Streamlit Community Cloud.
* Modalità risparmio token (saltare la griglia quando `Max zoom/filtri AI = 0` e accorciare gli output dei tool dei vecchi turni).
* Mostrare direttamente in UI il dettaglio testuale degli errori `400` e gli header di reset (`x-ratelimit-reset-*`, `retry-after`).
* Mantenere allegata l'immagine originale anche nei follow-up.

## Contributi e licenza

Se vuoi aggiungere un cifrario o sistemare un bug trovi due righe di istruzioni in [`CONTRIBUTING.md`](CONTRIBUTING.md). Il progetto è sotto licenza **MIT** (vedi [`LICENSE`](LICENSE)) ed è uno strumento non ufficiale fatto per chi gioca a La Vicaccia.