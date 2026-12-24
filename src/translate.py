import json

from .llm import ask
from .summarize import _parse_json
from .transcript.base import Segment

LANG_NAMES = {"en": "English", "ar": "Arabic"}
BATCH = 200


def arabic_ratio(segments: list[Segment]) -> float:
    text = " ".join(s.text for s in segments)
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if "\u0600" <= c <= "\u06FF") / len(letters)


def needs_translation(segments: list[Segment], lang: str) -> bool:
    """Arabic/English only: translate when the transcript's script differs from the target."""
    if lang == "ar":
        return arabic_ratio(segments) < 0.5
    text = " ".join(s.text for s in segments)
    letters = [c for c in text if c.isalpha()]
    latin = sum(1 for c in letters if "a" <= c.lower() <= "z")
    return not letters or latin / len(letters) < 0.5


def _translate_batch(batch: list[Segment], lang: str):
    items = [{"i": n, "t": s.text} for n, s in enumerate(batch)]
    prompt = (
        f"Translate each transcript line into {LANG_NAMES[lang]}.\n"
        "Rules: translate faithfully; do not summarize; do not add or remove information; "
        "keep names and numbers. Return exactly one output item per input item and keep "
        'every "i" value unchanged.\n'
        'Return ONLY a JSON array like [{"i": 0, "t": "translated text"}].\n\n'
        "INPUT:\n" + json.dumps(items, ensure_ascii=False)
    )
    total_in = total_out = 0
    reason = "unknown"
    for _ in range(2):  # one retry if the structure is wrong
        raw, tin, tout = ask(prompt, json_mode=True)
        total_in += tin
        total_out += tout
        try:
            result = _parse_json(raw)
            by_index = {int(r["i"]): str(r["t"]) for r in result}
        except (ValueError, KeyError, TypeError) as e:
            reason = f"unparseable output ({type(e).__name__}), {len(raw)} characters"
            continue
        if set(by_index) == set(range(len(batch))):
            return [by_index[n] for n in range(len(batch))], total_in, total_out
        reason = f"expected {len(batch)} items, got {len(by_index)}"
    raise ValueError(f"translation batch invalid twice: {reason}")


def translate_segments(segments: list[Segment], lang: str):
    """Returns (translated segments with the original timestamps, tokens_in, tokens_out)."""
    out, total_in, total_out = [], 0, 0
    for k in range(0, len(segments), BATCH):
        batch = segments[k : k + BATCH]
        texts, tin, tout = _translate_batch(batch, lang)
        total_in += tin
        total_out += tout
        out.extend(Segment(s.start, s.duration, t) for s, t in zip(batch, texts))
    return out, total_in, total_out
