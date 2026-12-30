"""Fragt die persoenlichen Angaben ab und schreibt config.json."""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "config.json")


def ask(question: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    return input(f"{question}{hint}: ").strip() or default


def main():
    source = TARGET if os.path.exists(TARGET) else os.path.join(HERE, "config.example.json")
    with open(source, encoding="utf-8-sig") as f:
        config = json.load(f)

    print("\n=== Jarvis einrichten ===  (Enter uebernimmt den Wert in Klammern)\n")
    config["user_name"] = ask("Dein Vorname", config.get("user_name", ""))
    config["user_address"] = ask("Wie soll Jarvis dich anreden", config.get("user_address") or "Sir")
    config["city"] = ask("Deine Stadt (fuers Wetter)", config.get("city") or "Berlin")

    print("\nWelches Gehirn soll Jarvis benutzen?")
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

    with open(TARGET, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print("\nGespeichert. Starte Jarvis jetzt mit 2_jarvis_starten.bat\n")


if __name__ == "__main__":
    main()
