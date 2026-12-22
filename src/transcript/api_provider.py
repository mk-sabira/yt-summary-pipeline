from .base import NoTranscript, Segment


def fetch_from_api(video_id: str) -> list[Segment]:
    raise NoTranscript("Third-party API source not implemented yet")
