import logging
import os
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from ..llm import RETRY_CODES
from .base import NoSpeech, NoTranscript, Segment

load_dotenv()
log = logging.getLogger("asr")

AUDIO_DIR = Path("audio")
ASR_MODEL = os.getenv("ASR_MODEL", "gemini-transcribe-1")
TIMEOUT_SECONDS = float(os.getenv("ASR_TIMEOUT_SECONDS") or 600)  # per request
GROUP_SECONDS = 10.0  # words are grouped into segments of about this length


def download_audio(video_id: str) -> Path:
    """Download audio as mp3 with yt-dlp. Set ASR_MAX_SECONDS to fetch only the start (testing)."""
    limit = os.getenv("ASR_MAX_SECONDS")
    suffix = f"_first{limit}s" if limit else ""
    AUDIO_DIR.mkdir(exist_ok=True)
    target = AUDIO_DIR / f"{video_id}{suffix}.mp3"
    if target.exists():
        return target
    cmd = [
        sys.executable, "-m", "yt_dlp", "-x", "--audio-format", "mp3",
        "-o", str(AUDIO_DIR / f"{video_id}{suffix}.%(ext)s"),
    ]
    if limit:
        cmd += ["--download-sections", f"*0-{limit}"]
    cmd.append(f"https://www.youtube.com/watch?v={video_id}")
    log.info("Downloading audio (this can take a while)...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not target.exists():
        last = (result.stderr.strip().splitlines() or ["unknown error"])[-1]
        raise NoTranscript(f"audio download failed: {last}")
    return target


def _seconds(value) -> float:
    return float(str(value).rstrip("s"))


def _timed_words(response):
    for step in getattr(response, "steps", None) or []:
        for content in getattr(step, "content", None) or []:
            for ann in getattr(content, "annotations", None) or []:
                if getattr(ann, "type", None) != "word_info":
                    continue
                if getattr(ann, "start_offset", None) is None:
                    continue
                if getattr(ann, "end_offset", None) is None:
                    continue
                yield ann


def _group(words) -> list[Segment]:
    segments, current, start, end = [], [], None, 0.0
    for w in words:
        s, e = _seconds(w.start_offset), _seconds(w.end_offset)
        if start is None:
            start = s
        current.append(w.text)
        end = e
        if end - start >= GROUP_SECONDS:
            segments.append(Segment(start, end - start, " ".join(current)))
            current, start = [], None
    if current:
        segments.append(Segment(start, end - start, " ".join(current)))
    return segments


def _error_code(e: Exception):
    """HTTP status if there is one, else the error type (timeouts, lost connections).
    The interactions API raises different exception classes from the rest of the SDK,
    with `status_code` instead of `code`."""
    return getattr(e, "code", None) or getattr(e, "status_code", None) or type(e).__name__


def transcribe_audio(video_id: str, lang: str = "en"):
    """Fallback 3: speech recognition. Returns (detail, segments)."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")
    path = download_audio(video_id)
    client = genai.Client(api_key=key, http_options={
        "api_version": "v1beta",
        "timeout": int(TIMEOUT_SECONDS * 1000),
        "retry_options": {"attempts": 1},  # we retry below; avoid retrying twice over
    })

    try:
        audio_file = client.files.upload(file=str(path))
    except Exception as e:
        raise NoTranscript(f"audio upload failed ({_error_code(e)})")

    response = None
    for attempt in range(3):
        try:
            response = client.interactions.create(
                model=ASR_MODEL,
                input=[{
                    "type": "audio",
                    "uri": audio_file.uri,
                    "mime_type": audio_file.mime_type,
                }],
                generation_config={
                    "transcription_config": {
                        "mode": {"type": "verbatim", "timestamp_granularities": ["word"]}
                    }
                },
            )
            break
        except Exception as e:
            code = _error_code(e)
            if code in RETRY_CODES and attempt < 2:
                wait = 2 * 2**attempt
                log.warning("ASR error %s, retrying in %ss", code, wait)
                time.sleep(wait)
                continue
            raise NoTranscript(f"transcription failed ({code})")

    text = (getattr(response, "output_text", "") or "").strip()
    if not text:
        raise NoSpeech("No speech detected in the audio.")
    segments = _group(_timed_words(response))
    if not segments:
        raise NoTranscript("Transcription returned no word timestamps.")
    limit = os.getenv("ASR_MAX_SECONDS")
    return f"{ASR_MODEL}, first {limit}s only" if limit else ASR_MODEL, segments
