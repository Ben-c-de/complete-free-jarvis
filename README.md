# J.A.R.V.I.S. – kostenlose Variante für Windows

Deutscher Sprachassistent im Iron-Man-Stil. Angepasste Version von
[Julian-Ivanov/jarvis-voice-assistant](https://github.com/Julian-Ivanov/jarvis-voice-assistant)
(laut Original-README MIT-Lizenz, Danke an Julian Ivanov).

| Aufgabe | Original | Hier |
|---|---|---|
| Gehirn und Bildschirm sehen | Claude Haiku (kostenpflichtig) | Google Gemini (Gratis-Kontingent) oder Ollama (auf dem eigenen PC) |
| Stimme | ElevenLabs | edge-tts, sonst automatisch die Browser-Stimme |
| Zuhören | Chrome | Chrome (unverändert) |

## Einrichten

1. ZIP entpacken, zum Beispiel nach `C:\Jarvis`. Google Chrome muss installiert sein.
2. Nur für Gemini: auf https://aistudio.google.com/apikey einen Schlüssel erstellen. **Keine Zahlungsdaten hinterlegen**, dann können keine Kosten entstehen.
3. `1_installieren.bat` doppelklicken und die Fragen beantworten.
4. `2_jarvis_starten.bat` doppelklicken und das Mikrofon erlauben. Jarvis öffnet sich als eigenes Fenster.

Beenden: das Jarvis-Fenster schließen. Einstellungen, Desktop-Symbol und Autostart: `1_installieren.bat` erneut starten.
Neue Version holen: `3_aktualisieren.bat` starten, deine Einstellungen bleiben erhalten.

## Bedienung

- Klick auf den Reaktor: Jarvis unterbrechen, sonst Zuhören pausieren oder fortsetzen
- „Verlauf und Stimme“: Stimme wechseln und einstellen, dass er nur auf „Jarvis“ reagiert

### Ollama statt Gemini

1. Ollama von https://ollama.com/download installieren.
2. Eingabeaufforderung öffnen und `ollama pull gemma3:4b` eingeben.
3. In `1_installieren.bat` die Option 2 wählen.

## Was du sagen kannst

- „Wie ist das Wetter?“
- „Such nach …“ – öffnet den Browser und fasst das Ergebnis zusammen
- „Öffne youtube.com“
- „Was siehst du auf meinem Bildschirm?“
- „Was gibt es Neues in der Welt?“

## Doppelklatschen (optional)

Eingabeaufforderung im Jarvis-Ordner öffnen und eingeben:

```
.venv\Scripts\python.exe scripts\clap-trigger.py
```

Zusätzliche Programme beim Start: `apps`, `spotify_track` und `browser_url` in `config.json`.

## Jarvis auf dem Raspberry Pi 5

Als Lautsprecher, der auf „Hey Jarvis“ hört: siehe [pi/README.md](pi/README.md).

## Datenschutz

- Chrome schickt das Gesprochene zur Erkennung an Google.
- edge-tts schickt Jarvis' Antworten an Microsoft. Mit `"tts_provider": "browser"` lässt sich das abschalten.
- Mit Gemini gehen Fragen und Bildschirmfotos an Google. Vorher Passwörter, Banking und Kundendaten schließen.
- `config.json` enthält den Schlüssel. Nie weitergeben oder hochladen.

## Probleme

| Problem | Lösung |
|---|---|
| Kein Ton | Einmal ins Fenster klicken |
| „Kontingent erschöpft“ | Warten oder Ollama benutzen |
| Stimme klingt plötzlich anders | edge-tts ist gestört, die Browser-Stimme springt ein. `1_installieren.bat` neu starten |
| „Mikrofon blockiert“ | Über das Symbol oben im Fenster das Mikrofon erlauben, dann F5 |
| Klatschen wird nicht erkannt | `THRESHOLD` in `scripts/clap-trigger.py` senken |
