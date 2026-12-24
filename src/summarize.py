import json
import re

from .llm import ask
from .transcript.base import NoSpeech, Segment

LANG_NAMES = {"en": "English", "ar": "Arabic"}


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def transcript_to_text(segments: list[Segment]) -> str:
    return "\n".join(f"[{fmt_time(s.start)}] {s.text}" for s in segments)


def build_prompt(transcript_text: str, lang: str) -> str:
    language = LANG_NAMES[lang]
    return f"""You summarize video transcripts. Use ONLY the transcript below.
Do not add facts that are not in it. If the transcript is empty or meaningless, return {{"error": "no_content"}}.

Write the output in {language}.
Return ONLY valid JSON, with no markdown and no extra text, in this format:
{{"summary": "a short paragraph",
  "key_points": [{{"time": "MM:SS", "text": "one key point"}}]}}

Give 4 to 8 key points. Each "time" must be copied exactly from the transcript line where that point STARTS to be discussed. Never invent or estimate a time.

TRANSCRIPT:
{transcript_text}
"""


def _parse_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    return json.loads(cleaned)


def _to_seconds(t):
    parts = str(t).strip().split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    return None


def validate_key_points(key_points, segments):
    """Snap each time to the nearest real segment start; drop invalid ones."""
    starts = [s.start for s in segments]
    end = segments[-1].start + segments[-1].duration
    cleaned = []
    for kp in key_points:
        sec = _to_seconds(kp.get("time", ""))
        if sec is None or sec > end + 5 or not kp.get("text"):
            continue
        nearest = min(starts, key=lambda x: abs(x - sec))
        cleaned.append(
            {"time": fmt_time(nearest), "seconds": int(nearest), "text": kp["text"]}
        )
    cleaned.sort(key=lambda k: k["seconds"])
    return cleaned


_TAGS = re.compile(r"\[[^\]]*\]|[♪♫♬]")


def speech_words(segments) -> int:
    """Count real words after removing bracketed tags like [Music] in any language."""
    text = _TAGS.sub(" ", " ".join(s.text for s in segments))
    return len([w for w in text.split() if any(c.isalpha() for c in w)])


def check_speech(segments) -> None:
    minutes = max((segments[-1].start + segments[-1].duration) / 60, 1 / 60)
    words = speech_words(segments)
    if words == 0 or words / minutes < 3:
        raise NoSpeech(
            f"Transcript has almost no spoken words ({words} words in {minutes:.0f} min); "
            "likely music or silence."
        )


def summarize(segments: list[Segment], lang: str) -> tuple[dict, int, int]:
    if not segments or not any(s.text.strip() for s in segments):
        raise NoSpeech("Transcript is empty; refusing to summarize.")
    check_speech(segments)
    prompt = build_prompt(transcript_to_text(segments), lang)
    total_in = total_out = 0
    last_error = None
    for attempt in range(2):  # one retry if the JSON is still invalid
        raw, tin, tout = ask(prompt, json_mode=True)
        total_in += tin
        total_out += tout
        try:
            result = _parse_json(raw)
        except json.JSONDecodeError as e:
            last_error = e
            continue
        if "error" in result:
            raise NoSpeech("Model found no meaningful content in the transcript.")
        result["key_points"] = validate_key_points(result.get("key_points", []), segments)
        if not result["key_points"]:
            raise ValueError("Model returned no valid key points.")
        return result, total_in, total_out
    raise ValueError(f"Model returned invalid JSON twice: {last_error}")
