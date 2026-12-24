import logging
import os

from .transcript.api_provider import fetch_from_api
from .transcript.base import AllSourcesFailed, NoTranscript, Segment, VideoUnavailable
from .transcript.captions import fetch_captions
from .transcript.asr import transcribe_audio

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("chain")
SKIP = {s.strip() for s in os.getenv("SKIP_SOURCES", "").split(",") if s.strip()}

SOURCES = [
    ("captions", fetch_captions),
    ("transcript_api", fetch_from_api),
    ("speech_recognition", transcribe_audio),
]


def get_transcript(video_id: str, lang: str = "en") -> tuple[str, list[Segment]]:
    errors = []
    for name, fetch in SOURCES:
        if name in SKIP:
            log.info("%s skipped (SKIP_SOURCES)", name)
            errors.append(f"{name}: skipped")
            continue
        try:
            detail, segments = fetch(video_id, lang)
        except VideoUnavailable:
            raise  # private or removed: no fallback can help
        except NoTranscript as e:
            log.info("%s failed: %s", name, str(e).splitlines()[0])
            errors.append(f"{name}: {str(e).splitlines()[0]}")
            continue
        if segments:
            label = f"{name} ({detail})" if detail else name
            log.info("Transcript obtained from: %s", label)
            return label, segments
        errors.append(f"{name}: empty result")
    raise AllSourcesFailed("; ".join(errors))
