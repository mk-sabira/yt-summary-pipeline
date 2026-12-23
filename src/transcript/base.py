from dataclasses import dataclass


@dataclass
class Segment:
    start: float      # seconds
    duration: float
    text: str


class PipelineError(Exception):
    """Base class for all pipeline errors."""


class VideoUnavailable(PipelineError):
    """Video is private, removed or inaccessible."""


class NoTranscript(PipelineError):
    """This source has no transcript, so try the next fallback."""


class NoSpeech(PipelineError):
    """Audio has no speech, so do not summarize."""


class AllSourcesFailed(PipelineError):
    """Every fallback failed."""


class LLMUnavailable(PipelineError):
    """The language model could not be reached after retries and fallback."""
