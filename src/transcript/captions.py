from youtube_transcript_api import YouTubeTranscriptApi

from .base import NoTranscript, Segment, VideoUnavailable

OTHER_LANGS = ["en", "ar"]


def _choose(tracks, lang):
    """Pick a track: requested language first, then en, then ar.
    Within a language, manual captions beat auto-generated ones."""
    order = [lang] + [c for c in OTHER_LANGS if c != lang]
    for code in order:
        for want_manual in (True, False):
            for t in tracks:
                same_lang = t.language_code.split("-")[0] == code
                if same_lang and (not t.is_generated) == want_manual:
                    return t
    return None


def fetch_captions(video_id: str, lang: str = "en"):
    """Returns (detail, segments); detail says which track was used."""
    api = YouTubeTranscriptApi()
    try:
        tracks = list(api.list(video_id))
    except Exception as e:
        name = type(e).__name__
        if name in ("VideoUnavailable", "VideoUnplayable"):
            raise VideoUnavailable(f"{name}: {e}")
        raise NoTranscript(f"{name}: {e}")

    track = _choose(tracks, lang)
    if track is None:
        raise NoTranscript("No caption track in a supported language")
    try:
        fetched = track.fetch()
    except Exception as e:
        raise NoTranscript(f"{type(e).__name__}: {e}")

    kind = "auto-generated" if track.is_generated else "manual"
    segments = [Segment(s.start, s.duration, s.text) for s in fetched]
    return f"{track.language_code}, {kind}", segments
