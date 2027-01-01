"""Jarvis als eigenes Fenster statt als Browser-Tab. Fenster zu = Jarvis aus."""

import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

ROOT = os.path.dirname(os.path.abspath(__file__))


def is_running(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_browser() -> str | None:
    """Chrome suchen, sonst Edge (auf jedem Windows vorhanden)."""
    bases = [os.environ.get(v) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    for program in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
        for base in filter(None, bases):
            path = os.path.join(base, program)
            if os.path.exists(path):
                return path
    return shutil.which("google-chrome") or shutil.which("chromium")


def open_window(url: str):
    browser = find_browser()
    if not browser:
        webbrowser.open(url)
        return None
    return subprocess.Popen([
        browser,
        f"--app={url}",
        # Eigenes Profil: Ton ohne Klick, und das Programmende ist erkennbar
        f"--user-data-dir={os.path.join(ROOT, '.fenster')}",
        "--autoplay-policy=no-user-gesture-required",
        "--no-first-run",
        "--no-default-browser-check",
        "--window-size=1180,800",
    ])


def photograph(path: str, width: int = 1280, height: int = 1800) -> bytes:
    """Webseite von der Festplatte unsichtbar oeffnen und als Bild zurueckgeben."""
    browser = find_browser()
    if not browser:
        raise OSError("Kein Chrome oder Edge gefunden.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        target, url = os.path.join(empty, "bild.png"), Path(path).as_uri()
        if width < 600:  # so schmal macht Chrome kein Fenster, darum steckt die Seite in einem Rahmen
            frame = Path(empty, "handy.html")
            frame.write_text(f'<body style="margin:0;background:#888"><iframe src="{url}" style="border:0;width:{width}px;height:{height}px"></iframe>', encoding="utf-8")
            url, width = frame.as_uri(), 600
        subprocess.run([browser, "--headless=new", "--hide-scrollbars", "--mute-audio", "--no-first-run", f"--user-data-dir={os.path.join(empty, 'profil')}",
                        f"--window-size={width},{height}", "--virtual-time-budget=4000", f"--screenshot={target}", url],
                       capture_output=True, timeout=40)
        if not os.path.exists(target):
            raise OSError("Die Webseite liess sich nicht ansehen.")
        return Path(target).read_bytes()


def open_when_ready(server, url: str):
    """Fenster oeffnen, sobald der Server laeuft, und ihn mit dem Fenster beenden."""
    def run():
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.1)
        window = open_window(url)
        if window is None:
            return
        opened = time.monotonic()
        window.wait()
        # Sofortiges Ende heisst: ein vorhandenes Fenster hat uebernommen
        if time.monotonic() - opened > 5:
            server.should_exit = True

    threading.Thread(target=run, daemon=True).start()
