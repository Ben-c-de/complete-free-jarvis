"""
Jarvis - Gehirn (kostenlos).

Zwei Anbieter, beide ueber dieselbe Schnittstelle ("OpenAI-kompatibel"):
  gemini  - Google Gemini, kostenloses Kontingent, braucht einen Gratis-Schluessel
  ollama  - laeuft komplett auf dem eigenen PC, braucht keinen Schluessel
"""

import asyncio
import json
import shutil
import subprocess

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
OLLAMA_MODEL = "gemma3:4b"


class LLMError(Exception):
    """Fehler mit einer Meldung, die Jarvis dem Nutzer vorlesen kann."""


class LLM:
    def __init__(self, config: dict, client: httpx.AsyncClient | None = None):
        self.provider = config.get("llm_provider", "gemini")
        self.http = client or httpx.AsyncClient(timeout=120)
        self.headers = {}
        if self.provider == "gemini":
            self.url = GEMINI_URL
            self.models = config.get("gemini_models") or GEMINI_MODELS
            self.headers["Authorization"] = f"Bearer {config.get('gemini_api_key', '').strip()}"
        elif self.provider == "ollama":
            base = config.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
            self.url = f"{base}/v1/chat/completions"
            self.models = [config.get("ollama_model") or OLLAMA_MODEL]
        else:
            raise ValueError(f"Unbekannter llm_provider in config.json: {self.provider}")

    async def ask(self, messages: list, system: str = "") -> str:
        """Ganze Antwort auf einmal."""
        return "".join([part async for part in self.stream(messages, system)]).strip()

    async def stream(self, messages: list, system: str = ""):
        """Antwort Stueck fuer Stueck, damit Jarvis frueher zu sprechen beginnt."""
        if system:
            messages = [{"role": "system", "content": system}] + messages

        problem = ""
        for model in self.models:
            # max_tokens grosszuegig: bei Gemini zaehlt auch das "Nachdenken" mit.
            body = {"model": model, "messages": messages, "max_tokens": 2000, "stream": True}
            if self.provider == "gemini":
                body["reasoning_effort"] = "low"
            started = False
            try:
                async with self.http.stream("POST", self.url, headers=self.headers, json=body) as resp:
                    if resp.status_code != 200:
                        await resp.aread()
                        problem = self._explain(resp, model)
                        continue
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                            continue
                        choices = json.loads(line[5:]).get("choices") or [{}]
                        text = (choices[0].get("delta") or {}).get("content")
                        if text:
                            started = True
                            yield text
            except httpx.ConnectError:
                if self.provider == "ollama":
                    raise LLMError("Ollama ist nicht erreichbar. Bitte starten Sie das Programm Ollama.")
                raise LLMError("Ich erreiche Google nicht. Bitte pruefen Sie die Internetverbindung.")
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
            raise LLMError("Der Gemini-Schluessel wird nicht akzeptiert. Bitte pruefen Sie ihn in der Datei config.json.")
        if resp.status_code == 404 and self.provider == "ollama":
            raise LLMError(f"Das Modell {model} fehlt. Bitte laden Sie es mit ollama pull herunter.")
        if resp.status_code == 429:
            return "Das kostenlose Kontingent ist gerade erschoepft. Bitte versuchen Sie es spaeter erneut."
        return f"Das Sprachmodell meldet Fehler {resp.status_code}."

    async def warm_up(self):
        """Ollama starten falls noetig und das Modell eine Stunde im Speicher halten."""
        if self.provider != "ollama":
            return
        url = self.url.replace("/v1/chat/completions", "/api/generate")
        body = {"model": self.models[0], "keep_alive": "60m"}
        for attempt in range(10):
            try:
                await self.http.post(url, json=body)
                return
            except httpx.ConnectError:
                if attempt == 0:
                    program = shutil.which("ollama")
                    if not program:
                        return
                    subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                await asyncio.sleep(1)
            except httpx.HTTPError:
                return
