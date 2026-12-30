import asyncio, io, json, os, sys, tempfile, zipfile
import httpx, pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = os.path.join(tempfile.mkdtemp(), "config.json")
with open(cfg, "w", encoding="utf-8-sig") as f:
    json.dump({"llm_provider": "ollama", "tts_provider": "browser", "user_name": "Jörg", "city": "Köln"}, f, ensure_ascii=False)
os.environ["JARVIS_CONFIG"] = cfg
import aktualisieren, browser_tools, screen_capture, server, tts
from llm import LLM, LLMError

ORIGIN = {"origin": "http://localhost:8340"}


def llm(replies, provider="gemini"):
    seen = []
    def handler(req):
        if req.url.path == "/api/generate":
            return httpx.Response(200, json={})
        seen.append(json.loads(req.content))
        code, text = replies.pop(0)
        if code != 200:
            return httpx.Response(code, json={"error": text})
        parts = [text[i:i + 3] for i in range(0, len(text), 3)]
        lines = [json.dumps({"choices": [{"delta": {"content": p}}]}) for p in parts] + ["[DONE]"]
        return httpx.Response(200, text="".join(f"data: {l}\n\n" for l in lines))
    obj = LLM({"llm_provider": provider, "gemini_api_key": "k"}, httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    return obj, seen


def spoken(ws):
    """Alles Gesprochene bis Jarvis fertig ist."""
    texts = []
    while (msg := ws.receive_json())["type"] != "done":
        if msg["type"] == "response":
            texts.append(msg["text"])
    return texts


def talk(monkeypatch, replies, text):
    ai, seen = llm(replies, "ollama")
    monkeypatch.setattr(server, "ai", ai)
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"text": text})
        return spoken(ws), seen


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
    texts, _ = talk(monkeypatch, [(200, "**Guten** Tag, Sir.")], "Hallo")
    assert texts == ["Guten Tag, Sir."]


def test_error_is_spoken_and_connection_survives(monkeypatch):
    ai, _ = llm([(500, "x"), (200, "Da bin ich.")], "ollama")
    monkeypatch.setattr(server, "ai", ai)
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_json({"text": "a"}); assert "500" in spoken(ws)[0]
        ws.send_json({"text": "b"}); assert spoken(ws) == ["Da bin ich."]


def test_search(monkeypatch):
    async def fake(q): return {"title": "T", "url": "u", "content": "Inhalt " + q}
    monkeypatch.setattr(browser_tools, "search_and_read", fake)
    texts, seen = talk(monkeypatch, [(200, "Ich suche.\n[ACTION:SEARCH] Köln & Dom"), (200, "Ergebnis.")], "such")
    assert texts == ["Ich suche.", "Ergebnis."] and "Köln & Dom" in seen[1]["messages"][1]["content"]


def test_screen(monkeypatch):
    monkeypatch.setattr(screen_capture, "capture_screen", lambda: b"jpg")
    texts, seen = talk(monkeypatch, [(200, "[ACTION:SCREEN]"), (200, "Ein Editor."), (200, "Ein Editor, Sir.")], "Bildschirm")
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


def test_speaks_sentence_by_sentence(monkeypatch):
    reply = "Nun ja, es ist der 3. Januar und kalt. Ziehen Sie sich warm an, Sir. [ACTION:OPEN] wetter.de"
    opened = []
    monkeypatch.setattr(browser_tools.webbrowser, "open", opened.append)
    texts, _ = talk(monkeypatch, [(200, reply)], "Wetter")
    assert texts == ["Nun ja, es ist der 3. Januar und kalt.", "Ziehen Sie sich warm an, Sir."]
    assert opened == ["https://wetter.de"]


def test_voice_is_saved(monkeypatch):
    with TestClient(server.app).websocket_connect("/ws", headers=ORIGIN) as ws:
        assert ws.receive_json()["voice"] == "browser"
        ws.send_json({"voice": "gibtsnicht"}); assert spoken(ws) == []
        ws.send_json({"voice": "browser"}); assert len(spoken(ws)) >= 1
    with open(cfg, encoding="utf-8") as f:
        assert json.load(f)["city"] == "Köln"
    c = {"tts_provider": "browser"}
    assert tts.choose_voice(c, "de-DE-KatjaNeural") and tts.current_voice(c) == "de-DE-KatjaNeural"


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_update_keeps_config(tmp_path):
    (tmp_path / "config.json").write_text("mein")
    n = aktualisieren.unpack(make_zip({"x-main/server.py": "neu", "x-main/a/b.js": "b", "x-main/config.json": "weg"}), str(tmp_path))
    assert n == 2 and (tmp_path / "server.py").read_text() == "neu" and (tmp_path / "config.json").read_text() == "mein"
    with pytest.raises(ValueError):
        aktualisieren.unpack(make_zip({"x/../../boese.txt": "x"}), str(tmp_path))
