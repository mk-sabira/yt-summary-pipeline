from youtube_transcript_api import YouTubeTranscriptApi

from .base import NoTranscript, Segment, VideoUnavailable

PREFERRED_LANGS = ["en", "ar"]


def fetch_captions(video_id: str) -> list[Segment]:
    api = YouTubeTranscriptApi()
    try:
        fetched = api.fetch(video_id, languages=PREFERRED_LANGS)
    except Exception as e:
        name = type(e).__name__
        if name in ("VideoUnavailable", "VideoUnplayable"):
            raise VideoUnavailable(f"{name}: {e}")
        # Captions disabled, not found, or YouTube blocked us:
        # let the chain try the next fallback.
        raise NoTranscript(f"{name}: {e}")
    return [Segment(s.start, s.duration, s.text) for s in fetched]
