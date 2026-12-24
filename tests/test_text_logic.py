"""Pure logic: URL parsing, key points, speech check, translation check, ASR word grouping."""
from types import SimpleNamespace

import pytest

from src.summarize import check_speech, validate_key_points
from src.transcript.asr import _group
from src.transcript.base import NoSpeech, Segment
from src.translate import needs_translation
from src.video import extract_video_id


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=BrUKZ4ieH2Q",
    "https://www.youtube.com/watch?list=abc&v=BrUKZ4ieH2Q&t=10s",
    "https://youtu.be/BrUKZ4ieH2Q?si=xyz",
    "https://www.youtube.com/shorts/BrUKZ4ieH2Q",
    "https://www.youtube.com/live/BrUKZ4ieH2Q",
    "https://www.youtube.com/embed/BrUKZ4ieH2Q",
])
def test_video_id_is_found(url):
    assert extract_video_id(url) == "BrUKZ4ieH2Q"


@pytest.mark.parametrize("url", ["", "https://example.com", "https://youtu.be/short"])
def test_bad_url_is_rejected(url):
    with pytest.raises(ValueError):
        extract_video_id(url)


SEGMENTS = [Segment(0, 5, "intro"), Segment(60, 5, "middle"), Segment(3700, 5, "end")]


def test_key_point_times_snap_to_real_segments_and_are_sorted():
    points = [{"time": "1:01:38", "text": "c"}, {"time": "00:55", "text": "b"}]
    assert validate_key_points(points, SEGMENTS) == [
        {"time": "01:00", "seconds": 60, "text": "b"},
        {"time": "1:01:40", "seconds": 3700, "text": "c"},
    ]


@pytest.mark.parametrize("point", [
    {"time": "2:00:00", "text": "after the end"},
    {"time": "soon", "text": "not a time"},
    {"text": "no time"},
    {"time": "00:05", "text": ""},
])
def test_invalid_key_points_are_dropped(point):
    assert validate_key_points([point], SEGMENTS) == []


@pytest.mark.parametrize("segments", [
    [Segment(0, 60, "[Music] ♪♪"), Segment(60, 60, "[موسيقى] [संगीत]")],
    [Segment(0, 600, "hello there")],  # 2 words in 10 minutes
])
def test_music_or_silence_is_rejected(segments):
    with pytest.raises(NoSpeech):
        check_speech(segments)


@pytest.mark.parametrize("text", ["we multiply the two matrices now", "نضرب المصفوفتين الآن معا"])
def test_real_speech_is_accepted(text):
    check_speech([Segment(0, 30, text)])


@pytest.mark.parametrize("text,lang,expected", [
    ("hello world", "en", False),
    ("hello world", "ar", True),
    ("مرحبا بالعالم", "ar", False),
    ("مرحبا بالعالم", "en", True),
    ("नमस्ते दुनिया", "en", True),  # the Hindi case that used to pass as English
])
def test_needs_translation(text, lang, expected):
    assert needs_translation([Segment(0, 1, text)], lang) is expected


def word(text, start, end):
    return SimpleNamespace(text=text, start_offset=f"{start}s", end_offset=f"{end}s")


def test_words_are_grouped_into_segments_of_about_ten_seconds():
    words = [word("a", 0.5, 4), word("b", 4, 10.5), word("c", 11, 12)]
    assert _group(words) == [Segment(0.5, 10.0, "a b"), Segment(11.0, 1.0, "c")]


def test_no_words_gives_no_segments():
    assert _group([]) == []
