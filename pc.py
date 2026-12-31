"""Jarvis - Zugriff auf den Windows-PC: Programme, Dateien, Lautstaerke, Fenster, Zustand.

Bewusst nicht enthalten: Dateien loeschen. Freie Befehle nur ueber run_approved(), das werkzeuge.py
ausschliesslich nach einer Freigabe durch den Nutzer aufruft.
"""

import ctypes
import difflib
import json
import errno
import os
import re
import shutil
import subprocess
import sys
import time

import psutil

WINDOWS = sys.platform == "win32"
KEYS = {"lauter": 0xAF, "leiser": 0xAE, "stumm": 0xAD, "weiter": 0xB0, "zurueck": 0xB1, "pause": 0xB3}


# ---------- Hilfen ----------
def powershell(script: str, timeout: float = 15, **values) -> str:
    """Festes Skript ausfuehren. Werte kommen nur als Umgebungsvariablen hinein, nie als Text im Befehl."""
    env = {**os.environ, **{f"J_{k.upper()}": v for k, v in values.items()}}
    result = subprocess.run(
        [shutil.which("powershell") or os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script],
        env=env, capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.stdout.decode("utf-8", "replace").strip()


def run_approved(command: str) -> str:
    """Befehl des Nutzers offen im Klartext ausfuehren und die Ausgabe zurueckgeben.

    Bewusst ohne Umweg ueber Variable und ScriptBlock: Der Virenschutz soll sehen, was wirklich laeuft."""
    return powershell("try { & {\n" + command + "\n} 2>&1 | Out-String -Width 200 } catch { \"Fehler: $_\" }", 300)


def press(*codes: int, times: int = 1):
    """Taste oder Tastenkombination druecken."""
    for _ in range(times):
        for code in codes:
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        for code in reversed(codes):
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)


def start(path: str):
    """Datei, Ordner oder Adresse so oeffnen wie mit einem Doppelklick."""
    if WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def outlook() -> str | None:
    """Das installierte Outlook (klassisch). Bei .eml und .ics fragt Windows sonst oft nur "App auswaehlen"."""
    if not WINDOWS:
        return None
    import winreg
    try:
        path = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\OUTLOOK.EXE").strip('"')
        return path if os.path.exists(path) else None
    except OSError:
        return None


def open_draft(path: str):
    """E-Mail-Entwurf (.eml) oder Termin (.ics) im Mailprogramm oeffnen."""
    if program := outlook():
        subprocess.Popen([program, "/eml" if path.lower().endswith(".eml") else "/ical", path])
    else:
        start(path)


def simple(text: str) -> str:
    """Zum Vergleichen: klein, ohne Leerzeichen und Sonderzeichen."""
    return re.sub(r"[^a-z0-9äöüß]", "", text.lower())


# ---------- Ordner ----------
FOLDER_KEYS = {
    "Desktop": "Desktop", "Dokumente": "Personal", "Bilder": "My Pictures", "Musik": "My Music", "Videos": "My Video",
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
}
FOLDER_NAMES = {"desktop": "Desktop", "schreibtisch": "Desktop", "dokumente": "Dokumente", "eigene dateien": "Dokumente",
                "bilder": "Bilder", "fotos": "Bilder", "musik": "Musik", "videos": "Videos", "downloads": "Downloads", "download": "Downloads"}
ENGLISH = {"Dokumente": "Documents", "Bilder": "Pictures", "Musik": "Music"}


def folder(name: str) -> str:
    """Echter Ort eines Standardordners, auch wenn OneDrive ihn verschoben hat."""
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                return os.path.expandvars(winreg.QueryValueEx(key, FOLDER_KEYS[name])[0])
        except OSError:
            pass
    return os.path.join(os.path.expanduser("~"), ENGLISH.get(name, name))


def work_folder() -> str:
    """Hier landet alles, was Jarvis erstellt."""
    path = os.path.join(folder("Dokumente"), "Jarvis")
    os.makedirs(path, exist_ok=True)
    return path


