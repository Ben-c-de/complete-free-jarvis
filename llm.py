"""
Jarvis - Gehirn (kostenlos).

  ollama  - laeuft komplett auf dem eigenen PC, braucht keinen Schluessel
  gemini  - Google Gemini, kostenloses Kontingent, braucht einen Gratis-Schluessel
"""

import asyncio
import json
import re
import shutil
import subprocess

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
OLLAMA_MODEL = "gemma3:4b"
# Immer gleich lassen: ein anderer Wert zwingt Ollama, das Modell neu zu laden.
CONTEXT = 4096


class LLMError(Exception):
    """Fehler mit einer Meldung, die Jarvis dem Nutzer vorlesen kann."""


def read_json(text: str) -> dict:
    """JSON aus einer Antwort holen, auch wenn Text oder ``` drumherum steht."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise LLMError("Das Ergebnis war unbrauchbar. Ein zweiter Versuch hilft oft.")
    return data


def _native(message: dict) -> dict:
    """Nachricht mit Bild in das Format von Ollama umwandeln."""
    if isinstance(message["content"], str):
        return message
    texts = [p["text"] for p in message["content"] if p["type"] == "text"]
    images = [p["image_url"]["url"].partition(",")[2] for p in message["content"] if p["type"] == "image_url"]
    return {"role": message["role"], "content": "\n".join(texts), "images": images}


class LLM:
    def __init__(self, config: dict, client: httpx.AsyncClient | None = None):
        self.provider = config.get("llm_provider", "gemini")
        self.http = client or httpx.AsyncClient(timeout=httpx.Timeout(300, connect=5))
        self.headers = {}
        self.think = {"think": False}  # Nachdenk-Modelle sollen sofort antworten
        self.speed = 0.0               # Woerter-Stuecke pro Sekunde bei der letzten Antwort
        if self.provider == "gemini":
            self.url = GEMINI_URL
            self.models = config.get("gemini_models") or GEMINI_MODELS
            self.headers["Authorization"] = f"Bearer {config.get('gemini_api_key', '').strip()}"
        elif self.provider == "ollama":
            self.base = config.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
            self.url = f"{self.base}/api/chat"
            self.models = [config.get("ollama_model") or OLLAMA_MODEL]
        else:
            raise ValueError(f"Unbekannter llm_provider in config.json: {self.provider}")

    async def ask(self, messages: list, system: str = "", schema: dict | None = None, limit: int = 400) -> str:
        """Ganze Antwort auf einmal."""
        return "".join([part async for part in self.stream(messages, system, schema, limit)]).strip()

    async def ask_json(self, prompt: str, schema: dict) -> dict:
        """Antwort in fester Form, z. B. fuer Praesentationen."""
        return read_json(await self.ask([{"role": "user", "content": prompt}], schema=schema, limit=2500))

    def _body(self, model: str, messages: list, schema: dict | None, limit: int) -> dict:
        if self.provider == "ollama":
            body = {
                "model": model,
                "messages": [_native(m) for m in messages],
                "stream": True,
                "keep_alive": "60m",
                "options": {"num_ctx": CONTEXT, "num_predict": limit},
                **self.think,
            }
            return {**body, "format": schema} if schema else body
        # Bei Gemini zaehlt auch das "Nachdenken" mit, deshalb grosszuegig
        body = {"model": model, "messages": messages, "max_tokens": max(limit, 2000), "stream": True, "reasoning_effort": "low"}
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "antwort", "schema": schema}}
        return body

    def _read_line(self, line: str) -> str:
        """Textstueck aus einer Zeile des Datenstroms."""
        if self.provider == "ollama":
            if not line.strip():
                return ""
            data = json.loads(line)
            if data.get("error"):
                raise LLMError(f"Ollama meldet: {str(data['error'])[:150]}")
            if data.get("done") and data.get("eval_duration"):
                self.speed = data.get("eval_count", 0) / data["eval_duration"] * 1e9
                print(f"  Tempo: {self.speed:.0f} Token/s, Vorlauf {data.get('prompt_eval_duration', 0) / 1e9:.1f} s", flush=True)
            return (data.get("message") or {}).get("content") or ""
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            return ""
        choices = json.loads(line[5:]).get("choices") or [{}]
        return (choices[0].get("delta") or {}).get("content") or ""

    async def stream(self, messages: list, system: str = "", schema: dict | None = None, limit: int = 400):
        """Antwort Stueck fuer Stueck, damit Jarvis frueher zu sprechen beginnt."""
        if system:
            messages = [{"role": "system", "content": system}] + messages

        problem = ""
        attempts = list(self.models)
        while attempts:
            model = attempts.pop(0)
            started = False
            try:
                async with self.http.stream("POST", self.url, headers=self.headers,
                                            json=self._body(model, messages, schema, limit)) as resp:
                    if resp.status_code != 200:
                        await resp.aread()
                        if self.think and self.provider == "ollama" and "think" in resp.text:
                            self.think = {}  # dieses Modell kennt den Schalter nicht
                            attempts.insert(0, model)
                            continue
                        problem = self._explain(resp, model)
                        continue
                    async for line in resp.aiter_lines():
                        if text := self._read_line(line):
                            started = True
                            yield text
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if self.provider == "ollama":
                    raise LLMError("Ollama ist nicht erreichbar. Bitte das Programm Ollama starten.")
                raise LLMError("Ich erreiche Google nicht. Bitte die Internetverbindung pruefen.")
            except httpx.HTTPError as e:
                problem = f"Das Sprachmodell antwortet nicht ({type(e).__name__})."
            else:
                problem = "Das Sprachmodell hat eine leere Antwort geliefert."
            if started:
                return
        raise LLMError(problem)

    def _explain(self, resp, model: str) -> str:
        """Fehler verstaendlich machen. Aussichtslose Fehler brechen sofort ab."""
        print(f"  LLM-Fehler {resp.status_code} ({model}): {resp.text[:300]}", flush=True)
        if self.provider == "gemini" and (resp.status_code in (401, 403) or "API key not valid" in resp.text):
            raise LLMError("Der Gemini-Schluessel wird nicht akzeptiert. Bitte in der Datei config.json pruefen.")
        if resp.status_code == 404 and self.provider == "ollama":
            raise LLMError(f"Das Modell {model} fehlt. Es laesst sich mit ollama pull herunterladen.")
        if resp.status_code == 429:
            return "Das kostenlose Kontingent ist gerade erschoepft. Bitte spaeter erneut versuchen."
        return f"Das Sprachmodell meldet Fehler {resp.status_code}."

    async def installed(self) -> list[str]:
        """Modelle, die auf diesem PC bereitliegen."""
        if self.provider != "ollama":
            return self.models[:1]
        try:
            resp = await self.http.get(f"{self.base}/api/tags", timeout=4)
            names = [m["name"] for m in resp.json()["models"]]
        except (httpx.HTTPError, ValueError, KeyError):
            names = []
        return names if self.models[0] in names else [self.models[0], *names]

    async def is_running(self) -> bool:
        try:
            return (await self.http.get(f"{self.base}/api/tags", timeout=2)).status_code == 200
        except httpx.HTTPError:
            return False

    async def where(self) -> str:
        """Rechnet Ollama auf der Grafikkarte oder nur auf dem Prozessor?"""
        if self.provider != "ollama":
            return "bei Google"
        try:
            loaded = (await self.http.get(f"{self.base}/api/ps", timeout=4)).json()["models"][0]
            share = loaded.get("size_vram", 0) / max(loaded.get("size", 1), 1)
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            return "noch gar nicht, es ist kein Modell geladen"
        if share > 0.95:
            return "komplett auf der Grafikkarte"
        return "nur auf dem Prozessor, das ist langsam" if share < 0.05 else f"zu {share:.0%} auf der Grafikkarte"

    async def warm_up(self, system: str = ""):
        """Ollama starten, Modell laden und die Anweisungen vorab lesen lassen: dann kommt die erste Antwort schneller."""
        if self.provider != "ollama":
            return
        messages = [{"role": "system", "content": system}, {"role": "user", "content": "Hallo"}] if system else []
        body = self._body(self.models[0], messages, None, 1)
        body["stream"] = False
        for attempt in range(10):
            try:
                await self.http.post(self.url, json=body)
                return
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 0:
                    program = shutil.which("ollama")
                    if not program:
                        return
                    subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                await asyncio.sleep(1)
            except httpx.HTTPError:
                return
