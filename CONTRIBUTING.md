# Come contribuire a Vicaccia ASSIstant

Grazie per voler migliorare **Vicaccia ASSIstant**!

## Come proporre modifiche
1. Fai un fork del repository e crea un branch dedicato (`git checkout -b fix/nome-modifica`).
2. Mantieni le modifiche piccole, modulari e coerenti con la separazione esistente (`src/tools/`, `src/llm/`, `src/ui/`).
3. **Non committare mai** `.env`, chiavi API, `data/providers.json` o appunti privati non destinati alla condivisione.
4. Verifica che l'app si avvii correttamente con `streamlit run app.py` e apri una Pull Request descrivendo cosa cambia e come testarlo.

## Aggiungere un nuovo cifrario
- Registra il nuovo strumento deterministico nel `CipherRegistry` con descrizione chiara degli argomenti accettati (usata dall'agente nel prompt di sistema).
- Aggiungi una breve nota di test con input e output atteso nella Pull Request.

## Segnalare bug nei modelli o negli errori HTTP
Indica sempre:
- il **provider** e il **Model ID** esatto;
- se l'errore avviene da **`API e Modelli → Testa`** oppure dalla **Chat IA** (con o senza immagine);
- eventuali righe rilevanti dell'expander **`Passaggi e tool usati dall'IA`**.