def new_path(title: str, ending: str, where: str | None = None) -> str:
    """Freier Dateiname. Vorhandenes wird nie ueberschrieben."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip(" .")[:60] or "Ohne Titel"
    base = os.path.join(where or work_folder(), clean)
    path, number = base + ending, 2
    while os.path.exists(path):
        path, number = f"{base} {number}{ending}", number + 1
    return path


# ---------- Programme ----------
ALIASES = {"taschenrechner": "rechner", "notepad": "editor", "texteditor": "editor", "dateien": "explorer", "dateiexplorer": "explorer",
           "browser": "googlechrome", "chrome": "googlechrome", "internet": "googlechrome", "edge": "microsoftedge",
           "vscode": "visualstudiocode", "systemeinstellungen": "einstellungen", "kommandozeile": "eingabeaufforderung",
           "cmd": "eingabeaufforderung", "teams": "microsoftteams", "store": "microsoftstore"}
# Funktionieren auch, wenn das Startmenue sie anders nennt
BUILT_IN = {"rechner": "calc.exe", "editor": "notepad.exe", "explorer": "explorer.exe", "einstellungen": "ms-settings:",
            "paint": "mspaint.exe", "taskmanager": "taskmgr.exe", "eingabeaufforderung": "cmd.exe", "papierkorb": "shell:RecycleBinFolder"}
_apps: list[dict] = []


def shortcuts() -> list[dict]:
    """Verknuepfungen vom Desktop und aus dem Startmenue, z. B. Spiele. Klappt auch ohne PowerShell."""
    data, public = os.environ.get("APPDATA", ""), os.environ.get("PUBLIC", "")
    menu = os.path.join("Microsoft", "Windows", "Start Menu", "Programs")
    places = [folder("Desktop"), public and os.path.join(public, "Desktop"), data and os.path.join(data, menu),
              os.environ.get("PROGRAMDATA") and os.path.join(os.environ["PROGRAMDATA"], menu)]
    found = []
    for place in filter(None, places):
        for path, dirs, files in os.walk(place):
            if path.count(os.sep) - place.count(os.sep) >= 3:
                dirs.clear()
            found += [{"Name": os.path.splitext(f)[0], "Path": os.path.join(path, f)} for f in files if f.lower().endswith((".lnk", ".url", ".appref-ms"))]
    return found


def load_apps(fresh: bool = False) -> list[dict]:
    """Alle Programme: Startmenue, Microsoft Store und Desktop-Symbole."""
    global _apps
    if WINDOWS and (fresh or not _apps):
        listed = []
        try:
            found = json.loads(powershell("Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress", 30) or "[]")
            listed = [a for a in (found if isinstance(found, list) else [found]) if a.get("Name") and a.get("AppID")]
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            print(f"  Programmliste: {type(e).__name__}: {e}", flush=True)
        known = {simple(a["Name"]) for a in listed}
        extra = {simple(a["Name"]): a for a in reversed(shortcuts()) if simple(a["Name"]) not in known}
        _apps = listed + list(extra.values())
        print(f"  Programme gefunden: {len(_apps)}", flush=True)
    return _apps


def find_app(name: str, apps: list[dict]) -> dict | None:
    wanted = simple(name)
    wanted = ALIASES.get(wanted, wanted)
    if len(wanted) < 2:
        return None
    named = [(simple(a["Name"]), a) for a in apps]
    named = [(n, a) for n, a in named if n and not re.search(r"uninstall|deinstall|readme|hilfe$", n)]
    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted), lambda n: len(wanted) > 3 and wanted in n):
        if hits := [(n, a) for n, a in named if test(n)]:
            return min(hits, key=lambda h: len(h[0]))[1]
    close = difflib.get_close_matches(wanted, [n for n, _ in named], 1, 0.82)
    return next((a for n, a in named if close and n == close[0]), None)


def open_app(name: str) -> str | None:
    """Programm starten. Liefert den gefundenen Namen oder None."""
    key = ALIASES.get(simple(name), simple(name))
    app = find_app(name, load_apps())
    if not app and WINDOWS and key not in BUILT_IN:
        app = find_app(name, load_apps(fresh=True))  # vielleicht gerade erst installiert
    if app and app.get("Path"):
        start(app["Path"])
        return app["Name"]
    if app:
        subprocess.Popen([os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "explorer.exe"), "shell:AppsFolder\\" + app["AppID"]])
        return app["Name"]
    if WINDOWS and key in BUILT_IN:
        start(BUILT_IN[key])
        return name
    return None


def close_app(name: str) -> int:
    """Fenster hoeflich schliessen: das Programm fragt selbst nach, ob gespeichert werden soll."""
    wanted = re.sub(r"[\[\]*?`]", "", name).strip()
    wanted = {"chrome": "chrome", "google chrome": "chrome", "browser": "chrome", "word": "winword", "powerpoint": "powerpnt",
              "explorer": "explorer", "edge": "msedge", "rechner": "Rechner"}.get(wanted.lower(), wanted)
    if len(wanted) < 3:
        return 0
    count = powershell(
        "$n=0; Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -notlike 'Jarvis*' -and "
        "($_.ProcessName -like \"*$env:J_NAME*\" -or $_.MainWindowTitle -like \"*$env:J_NAME*\") } | "
        "ForEach-Object { if ($_.CloseMainWindow()) { $n++ } }; $n", name=wanted)
    return int(count) if count.isdigit() else 0


# ---------- Dateien ----------
def recycle(path: str):
    """In den Papierkorb legen, ueber die Windows-Funktion dafuer. Von dort laesst es sich wiederherstellen."""
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort),
                    ("aborted", wintypes.BOOL), ("mappings", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]
    names = ctypes.create_unicode_buffer(path + "\0")  # Liste, die mit zwei Nullen endet
    # Loeschen (3) mit Papierkorb (0x40), ohne Fenster (0x4, 0x10, 0x400). 0x4000: lieber abbrechen als endgueltig loeschen
    job = Operation(None, 3, ctypes.cast(names, wintypes.LPCWSTR), None, 0x40 | 0x4 | 0x10 | 0x400 | 0x4000, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(job))
    if code or job.aborted or os.path.exists(path):
        raise ValueError(f"{os.path.basename(path)} liess sich nicht in den Papierkorb legen. Ist es noch geoeffnet?")


def find_files(name: str, limit: int = 5, seconds: float = 3) -> list[str]:
    """In den eigenen Ordnern nach Dateien und Ordnern suchen."""
    words = [w for w in re.split(r"[\s_.\-]+", name.lower()) if w]
    if not words or len("".join(words)) < 2:
        return []
    end, hits = time.monotonic() + seconds, {}
    for root in dict.fromkeys(folder(n) for n in ("Desktop", "Dokumente", "Downloads", "Bilder", "Musik", "Videos")):
        for path, dirs, files in os.walk(root):
            if time.monotonic() > end:
                break
            dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__", "AppData")]
            for entry in files + dirs:
                if not entry.startswith(("~$", ".")) and all(w in entry.lower() for w in words):
                    full = os.path.join(path, entry)
                    try:
                        hits[full] = (len(simple(entry)) - len(simple(name)), -os.path.getmtime(full))
                    except OSError:
                        pass
    return sorted(hits, key=hits.get)[:limit]


def listing(name: str = "Desktop") -> tuple[list[str], list[str]]:
    """Ordner und Dateien, ohne Endungen von Verknuepfungen."""
    root = folder(name)
    entries = sorted((e for e in os.scandir(root) if not e.name.startswith((".", "~$")) and e.name.lower() != "desktop.ini"),
                     key=lambda e: e.name.lower())
    return [e.name for e in entries if e.is_dir()], [re.sub(r"\.(lnk|url)$", "", e.name) for e in entries if e.is_file()]


GROUPS = {
    "Bilder": ".jpg .jpeg .png .gif .webp .bmp .heic .svg", "Videos": ".mp4 .mov .mkv .avi .webm", "Musik": ".mp3 .wav .m4a .flac .ogg",
    "Dokumente": ".pdf .docx .doc .odt .txt .rtf .md .xlsx .xls .csv .pptx .ppt", "Archive": ".zip .rar .7z", "Installer": ".exe .msi",
}


def tidy(name: str) -> list[tuple[str, str]]:
    """Lose Dateien nach Art in Unterordner verschieben. Verknuepfungen und Ordner bleiben liegen."""
    root, moves = folder(name), []
    endings = {e: group for group, text in GROUPS.items() for e in text.split()}
    for entry in list(os.scandir(root)):
        group = endings.get(os.path.splitext(entry.name)[1].lower())
        if not entry.is_file() or not group or entry.name.startswith(("~$", ".")):
            continue
        target_folder = os.path.join(root, "Sortiert", group)
        os.makedirs(target_folder, exist_ok=True)
        stem, ending = os.path.splitext(entry.name)
        target = new_path(stem, ending, target_folder)
        try:
            shutil.move(entry.path, target)
            moves.append((entry.path, target))
        except OSError as e:  # z. B. gerade geoeffnet
            print(f"  Bleibt liegen: {entry.name} ({e})", flush=True)
    return moves


def undo(moves: list[tuple[str, str]]) -> int:
    count = 0
    for old, new in moves:
        if os.path.exists(new) and not os.path.exists(old):
            shutil.move(new, old)
            count += 1
    return count


def relocate(path: str, target: str, copy: bool = False):
    """Verschieben, umbenennen oder kopieren. Vorhandenes wird nie ueberschrieben."""
    if os.path.exists(target):
        raise ValueError("Am Ziel gibt es schon etwas mit diesem Namen.")
    if copy:
        (shutil.copytree if os.path.isdir(path) else shutil.copy2)(path, target)
        return
    # Nicht shutil.move: das kopiert bei offenen Dateien und laesst dann beides oder einen halben Ordner zurueck
    busy = ValueError(f"{os.path.basename(path)} ist noch in einem Programm geoeffnet oder gesperrt. Es wurde nichts verschoben, der Nutzer muss es erst schliessen.")
    try:
        os.rename(path, target)
    except PermissionError:
        raise busy from None
    except OSError as error:
        if getattr(error, "winerror", None) != 17 and error.errno != errno.EXDEV:
            raise
        if os.path.isdir(path):  # anderes Laufwerk
            raise ValueError("Ganze Ordner kann ich auf ein anderes Laufwerk nur kopieren.") from None
        shutil.copy2(path, target)
        try:
            os.remove(path)
        except OSError:
            os.remove(target)  # nur die eben angelegte Kopie
            raise busy from None


def to_pdf(path: str, target: str):
    """Mit dem installierten Word, Excel oder PowerPoint als PDF speichern. Das Original bleibt unveraendert."""
    ending = os.path.splitext(path)[1].lower()
    if ending in (".docx", ".doc", ".rtf"):
        script = ("$a=New-Object -ComObject Word.Application; $a.DisplayAlerts=0; $a.AutomationSecurity=3;"
                  "try { $d=$a.Documents.Open($env:J_VON,$false,$true); $d.ExportAsFixedFormat($env:J_NACH,17); $d.Close(0) } finally { $a.Quit(0) }")
    elif ending in (".xlsx", ".xls"):
        script = ("$a=New-Object -ComObject Excel.Application; $a.DisplayAlerts=$false; $a.AutomationSecurity=3;"
                  "try { $d=$a.Workbooks.Open($env:J_VON,0,$true); $d.ExportAsFixedFormat(0,$env:J_NACH); $d.Close($false) } finally { $a.Quit() }")
    elif ending in (".pptx", ".ppt"):
        # PowerPoint laeuft nur einmal: nicht beenden, wenn der Nutzer selbst etwas offen hat
        script = ("$a=New-Object -ComObject PowerPoint.Application; $a.AutomationSecurity=3; $vorher=$a.Presentations.Count;"
                  "try { $d=$a.Presentations.Open($env:J_VON,-1,0,0); $d.SaveAs($env:J_NACH,32); $d.Close() } finally { if ($vorher -eq 0) { $a.Quit() } }")
    else:
        raise ValueError("Als PDF speichern geht mit Word, Excel und PowerPoint.")
    powershell(script, 120, von=path, nach=target)
    if not os.path.exists(target):
        raise ValueError("Das PDF ist nicht entstanden. Ist Microsoft Office installiert und die Datei nicht gesperrt?")


SETTINGS = {"bildschirm": "display", "ton": "sound", "bluetooth": "bluetooth", "wlan": "network-wifi", "drucker": "printers", "maus": "mousetouchpad",
            "hintergrund": "personalization-background", "farben": "colors", "akku": "batterysaver", "speicher": "storagesense", "updates": "windowsupdate",
            "apps": "appsfeatures", "standard_apps": "defaultapps", "autostart": "startupapps", "mikrofon": "privacy-microphone",
            "benachrichtigungen": "notifications", "nachtmodus": "nightlight", "datum": "dateandtime", "alle": ""}


# ---------- Bedienung ----------
def volume(percent: int):
    """Ein Tastendruck sind zwei Prozent: erst ganz herunter, dann auf den Wunschwert."""
    press(KEYS["leiser"], times=50)
    press(KEYS["lauter"], times=max(0, min(100, percent)) // 2)


def show_desktop():
    press(0x5B, 0x44)  # Windows + D


def lock():
    ctypes.windll.user32.LockWorkStation()


def power(kind: str):
    """Mit zehn Sekunden Vorlauf, damit offene Programme noch speichern koennen."""
    subprocess.Popen(["shutdown", "/r" if kind == "neustart" else "/s", "/t", "10"])


def screenshot() -> str:
    from PIL import ImageGrab
    path = new_path(time.strftime("Bildschirmfoto %Y-%m-%d %H-%M-%S"), ".png")
    ImageGrab.grab().save(path)
    return path


def clipboard() -> str:
    return powershell("Get-Clipboard -Raw", 6)


def status() -> dict:
    disk = psutil.disk_usage(os.path.expanduser("~"))
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return {
        "Prozessor": f"{psutil.cpu_percent(0.4):.0f} %",
        "Arbeitsspeicher": f"{psutil.virtual_memory().percent:.0f} % von {psutil.virtual_memory().total / 1024**3:.0f} GB",
        "Festplatte": f"{disk.free / 1024**3:.0f} GB frei von {disk.total / 1024**3:.0f} GB",
        **({"Akku": f"{battery.percent:.0f} %{', laedt' if battery.power_plugged else ''}"} if battery else {}),
    }
