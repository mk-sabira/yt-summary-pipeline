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

Give 4 to 8 key points. Each "time" must be a timestamp that appears in the transcript.

TRANSCRIPT:
{transcript_text}
"""


def _parse_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    return json.loads(cleaned)


def summarize(segments: list[Segment], lang: str) -> tuple[dict, int, int]:
    if not segments or not any(s.text.strip() for s in segments):
        raise NoSpeech("Transcript is empty; refusing to summarize.")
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
        return result, total_in, total_out
    raise ValueError(f"Model returned invalid JSON twice: {last_error}")
