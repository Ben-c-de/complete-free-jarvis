#!/usr/bin/env python3
"""
Jarvis - Doppelklatschen
Hoert auf zwei laute Klatscher kurz hintereinander und startet dann Jarvis.
Laeuft weiter, bis das Fenster geschlossen wird. Ist Jarvis schon offen, passiert nichts.
"""

import json
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import fenster

SCRIPT_PATH = os.path.join(HERE, "launch-session.ps1")
PORT = 8340

SAMPLE_RATE = 44100
BLOCK_SIZE = 1024
THRESHOLD = 0.15       # Lautstaerke: kleiner = empfindlicher
MIN_GAP = 0.1          # Mindestabstand zwischen den Klatschern in Sekunden
MAX_GAP = 1.2          # Hoechstabstand
COOLDOWN = 15.0        # Pause nach dem Start, bis Jarvis offen ist
RETRY = 5.0            # Pause, wenn das Mikrofon fehlt (z. B. direkt nach dem Windows-Start)


class ClapDetector:
    def __init__(self):
        self.last_loud = self.first_clap = self.quiet_until = float("-inf")

    def feed(self, volume: float, now: float) -> bool:
        """True beim zweiten Klatscher."""
        if volume <= THRESHOLD or now < self.quiet_until:
            return False
        new_clap = now - self.last_loud >= MIN_GAP  # sonst nur der Nachhall
        self.last_loud = now
        if not new_clap:
            return False
        if now - self.first_clap <= MAX_GAP:
            self.first_clap = float("-inf")
            self.quiet_until = now + COOLDOWN
            return True
        self.first_clap = now
        return False


def launch():
    """Jarvis direkt starten. Das PowerShell-Skript braucht es nur, wenn weitere Programme mitstarten und angeordnet werden."""
    root = os.path.dirname(HERE)
    with open(os.path.join(root, "config.json"), encoding="utf-8-sig") as f:
        config = json.load(f)
    if any(config.get("apps") or []) or config.get("spotify_track") or config.get("browser_url"):
        subprocess.Popen(["powershell", "-ExecutionPolicy", "Bypass", "-File", SCRIPT_PATH])
        return
    subprocess.Popen([sys.executable, "server.py", "--fenster"], cwd=root, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                     startupinfo=minimized())


def minimized():
    if sys.platform != "win32":
        return None
    info = subprocess.STARTUPINFO()
    info.dwFlags, info.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 7
    return info


def listen(sd, detector):
    """Hoeren, bis das Mikrofon ausfaellt."""
    print("Ich warte auf zweimal Klatschen. Fenster offen lassen (minimieren ist ok).", flush=True)
    with sd.InputStream(samplerate=SAMPLE_RATE, blocksize=BLOCK_SIZE, channels=1, dtype="float32") as mic:
        while True:
            data, _ = mic.read(BLOCK_SIZE)
            if not detector.feed(float(np.sqrt(np.mean(data ** 2))), time.monotonic()):
                continue
            if fenster.is_running(PORT):
                print("Geklatscht, aber Jarvis ist schon offen.", flush=True)
            else:
                print("Geklatscht! Jarvis startet.", flush=True)
                launch()


def main():
    import sounddevice as sd

    detector = ClapDetector()
    while True:
        try:
            listen(sd, detector)
        except (sd.PortAudioError, ValueError) as e:
            print(f"Kein Mikrofon bereit, ich versuche es weiter: {e}", flush=True)
            time.sleep(RETRY)
            sd._terminate()  # sonst bleibt die alte Geraeteliste gemerkt
            sd._initialize()


if __name__ == "__main__":
    main()
