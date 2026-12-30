import asyncio, json, os, sys, tempfile
import httpx, pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = os.path.join(tempfile.mkdtemp(), "config.json")
with open(cfg, "w", encoding="utf-8-sig") as f:
    json.dump({"llm_provider": "ollama", "tts_provider": "browser", "user_name": "Jörg", "city": "Köln"}, f, ensure_ascii=False)
os.environ["JARVIS_CONFIG"] = cfg
import browser_tools, screen_capture, server, tts
from llm import LLM, LLMError

ORIGIN = {"origin": "http://localhost:8340"}


def llm(replies, provider="gemini"):
    seen = []
    def handler(req):
        seen.append(json.loads(req.content))
        code, text = replies.pop(0)
        return httpx.Response(code, json={"choices": [{"message": {"content": text}}]} if code == 200 else {"error": text})
    obj = LLM({"llm_provider": provider, "gemini_api_key": "k"}, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return obj, seen


def talk(monkeypatch, replies, text, answers):
    ai, seen = llm(replies, "ollama")
    monkeypatch.setattr(server, "ai", ai)
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"text": text})
        return [ws.receive_json()["text"] for _ in range(answers)], seen


def test_fallback_model_on_quota():
    ai, seen = llm([(429, "quota"), (200, "Hallo")])
    assert asyncio.run(ai.ask([{"role": "user", "content": "x"}], "sys")) == "Hallo"
    assert seen[0]["model"] != seen[1]["model"] and seen[0]["messages"][0]["role"] == "system"


@pytest.mark.parametrize("replies,word", [([(429, "q")] * 2, "Kontingent"), ([(400, "API key not valid")], "Schluessel")])
def test_errors_are_readable(replies, word):
    ai, _ = llm(replies)
    with pytest.raises(LLMError, match=word):
        asyncio.run(ai.ask([{"role": "user", "content": "x"}]))


def test_config_and_prompt():
    prompt = server.get_system_prompt()
    assert "Jörg" in prompt and "Julian" not in prompt and "{" not in prompt


def test_chat(monkeypatch):
    texts, _ = talk(monkeypatch, [(200, "**Guten** Tag, Sir.")], "Hallo", 1)
    assert texts == ["Guten Tag, Sir."]


def test_error_is_spoken_and_connection_survives(monkeypatch):
    ai, _ = llm([(500, "x"), (200, "Da bin ich.")], "ollama")
    monkeypatch.setattr(server, "ai", ai)
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"text": "a"}); assert "500" in ws.receive_json()["text"]
        ws.send_json({"text": "b"}); assert ws.receive_json()["text"] == "Da bin ich."


def test_search(monkeypatch):
    async def fake(q): return {"title": "T", "url": "u", "content": "Inhalt " + q}
    monkeypatch.setattr(browser_tools, "search_and_read", fake)
    texts, seen = talk(monkeypatch, [(200, "Ich suche.\n[ACTION:SEARCH] Köln & Dom"), (200, "Ergebnis.")], "such", 2)
    assert texts == ["Ich suche.", "Ergebnis."] and "Köln & Dom" in seen[1]["messages"][1]["content"]


def test_screen(monkeypatch):
    monkeypatch.setattr(screen_capture, "capture_screen", lambda: b"jpg")
    texts, seen = talk(monkeypatch, [(200, "[ACTION:SCREEN]"), (200, "Ein Editor."), (200, "Ein Editor, Sir.")], "Bildschirm", 2)
    assert texts[1] == "Ein Editor, Sir."
    assert seen[1]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_open_only_websites(monkeypatch):
    opened = []
    monkeypatch.setattr(browser_tools.webbrowser, "open", opened.append)
    assert asyncio.run(browser_tools.open_url("youtube.com"))["success"]
    for bad in ("file:///C:/Windows/System32/calc.exe", "ms-settings://x"):
        assert not asyncio.run(browser_tools.open_url(bad))["success"]
    assert opened == ["https://youtube.com"]


@pytest.mark.parametrize("headers", [{}, {"origin": "https://evil.example"}])
def test_foreign_pages_rejected(headers):
    with pytest.raises(WebSocketDisconnect):
        with TestClient(server.app).websocket_connect("/ws", headers=headers):
            pass


def test_edge_voice_and_fallback(monkeypatch):
    class Good:
        def __init__(self, *a, **k): pass
        async def stream(self):
            yield {"type": "audio", "data": b"ab"}
            yield {"type": "SentenceBoundary"}
            yield {"type": "audio", "data": b"c"}
    monkeypatch.setattr(tts.edge_tts, "Communicate", Good)
    assert asyncio.run(tts.synthesize("Hallo", {})) == b"abc"
    def boom(*a, **k): raise RuntimeError("403")
    monkeypatch.setattr(tts.edge_tts, "Communicate", boom)
    assert asyncio.run(tts.synthesize("Hallo", {})) == b""
