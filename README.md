# J.A.R.V.I.S. – kostenlose Variante für Windows

Deutscher Sprachassistent im Iron-Man-Stil. Angepasste Version von
[Julian-Ivanov/jarvis-voice-assistant](https://github.com/Julian-Ivanov/jarvis-voice-assistant)
(laut Original-README MIT-Lizenz, Danke an Julian Ivanov).

Läuft komplett kostenlos auf deinem PC. Klare Befehle erkennt Jarvis selbst und führt sie sofort aus, nur für echte Fragen denkt das Sprachmodell nach.

## Einrichten

1. ZIP entpacken, zum Beispiel nach `C:\Jarvis`. Google Chrome muss installiert sein.
2. Nur für Gemini: auf https://aistudio.google.com/apikey einen Schlüssel erstellen. **Keine Zahlungsdaten hinterlegen**, dann können keine Kosten entstehen.
3. `1_installieren.bat` doppelklicken und die Fragen beantworten.
4. `2_jarvis_starten.bat` doppelklicken und das Mikrofon erlauben. Jarvis öffnet sich als eigenes Fenster.

Beenden: das Jarvis-Fenster schließen. Einstellungen, Desktop-Symbol und Autostart: `1_installieren.bat` erneut starten.
Neue Version holen: `3_aktualisieren.bat` starten, deine Einstellungen bleiben erhalten.

## Bedienung

- Klick auf die Kugel: Jarvis unterbrechen, sonst Mikrofon aus und an
- Neue Frage tippen, während er denkt: Die alte wird sofort abgebrochen
- **Einstellungen**: Stimme, Sprachmodell und „nur auf ‚Jarvis‘ reagieren“

## Was er kann

| Bereich | Beispiele |
|---|---|
| Programme und Dateien | „Öffne Word“, „Schließ Spotify“, „Such die Datei Mietvertrag“, „Fass die Datei Mietvertrag zusammen“, „Was liegt auf meinem Desktop?“ |
| Ordnung | „Räum meine Downloads auf“ (verschiebt in den Ordner „Sortiert“), „Mach das rückgängig“, „Erstell einen Ordner namens Ideen“ |
| PC | „Lautstärke auf 30“, „Nächstes Lied“, „Mach einen Screenshot“, „Wie geht es dem PC?“, „Sperr den PC“, „Fahr den PC runter“ |
| Schreiben | „Schreib eine Mail an Oma, dass …“, „Erstelle eine Präsentation über … mit 6 Folien“, „Schreib einen Brief an …“ |
| Internet | „Such nach …“ (ohne Browserfenster), „Was gibt es Neues?“, „Wie wird das Wetter morgen?“ |
| Merken | „Merk dir, dass …“, „Was weißt du über mich?“, „Notiere …“, „Erinnere mich in 10 Minuten an …“ |
| Andere KIs | „Frag Claude …“, „Frag ChatGPT …“, „Frag Perplexity …“ |
| Sonstiges | „Was siehst du auf meinem Bildschirm?“, „Übersetze, was ich kopiert habe“, „Was ist 17 mal 23?“ |

Erstellte Dateien liegen in **Dokumente > Jarvis**.

**Was er bewusst nicht darf:** Dateien löschen, beliebige Befehle ausführen, E-Mails selbst abschicken. Vor dem Aufräumen und Herunterfahren fragt er nach.

## Claude verbinden (optional)

Ohne Einrichtung öffnet „Frag Claude …“ die Webseite mit der fertigen Frage. Mit einem Claude-Abo antwortet Claude direkt in Jarvis:

1. PowerShell öffnen und `irm https://claude.ai/install.ps1 | iex` eingeben.
2. Danach `claude` eingeben und mit dem eigenen Konto anmelden.
3. Jarvis neu starten.

Dann geht auch „Erstelle eine Präsentation über … **mit Claude**“. Das verbraucht dein normales Claude-Limit.

## Schneller oder klüger

- „Wie schnell bist du?“ zeigt, ob das Modell auf der Grafikkarte rechnet.
- `5_besseres_modell.bat` lädt das neuere Modell `gemma4:e2b` (mehrere GB). In den Einstellungen wechselst du jederzeit zurück.

## Doppelklatschen (optional)

`4_klatschen.bat` starten und das Fenster minimieren. Zweimal klatschen öffnet Jarvis.

Zusätzliche Programme beim Start: `apps`, `spotify_track` und `browser_url` in `config.json`.

## Jarvis auf dem Raspberry Pi 5

Als Lautsprecher, der auf „Hey Jarvis“ hört: siehe [pi/README.md](pi/README.md).

## Datenschutz

- Chrome schickt das Gesprochene zur Erkennung an Google.
- edge-tts schickt Jarvis' Antworten an Microsoft. Mit `"tts_provider": "browser"` lässt sich das abschalten.
- Suche, Nachrichten und Wetter laufen über DuckDuckGo und andere Suchdienste, tagesschau.de und open-meteo.com.
- „Frag Claude/ChatGPT …“ schickt die Frage an den jeweiligen Anbieter.
- Gedächtnis (`gedaechtnis.json`) und Notizen bleiben auf dem PC. Das Gedächtnis wird dem Sprachmodell mitgegeben, mit Gemini also auch Google.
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
