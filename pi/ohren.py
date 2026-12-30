"""Hoeren auf dem Pi: Aktivierungswort "Hey Jarvis", Sprechpausen und Spracherkennung. Alles lokal."""

import os

import numpy as np
import onnxruntime as ort
import sherpa_onnx

RATE = 16000
BLOCK = 1280  # 80 Millisekunden


class WakeWord:
    """Erkennt "Hey Jarvis" mit den Modellen von openWakeWord."""

    def __init__(self, folder: str, threshold: float = 0.5):
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1

        def load(name):
            session = ort.InferenceSession(os.path.join(folder, name), options, providers=["CPUExecutionProvider"])
            return lambda x, s=session, i=session.get_inputs()[0].name: s.run(None, {i: x.astype(np.float32)})[0]

        self.mel, self.embed, self.detect = (
            load(n) for n in ("melspectrogram.onnx", "embedding_model.onnx", "hey_jarvis_v0.1.onnx"))
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.audio = np.zeros(BLOCK + 480, np.float32)
        self.mels = np.ones((76, 32), np.float32)
        self.features = np.zeros((16, 96), np.float32)
        self.blocks = 0

    def score(self, block: np.ndarray) -> float:
        """Einen Block (Werte -1 bis 1) auswerten, Ergebnis 0 bis 1."""
        self.audio = np.concatenate([self.audio[BLOCK:], block * 32767])
        mel = self.mel(self.audio[None]).reshape(-1, 32) / 10 + 2
        self.mels = np.concatenate([self.mels, mel])[-76:]
        feature = self.embed(self.mels[None, :, :, None]).reshape(1, 96)
        self.features = np.concatenate([self.features[1:], feature])
        self.blocks += 1
        if self.blocks < 16:  # erst nach gut einer Sekunde aussagekraeftig
            return 0.0
        return float(self.detect(self.features[None]).reshape(-1)[0])


class Listener:
    """Sammelt Bloecke, bis eine Aeusserung zu Ende gesprochen ist."""

    def __init__(self, folder: str):
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = os.path.join(folder, "silero_vad.onnx")
        config.silero_vad.min_silence_duration = 0.8
        config.silero_vad.min_speech_duration = 0.25
        config.silero_vad.max_speech_duration = 20
        config.sample_rate = RATE
        self.vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)

    def start(self, wait_seconds: float):
        self.vad.reset()
        self.left = int(wait_seconds * RATE / BLOCK)

    def feed(self, block: np.ndarray):
        """None = weiter zuhoeren, leeres Feld = niemand hat gesprochen, sonst die Aufnahme."""
        self.vad.accept_waveform(block)
        if not self.vad.empty():
            speech = np.array(self.vad.front.samples, np.float32)
            self.vad.pop()
            return speech
        if not self.vad.is_speech_detected():
            self.left -= 1
            if self.left <= 0:
                return np.zeros(0, np.float32)
        return None


class Transcriber:
    """Sprache zu Text mit NVIDIA Parakeet v3 (25 Sprachen, darunter Deutsch)."""

    def __init__(self, folder: str):
        m = os.path.join(folder, "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8")
        self.engine = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f"{m}/encoder.int8.onnx", decoder=f"{m}/decoder.int8.onnx", joiner=f"{m}/joiner.int8.onnx",
            tokens=f"{m}/tokens.txt", num_threads=4, model_type="nemo_transducer")

    def text(self, speech: np.ndarray) -> str:
        stream = self.engine.create_stream()
        # Etwas Stille am Rand, sonst gehen erste und letzte Silben verloren
        pad = np.zeros(RATE // 4, np.float32)
        stream.accept_waveform(RATE, np.concatenate([pad, speech, pad]))
        self.engine.decode_stream(stream)
        return stream.result.text.strip()
