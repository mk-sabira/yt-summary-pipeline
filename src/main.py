import argparse
import json
import sys
from dataclasses import asdict

from . import cache
from .chain import get_transcript
from .metrics import Timer, estimate_asr_cost, estimate_cost
from .summarize import summarize
from .transcript.base import AllSourcesFailed, LLMUnavailable, NoSpeech, VideoUnavailable
from .translate import needs_translation, translate_segments
from .video import extract_video_id


def run(url: str, lang: str) -> dict:
    video_id = extract_video_id(url)
    key = cache.make_key(video_id, lang)

    with Timer() as t:
        hit = cache.get(key)
    if hit:
        hit["cached"] = True
        hit["metrics"] = {"processing_seconds": t.seconds, "cost_usd": 0.0}
        return hit

    with Timer() as t:
        source, segments = get_transcript(video_id, lang)
        result, tin, tout = summarize(segments, lang)

        translation = None
        status = "not needed (transcript already in target language)"
        if needs_translation(segments, lang):
            try:
                translated, xin, xout = translate_segments(segments, lang)
                translation = [asdict(s) for s in translated]
                tin += xin
                tout += xout
                status = "translated"
            except (LLMUnavailable, ValueError) as e:
                status = f"failed: {e}"

    llm_cost = estimate_cost(tin, tout)
    asr_cost = 0.0
    if source.startswith("speech_recognition"):
        minutes = (segments[-1].start + segments[-1].duration) / 60
        asr_cost = estimate_asr_cost(minutes)

    output = {
        "video_id": video_id,
        "language": lang,
        "text_source": source,
        "transcript": [asdict(s) for s in segments],
        "translation_status": status,
        "translation": translation,
        "summary": result["summary"],
        "key_points": result["key_points"],
        "cached": False,
        "metrics": {
            "processing_seconds": t.seconds,
            "tokens_in": tin,
            "tokens_out": tout,
            "llm_cost_usd": llm_cost,
            "asr_cost_usd": asr_cost,
            "cost_usd": round(llm_cost + asr_cost, 6),
        },
    }
    cache.put(key, output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="YouTube video summary pipeline")
    parser.add_argument("url")
    parser.add_argument("--lang", choices=["en", "ar"], default="en")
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
