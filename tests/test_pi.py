"""Pi-Ablauf ohne echte Hardware: Aktivierungswort, Antwort, Folgefrage, Unterbrechen, Timer, PC aus."""
import asyncio, os, queue, sys, threading, time, types
import httpx, numpy as np, pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "pi")]
if "ton" not in sys.modules:  # braucht sonst Audio-Treiber
    sys.modules["ton"] = types.SimpleNamespace(tone=lambda *f: (np.zeros(1), 48000), decode_mp3=None)
import jarvis_pi
from llm import LLMError

CONFIG = {"user_name": "Test", "user_address": "Sir", "city": "Köln", "tts_provider": "browser", "brains": []}


class Mic:
    def __init__(self, script): self.script = list(script)
    def flush(self): pass
    def read(self):
        time.sleep(0.005)
        return self.script.pop(0) if self.script else "still"


class Speaker:
    def __init__(self): self.stopped = False
    def play(self, audio, rate):
        for _ in range(10 if len(audio) > 1 else 0):
            if self.stopped: return
            time.sleep(0.01)
    def stop(self): self.stopped = True
    def allow(self): self.stopped = False


class Wake:
    threshold = 0.5
    def reset(self): pass
    def score(self, block): return 1.0 if block == "name" else 0.0


class Listener:
    def start(self, wait): self.left = 3
    def feed(self, block):
        if block not in ("still", "name"): return [block]
        self.left -= 1
        return [] if self.left <= 0 else None


class Brain:
    def __init__(self, *replies): self.replies, self.asked = list(replies), []
    async def stream(self, messages, system=""):
        self.asked.append(messages[-1]["content"])
        reply = self.replies.pop(0)
        if isinstance(reply, Exception): raise reply
        yield reply


def make(script, *replies):
    said = []
    def voice(text):
        said.append(text)
        return np.zeros(5), 1
    j = jarvis_pi.Jarvis(CONFIG, Mic(script), Speaker(), Wake(), Listener(),
                         types.SimpleNamespace(text=lambda s: s[0]), Brain(*replies), voice)
    return j, said


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    monkeypatch.setattr(jarvis_pi, "get_weather", lambda c: None)


def test_follow_up_question():
    j, said = make(["still", "name", "Wie geht es dir?"], "Bestens, Sir.")
    async def go():
        assert await j.wait_for_name()
        await j.conversation()
    asyncio.run(go())
    assert said == ["Bestens, Sir."] and len(j.history) == 2


def test_stop_word_ends_without_thinking():
    j, said = make(["Danke, Jarvis!"])
    asyncio.run(j.conversation())
    assert said == [] and j.brains.asked == []


def test_interrupt():
    j, said = make(["Erzähl was"] + ["still"] * 8 + ["name"], "Dies ist ein langer erster Satz. Das hier ist der zweite lange Satz.")
    stops, played = [], []
    stop, play = j.speaker.stop, j.speaker.play
    j.speaker.stop = lambda: (stops.append(1), stop())
    j.speaker.play = lambda audio, rate: (played.append(len(audio)), play(audio, rate))
    asyncio.run(j.conversation())
    assert len(stops) == 1 and played.count(5) == 1  # zweiter Satz kommt nicht mehr


def test_timer(monkeypatch):
    j, said = make([], "Gern, Sir. [ACTION:TIMER] 0,001")
    async def go():
        await j.answer("Timer")
        await asyncio.gather(*j.timers)
    asyncio.run(go())
    assert said == ["Gern, Sir.", "Sir, Ihr Timer ist abgelaufen."]


def test_news(monkeypatch):
    monkeypatch.setattr(jarvis_pi, "get_news", lambda: "- Schlagzeile: Text")
    j, said = make([], "Einen Moment bitte. [ACTION:NEWS]", "Es gibt eine Schlagzeile.")
    asyncio.run(j.answer("Nachrichten"))
    assert said == ["Einen Moment bitte.", "Es gibt eine Schlagzeile."]


def test_error_is_spoken():
    j, said = make([], LLMError("Kein Modell."))
    asyncio.run(j.answer("Hallo"))
    assert said == ["Kein Modell."] and j.history == []


def test_pi_takes_over_when_pc_is_off():
    b = jarvis_pi.Brains({"brains": [{"url": "http://pc:11434", "model": "a"}, {"url": "http://pi:11434", "model": "b"}]})
    def pc(req): raise httpx.ConnectTimeout("aus")
    def pi(req): return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Hier Pi."}}]}\n\n')
    b.brains[0].http = httpx.AsyncClient(transport=httpx.MockTransport(pc))
    b.brains[1].http = httpx.AsyncClient(transport=httpx.MockTransport(pi))
    async def go(): return "".join([p async for p in b.stream([{"role": "user", "content": "x"}])])
    assert asyncio.run(go()) == "Hier Pi."
