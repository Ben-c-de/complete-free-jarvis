"""
Jarvis - hoert nur auf das eine Wort "Stopp", waehrend er spricht oder arbeitet.

Chrome ueberhoert ein "Stopp" fast immer, solange Jarvis redet. Darum laeuft hier eine kleine Erkennung (Vosk) auf
dem PC mit, der Ton verlaesst ihn dafuer nicht. Zwei Bedingungen halten Gespraeche und Videos im Hintergrund fern:
Der Zuruf steht kurz und einzeln da, und er klingt eher nach "Stopp" als nach jedem der anderen Woerter.

Ohne Vosk laeuft Jarvis normal weiter, dann zaehlen nur Chrome, Esc und der Klick auf die Kugel.
"""

import hashlib
import json
import os
import subprocess
import sys
import threading
import types
import urllib.request
import zipfile
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "vosk-model-small-de-0.15"
MODEL = os.path.join(HERE, "modelle", NAME)
URL = f"https://alphacephei.com/vosk/models/{NAME}.zip"
SHA256 = "b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43"

RATE, FRAME = 16000, 320            # 20 Millisekunden
SHORT, LONG, PAUSE = 4, 75, 13      # ein Zuruf dauert 0,08 bis 1,5 Sekunden, danach ist eine Viertelsekunde Ruhe
LOUDER, FLOOR = 5, -50              # so viel lauter als eben noch, und mindestens so laut (Dezibel)
# Ohne die anderen Woerter wuerde alles, was entfernt aehnlich klingt, zu "Stopp"
WORDS = json.dumps(["stopp", "jarvis stopp", "stopp jarvis", "jarvis", "ja", "nein", "okay", "was", "genau", "danke", "hallo", "komm", "gut", "und",
                    "top", "doch", "warte", "oben", "tor", "[unk]"])
CUTS = ((6, 10), (9, 3))            # zwei Ausschnitte, einer knapp: dahinter redet vielleicht noch jemand
SURE = .9

_model = None
_loading = threading.Lock()


def load():
    """Sprachmodell laden (etwa eine Sekunde). None, wenn es nicht eingerichtet ist."""
    global _model
    with _loading:
        if _model is None and os.path.isdir(MODEL):
            try:
                sys.modules.setdefault("srt", types.ModuleType("srt"))  # nur fuer Untertitel, die Jarvis nicht braucht
                import vosk
                vosk.SetLogLevel(-1)
                _model = vosk.Model(MODEL)
            except Exception as e:
                print(f"  Stoppwort: {type(e).__name__}: {e}", flush=True)
        return _model


