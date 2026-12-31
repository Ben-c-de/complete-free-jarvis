"""Jarvis - Apps bedienen: Fenster finden, ansehen, klicken, tippen, scrollen (Windows).

Arbeitet immer nur in dem einen Fenster, das der Nutzer freigegeben hat (siehe werkzeuge.py).
"""

import ctypes
import io
import os
import re
import sys
import time

import psutil

WINDOWS = sys.platform == "win32"
# Hier koennte ein Klick Befehle ausfuehren, Passwoerter zeigen oder Freigaben umgehen
BLOCKED = {"cmd.exe", "powershell.exe", "pwsh.exe", "powershell_ise.exe", "windowsterminal.exe", "openconsole.exe", "conhost.exe", "wsl.exe", "bash.exe",
           "regedit.exe", "mmc.exe", "taskmgr.exe", "explorer.exe", "consent.exe", "credentialuibroker.exe", "securityhealthhost.exe",
           "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe"}
HOST = "applicationframehost.exe"  # gemeinsamer Rahmen der Store-Apps, sagt nicht, welche App es ist
# Hier schickt Enter etwas ab: immer nachfragen, egal was das Modell meint
MESSENGERS = re.compile(r"whatsapp|telegram|signal|discord|slack|teams|outlook|olk|thunderbird|skype|hxoutlook")
KEYS = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "leertaste": 0x20, "rueck": 0x08, "entf": 0x2E, "hoch": 0x26, "runter": 0x28, "links": 0x25, "rechts": 0x27,
        "pos1": 0x24, "ende": 0x23, "bildhoch": 0x21, "bildrunter": 0x22, "strg": 0x11, "alt": 0x12, "umschalt": 0x10,
        **{f"f{i}": 0x6F + i for i in range(1, 13)}, **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
EXTENDED = {0x2E, 0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22}

