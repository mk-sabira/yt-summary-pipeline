import logging

from .transcript.api_provider import fetch_from_api
from .transcript.base import AllSourcesFailed, NoTranscript, Segment, VideoUnavailable
from .transcript.captions import fetch_captions
from .transcript.whisper_asr import transcribe_audio

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("chain")

SOURCES = [
    ("captions", fetch_captions),
    ("transcript_api", fetch_from_api),
    ("speech_recognition", transcribe_audio),
]


def get_transcript(video_id: str) -> tuple[str, list[Segment]]:
    errors = []
    for name, fetch in SOURCES:
        try:
            segments = fetch(video_id)
        except VideoUnavailable:
            raise  # private or removed: no fallback can help
        except NoTranscript as e:
            log.info("%s failed: %s", name, e)
            errors.append(f"{name}: {e}")
            continue
        if segments:
            log.info("Transcript obtained from: %s", name)
            return name, segments
        errors.append(f"{name}: empty result")
    raise AllSourcesFailed("; ".join(errors))