def is_stop(sound) -> bool:
    """Ist dieser kurze Ausschnitt genau das Wort "Stopp", mit oder ohne "Jarvis"?"""
    import numpy as np
    model = load()
    peak = float(np.abs(sound).max()) if len(sound) else 0
    if not model or not peak:
        return False
    import vosk
    padded = np.concatenate([np.zeros(RATE // 5), sound / peak * .5, np.zeros(RATE * 3 // 10)])
    recognizer = vosk.KaldiRecognizer(model, RATE, WORDS)
    recognizer.SetWords(True)
    recognizer.AcceptWaveform((padded * 32767).astype("int16").tobytes())
    found = [w for w in json.loads(recognizer.FinalResult()).get("result", []) if w["word"] != "[unk]"]
    return {w["word"] for w in found} in ({"stopp"}, {"stopp", "jarvis"}) and max(w["conf"] for w in found if w["word"] == "stopp") >= SURE


class Ear:
    """Nimmt fortlaufend Ton an (16 kHz, 16 Bit, eine Spur) und findet darin einzelne kurze Zurufe."""

    def __init__(self):
        self.rest = b""
        self.sound = deque(maxlen=LONG + 60)      # Ton und Lautstaerke der letzten Sekunden, je Schritt
        self.levels = deque(maxlen=LONG)          # so laut war es vor dem Zuruf
        self.before = -140.0
        self.burst = None                         # [Laenge, letzter lauter Schritt, Spitze, Grundpegel]

    def feed(self, data: bytes) -> list[tuple]:
        """Fertige Zurufe als (Lautstaerke, Ausschnitte)."""
        import numpy as np
        self.rest += data
        calls = []
        while len(self.rest) >= FRAME * 2:
            frame, self.rest = np.frombuffer(self.rest[:FRAME * 2], "<i2") / 32768, self.rest[FRAME * 2:]
            now = 20 * float(np.log10(np.sqrt((frame ** 2).mean()) + 1e-7))
            level, self.before = max(now, self.before), now
            self.sound.append(frame)
            if call := self._step(level):
                calls.append(call)
        return calls

    def _step(self, level: float):
        import numpy as np
        call = None
        if self.burst and self.burst[0] > 25 and level > self.burst[2] + 8:
            self.burst = [0, 0, level, self.burst[2]]  # jemand ruft in einen leiseren Laut hinein: der Ruf zaehlt
        elif self.burst:
            burst = self.burst
            burst[0] += 1
            burst[2] = max(burst[2], level)
            if level > max(burst[2] - 16, burst[3] + 4):
                burst[1] = burst[0]
            if burst[1] > LONG + 5:
                self.burst = None  # zu lang fuer einen Zuruf
            elif burst[0] - burst[1] >= PAUSE:
                self.burst = None
                if SHORT <= burst[1] <= LONG:
                    call = burst[2], self._cut(burst[0], burst[1])
        elif len(self.levels) >= 50:
            ground = float(np.percentile(self.levels, 80))
            if level > max(ground + LOUDER, FLOOR):
                self.burst = [0, 0, level, ground]
        self.levels.append(level)
        return call

    def _cut(self, length: int, last: int) -> list:
        import numpy as np
        sound = list(self.sound)
        start = len(sound) - 1 - length
        return [np.concatenate(sound[max(0, start - before):start + last + after]) for before, after in CUTS]


def heard_stop(cuts: list) -> bool:
    return any(is_stop(cut) for cut in cuts)


# ---------- Einrichten ----------
def set_up() -> bool:
    """Vosk und das deutsche Sprachmodell holen (zusammen etwa 60 MB). Klappt das nicht, geht alles andere trotzdem."""
    pip = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--only-binary=:all:"]
    try:
        # Vosk ohne seine Liste: ein Paket darin gibt es nur als Quelltext, und Jarvis braucht es nicht
        subprocess.run([*pip, "cffi", "requests", "tqdm"], check=True)
        subprocess.run([*pip, "--no-deps", "vosk==0.3.45"], check=True)
        if not os.path.isdir(MODEL):
            print("Lade das Sprachmodell fuer das Stoppwort (46 MB) ...", flush=True)
            fetch()
        return load() is not None
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as e:
        print(f"Das Stoppwort ist nicht eingerichtet: {type(e).__name__}: {e}", flush=True)
        return False


def fetch():
    folder = os.path.dirname(MODEL)
    os.makedirs(folder, exist_ok=True)
    archive = MODEL + ".zip.neu"
    try:
        with urllib.request.urlopen(URL, timeout=60) as source, open(archive, "wb") as target:
            while part := source.read(1 << 20):
                target.write(part)
        unpack(archive, folder)
    finally:
        if os.path.exists(archive):
            os.remove(archive)


def unpack(archive: str, folder: str, checksum: str = SHA256):
    """Nur genau die gepruefte Datei auspacken, und nur in den eigenen Ordner."""
    with open(archive, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != checksum:
            raise ValueError("Die geladene Datei ist nicht die erwartete.")
    root = os.path.realpath(folder) + os.sep
    with zipfile.ZipFile(archive) as z:
        if any(not os.path.realpath(os.path.join(folder, name)).startswith(root) for name in z.namelist()):
            raise ValueError("Ungueltiger Pfad im Archiv.")
        z.extractall(folder)


if __name__ == "__main__":
    print("Das Stoppwort ist bereit." if set_up() else "Jarvis laeuft trotzdem. „Stopp“ hoert er dann schlechter, Esc und ein Klick auf die Kugel gehen immer.")
