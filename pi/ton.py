"""Mikrofon und Lautsprecher auf dem Pi."""

import queue
import subprocess
import threading

import numpy as np
import sounddevice as sd
import soxr

from ohren import BLOCK, RATE


def short_name(name: str) -> str:
    """Die Nummer (hw:2,0) kann sich nach jedem Neustart aendern, der Name bleibt."""
    return name.split(" (hw:")[0]


def devices(kind: str) -> list[dict]:
    return [d for d in sd.query_devices() if d[f"max_{kind}_channels"] > 0]


def find_device(name: str, kind: str):
    if not name:
        return None  # Standardgeraet
    for d in devices(kind):
        if short_name(d["name"]) == name:
            return d["index"]
    raise RuntimeError(f"Geraet nicht gefunden: {name}. Steckt es? Sonst installieren.sh erneut starten.")


def usable_rate(device, kind: str, wanted: int, channels: int) -> int:
    check = sd.check_input_settings if kind == "input" else sd.check_output_settings
    for rate in (wanted, int(sd.query_devices(device, kind)["default_samplerate"])):
        try:
            check(device=device, samplerate=rate, channels=channels, dtype="float32")
            return rate
        except sd.PortAudioError:
            continue
    raise RuntimeError(f"Das Geraet laesst sich nicht oeffnen: {sd.query_devices(device, kind)['name']}")


class Microphone:
    """Liefert Bloecke von 80 ms mit 16 kHz."""

    def __init__(self, name: str = ""):
        device = find_device(name, "input")
        rate = usable_rate(device, "input", RATE, 1)
        self.blocks: queue.Queue = queue.Queue(maxsize=400)
        self.resampler = soxr.ResampleStream(rate, RATE, 1, dtype="float32") if rate != RATE else None
        self.rest = np.zeros(0, np.float32)
        self.stream = sd.InputStream(device=device, samplerate=rate, channels=1, dtype="float32",
                                     blocksize=rate * BLOCK // RATE, callback=self._callback)
        self.stream.start()

    def _callback(self, data, frames, time_info, status):
        audio = data[:, 0].copy()
        if self.resampler:
            audio = self.resampler.resample_chunk(audio)
        self.rest = np.concatenate([self.rest, audio])
        while len(self.rest) >= BLOCK:
            block, self.rest = self.rest[:BLOCK], self.rest[BLOCK:]
            try:
                self.blocks.put_nowait(block)
            except queue.Full:
                pass

    def read(self) -> np.ndarray:
        try:
            return self.blocks.get(timeout=5)
        except queue.Empty:
            raise RuntimeError("Das Mikrofon liefert keinen Ton mehr.") from None

    def flush(self):
        while not self.blocks.empty():
            self.blocks.get_nowait()


class Speaker:
    def __init__(self, name: str = ""):
        self.device = find_device(name, "output")
        self.rate = usable_rate(self.device, "output", 48000, 2)
        self.cancelled = threading.Event()
        self.lock = threading.Lock()

    def play(self, audio: np.ndarray, rate: int):
        """Spielt ab und wartet, bis es zu Ende ist oder stop() kommt."""
        if rate != self.rate:
            audio = soxr.resample(audio, rate, self.rate)
        stereo = np.repeat(np.clip(audio, -1, 1).astype(np.float32)[:, None], 2, axis=1)
        step = self.rate // 20
        with self.lock, sd.OutputStream(device=self.device, samplerate=self.rate, channels=2, dtype="float32") as out:
            for i in range(0, len(stereo), step):
                if self.cancelled.is_set():
                    out.abort()
                    return
                out.write(stereo[i:i + step])

    def stop(self):
        self.cancelled.set()

    def allow(self):
        self.cancelled.clear()


def tone(*frequencies: float) -> tuple[np.ndarray, int]:
    """Kurzer Signalton, damit man weiss, dass Jarvis zuhoert."""
    rate, parts = 48000, []
    for f in frequencies:
        t = np.arange(int(rate * 0.09)) / rate
        parts.append(np.sin(2 * np.pi * f * t) * np.sin(np.pi * t / t[-1]) * 0.25)
    return np.concatenate(parts).astype(np.float32), rate


def decode_mp3(data: bytes) -> tuple[np.ndarray, int]:
    pcm = subprocess.run(["mpg123", "-q", "-s", "--mono", "-r", "24000", "-e", "s16", "-"],
                         input=data, capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, 24000
