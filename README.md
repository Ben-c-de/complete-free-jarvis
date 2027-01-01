# J.A.R.V.I.S. – kostenlose Variante für Windows

Deutscher Sprachassistent im Iron-Man-Stil. Angepasste Version von
[Julian-Ivanov/jarvis-voice-assistant](https://github.com/Julian-Ivanov/jarvis-voice-assistant)
(laut Original-README MIT-Lizenz, Danke an Julian Ivanov).

Jarvis hat zwei mögliche Gehirne:

- **Claude (empfohlen):** denkt frei mit, recherchiert, erstellt Dateien und erledigt ganze Aufgaben. Braucht ein eigenes Claude-Abo mit Claude Code, keine Zusatzkosten.
- **Gratis-Modell (Ollama oder Gemini):** versteht einfache Befehle und kurze Fragen, mehr nicht.

## Einrichten

1. ZIP entpacken, zum Beispiel nach `C:\Jarvis`. Google Chrome muss installiert sein.
2. Nur für Gemini: auf https://aistudio.google.com/apikey einen Schlüssel erstellen. **Keine Zahlungsdaten hinterlegen**, dann können keine Kosten entstehen.
3. `1_installieren.bat` doppelklicken und die Fragen beantworten.
4. `2_jarvis_starten.bat` doppelklicken und das Mikrofon erlauben. Jarvis öffnet sich als eigenes Fenster.

Beenden: das Jarvis-Fenster schließen. Einstellungen, Desktop-Symbol und Autostart: `1_installieren.bat` erneut starten.
Neue Version holen: `3_aktualisieren.bat` starten, deine Einstellungen bleiben erhalten.

## Claude als Gehirn verbinden

1. `6_claude_verbinden.bat` doppelklicken. Fehlt Claude Code, wird es von claude.ai geladen.
2. Im Browser mit dem Konto anmelden, auf dem dein Claude-Abo läuft.
3. Jarvis schließen und neu starten.

**Kosten:** Jarvis zählt auf dein normales Claude-Limit, das er sich mit der Claude-App teilt. Ist es erreicht, pausiert er und nutzt solange Ollama, falls es läuft. Kostenpflichtiges Zusatzguthaben benutzt er nicht (nur mit `"claude_zusatzkosten": true` in `config.json`).

**Modell:** In den Einstellungen wählst du Sonnet (Standard), Opus (klüger, verbraucht mehr) oder Haiku (schneller, sparsamer).

## Bedienung

- Einfach reden. Jarvis wartet, bis du fertig bist. Wie lange, stellst du unter **Einstellungen** ein.
- Während er spricht oder arbeitet, hält ihn nur ein einzeln gerufenes „Stopp“ an, ein Klick auf die Kugel oder die Taste Esc auch. Andere Stimmen und Videos ignoriert er dabei. Hat er es nicht gehört, ruf es noch einmal.
- Läuft auf dem PC ein Video oder Musik, hört er nur auf Sätze mit „Jarvis“ und auf kurze Befehle wie „scroll weiter“ oder „Pause“.
- Gespräche im Raum, die nicht ihm gelten, übergeht Claude meistens. Sicher ist nur: Mikrofon ausschalten.

## Was er mit Claude kann

Es gibt keine feste Befehlsliste, sag es in deinen Worten. Zur Verfügung stehen ihm:

- freies Gespräch, Wissen, Ideen durchdenken, Lernhilfe, Netzrecherche
- gestaltete PowerPoint-Präsentationen mit Fotos, Diagrammen und Sprechtext, auch nachträgliche Änderungen („mach Folie 2 kürzer“)
- Word-Dokumente, Excel-Tabellen, E-Mail-Entwürfe
- Webseiten und Spiele: mit freien Symbolen und aktuellen Anleitungen (Context7, DeepWiki). Er sieht sich das Ergebnis selbst an und bessert nach
- deine Dateien suchen, lesen, zusammenfassen (Desktop, Dokumente, Downloads, Bilder, Musik, Videos)
- Programme, Musik, Lautstärke, Bildschirm ansehen, Zwischenablage, Erinnerungen, Notizen
- sich merken, was dir wichtig ist, und sich an frühere Gespräche erinnern, auch nach einem Neustart („Weißt du noch, was wir über den Verleih besprochen haben?“)
- gründlich nachdenken: „Denk gründlich darüber nach, …“ Er recherchiert und prüft im Hintergrund und meldet sich nach einigen Minuten. Das verbraucht mehr von deinem Claude-Limit
- Routinen lernen: „Wenn ich Feierabend sage, mach die Musik aus und zeig mir das Wetter für morgen.“
- Erinnerungen bis zu einem Jahr im Voraus. War Jarvis zu, holt er sie beim nächsten Start nach
- Apps bedienen: Er sieht das Fenster, klickt und tippt. Je App fragt er einmal, vor dem Senden, Kaufen oder Löschen jedes Mal. Mit `"rueckfragen": "wichtig"` in `config.json` fragt er nur noch bei Heiklem, mit `"nie"` gar nicht mehr (riskant: dann laufen auch Befehle, Käufe und Löschen sofort)
- alles andere über einen PowerShell-Befehl, den **du vorher siehst und freigibst**

Erstellte Dateien liegen in **Dokumente > Jarvis**. Fotos kommen von Openverse und Wikimedia Commons, die Nachweise stehen auf der letzten Folie.

**Feste Grenzen:** Er löscht und überschreibt nichts von selbst und schickt keine E-Mails ab. Vor Befehlen, Aufräumen, Herunterfahren und dem Start geladener Programme musst du zustimmen. Gib nur Befehle frei, deren Erklärung du verstehst.

## Gratis-Modell: schneller oder klüger

- „Wie schnell bist du?“ zeigt, ob das Modell auf der Grafikkarte rechnet.
- `5_besseres_modell.bat` lädt das neuere Modell `gemma4:e2b` (mehrere GB). In den Einstellungen wechselst du jederzeit zurück.

## Doppelklatschen (optional)

`4_klatschen.bat` starten und das Fenster minimieren. Zweimal klatschen öffnet Jarvis. Soll das Fenster mit Windows starten, sag bei `1_installieren.bat` ja dazu.

Zusätzliche Programme beim Start: `apps`, `spotify_track` und `browser_url` in `config.json`.

## Jarvis auf dem Raspberry Pi 5

Als Lautsprecher, der auf „Hey Jarvis“ hört: siehe [pi/README.md](pi/README.md).

## Datenschutz

- Chrome schickt das Gesprochene zur Erkennung an Google. Das Wort „Stopp“ erkennt zusätzlich Vosk direkt auf dem PC.
- Beim Bauen von Webseiten fragt Claude bei Context7 und DeepWiki nach Anleitungen und bei Iconify nach Symbolen. Dorthin gehen nur die Suchwörter.
- edge-tts schickt Jarvis' Antworten an Microsoft. Mit `"tts_provider": "browser"` lässt sich das abschalten.
- Suche, Nachrichten und Wetter laufen über DuckDuckGo und andere Suchdienste, tagesschau.de und open-meteo.com.
- Mit Claude als Gehirn gehen deine Fragen, das Gedächtnis und alles, was er dafür liest oder ansieht (Dateien, Bildschirm, Zwischenablage), an Anthropic. Ob das zum Training benutzt werden darf, stellst du auf claude.ai unter Einstellungen, Datenschutz ein.
- Für Fotos in Präsentationen geht nur das Suchwort an Openverse und Wikimedia Commons.
- Gedächtnis (`gedaechtnis.json`) und Notizen bleiben auf dem PC. Das Gedächtnis wird dem Sprachmodell mitgegeben, mit Gemini also auch Google.
- Gespräche speichert Jarvis unverschlüsselt in `verlauf.jsonl` auf dem PC. Nach einem Start bekommt das Sprachmodell die letzten fünf Wortwechsel, ältere nur, wenn Claude danach sucht. „Vergiss alles“ löscht Merksätze, Verlauf und Routinen.
- Mit Gemini gehen Fragen und Bildschirmfotos an Google. Vorher Passwörter, Banking und Kundendaten schließen.
- `config.json` enthält den Schlüssel. Nie weitergeben oder hochladen.

## Probleme

`7_pruefen.bat` zeigt, was auf deinem PC klappt und was nicht.

| Problem | Lösung |
|---|---|
| „Claude ist nicht angemeldet“ | `6_claude_verbinden.bat` noch einmal starten |
| Er antwortet zu früh oder zu spät | Einstellungen, Wartezeit ändern |
| Er hört nicht auf „Stopp“ | `7_pruefen.bat` zeigt, ob das Stoppwort bereit ist. Wenn nicht: `3_aktualisieren.bat` |
| Kein Ton | Einmal ins Fenster klicken |
| „Kontingent erschöpft“ | Warten oder Ollama benutzen |
| Stimme klingt plötzlich anders | edge-tts ist gestört, die Browser-Stimme springt ein. `1_installieren.bat` neu starten |
| „Mikrofon blockiert“ | Über das Symbol oben im Fenster das Mikrofon erlauben, dann F5 |
| Klatschen wird nicht erkannt | `THRESHOLD` in `scripts/clap-trigger.py` senken |
