"""
Jarvis - das grosse Gehirn: Claude ueber das eigene Abo des Nutzers.

Benutzt das Programm "Claude Code", das der Nutzer selbst installiert und angemeldet hat
(6_claude_verbinden.bat). Ein Prozess laeuft dauerhaft mit, dadurch bleibt das Gespraech im
Gedaechtnis und Antworten beginnen schnell. An den PC kommt Claude nur ueber werkzeuge.py.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

from llm import LLMError, read_json

MODELS = {"sonnet": "Claude Sonnet, klug und zügig", "opus": "Claude Opus, am klügsten, verbraucht mehr", "haiku": "Claude Haiku, am schnellsten"}
IDLE = 3 * 3600        # danach beginnt ein frisches Gespraech, das spart Limit
WEB = "WebSearch,WebFetch"
HIDDEN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
# Kostenlose Nachschlagewerke fuers Bauen von Webseiten und Programmen, ohne Anmeldung und ohne Schluessel.
# Faellt eines aus, arbeitet Claude ohne weiter.
HELPERS = {"context7": "https://mcp.context7.com/mcp", "deepwiki": "https://mcp.deepwiki.com/mcp"}
CONNECT = "Claude ist nicht angemeldet. Starte bitte die Datei 6 Claude verbinden."


def environment() -> dict:
    """Ohne API-Schluessel: es soll nur das Abo benutzt werden, nie eine Abrechnung nach Verbrauch."""
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    return {**env, "MCP_TOOL_TIMEOUT": "600000", "ENABLE_TOOL_SEARCH": "false"}


def explain(text: str, kind: str = "") -> LLMError:
    """Fehlermeldung von Claude in einen Satz zum Vorlesen uebersetzen."""
    print(f"  Claude: {kind} {text[:300]}", flush=True)
    both = f"{kind} {text}".lower()
    if re.search(r"rate_limit|usage limit|hit your|limit reached|out of .*usage", both):
        when = re.search(r"resets?\s+(?:at\s+)?([^·\n.]{2,30})", text)
        return LLMError("Dein Claude-Limit ist gerade aufgebraucht" + (f", neu ab {when[1].strip()}." if when else "."))
    if re.search(r"authentication|log ?in|oauth|unauthorized|401", both):
        return LLMError(CONNECT)
    if re.search(r"billing|credit|subscription|plan", both):
        return LLMError("Dein Claude-Konto hat dafür kein passendes Abo.")
    if re.search(r"overloaded|server_error|50\d|529", both):
        return LLMError("Claude ist gerade überlastet. Versuch es gleich noch einmal.")
    return LLMError("Claude antwortet gerade nicht. Der Grund steht im schwarzen Fenster.")


class Claude:
    """Einzelne Auftraege ohne Gespraech, zum Beispiel der Inhalt einer Praesentation."""

    def __init__(self, model: str = "sonnet"):
        self.model = model if model in MODELS else "sonnet"

    @staticmethod
    def program() -> str | None:
        home = os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe")
        return home if os.path.exists(home) else shutil.which("claude")

    @classmethod
    def logged_in(cls) -> bool:
        program = cls.program()
        if not program:
            return False
        try:
            out = subprocess.run([program, "auth", "status"], capture_output=True, timeout=30, env=environment(), **HIDDEN).stdout
            return bool(read_json(out.decode("utf-8", "replace")).get("loggedIn"))
        except (OSError, subprocess.SubprocessError, LLMError):
            return False

    async def ask(self, prompt: str, schema: dict | None = None, effort: str = "low", seconds: float = 420):
        """Antwort als Text oder, mit schema, als fertige Daten."""
        program = self.program()
        if not program:
            raise LLMError("Claude Code ist auf diesem PC nicht installiert.")
        command = [program, "-p", "--output-format", "json", "--model", self.model, "--effort", effort, "--tools", WEB, "--allowedTools", WEB,
                   "--permission-mode", "dontAsk", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence"]
        if schema:
            command += ["--json-schema", json.dumps(schema)]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
            # Der Auftrag geht ueber die Eingabe hinein, nicht als Teil des Befehls
            process = await asyncio.create_subprocess_exec(*command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                           cwd=empty, env=environment(), **HIDDEN)
            try:
                out, err = await asyncio.wait_for(process.communicate(prompt.encode()), seconds)
            except asyncio.TimeoutError:
                raise LLMError("Claude hat zu lange gebraucht.")
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        text = out.decode("utf-8", "replace").strip()
        try:
            data = json.loads(text)
            data = data[-1] if isinstance(data, list) else data
        except ValueError:
            raise explain(text + err.decode("utf-8", "replace"))
        if data.get("is_error") or not (data.get("result") or data.get("structured_output")):
            raise explain(str(data.get("result") or data.get("subtype")))
        if schema:
            return data.get("structured_output") or read_json(str(data["result"]))
        return str(data["result"]).strip()

    async def ask_json(self, prompt: str, schema: dict) -> dict:
        return await self.ask(prompt, schema)


class Conversation:
    """Das laufende Gespraech. stream() liefert ("text", Stueck), ("pause", "") und ("tool", (Name, Eingabe))."""

    def __init__(self, model: str, system, tools_url: str, token: str, effort: str = "medium", allow_extra_cost: bool = False):
        self.model, self.system, self.effort = model if model in MODELS else "sonnet", system, effort
        self.tools_url, self.token, self.allow_extra_cost = tools_url, token, allow_extra_cost
        self.process = None
        self.folder = None
        self.used = False            # in diesem Prozess wurde schon gesprochen
        self.last_used = 0.0
        self.unfinished = False      # eine abgebrochene Antwort ist noch unterwegs
        self.blocked_until = 0.0     # Limit erreicht
        self.tools: int | None = None  # wie viele Jarvis-Werkzeuge bei Claude angekommen sind
        self.lock = asyncio.Lock()

    async def start(self):
        program = Claude.program()
        if not program:
            raise LLMError(CONNECT)
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        rules, tools = (os.path.join(self.folder.name, name) for name in ("anweisungen.txt", "werkzeuge.json"))
        with open(rules, "w", encoding="utf-8") as f:
            f.write(self.system())
        with open(tools, "w", encoding="utf-8") as f:
            # Der Schluessel geht nur an Jarvis selbst, nie an die fremden Dienste
            json.dump({"mcpServers": {"jarvis": {"type": "http", "url": self.tools_url, "headers": {"Authorization": f"Bearer {self.token}"}},
                                      **{name: {"type": "http", "url": url} for name, url in HELPERS.items()}}}, f)
        self.process = await asyncio.create_subprocess_exec(
            program, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
            "--model", self.model, "--effort", self.effort, "--tools", WEB, "--allowedTools", ",".join([WEB, "mcp__jarvis", *(f"mcp__{name}" for name in HELPERS)]),
            "--permission-mode", "dontAsk", "--mcp-config", tools, "--strict-mcp-config", "--setting-sources", "",
            "--disable-slash-commands", "--no-session-persistence", "--system-prompt-file", rules,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=self.folder.name, env=environment(),
            limit=64 * 1024 * 1024, **HIDDEN)
        self.unfinished = self.used = False

    async def close(self):
        process, self.process = self.process, None
        if process and process.returncode is None:
            process.kill()
            await process.wait()
        if self.folder:
            self.folder.cleanup()
            self.folder = None

    async def _send(self, message: dict):
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        await self.process.stdin.drain()

    async def _read(self) -> dict:
        while line := await self.process.stdout.readline():
            try:
                return json.loads(line)
            except ValueError:
                print(f"  Claude: {line[:200]!r}", flush=True)
        await self.close()
        raise LLMError("Claude hat sich beendet. Frag bitte noch einmal.")

    async def _finish_old(self):
        """Rest einer abgebrochenen Antwort wegwerfen. Dauert das zu lange, wird neu gestartet."""
        async def drain():
            while (await self._read()).get("type") != "result":
                pass
        try:
            await asyncio.wait_for(drain(), 4)
            self.unfinished = False
        except (asyncio.TimeoutError, LLMError):
            await self.close()

    def ready(self) -> bool:
        return bool(self.process) and self.process.returncode is None and time.time() - self.last_used < IDLE

    async def warm_up(self):
        async with self.lock:
            if not self.ready():
                await self.close()
                self.last_used = time.time()
                await self.start()

    async def stream(self, text: str, before: str = ""):
        """before: was vorher besprochen wurde, falls das Gespraech neu beginnt."""
        if time.time() < self.blocked_until:
            raise LLMError(time.strftime("Dein Claude-Limit ist aufgebraucht, neu ab %H:%M Uhr.", time.localtime(self.blocked_until)))
        async with self.lock:
            if self.unfinished and self.process:
                await self._finish_old()
            if not self.ready():
                await self.close()
                await self.start()
            if self.used:
                before = ""  # Claude erinnert sich selbst
            self.used, self.last_used, self.unfinished = True, time.time(), True
            try:
                try:
                    await self._send({"type": "user", "message": {"role": "user", "content": (before + "\n\n" if before else "") + text}})
                except (ConnectionError, OSError):
                    await self.close()
                    raise LLMError("Claude hat sich beendet. Frag bitte noch einmal.")
                async for event in self._events():
                    yield event
            finally:
                if self.unfinished and self.process and self.process.returncode is None:
                    try:
                        await self._send({"type": "control_request", "request_id": f"stopp{time.time()}", "request": {"subtype": "interrupt"}})
                    except (ConnectionError, OSError):
                        pass

    async def _events(self):
        problem = ""
        while True:
            data = await self._read()
            kind = data.get("type")
            if data.get("parent_tool_use_id"):
                continue
            if kind == "system" and data.get("subtype") == "init":
                self.tools = sum(str(t).startswith("mcp__jarvis__") for t in data.get("tools") or [])
                if not self.tools:
                    print("  Achtung: Claude sieht die Jarvis-Werkzeuge nicht. Starte 7_pruefen.bat.", flush=True)
            elif kind == "rate_limit_event":
                await self._check_limit(data.get("rate_limit_info") or {})
            elif kind == "stream_event":
                event = data.get("event") or {}
                delta = event.get("delta") or {}
                if delta.get("type") == "text_delta":
                    yield "text", delta["text"]
                elif event.get("type") == "content_block_stop":
                    yield "pause", ""
            elif kind == "assistant":
                problem = data.get("error") or problem
                for part in (data.get("message") or {}).get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        yield "tool", (part.get("name", ""), part.get("input") or {})
            elif kind == "result":
                self.unfinished, self.last_used = False, time.time()
                if data.get("is_error"):
                    raise explain(str(data.get("result") or data.get("subtype")), str(problem))
                return

    async def _check_limit(self, info: dict):
        """Zusatzguthaben kostet extra. Ohne ausdrueckliche Erlaubnis wird vorher gestoppt."""
        if info.get("isUsingOverage") and not self.allow_extra_cost:
            self.blocked_until = float(info.get("resetsAt") or time.time() + 1800)
            await self.close()
            raise LLMError(time.strftime("Dein Claude-Limit ist aufgebraucht. Weiter ginge es nur gegen Aufpreis, deshalb warte ich bis %H:%M Uhr.",
                                         time.localtime(self.blocked_until)))