if WINDOWS:
    from ctypes import wintypes
    user32, dwm = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("dwmapi")
    try:  # sonst stimmen Bild und Klickpunkt bei vergroesserter Anzeige nicht ueberein
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user32.SetProcessDPIAware()
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [PROC, wintypes.LPARAM]
    user32.EnumChildWindows.argtypes = [wintypes.HWND, PROC, wintypes.LPARAM]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    for name, arguments, result in (
            ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL), ("IsWindow", [wintypes.HWND], wintypes.BOOL), ("IsIconic", [wintypes.HWND], wintypes.BOOL),
            ("GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int), ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL), ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
            ("GetForegroundWindow", [], wintypes.HWND), ("GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            ("SetCursorPos", [ctypes.c_int, ctypes.c_int], wintypes.BOOL), ("WindowFromPoint", [wintypes.POINT], wintypes.HWND), ("GetAncestor", [wintypes.HWND, wintypes.UINT], wintypes.HWND)):
        function = getattr(user32, name)
        function.argtypes, function.restype = arguments, result
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

    class KeyInput(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class MouseInput(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class Either(ctypes.Union):
        _fields_ = [("ki", KeyInput), ("mi", MouseInput)]

    class Input(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", Either)]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]


def windows() -> list[dict]:
    """Alle sichtbaren Fenster mit Titel, das vorderste zuerst."""
    found = []
    if not WINDOWS:
        return found

    @PROC
    def look(handle, _):
        length = user32.GetWindowTextLengthW(handle)
        hidden = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(handle, 14, ctypes.byref(hidden), 4)  # Store-Apps im Hintergrund
        if user32.IsWindowVisible(handle) and length and not hidden.value:
            text = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, text, length + 1)
            if text.value != "Program Manager":
                found.append({"id": handle, "title": text.value, "program": program_of(handle)})
        return True
    user32.EnumWindows(look, 0)
    return found


def program_of(handle) -> str:
    """Programm hinter einem Fenster. Store-Apps stecken in einem gemeinsamen Rahmen (HOST): dann zaehlt die App darin,
    sonst gaelte die Freigabe fuer den Rechner auch fuer die Windows-Einstellungen."""
    name = process_name(handle)
    if name != HOST:
        return name
    inside = []

    @PROC
    def look(child, _):
        kind = ctypes.create_unicode_buffer(100)
        user32.GetClassNameW(child, kind, 100)
        if kind.value == "Windows.UI.Core.CoreWindow":
            inside.append(process_name(child))
        return True
    user32.EnumChildWindows(handle, look, 0)
    return next((n for n in inside if n and n != HOST), HOST)


def process_name(handle) -> str:
    number = wintypes.DWORD()
    user32.GetWindowThreadProcessId(handle, ctypes.byref(number))
    try:
        return psutil.Process(number.value).name().lower()
    except (psutil.Error, ValueError):
        return ""


def identify(window: dict) -> dict:
    """Minimierte Store-Apps verraten nicht, wer sie sind: erst wiederherstellen, dann noch einmal nachsehen."""
    if window["program"] != HOST:
        return window
    user32.ShowWindow(window["id"], 9)
    for _ in range(15):
        if (name := program_of(window["id"])) != HOST:
            return {**window, "program": name}
        time.sleep(.2)
    return window


def allowed(window: dict) -> bool:
    return window["program"] not in ("", HOST) and window["program"] not in BLOCKED and not window["title"].startswith("Jarvis")


def find(name: str, among: list[dict]) -> dict | None:
    """Fenster nach Titel oder Programmname."""
    wanted = re.sub(r"[^a-z0-9äöüß]", "", name.lower())
    wanted = {"word": "winword", "powerpoint": "powerpnt", "edge": "msedge", "editor": "notepad", "googlechrome": "chrome"}.get(wanted, wanted)
    if len(wanted) < 2:
        return None
    clean = lambda text: re.sub(r"[^a-z0-9äöüß]", "", text.lower())
    for test in (lambda w: clean(w["program"].removesuffix(".exe")) == wanted, lambda w: wanted in clean(w["program"]), lambda w: wanted in clean(w["title"])):
        if hit := next((w for w in among if test(w)), None):
            return hit
    return None


def activate(window: dict) -> bool:
    """Fenster nach vorn holen."""
    handle = window["id"]
    if not user32.IsWindow(handle):
        return False
    if user32.IsIconic(handle):
        user32.ShowWindow(handle, 9)
    for _ in range(4):
        if user32.GetForegroundWindow() == handle:
            return True
        send_keys([0x12])  # Windows erlaubt den Wechsel nur direkt nach einer Eingabe
        user32.SetForegroundWindow(handle)
        time.sleep(.15)
    return user32.GetForegroundWindow() == handle


def arrange(window: dict, how: str) -> bool:
    """Fenster minimieren, maximieren oder wiederherstellen. Geht auch bei Jarvis selbst, denn es wird nichts bedient."""
    user32.ShowWindow(window["id"], {"minimieren": 6, "maximieren": 3, "wiederherstellen": 9}[how])
    time.sleep(.3)
    return bool(user32.IsIconic(window["id"])) == (how == "minimieren")


def title_of(handle) -> str:
    text = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(handle, text, 300)
    return text.value


def belongs(handle, window: dict) -> bool:
    """Fenster oder Dialog desselben Programms, aber nie Jarvis selbst: der laeuft auch in Chrome, dort sind die Ja-Knoepfe."""
    return bool(handle) and program_of(handle) == window["program"] and not title_of(handle).startswith("Jarvis")


def in_front(window: dict) -> bool:
    return belongs(user32.GetForegroundWindow(), window)


def aim(window: dict, view: dict, x: float, y: float):
    """Maus hinsetzen, aber nur, wenn dort wirklich die freigegebene App liegt."""
    px, py = to_screen(view, x, y)
    if not belongs(user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(px, py)), 2), window):
        raise OSError("An dieser Stelle liegt ein anderes Fenster darueber.")
    user32.SetCursorPos(px, py)
    time.sleep(.06)


def look(window: dict) -> tuple[bytes, dict]:
    """Bild des Fensters und die Angaben, um Bildpunkte in Bildschirmpunkte umzurechnen."""
    from PIL import ImageGrab
    front = user32.GetForegroundWindow()
    handle = front if belongs(front, window) else window["id"]
    box = wintypes.RECT()
    if dwm.DwmGetWindowAttribute(handle, 9, ctypes.byref(box), ctypes.sizeof(box)):
        user32.GetWindowRect(handle, ctypes.byref(box))
    image = ImageGrab.grab((box.left, box.top, box.right, box.bottom), all_screens=True).convert("RGB")
    width = image.width
    image.thumbnail((1400, 1400))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82)
    return out.getvalue(), {"left": box.left, "top": box.top, "scale": width / image.width, "width": image.width, "height": image.height}


def to_screen(view: dict, x: float, y: float) -> tuple[int, int]:
    if not (0 <= x < view["width"] and 0 <= y < view["height"]):
        raise ValueError(f"Der Punkt liegt ausserhalb des Bildes ({view['width']} x {view['height']}).")
    return round(view["left"] + x * view["scale"]), round(view["top"] + y * view["scale"])


def _send(items: list):
    data = (Input * len(items))(*items)
    if user32.SendInput(len(items), data, ctypes.sizeof(Input)) != len(items):
        raise OSError("Windows hat die Eingabe blockiert. Laeuft das Programm als Administrator?")


def send_keys(codes: list[int]):
    """Tasten zusammen druecken und wieder loslassen."""
    flag = lambda c: 1 if c in EXTENDED else 0
    _send([Input(1, Either(ki=KeyInput(c, 0, flag(c), 0, 0))) for c in codes] + [Input(1, Either(ki=KeyInput(c, 0, flag(c) | 2, 0, 0))) for c in reversed(codes)])


def parse_keys(text: str) -> list[int]:
    """"strg+s" in Tastencodes. Die Windows-Taste gibt es absichtlich nicht."""
    names = {"ctrl": "strg", "control": "strg", "shift": "umschalt", "escape": "esc", "return": "enter", "space": "leertaste", "backspace": "rueck", "rück": "rueck",
             "delete": "entf", "up": "hoch", "down": "runter", "left": "links", "right": "rechts", "home": "pos1", "end": "ende", "pageup": "bildhoch", "pagedown": "bildrunter"}
    parts = [names.get(p, p) for p in re.split(r"\s*\+\s*", text.strip().lower())]
    if unknown := [p for p in parts if p not in KEYS]:
        raise ValueError(f"Unbekannte Taste: {', '.join(unknown)}")
    return [KEYS[p] for p in parts]


def click(window: dict, view: dict, x: float, y: float, kind: str = "klick"):
    aim(window, view, x, y)
    down, up = (0x8, 0x10) if kind == "rechtsklick" else (0x2, 0x4)
    for _ in range(2 if kind == "doppelklick" else 1):
        _send([Input(0, Either(mi=MouseInput(0, 0, 0, flag, 0, 0))) for flag in (down, up)])
        time.sleep(.05)


def scroll(window: dict, view: dict, x: float, y: float, steps: int):
    aim(window, view, x, y)
    _send([Input(0, Either(mi=MouseInput(0, 0, ctypes.c_uint32(-120 * max(-20, min(20, steps))).value, 0x800, 0, 0)))])


def write(text: str):
    """Text tippen. Zeilenumbrueche als Umschalt+Enter: so wird in Chats nichts versehentlich abgeschickt."""
    for number, line in enumerate(text.replace("\r", "").split("\n")):
        if number:
            send_keys([0x10, 0x0D])
        raw = line.encode("utf-16-le")
        for i in range(0, len(raw), 2):
            unit = int.from_bytes(raw[i:i + 2], "little")
            _send([Input(1, Either(ki=KeyInput(0, unit, flag, 0, 0))) for flag in (4, 6)])
            time.sleep(.004)
