# CLAUDE.md

Jarvis: deutscher Sprachassistent für Windows, kostenlose Variante. Der Nutzer ist Einsteiger, Einrichtung siehe `README.md`.

- `server.py` – FastAPI-Server, Persönlichkeit in `build_system_prompt()`, Name/Anrede/Stadt kommen aus `config.json`
- `llm.py` – Gemini oder Ollama
- `tts.py` – Stimme (edge-tts); ohne Ton spricht `frontend/main.js` über den Browser
- `browser_tools.py`, `screen_capture.py` – Browser steuern, Bildschirm ansehen
- `fenster.py` – eigenes Fenster (Chrome im App-Modus), Fenster zu beendet den Server
- `aktualisieren.py` – holt die neueste Version aus dem Repo, lässt `config.json` stehen
- `frontend/` – Lackrot, Gold und Reaktorlicht; Mikrofon bleibt aus, bis der Server `done` meldet
- `scripts/` – Doppelklatschen und Start aller Programme
- `gespraech.py` – von PC und Pi gemeinsam genutzt
- `pi/` – Sprachassistent für den Raspberry Pi 5 (systemd-Dienst `jarvis`), eigene `requirements.txt`
- `tests/` – `python -m pytest tests`

Regeln: Server nur an 127.0.0.1 binden, Origin-Prüfung im WebSocket behalten, `OPEN` nur für http/https. Keine Schlüssel in Code oder Chat. Keine kostenpflichtigen Dienste einbauen.
