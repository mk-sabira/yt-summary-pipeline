import argparse
import json
import logging
import os
import sys
from dataclasses import asdict

from . import cache
from .chain import get_transcript
from .metrics import Timer, Usage, estimate_asr_cost
from .summarize import summarize
from .transcript.base import (
    AllSourcesFailed,
    LLMUnavailable,
    NoSpeech,
    PipelineError,
    Segment,
    VideoUnavailable,
)
from .translate import needs_translation, translate_segments
from .video import extract_video_id

log = logging.getLogger("main")
OUTPUT_DIR = "output"


def _test_switches_on() -> bool:
    """Test runs may use a shortened transcript or a forced source: keep them out of the cache."""
    return bool(os.getenv("SKIP_SOURCES") or os.getenv("ASR_MAX_SECONDS"))


def _is_complete(saved: dict, lang: str) -> bool:
    """False for a cached result that should have a translation but does not: saved by an
    older version, or saved after the translation failed. Such entries are recomputed."""
    segments = [Segment(**s) for s in saved["transcript"]]
    if not needs_translation(segments, lang):
        return True
    translation = saved.get("translation") or []
    return saved.get("translation_status") == "translated" and len(translation) == len(segments)


def run(url: str, lang: str) -> dict:
    video_id = extract_video_id(url)
    key = cache.make_key(video_id, lang)

    use_cache = not _test_switches_on()
    with Timer() as t:
        hit = cache.get(key) if use_cache else None
    if hit and not _is_complete(hit, lang):
        log.info("Cached result has no complete translation; computing it again")
        hit = None
    if hit:
        hit["cached"] = True
        hit["metrics"] = {"processing_seconds": t.seconds, "cost_usd": 0.0}
        return hit

    with Timer() as t:
        source, segments = get_transcript(video_id, lang)
        asr_cost = 0.0
        if source.startswith("speech_recognition"):
            minutes = (segments[-1].start + segments[-1].duration) / 60
            asr_cost = estimate_asr_cost(minutes)

        summary_usage, translation_usage = Usage(), Usage()
        try:
            result = summarize(segments, lang, summary_usage)
        except (PipelineError, ValueError):
            log.warning(
                "Failed after spending about $%.6f (LLM %.6f, speech recognition %.6f)",
                summary_usage.cost + asr_cost, summary_usage.cost, asr_cost,
            )
            raise

        translation = None
        status = "not needed (transcript already in target language)"
        if needs_translation(segments, lang):
            try:
                translated = translate_segments(segments, lang, translation_usage)
                translation = [asdict(s) for s in translated]
                status = "translated"
            except (LLMUnavailable, ValueError) as e:
                status = f"failed: {e}"

    llm_cost = round(summary_usage.cost + translation_usage.cost, 6)

    output = {
        "video_id": video_id,
        "language": lang,
        "text_source": source,
        "summary_model": summary_usage.models[-1],
        "translation_models": translation_usage.models,
        "transcript": [asdict(s) for s in segments],
        "translation_status": status,
        "translation": translation,
        "summary": result["summary"],
        "key_points": result["key_points"],
        "cached": False,
        "metrics": {
            "processing_seconds": t.seconds,
            "tokens_in": summary_usage.tokens_in + translation_usage.tokens_in,
            "tokens_out": summary_usage.tokens_out + translation_usage.tokens_out,
            "llm_cost_usd": llm_cost,
            "asr_cost_usd": asr_cost,
            "cost_usd": round(llm_cost + asr_cost, 6),
        },
    }
    if use_cache:
        cache.put(key, output)
    return output


def save_result(output: dict, path: str) -> None:
    """Write the full result, including every transcript and translation segment, as UTF-8 JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
        f.write("\n")


def auto_path(output: dict) -> str:
    """output/<video_id>_<lang>.json. Test runs get their own name, so that a
    shortened result never overwrites a full one."""
    partial = "_partial" if _test_switches_on() else ""
    return os.path.join(OUTPUT_DIR, f"{output['video_id']}_{output['language']}{partial}.json")


def main() -> int:
    parser = argparse.ArgumentParser(description="YouTube video summary pipeline")
    parser.add_argument("url")
    parser.add_argument("--lang", choices=["en", "ar"], default="en")
    parser.add_argument("--out", metavar="PATH", help=f"save the full result to PATH instead of {OUTPUT_DIR}/")
    args = parser.parse_args()

    try:
        output = run(args.url, args.lang)
    except ValueError as e:
        print(f"Error: {e}")
        return 1
    except VideoUnavailable:
        print("Error: this video is private, removed or inaccessible.")
        return 1
    except NoSpeech as e:
        print(f"Error: no usable speech found. {e}")
        return 1
    except LLMUnavailable:
        print("Error: the AI service is temporarily unavailable. Please try again later.")
        return 1
    except AllSourcesFailed as e:
        print(f"Error: could not get a transcript from any source. {e}")
        return 1

    printable = {k: v for k, v in output.items() if k not in ("transcript", "translation")}
    printable["transcript_segments"] = len(output["transcript"])
    translation = output.get("translation")
    if translation:
        printable["translation_segments"] = len(translation)
        printable["translation_preview"] = translation[:3]
    print(json.dumps(printable, ensure_ascii=False, indent=2))

    # Messages about saving go to stderr, so that stdout stays valid JSON.
    if args.out:
        try:
            save_result(output, args.out)
        except OSError as e:
            print(f"Error: could not save the result to {args.out}: {e.strerror}", file=sys.stderr)
            return 1
        print(f"Full result saved to {args.out}", file=sys.stderr)
    else:
        path = auto_path(output)
        try:
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            save_result(output, path)
        except OSError as e:
            # The result is already on the screen, so this is not worth failing the run.
            print(f"Warning: could not save the result to {path}: {e.strerror}", file=sys.stderr)
        else:
            print(f"Saved full result: {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
