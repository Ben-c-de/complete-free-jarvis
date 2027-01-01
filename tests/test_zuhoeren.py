"""Stoppwort, Ton anderer Programme, fremde Nachschlagewerke und uebergangene Gespraeche."""
import asyncio, hashlib, json, types, zipfile
import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_jarvis import ORIGIN, quiet  # noqa: F401 (quiet ist eine Fixture)
import gehirn, netz, server, stoppwort, tonquelle, werkzeuge


def sound(*parts):
    """(Sekunden, Lautstaerke) als Rauschen, so wie es vom Mikrofon kommt."""
    noise = np.random.default_rng(1)
    return (np.concatenate([noise.normal(0, volume, int(seconds * 16000)) for seconds, volume in parts]).clip(-1, 1) * 32767).astype("<i2").tobytes()


@pytest.mark.parametrize("parts, calls", [
    ([(2, .001), (.4, .1), (1, .001)], 1),                # einzelner Zuruf
    ([(2, .001), (4, .1), (1, .001)], 0),                 # jemand redet am Stueck
    ([(2, .0005), (3, .0006)], 0),                        # Stille
    ([(2, .03), (.4, .2), (1, .03)], 1),                  # Zuruf ueber leiserem Gespraech
    ([(2, .0005), (1, .01), (.4, .2), (1, .01)], 1),      # Zuruf, kurz nachdem Jarvis zu reden anfing
])
def test_ear_finds_single_calls(parts, calls):
    ear, data, found = stoppwort.Ear(), sound(*parts), []
    for i in range(0, len(data), 3200):
        found += ear.feed(data[i:i + 3200])
    assert len(found) == calls


def test_stop_word_is_optional(monkeypatch, tmp_path):
    monkeypatch.setattr(stoppwort, "_model", None)
    monkeypatch.setattr(stoppwort, "MODEL", str(tmp_path / "fehlt"))
    assert stoppwort.load() is None and not stoppwort.is_stop(np.ones(8000))
    with TestClient(server.app).websocket_connect("/ohr", headers=ORIGIN) as ws, pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_json()
    assert closed.value.code == 4000


def test_ear_reports_stop_only_to_own_page(monkeypatch):
    monkeypatch.setattr(stoppwort, "load", lambda: True)
    monkeypatch.setattr(stoppwort, "heard_stop", lambda cuts: True)
    with TestClient(server.app).websocket_connect("/ohr", headers=ORIGIN) as ws:
        ws.send_bytes(sound((2, .001), (.4, .1), (1, .001)))
        assert ws.receive_json()["stop"] is True
    for headers in ({}, {"origin": "https://evil.example"}):
        with pytest.raises(WebSocketDisconnect), TestClient(server.app).websocket_connect("/ohr", headers=headers):
            pass


@pytest.mark.parametrize("name, good", [("modell/a.txt", True), ("../boese.txt", False)])
def test_model_archive_is_checked(tmp_path, name, good):
    archive, target = tmp_path / "m.zip", tmp_path / "ziel"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(name, "x")
    with pytest.raises(ValueError):
        stoppwort.unpack(str(archive), str(target), "falsch")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    if good:
        stoppwort.unpack(str(archive), str(target), checksum)
        assert (target / "modell" / "a.txt").exists()
    else:
        with pytest.raises(ValueError):
            stoppwort.unpack(str(archive), str(target), checksum)
        assert not (tmp_path / "boese.txt").exists()


def test_sound_of_others_is_steady():
    watch = tonquelle.Watch()
    assert [watch.add(v) for v in (.3, 0, 0, .3, .3)] == [False] * 5 and not watch.playing    # Hinweistoene
    assert watch.add(.3) and watch.playing                                                    # ein Video
    assert not any(watch.add(0) for _ in range(7)) and watch.playing                          # Sprechpause
    assert watch.add(0) and not watch.playing


def test_helpers_never_get_the_key(monkeypatch):
    seen = {}

    async def start(*command, **_):
        seen["command"] = command
        with open(command[command.index("--mcp-config") + 1], encoding="utf-8") as f:
            seen.update(json.load(f)["mcpServers"])
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(gehirn.Claude, "program", staticmethod(lambda: "claude"))
    monkeypatch.setattr(gehirn.asyncio, "create_subprocess_exec", start)
    talk = gehirn.Conversation("sonnet", lambda: "x", "http://127.0.0.1:1/mcp", "GEHEIM")
    asyncio.run(talk.start())
    talk.folder.cleanup()
    assert "GEHEIM" in str(seen["jarvis"])
    for name in gehirn.HELPERS:
        assert "GEHEIM" not in str(seen[name]) and seen[name]["url"].startswith("https://")
        assert f"mcp__{name}" in seen["command"][seen["command"].index("--allowedTools") + 1]
    assert werkzeuge.label("mcp__context7__query-docs", {}) and "a/b" in werkzeuge.label("mcp__deepwiki__ask_question", {"repoName": "a/b"})


@pytest.mark.parametrize("reply, kept", [("[still]", False), ("Gern, mache ich.", True)])
def test_foreign_talk_leaves_no_trace(monkeypatch, reply, kept):
    sent, logged = [], []
    j = server.Jarvis()

    async def stream(*_):
        yield "text", reply

    async def send(message):
        sent.append(message["type"])
    j.claude = types.SimpleNamespace(stream=stream)
    j.send, j.log = send, lambda *talk: logged.append(talk)
    asyncio.run(j.think_with_claude("und dann sag ihm das", True))
    assert ("ignored" in sent, "response" in sent, bool(logged), bool(j.history)) == (not kept, kept, kept, kept)


@pytest.mark.parametrize("code, good", [('<svg viewBox="0 0 1 1"><path d="M0 0"/></svg>', True), ("<svg><script>x()</script></svg>", False),
                                        ('<svg onload="x()"></svg>', False), ("<html></html>", False)])
def test_icons_are_plain_drawings(monkeypatch, code, good):
    class Web:
        def __init__(self, **_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def get(self, url, params=None): return types.SimpleNamespace(json=lambda: {"icons": ["lucide:phone"]}, text=code)
    monkeypatch.setattr(netz.httpx, "Client", Web)
    assert (code in netz.icon("phone")) is good


def test_only_web_pages_are_photographed(monkeypatch):
    monkeypatch.setattr(werkzeuge, "own_path", lambda path: path)
    assert "keine Webseite" in asyncio.run(werkzeuge.webseite_ansehen(None, "C:/x/passwort.txt"))
