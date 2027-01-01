"""Jarvis - Internet ohne Browserfenster: suchen, lesen, Nachrichten, Webseiten oeffnen."""

import asyncio
import re
import webbrowser
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx
from lxml import etree, html

AGENT = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36",
         "Accept-Language": "de-DE,de;q=0.9"}
NEWS_URL = "https://www.tagesschau.de/index~rss2.xml"
# Virenscanner wie Norton pruefen verschluesselte Verbindungen mit einem eigenen Zertifikat, das nur Windows kennt.
# Geprueft wird weiterhin, nur zusaetzlich gegen die Zertifikate, denen das System vertraut.
TRUST = httpx.create_ssl_context()
TRUST.load_default_certs()


def _find(query: str) -> list[dict]:
    from ddgs import DDGS
    return DDGS(timeout=8).text(query, region="de-de", max_results=5)


def page_text(source: bytes, limit: int = 1800) -> str:
    """Lesbarer Text einer Webseite, ohne Menues und Skripte."""
    tree = html.fromstring(source)
    for junk in tree.xpath("//script|//style|//nav|//header|//footer|//aside|//form|//noscript"):
        junk.drop_tree()
    for area in ("//article", "//main", "//body"):
        for node in tree.xpath(area):
            parts = [re.sub(r"\s+", " ", p.text_content()).strip() for p in node.xpath(".//p|.//li|.//h1|.//h2|.//td")]
            text = "\n".join(p for p in parts if len(p) > 40)
            if len(text) > 200:
                return text[:limit]
    return ""


async def read_page(url: str, limit: int = 1800) -> str:
    try:
        async with httpx.AsyncClient(verify=TRUST, timeout=5, follow_redirects=True, headers=AGENT) as http:
            resp = await http.get(url)
        if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
            return ""
        return page_text(resp.content, limit)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, etree.LxmlError):
        return ""


async def search(query: str) -> tuple[str, list[dict]]:
    """Suchen und die beste Seite gleich mitlesen. Liefert (Text fuers Modell, Treffer)."""
    try:
        hits = await asyncio.to_thread(_find, query)
    except Exception as e:  # ddgs wirft bei "nichts gefunden" ebenfalls
        print(f"  Suche: {type(e).__name__}: {e}", flush=True)
        hits = []
    hits = [{"title": h.get("title", ""), "url": h.get("href", ""), "text": h.get("body", "")} for h in hits]
    hits = [h for h in hits if urlparse(h["url"]).scheme in ("http", "https")]
    if not hits:
        return "", []
    pages = await asyncio.gather(*(read_page(h["url"], 1400) for h in hits[:2]))
    text = "\n\n".join(f"{h['title']}: {h['text'][:300]}" for h in hits)
    return text + "\n\n" + "\n\n".join(p for p in pages if p), hits


def icon(word: str) -> str:
    """Ein freies Symbol als SVG-Code, aus Sammlungen mit freier Lizenz (Lucide, Tabler, Phosphor)."""
    try:
        with httpx.Client(verify=TRUST, timeout=8, headers=AGENT) as http:
            found = http.get("https://api.iconify.design/search", params={"query": word, "limit": 32, "prefixes": "lucide,tabler,ph"}).json().get("icons") or []
            if not found:
                return f"{word}: nichts gefunden, versuch ein anderes englisches Wort."
            collection, _, name = str(found[0]).partition(":")
            code = http.get(f"https://api.iconify.design/{collection}/{name}.svg").text.strip()
    except (httpx.HTTPError, ValueError):
        return f"{word}: gerade nicht erreichbar."
    # Fremder Code kommt in die Webseite des Nutzers: nur reine Zeichnungen durchlassen
    if not code.startswith("<svg") or len(code) > 6000 or re.search(r"<(?:script|foreignObject|image|use|a)\b|\bon\w+\s*=|href|javascript:|url\(", code, re.I):
        return f"{word}: nichts Brauchbares gefunden."
    return f"{word}: {code}"


def parse_news(source: bytes, count: int = 6) -> list[dict]:
    items = ET.fromstring(source).iter("item")
    return [{"title": (i.findtext("title") or "").strip(), "url": (i.findtext("link") or "").strip(),
             "text": (i.findtext("description") or "").strip()} for i, _ in zip(items, range(count))]


async def news() -> list[dict]:
    try:
        async with httpx.AsyncClient(verify=TRUST, timeout=6, follow_redirects=True, headers=AGENT) as http:
            return parse_news((await http.get(NEWS_URL)).content)
    except (httpx.HTTPError, ET.ParseError) as e:
        print(f"  Nachrichten: {type(e).__name__}", flush=True)
        return []


def open_url(url: str) -> bool:
    """Webseite im normalen Browser oeffnen. Nur http/https: sonst koennten Programme gestartet werden."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    if urlparse(url).scheme not in ("http", "https"):
        return False
    webbrowser.open(url)
    return True
