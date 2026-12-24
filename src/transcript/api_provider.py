import logging
import os

import requests
from dotenv import load_dotenv

from .base import NoTranscript, Segment

load_dotenv()
log = logging.getLogger("api_provider")

ENDPOINT = "https://api.supadata.ai/v1/transcript"
TIMEOUT_SECONDS = 60


def fetch_from_api(video_id: str, lang: str = "en"):
    """Fallback 2: third-party transcript API (Supadata, native captions only).
    Returns (detail, segments). Skipped cleanly when no API key is configured."""
    key = os.getenv("SUPADATA_API_KEY")
    if not key or key == "your_key_here":
        raise NoTranscript("SUPADATA_API_KEY not configured")

    try:
        r = requests.get(
            ENDPOINT,
            params={
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "mode": "native",
                "lang": lang,  # preferred track; Supadata returns another one if it is missing
            },
            headers={"x-api-key": key},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as e:
        raise NoTranscript(f"provider unreachable: {type(e).__name__}")

    if r.status_code != 200:
        # 202 would mean an asynchronous job, which this PoC does not handle.
        raise NoTranscript(f"provider returned HTTP {r.status_code}")

    try:
        data = r.json()
    except ValueError:
        raise NoTranscript("provider returned invalid JSON")
    items = data.get("content")
    if not isinstance(items, list) or not items:
        raise NoTranscript("provider returned no transcript content")

    segments = [
        Segment(i["offset"] / 1000, i.get("duration", 0) / 1000, i["text"])
        for i in items
        if i.get("text", "").strip()
    ]
    return f"supadata, {data.get('lang', '?')}", segments
