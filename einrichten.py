"""Fragt die persoenlichen Angaben ab und schreibt config.json."""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "config.json")


def ask(question: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    return input(f"{question}{hint}: ").strip() or default


def shortcut(folder: str):
    """Verknuepfung in einem Windows-Ordner anlegen. Desktop startet Jarvis, Startup (Autostart) wartet nur aufs Klatschen."""
    start = "4_klatschen.bat" if folder == "Startup" else "2_jarvis_starten.bat"
    script = (
        "$p = Join-Path ([Environment]::GetFolderPath($env:J_ORDNER)) 'Jarvis.lnk';"
        "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($p);"
        "$l.TargetPath = Join-Path $env:J_ROOT $env:J_START;"
        "$l.WorkingDirectory = $env:J_ROOT;"
        "$l.IconLocation = Join-Path $env:J_ROOT 'frontend\\jarvis.ico';"
        "$l.WindowStyle = 7; $l.Save()"
    )
    env = {**os.environ, "J_ORDNER": folder, "J_ROOT": HERE, "J_START": start}
    result = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env)
    print("Angelegt." if result.returncode == 0 else "Das hat nicht geklappt, Jarvis laeuft trotzdem.")


def use_model(name: str):
    """Fuer 5_besseres_modell.bat: anderes Ollama-Modell eintragen."""
    with open(TARGET, encoding="utf-8-sig") as f:
        config = json.load(f)
    config.update(llm_provider="ollama", ollama_model=name)
    save(config)
    print(f"Jarvis benutzt jetzt {name}. Zurueck geht es in Jarvis unter Einstellungen, Gehirn.")


def save(config: dict):
    with open(TARGET, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def connect_claude():
    """Fuer 6_claude_verbinden.bat: anmelden, ausprobieren, als Gehirn eintragen."""
    import asyncio
    import gehirn
    from llm import LLMError

    with open(TARGET, encoding="utf-8-sig") as f:
        config = json.load(f)
    program = gehirn.Claude.program()
    if not program:
        sys.exit("Claude Code wurde nicht gefunden. Schliesse das Fenster und starte 6_claude_verbinden.bat noch einmal.")
    if not gehirn.Claude.logged_in():
        print("\nGleich oeffnet sich dein Browser. Melde dich mit dem Konto an, auf dem dein Claude-Abo laeuft.\n")
        subprocess.run([program, "auth", "login", "--claudeai"], env=gehirn.environment())
        if not gehirn.Claude.logged_in():
            sys.exit("Die Anmeldung hat nicht geklappt. Starte 6_claude_verbinden.bat noch einmal.")
    print("Angemeldet. Ich stelle Claude eine Testfrage...")
    try:
        print("Claude sagt:", asyncio.run(gehirn.Claude().ask("Begruesse Jarvis mit einem kurzen Satz auf Deutsch.", seconds=90)))
    except LLMError as e:
        sys.exit(f"{e}\nJarvis benutzt weiter das bisherige Modell.")
    config.update(gehirn="claude", claude_modell=config.get("claude_modell") or "sonnet")
    save(config)
    print("\nFertig. Claude ist jetzt Jarvis' Gehirn. Schliesse Jarvis und starte ihn neu.")
    print("Es zaehlt auf dein normales Claude-Limit. Ist es erreicht, macht Jarvis Pause, statt Geld auszugeben.")


def main():
    source = TARGET if os.path.exists(TARGET) else os.path.join(HERE, "config.example.json")
    with open(source, encoding="utf-8-sig") as f:
        config = json.load(f)

    print("\n=== Jarvis einrichten ===  (Enter uebernimmt den Wert in Klammern)\n")
    config["user_name"] = ask("Dein Vorname", config.get("user_name", ""))
    config["user_address"] = ask("Wie soll Jarvis dich anreden", config.get("user_address") or "Sir")
    config["city"] = ask("Deine Stadt (fuers Wetter)", config.get("city") or "Berlin")

    print("\nWelches Gratis-Modell soll Jarvis benutzen, wenn Claude nicht verbunden ist?")
    print("  1 = Google Gemini (schnell, braucht einen Gratis-Schluessel)")
    print("  2 = Ollama (laeuft auf deinem PC, ohne Schluessel, braucht gute Hardware)")
    current = "2" if config.get("llm_provider") == "ollama" else "1"
    if ask("1 oder 2", current) == "2":
        config["llm_provider"] = "ollama"
    else:
        config["llm_provider"] = "gemini"
        print("\nSchluessel erstellen: https://aistudio.google.com/apikey")
        old = config.get("gemini_api_key", "")
        new = input("Schluessel hier einfuegen (Rechtsklick)" + (" [gespeicherten behalten]" if old else "") + ": ").strip()
        config["gemini_api_key"] = new or old
        if not config["gemini_api_key"]:
            print("ACHTUNG: Ohne Schluessel kann Jarvis nicht antworten. Starte 1_installieren.bat spaeter erneut.")

    # Alte Standardstimme durch die natuerlichere ersetzen
    if config.get("tts_voice") == "de-DE-ConradNeural":
        config["tts_voice"] = "de-DE-FlorianMultilingualNeural"

    save(config)
    if sys.platform == "win32":
        if ask("\nJarvis-Symbol auf den Desktop legen? j/n", "j").lower().startswith("j"):
            shortcut("Desktop")
        if ask("Mit Windows aufs Klatschen warten (zweimal klatschen oeffnet Jarvis)? j/n", "n").lower().startswith("j"):
            shortcut("Startup")
    print("\nGespeichert. Starte Jarvis jetzt mit 2_jarvis_starten.bat")
    print("Tipp: Mit einem Claude-Abo macht 6_claude_verbinden.bat ihn um Welten schlauer.\n")


if __name__ == "__main__":
    connect_claude() if sys.argv[1:] == ["--claude"] else use_model(sys.argv[2]) if sys.argv[1:2] == ["--modell"] and len(sys.argv) > 2 else main()
