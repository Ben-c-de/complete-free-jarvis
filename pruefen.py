"""Prueft fuer 7_pruefen.bat, was auf diesem PC klappt. Schreibt nichts Persoenliches in den Bericht."""

import json
import os
import platform
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
lines = []


def check(name: str, test):
    try:
        good, info = test()
    except Exception as e:
        good, info = False, f"{type(e).__name__}: {str(e)[:200]}"
    lines.append(f"[{'OK    ' if good else 'FEHLER'}] {name}: {info}".replace(os.path.expanduser("~"), "~"))
    print(lines[-1], flush=True)


def config():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8-sig") as f:
        return json.load(f)


def brain():
    on = config().get("gehirn") == "claude"
    return on, "Claude ist eingestellt" if on else "Claude ist NICHT eingestellt. Starte 6_claude_verbinden.bat"


def claude():
    import gehirn
    if not gehirn.Claude.program():
        return False, "Claude Code ist nicht installiert. Starte 6_claude_verbinden.bat"
    return (True, "angemeldet") if gehirn.Claude.logged_in() else (False, "nicht angemeldet. Starte 6_claude_verbinden.bat")


def question():
    import asyncio
    import gehirn
    asyncio.run(gehirn.Claude().ask("Antworte nur mit: bereit", seconds=90))
    return True, "Claude antwortet"


def tools():
    """Kommen die Jarvis-Werkzeuge wirklich bei Claude an? Eigener Server auf einem Nebenport."""
    import asyncio
    import uvicorn
    import gehirn
    import server
    port = 8349

    async def ask():
        web = uvicorn.Server(uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
        running = asyncio.create_task(web.serve())
        claude = gehirn.Conversation("haiku", lambda: "Antworte kurz.", f"http://127.0.0.1:{port}/mcp", server.TOKEN, "low")
        try:
            while not web.started and not running.done():
                await asyncio.sleep(.1)
            async for _ in claude.stream("Antworte nur mit: bereit"):
                pass
            return claude.tools or 0
        finally:
            await claude.close()
            web.should_exit = True
            await running
    count = asyncio.run(asyncio.wait_for(ask(), 90))
    return count > 0, f"{count} Werkzeuge kommen bei Claude an" if count else "Claude sieht keine Werkzeuge. Oft blockiert ein Virenscanner die Verbindung"


def apps():
    import pc
    found = pc.load_apps()
    return len(found) > 10, f"{len(found)} gefunden, davon {sum(1 for a in found if a.get('Path'))} ueber Verknuepfungen"


def control():
    """Rechner oeffnen, Fenster finden, ansehen."""
    import time
    import pc
    import steuerung
    if not pc.open_app("Rechner"):
        return False, "Der Rechner laesst sich nicht oeffnen"
    for _ in range(15):
        time.sleep(.6)
        window = next((w for w in steuerung.windows() if w["title"].lower() in ("rechner", "calculator")), None)
        if window:
            break
    else:
        return False, "Rechner gestartet, aber kein Fenster gefunden"
    front = steuerung.activate(window)
    _, view = steuerung.look(window)
    if front:
        steuerung.write("7*6")
    return front, f"Rechner geoeffnet, Bild {view['width']} x {view['height']}, " + ("im Rechner muesste jetzt 7 x 6 stehen" if front else "Fenster kommt nicht nach vorn")


def stop_word():
    import stoppwort
    return bool(stoppwort.load()), "bereit" if stoppwort.load() else "nicht eingerichtet. Starte 3_aktualisieren.bat"


if __name__ == "__main__":
    print("Einen Moment, gleich oeffnet sich kurz der Rechner...\n")
    check("Windows", lambda: (sys.platform == "win32", f"{platform.platform()}, Python {platform.python_version()}"))
    check("Version mit App-Steuerung", lambda: (os.path.exists(os.path.join(HERE, "steuerung.py")), "vorhanden"))
    check("Gehirn", brain)
    check("Claude", claude)
    check("Testfrage", question)
    check("Werkzeuge", tools)
    check("Programme", apps)
    check("Stoppwort", stop_word)
    check("App bedienen", control)
    with open(os.path.join(HERE, "pruefbericht.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\nSchick Claude ein Foto von diesem Fenster oder die Datei pruefbericht.txt aus diesem Ordner.")
