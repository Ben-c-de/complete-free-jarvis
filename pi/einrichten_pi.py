"""Fragt Mikrofon, Lautsprecher und PC ab und schreibt config.json fuer den Pi."""

import json
import os
import subprocess
import sys

import httpx
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]
TARGET = os.path.join(ROOT, "config.json")
PC_MODEL = "gemma3:4b"


def ask(question: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    return input(f"{question}{hint}: ").strip() or default


def yes(question: str, default: str = "j") -> bool:
    return ask(f"{question} j/n", default).lower().startswith("j")


def choose_device(kind: str, title: str, saved: str) -> str:
    from ton import devices, short_name
    names = list(dict.fromkeys(short_name(d["name"]) for d in devices(kind)))
    if not names:
        print(f"\n{title}: kein Geraet gefunden. Einstecken und installieren.sh erneut starten.")
        sys.exit(1)
    # Echte USB-Geraete zuerst vorschlagen
    guess = saved if saved in names else next((n for n in names if "usb" in n.lower()), names[0])
    print(f"\n{title}:")
    for i, name in enumerate(names, 1):
        print(f"  {i} = {name}")
    while True:
        answer = ask("Nummer", str(names.index(guess) + 1))
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]


def test_speaker(name: str) -> bool:
    from ton import Speaker, tone
    try:
        Speaker(name).play(*tone(660, 880, 990, 1320))
    except Exception as e:
        print(f"Fehler: {e}")
        return False
    return yes("Hast du die Toene gehoert?")


def test_microphone(name: str) -> bool:
    from ton import Microphone
    try:
        mic = Microphone(name)
        input("Druecke Enter und sprich dann drei Sekunden lang.")
        mic.flush()
        peak = max(float(np.abs(mic.read()).max()) for _ in range(38))
        mic.stream.close()
    except Exception as e:
        print(f"Fehler: {e}")
        return False
    print(f"Lautstaerke: {peak:.0%}")
    if peak < 0.03:
        print("Das ist sehr leise. Stimmt das Geraet? Lautstaerke stellst du mit dem Befehl alsamixer ein (F4, F6).")
        return yes("Trotzdem behalten?", "n")
    return True


def pick(kind, title, saved, test) -> str:
    while True:
        name = choose_device(kind, title, saved)
        if test(name) or not yes("Anderes Geraet probieren?"):
            return name


def find_pc(saved: str) -> str:
    print("\nDein PC soll fuer Jarvis denken. Dort muss Ollama im Netzwerk freigegeben sein (siehe pi/README.md).")
    while True:
        host = ask("Name oder IP-Adresse deines PCs (leer = ohne PC)", saved)
        if not host:
            return ""
        for candidate in ([host] if "." in host else [f"{host}.local", host]):
            try:
                models = httpx.get(f"http://{candidate}:11434/api/tags", timeout=4, trust_env=False).json()["models"]
            except Exception:
                continue
            if not any(m["name"] == PC_MODEL for m in models):
                print(f"PC gefunden, aber {PC_MODEL} fehlt dort. Auf dem PC eingeben: ollama pull {PC_MODEL}")
            else:
                print("PC gefunden, alles bereit.")
            return candidate
        print("Keine Verbindung. Ist der PC an und Ollama im Netzwerk freigegeben?")
        if not yes("Nochmal versuchen?"):
            return host


def local_model() -> str:
    """Modell passend zum Arbeitsspeicher."""
    gigabytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    return "gemma3:4b" if gigabytes > 7 else "gemma3:1b"


def main():
    config = {"tts_provider": "edge", "tts_voice": "de-DE-FlorianMultilingualNeural"}
    if os.path.exists(TARGET):
        with open(TARGET, encoding="utf-8-sig") as f:
            config.update(json.load(f))

    print("\n=== Jarvis auf dem Pi einrichten ===  (Enter uebernimmt den Wert in Klammern)\n")
    config["user_name"] = ask("Dein Vorname", config.get("user_name", "")) or "der Nutzer"
    config["user_address"] = ask("Wie soll Jarvis dich anreden", config.get("user_address") or "Sir")
    config["city"] = ask("Deine Stadt (fuers Wetter)", config.get("city") or "Berlin")
    config["lautsprecher"] = pick("output", "Lautsprecher", config.get("lautsprecher", ""), test_speaker)
    config["mikrofon"] = pick("input", "Mikrofon", config.get("mikrofon", ""), test_microphone)

    brains = []
    config["pc"] = find_pc(config.get("pc", ""))
    if config["pc"]:
        brains.append({"url": f"http://{config['pc']}:11434", "model": PC_MODEL})
    print("\nIst der PC aus, kann ein kleineres Modell auf dem Pi einspringen (langsamer, einige GB Speicher).")
    if yes("Auf dem Pi installieren?") or not brains:
        model = local_model()
        try:
            if subprocess.run(["which", "ollama"], capture_output=True).returncode:
                subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True)
            subprocess.run(["ollama", "pull", model], check=True)
            brains.append({"url": "http://127.0.0.1:11434", "model": model})
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("Das hat nicht geklappt. installieren.sh kannst du jederzeit erneut starten.")
    if not brains:
        sys.exit("Ohne PC und ohne Modell auf dem Pi kann Jarvis nicht denken.")
    config["brains"] = brains

    with open(TARGET, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print("\nGespeichert.")


if __name__ == "__main__":
    main()
