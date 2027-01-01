"""
Jarvis - spielt gerade ein anderes Programm Ton ab, zum Beispiel ein Video?

Dann kommt am Mikrofon viel an, das nicht fuer Jarvis gedacht ist. Gelesen wird nur der Pegel je Programm
aus dem Lautstaerkemixer von Windows, kein Ton.
"""

import ctypes
import os
import sys
import uuid

import psutil

WINDOW = os.path.normcase(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".fenster"))
QUIET = .005
_own: dict[tuple, bool] = {}


def _id(text: str):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(thing, number: int, *arguments):
    """Funktion Nummer number einer Windows-Schnittstelle (COM) aufrufen."""
    table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    kinds = [type(a) if isinstance(a, ctypes._SimpleCData) else ctypes.c_void_p for a in arguments]
    result = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[number])(thing, *arguments)
    if result < 0:
        raise OSError(f"Windows-Fehler {result & 0xFFFFFFFF:#x}")


def is_own(pid: int) -> bool:
    """Gehoert dieser Prozess zu Jarvis' eigenem Fenster? Ein YouTube-Video in Chrome gehoert nicht dazu."""
    try:
        process = psutil.Process(pid)
        key = pid, process.create_time()
        if key not in _own:
            family = [process, *process.parents()]
            _own[key] = pid == os.getpid() or any(WINDOW in os.path.normcase(" ".join(p.cmdline())) for p in family if p.name().lower() in ("chrome.exe", "msedge.exe"))
        return _own[key]
    except psutil.Error:
        return False


def others() -> float:
    """Lautester Pegel (0 bis 1) aller Programme ausser Jarvis, ueber alle Ausgaenge."""
    if sys.platform != "win32":
        return 0.0
    ole = ctypes.windll.ole32
    started = ole.CoInitializeEx(None, 0) >= 0
    held = []

    def get(thing, number, *arguments):
        found = ctypes.c_void_p()
        _call(thing, number, *arguments, ctypes.byref(found))
        held.append(found)
        return found
    loudest = 0.0
    try:
        finder = ctypes.c_void_p()
        if ole.CoCreateInstance(_id("bcde0395-e52f-467c-8e3d-c4579291692e"), None, 23, _id("a95664d2-9614-4f35-a746-de8db63617e6"), ctypes.byref(finder)) < 0:
            return 0.0
        held.append(finder)
        devices, count = get(finder, 3, ctypes.c_int(0), ctypes.c_ulong(1)), ctypes.c_uint()
        _call(devices, 3, ctypes.byref(count))
        for i in range(count.value):
            try:
                manager = get(get(devices, 4, ctypes.c_uint(i)), 3, _id("77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f"), ctypes.c_ulong(23), None)
                sessions, many = get(manager, 5), ctypes.c_int()
                _call(sessions, 3, ctypes.byref(many))
                for k in range(many.value):
                    session, peak, pid = get(sessions, 4, ctypes.c_int(k)), ctypes.c_float(), ctypes.c_ulong()
                    _call(get(session, 0, _id("c02216f6-8c67-4b5b-9d00-d008e73e0064")), 3, ctypes.byref(peak))
                    if peak.value > max(loudest, QUIET):
                        _call(get(session, 0, _id("bfb7ff88-7239-4fc9-8fa2-07c950be9c6d")), 14, ctypes.byref(pid))
                        if pid.value and not is_own(pid.value):  # 0 sind die Hinweistoene von Windows
                            loudest = peak.value
            except OSError:
                continue
        return loudest
    except OSError:
        return 0.0
    finally:
        for thing in reversed(held):
            if thing:
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(thing)
        if started:
            ole.CoUninitialize()


class Watch:
    """Aus vielen Pegeln ein ruhiges An oder Aus: ein kurzer Hinweiston zaehlt nicht, eine Sprechpause im Video auch nicht."""

    def __init__(self):
        self.playing, self.loud, self.quiet = False, 0, 0

    def add(self, level: float) -> bool:
        """True, wenn sich etwas geaendert hat."""
        self.loud, self.quiet = (self.loud + 1, 0) if level > QUIET else (0 if self.quiet else self.loud, self.quiet + 1)
        before = self.playing
        self.playing = self.quiet < 8 if before else self.loud >= 3
        return self.playing != before
