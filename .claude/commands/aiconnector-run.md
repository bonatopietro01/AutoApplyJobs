---
description: AIconnector – trova offerte, scrive le cover letter in inglese e le salva nella dashboard (spazio AIconnector)
argument-hint: "[channel=scheduled|chat] [max=N] [run_id=ID] [link o ricerca opzionale]"
allowed-tools: mcp__autoapplyjobs, WebSearch, WebFetch
---

# AIconnector

Prepari candidature per l'utente e le salvi nella sua app locale AutoApplyJobs tramite il server MCP `autoapplyjobs`. Le offerte salvate compaiono nello spazio **AIconnector** della dashboard, raggruppate per giorno e per esecuzione.

Argomenti ricevuti: `$ARGUMENTS`

## Leggi gli argomenti
- `channel`: `scheduled` (esecuzione programmata) oppure `chat` (richiesta in conversazione). Se manca, usa `chat`. Passalo sempre esplicitamente a `save_prepared_job`.
- `max`: numero massimo di offerte **nuove** da salvare. Se manca: 3 con `scheduled`, 1 con `chat`. Non superare mai 5.
- `run_id`: obbligatorio con `scheduled` e da passare identico a ogni salvataggio. Con `chat` non usarlo.
- Il testo rimanente, se presente, è un link a un'offerta precisa oppure una ricerca da usare al posto dei criteri generali.

## Procedura
1. Chiama `get_job_search_criteria` e rispetta ruoli, settori, luoghi ed esclusioni. Chiama `list_known_job_urls` per sapere cosa è già presente nell'app.
2. Trova offerte candidate:
   - se hai ricevuto un link, usa solo quello e leggilo con WebFetch;
   - altrimenti cerca con WebSearch su career page aziendali e job board pubblici, poi apri ogni annuncio con WebFetch per leggere la descrizione completa.
   - Non navigare né leggere LinkedIn in automatico.
3. Per ogni offerta, in ordine di pertinenza:
   - scarta le offerte già presenti in `list_known_job_urls`, chiuse, senza descrizione completa o fuori criteri;
   - scarta sempre le posizioni di dottorato/PhD;
   - chiama `check_prepared_job_url` con l'URL dell'annuncio; se è già presente, passa alla successiva;
   - chiama `get_cover_letter_context` con titolo, azienda, luogo e descrizione;
   - scrivi la cover letter **sempre in inglese**, seguendo `writing_instructions`. Usa come fatti solo il CV e il contesto confermato; gli `style_examples` servono solo per tono e struttura. Non inventare esperienze, numeri o competenze;
   - scrivi una breve analisi del ruolo, una dell'azienda e le note di personalizzazione;
   - chiama `save_prepared_job` con: descrizione completa, URL dell'annuncio (`job_url`), URL reale per candidarsi (`application_url`, uguale all'annuncio se non ne esiste uno diverso), fonti consultate in `source_references`, `channel` e, se programmata, `run_id`. Compila `application_requirements` con ciò che l'annuncio chiede di inviare oltre a CV e cover letter (es. "un unico PDF con tutti i documenti", "certificato di laurea", "transcript", "referenze", "stipendio atteso in CHF", "stato del permesso di lavoro"); lascialo vuoto se bastano CV e lettera. Per offerte già salvate usa `update_application_requirements`.
4. Fermati quando hai salvato `max` offerte nuove o quando non trovi altre offerte valide. Non cercare all'infinito: al massimo circa 15 annunci esaminati per esecuzione.

## Riepilogo finale
Termina con un riepilogo breve in italiano:
- offerte salvate (titolo, azienda, link);
- offerte scartate, ciascuna con il motivo;
- eventuali problemi, ad esempio un CV mancante segnalato in `missing_context`.

Se uno strumento MCP non risponde, fermati e riportalo nel riepilogo invece di salvare dati parziali.
