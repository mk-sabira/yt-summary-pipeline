# YouTube video summary pipeline

Give it a YouTube link and it returns a short summary and 4 to 8 key points with timestamps, in English or Arabic. If the transcript is in the other language, it is translated too.

This is a proof of concept (Task 1). The production design is Task 2, in [docs/architecture.md](docs/architecture.md).

## Requirements

- Python 3.11 or newer (tested on 3.11). The pinned google-genai and yt-dlp versions do not install on 3.10
- ffmpeg, for videos without captions
- A Gemini API key
- Optional: a Supadata API key, for the second transcript source
- Optional: deno, which yt-dlp uses on YouTube pages. Installing it did not solve our download problem; see [Limitations](#limitations)

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then put your keys in .env
brew install ffmpeg       # macOS
```

`.env` also holds the prices used for cost estimates. The example file has the list prices from 2026-12-24. If a price is missing, that cost is counted as 0, except the fallback model, which then uses the main model's price.

## Usage

Keep the quotes: zsh treats `?` as a special character.

```bash
python -m src.main "https://www.youtube.com/watch?v=BrUKZ4ieH2Q" --lang en
python -m src.main "https://www.youtube.com/watch?v=GRLmXabAia8" --lang ar
python -m src.main "https://www.youtube.com/watch?v=BrUKZ4ieH2Q" --lang en --out result.json   # save to another path
python -m tools.check_captions "https://www.youtube.com/watch?v=BrUKZ4ieH2Q"   # list caption tracks
```

Every successful run, including a cached one, saves the full result to `output/<video_id>_<lang>.json`. Use `--out PATH` to save it somewhere else instead.

### Test switches

| Variable | Effect |
|---|---|
| `SKIP_SOURCES=captions,transcript_api` | Skip sources, to test the fallbacks |
| `ASR_MAX_SECONDS=180` | Only use the first 180 seconds of audio |

```bash
SKIP_SOURCES=captions,transcript_api ASR_MAX_SECONDS=180 \
  python -m src.main "https://www.youtube.com/watch?v=RgaNgj_wcek" --lang ar
```

Runs with a switch on do not read or write the cache, so a shortened transcript is never returned later as the full one. They are saved as `output/<video_id>_<lang>_partial.json`, so they never replace a full result.

## Output

JSON on the screen, shortened here from a real run:

```json
{
  "video_id": "-6H89G8Tn0E",
  "language": "en",
  "text_source": "transcript_api (supadata, ar)",
  "summary_model": "gemini-3.5-flash-lite",
  "translation_models": ["gemini-3.5-flash-lite"],
  "translation_status": "translated",
  "summary": "Vivo the mouse explores the Happy Forest and ...",
  "key_points": [
    {"time": "00:09", "seconds": 9, "text": "Vivo the mouse loves exploring ..."}
  ],
  "cached": false,
  "metrics": {
    "processing_seconds": 16.58,
    "tokens_in": 7030,
    "tokens_out": 4157,
    "llm_cost_usd": 0.012502,
    "asr_cost_usd": 0.0,
    "cost_usd": 0.012502
  },
  "transcript_segments": 171,
  "translation_segments": 171,
  "translation_preview": ["first 3 translated lines"]
}
```

The screen shows only a short preview of the translation. The saved file has the full transcript and translation, with the start, duration and text of each segment. If something fails, you get a one-line error and exit code 1; if only the automatic save fails, you get a warning and the run still succeeds. Costs are estimates from token counts and list prices, not billed amounts.

## How it works

1. **Get the transcript** (`src/chain.py`), stopping at the first source that works:
   1. YouTube captions: requested language first, manual before automatic
   2. Supadata transcript API: existing captions only
   3. Speech recognition: yt-dlp and ffmpeg get the audio, Gemini transcribes it
2. **Check for speech.** Music or silence is rejected instead of summarized.
3. **Summarize** with Gemini. Each key point's time is moved to the nearest real transcript line.
4. **Translate** if needed, in batches of 200 lines, checking that no line is missing.
5. **Save** the result in SQLite. Asking again is free.

Temporary Gemini errors are retried, then a second model is tried.

## Tests

```bash
python -m pytest
```

The tests use fake services and block network access, so they need no keys and cost nothing.

## Limitations

- **YouTube often blocks requests.** It has refused both captions and audio downloads on our networks. The project does not use cookies, proxies or other workarounds.
- **Speech recognition was only tested on 3 minutes** of one Arabic video, plus a short synthetic English clip. A full-length video has not been run.
- **No real English video without captions has been tested.**
- **Arabic accuracy has not been measured.** Automatic captions may contain errors that reach the summary.
- **Downloading YouTube audio is for testing only.** YouTube's terms do not allow it without permission.
- **The speech check is a simple rule** (under 3 words per minute is rejected), tried on one music video and one spoken video. Songs with lyrics pass.
- **Language detection only tells Arabic script from Latin script,** so French, for example, counts as English.
- **Supadata may return a different language** from the one requested. For -6H89G8Tn0E it returned only an Arabic track, although YouTube lists English (auto-generated) for the same video (checked by hand in the browser). Cause not found. The pipeline translated the Arabic text to English, at about $0.0125 instead of about $0.002.
- **If translation fails, asking again repeats the whole run,** including the summary, because a cached result without its translation is not reused.

More detail is in [docs/results.md](docs/results.md) and [NOTES.md](NOTES.md).

## Documents

| File | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Task 2: production design, costs, risks, next steps |
| [docs/providers.md](docs/providers.md) | Transcript and speech-to-text providers compared |
| [docs/results.md](docs/results.md) | Test results |
| [docs/time-log.md](docs/time-log.md) | Actual time spent (my own estimates) |
| [NOTES.md](NOTES.md) | Working notes |
