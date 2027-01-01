"""Holt die neueste Jarvis-Version von GitHub. config.json bleibt erhalten."""

import io
import os
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://github.com/Ben-c-de/complete-free-jarvis/archive/refs/heads/main.zip"


def unpack(data: bytes, target: str) -> int:
    root = os.path.realpath(target)
    count = 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            name = info.filename.partition("/")[2]  # Oberordner aus der ZIP weglassen
            if not name or info.is_dir() or name == "config.json":
                continue
            path = os.path.realpath(os.path.join(root, name))
            if not path.startswith(root + os.sep):
                raise ValueError(f"Ungueltiger Pfad: {name}")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(z.read(info))
            count += 1
    return count


def stop_running():
    """Laufendes Jarvis beenden, sonst arbeitet die alte Version im Hintergrund weiter."""
    import psutil
    for process in psutil.process_iter(["exe", "cmdline"]):
        exe, line = process.info["exe"] or "", process.info["cmdline"] or []
        if process.pid != os.getpid() and "server.py" in line and any(os.path.normcase(p).startswith(os.path.normcase(HERE)) for p in (exe, line[0])):
            try:
                process.terminate()
                print("Laufendes Jarvis beendet.")
            except psutil.Error:
                print("Bitte Jarvis selbst schliessen.")


def main():
    stop_running()
    print("Lade die neueste Version ...")
    with urllib.request.urlopen(URL, timeout=60) as resp:
        print(f"{unpack(resp.read(), HERE)} Dateien aktualisiert.")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
                    "-r", os.path.join(HERE, "requirements.txt")], check=True)
    # Eigener Schritt: klappt er nicht, ist Jarvis trotzdem aktuell
    subprocess.run([sys.executable, os.path.join(HERE, "stoppwort.py")])
    print("Fertig. Starte Jarvis neu.")


if __name__ == "__main__":
    main()
