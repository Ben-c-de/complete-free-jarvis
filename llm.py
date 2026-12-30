"""
Jarvis - Gehirn (kostenlos).

Zwei Anbieter, beide ueber dieselbe Schnittstelle ("OpenAI-kompatibel"):
  gemini  - Google Gemini, kostenloses Kontingent, braucht einen Gratis-Schluessel
  ollama  - laeuft komplett auf dem eigenen PC, braucht keinen Schluessel
"""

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
        if system:
            messages = [{"role": "system", "content": system}] + messages

        problem = ""
        for model in self.models:
            # max_tokens grosszuegig: bei Gemini zaehlt auch das "Nachdenken" mit.
            body = {"model": model, "messages": messages, "max_tokens": 2000}
            if self.provider == "gemini":
                body["reasoning_effort"] = "low"
            try:
                resp = await self.http.post(self.url, headers=self.headers, json=body)
            except httpx.ConnectError:
                if self.provider == "ollama":
                    raise LLMError("Ollama ist nicht erreichbar. Bitte starten Sie das Programm Ollama.")
                raise LLMError("Ich erreiche Google nicht. Bitte pruefen Sie die Internetverbindung.")
            except httpx.HTTPError as e:
                problem = f"Das Sprachmodell antwortet nicht ({type(e).__name__})."
                continue

            if resp.status_code == 200:
                text = (resp.json()["choices"][0]["message"].get("content") or "").strip()
                if text:
                    return text
                problem = "Das Sprachmodell hat eine leere Antwort geliefert."
                continue

            print(f"  LLM-Fehler {resp.status_code} ({model}): {resp.text[:300]}", flush=True)
            if resp.status_code in (401, 403) or "API key not valid" in resp.text:
                raise LLMError("Der Gemini-Schluessel wird nicht akzeptiert. Bitte pruefen Sie ihn in der Datei config.json.")
            if resp.status_code == 429:
                problem = "Das kostenlose Kontingent ist gerade erschoepft. Bitte versuchen Sie es spaeter erneut."
            elif resp.status_code == 404 and self.provider == "ollama":
                raise LLMError(f"Das Modell {model} fehlt. Bitte laden Sie es mit ollama pull herunter.")
            else:
                problem = f"Das Sprachmodell meldet Fehler {resp.status_code}."
        raise LLMError(problem)
