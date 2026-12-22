from .base import NoTranscript, Segment


def transcribe_audio(video_id: str) -> list[Segment]:
    raise NoTranscript("Speech recognition source not implemented yet")
