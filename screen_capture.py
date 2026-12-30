"""Jarvis - Bildschirm ansehen: Screenshot machen und vom Sprachmodell beschreiben lassen."""

import asyncio
import base64
import io

from PIL import ImageGrab

PROMPT = (
    "Beschreibe kurz auf Deutsch was auf diesem Bildschirm zu sehen ist. "
    "Maximal 2-3 Saetze. Nenne die wichtigsten offenen Programme und Inhalte."
)


def capture_screen() -> bytes:
    """Bildschirm aufnehmen, verkleinern (schneller) und als JPEG zurueckgeben."""
    img = ImageGrab.grab().convert("RGB")
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


async def describe_screen(llm) -> str:
    b64 = base64.b64encode(await asyncio.to_thread(capture_screen)).decode("ascii")
    return await llm.ask([{
        "role": "user",
        "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ],
    }])
