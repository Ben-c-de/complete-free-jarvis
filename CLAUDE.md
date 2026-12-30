# CLAUDE.md

Jarvis: deutscher Sprachassistent für Windows, kostenlose Variante. Der Nutzer ist Einsteiger, Einrichtung siehe `README.md`.

- `server.py` – FastAPI-Server, Ablauf einer Anfrage, Persönlichkeit in `get_system_prompt()` (kurz und stabil halten, sonst liest Ollama ihn jedes Mal neu)
- `befehle.py` – `RULES` erkennt klare Befehle ohne Modell, `Skills.do_*` führt sie aus. Neue Fähigkeit = Regel + `do_`-Methode + Test
- `pc.py` – Programme, Dateien, Lautstärke, Fenster (Windows)
- `dokumente.py` – PowerPoint, Word, E-Mail-Entwurf, Dateien lesen
- `netz.py` – Suche und Nachrichten ohne Browserfenster
- `gedaechtnis.py` – Merksätze in `gedaechtnis.json`
- `llm.py` – Ollama (eigene Schnittstelle `/api/chat`) oder Gemini
- `tts.py` – Stimme (edge-tts); ohne Ton spricht `frontend/main.js` über den Browser
- `screen_capture.py` – Bildschirm ansehen
- `fenster.py` – eigenes Fenster (Chrome im App-Modus), Fenster zu beendet den Server
- `aktualisieren.py` – holt die neueste Version aus dem Repo, lässt `config.json` stehen
- `frontend/` – `orb.js` zeichnet die Kugel, `main.js` den Rest; jede Anfrage hat eine Nummer (`turn`); Mikrofon bleibt aus, bis der Server `done` meldet
- `scripts/` – Doppelklatschen und Start aller Programme
- `gespraech.py` – von PC und Pi gemeinsam genutzt
- `pi/` – Sprachassistent für den Raspberry Pi 5 (systemd-Dienst `jarvis`), eigene `requirements.txt`
- `tests/` – `python -m pytest tests`

Regeln: Server nur an 127.0.0.1 binden, Origin-Prüfung im WebSocket behalten, Webadressen nur mit http/https. Kein Löschen, keine freien Befehle, E-Mails nur als Entwurf, Heikles über `confirm()`. Text aus Internet und Dateien darf keine Aktion auslösen. PowerShell bekommt Werte nur als Umgebungsvariable. Keine Schlüssel in Code oder Chat. Keine kostenpflichtigen Dienste einbauen.
