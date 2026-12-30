# Jarvis auf dem Raspberry Pi 5

Der Pi hört auf „Hey Jarvis“, versteht dich ohne Internet und antwortet über den Lautsprecher. Gedacht wird auf deinem PC. Ist der aus, springt ein kleineres Modell auf dem Pi ein.

Du brauchst: Raspberry Pi 5 mit **Raspberry Pi OS (64-bit)**, USB-Mikrofon, USB- oder Bluetooth-Lautsprecher, etwa 8 GB freien Speicher.

## 1. PC vorbereiten

1. Ollama öffnen, **Settings**, dort **Expose Ollama to the network** einschalten.
2. Fragt die Windows-Firewall, nur **Private Netzwerke** erlauben.

Damit kann jedes Gerät in deinem WLAN das Modell benutzen, ein Passwort gibt es nicht. Nur zu Hause einschalten und im Router keinen Port dafür öffnen.

## 2. Pi einrichten

Mikrofon und Lautsprecher anschließen. Terminal auf dem Pi öffnen und eingeben:

```
sudo apt-get install -y git
git clone https://github.com/Ben-c-de/complete-free-jarvis.git jarvis
bash jarvis/pi/installieren.sh
```

Danach startet Jarvis bei jedem Einschalten von selbst.

## Benutzen

- „Hey Jarvis“, auf den Ton warten, sprechen.
- Nach der Antwort kommt der Ton wieder: Du kannst ein paar Sekunden lang ohne „Hey Jarvis“ weiterreden.
- „Hey Jarvis“ unterbricht ihn, „Danke“ oder „Stopp“ beendet das Gespräch.
- Er kann plaudern, Fragen beantworten, Uhrzeit, Wetter, Nachrichten der Tagesschau und Timer.

## Befehle

| Zweck | Befehl |
|---|---|
| Zuschauen, was er versteht | `journalctl --user -u jarvis -f` |
| Neu starten | `systemctl --user restart jarvis` |
| Ausschalten | `systemctl --user stop jarvis` |
| Einstellungen ändern | `bash ~/jarvis/pi/installieren.sh` |
| Neue Version holen | `bash ~/jarvis/pi/aktualisieren.sh` |

Reagiert er zu oft oder zu selten auf seinen Namen, in `config.json` den Wert `"wake_threshold"` ergänzen: Standard 0.5, höher ist strenger.

## Datenschutz und Lizenzen

Aktivierungswort und Spracherkennung laufen auf dem Pi. Die Antworttexte gehen für die Stimme an Microsoft; mit `"tts_provider": "browser"` in `config.json` spricht stattdessen die eingebaute Stimme „Thorsten“.

Das Modell für „Hey Jarvis“ stammt von openWakeWord (CC BY-NC-SA 4.0) und ist **nur für nicht kommerzielle Nutzung** frei. Weitere Bausteine: sherpa-onnx (Apache 2.0), NVIDIA Parakeet v3 (CC BY 4.0), Piper (GPL 3), Stimme von Thorsten Müller (CC0).
