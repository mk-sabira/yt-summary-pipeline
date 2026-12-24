"""Cache, fallback order, and how each source reports failures."""
from types import SimpleNamespace

import httpx2
import pytest
import requests

from src import cache, chain
from src.transcript import api_provider, asr
from src.transcript.base import AllSourcesFailed, NoTranscript, Segment, VideoUnavailable

SEG = [Segment(0, 5, "hello")]


def test_cache_round_trip_keeps_arabic_and_separates_languages():
    key = cache.make_key("abc", "ar")
    cache.put(key, {"summary": "ملخص"})
    assert cache.get(key) == {"summary": "ملخص"}
    assert cache.get(cache.make_key("abc", "en")) is None


def use_sources(monkeypatch, outcomes):
    """Replace the three real sources. An outcome is an exception to raise or a value to return."""
    called = []

    def make(name, outcome):
        def fetch(video_id, lang):
            called.append(name)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return fetch

    names = ["captions", "transcript_api", "speech_recognition"]
    monkeypatch.setattr(chain, "SOURCES", [(n, make(n, o)) for n, o in zip(names, outcomes)])
    monkeypatch.setattr(chain, "SKIP", set())
    return called


def test_first_source_that_works_is_used(monkeypatch):
    called = use_sources(monkeypatch, [("en, manual", SEG), None, None])
    assert chain.get_transcript("v") == ("captions (en, manual)", SEG)
    assert called == ["captions"]


def test_falls_through_failure_and_empty_result_in_order(monkeypatch):
    called = use_sources(monkeypatch, [NoTranscript("x"), ("", []), ("asr", SEG)])
    assert chain.get_transcript("v")[0] == "speech_recognition (asr)"
    assert called == ["captions", "transcript_api", "speech_recognition"]


def test_unavailable_video_stops_the_chain(monkeypatch):
    called = use_sources(monkeypatch, [VideoUnavailable("gone"), None, None])
    with pytest.raises(VideoUnavailable):
        chain.get_transcript("v")
    assert called == ["captions"]


def test_all_failures_are_listed(monkeypatch):
    use_sources(monkeypatch, [NoTranscript("one"), NoTranscript("two"), NoTranscript("three")])
    with pytest.raises(AllSourcesFailed) as e:
        chain.get_transcript("v")
    assert str(e.value) == "captions: one; transcript_api: two; speech_recognition: three"


def test_skip_switch(monkeypatch):
    called = use_sources(monkeypatch, [("a", SEG), ("b", SEG), None])
    monkeypatch.setattr(chain, "SKIP", {"captions"})
    assert chain.get_transcript("v")[0] == "transcript_api (b)"
    assert called == ["transcript_api"]


def test_supadata_has_a_timeout_and_a_timeout_moves_to_the_next_source(monkeypatch):
    seen = {}

    def fake_get(*args, **kwargs):
        seen.update(kwargs)
        raise requests.Timeout()

    monkeypatch.setattr(requests, "get", fake_get)
    with pytest.raises(NoTranscript, match="Timeout"):
        api_provider.fetch_from_api("v")
    assert seen["timeout"] == api_provider.TIMEOUT_SECONDS


def test_supadata_is_asked_for_the_requested_language(monkeypatch):
    seen = {}
    reply = SimpleNamespace(
        status_code=200,
        json=lambda: {"lang": "ar", "content": [{"offset": 1500, "duration": 2000, "text": "نص"}]},
    )
    monkeypatch.setattr(requests, "get", lambda *a, **kw: seen.update(kw) or reply)
    assert api_provider.fetch_from_api("v", "ar") == ("supadata, ar", [Segment(1.5, 2.0, "نص")])
    assert seen["params"]["lang"] == "ar"


def fake_asr_client(monkeypatch, tmp_path, create):
    monkeypatch.setattr(asr, "download_audio", lambda v: tmp_path / "a.mp3")
    client = SimpleNamespace(
        files=SimpleNamespace(upload=lambda file: SimpleNamespace(uri="u", mime_type="audio/mpeg")),
        interactions=SimpleNamespace(create=create),
    )
    monkeypatch.setattr(asr.genai, "Client", lambda **kw: client)


class InteractionsError(Exception):
    """Shaped like the SDK's interactions errors: status_code, and no `code`."""

    status_code = 503


def test_asr_503_is_retried_then_reported_as_no_transcript(monkeypatch, tmp_path):
    calls = []

    def create(**kw):
        calls.append(1)
        raise InteractionsError()

    fake_asr_client(monkeypatch, tmp_path, create)
    with pytest.raises(NoTranscript, match="503"):
        asr.transcribe_audio("v")
    assert len(calls) == 3


def test_asr_timeout_is_not_retried(monkeypatch, tmp_path):
    calls = []

    def create(**kw):
        calls.append(1)
        raise httpx2.ReadTimeout("slow")

    fake_asr_client(monkeypatch, tmp_path, create)
    with pytest.raises(NoTranscript, match="ReadTimeout"):
        asr.transcribe_audio("v")
    assert len(calls) == 1
