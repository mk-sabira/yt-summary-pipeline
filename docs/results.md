# Test results

Prices used for cost estimates: LLM $0.30 / 1M input tokens, $2.50 / 1M output tokens (gemini-3.5-flash-lite, paid-tier list price); speech recognition about $0.0032 per audio minute (Google's own estimate on its pricing page, checked 2026-12-24, not checked against an actual bill). Free tiers were used for all runs, so real spend was $0.

## Videos tested

| # | Video | Language | Length | Captions | Text source used | Output | Time (s) | Est. cost (USD) | What I checked by hand |
|---|---|---|---|---|---|---|---|---|---|
| 1 | BrUKZ4ieH2Q (matrices explainer) | EN | about 16 min | manual EN, auto AR | captions (en, manual) | EN summary | 3.7 | 0.0030 | Matrix-multiplication timestamp: model said 06:47, video explains it from 06:07 |
| 1b | same | EN to AR | about 16 min | same | transcript API (Supadata) | AR summary only | 4.1 | 0.0032 | Arabic text has spelling slips ("المصفوفت", "مصفومة") |
| 1c | same | EN to AR | about 16 min | same | transcript API | AR summary + full translation (474 segments) | 36.7 | 0.0350 | Lines 0 and 400 faithful; line 200 added a word not in the fragment |
| 2 | rK0C6Kyizg0 (linear algebra lecture) | EN | 1 h 12 min | yes | captions | EN summary | 5.1 | 0.0083 | Key points at 30:03 and 49:25 matched the video |
| 3 | -6H89G8Tn0E (children's story) | EN | 9 min 43 s | yes | captions | EN summary | 6.1 | 0.0019 | Summary matched the images and captions |
| 3b | -6H89G8Tn0E, 2026-12-24 | AR track to EN | 9 min 43 s | direct captions blocked (RequestBlocked) | transcript API (Supadata returned its Arabic track) | EN summary + full translation (171 segments) | 16.6 | 0.0125 | not checked |
| 3c | same, 2026-12-24, after adding `lang=en` to the Supadata request | AR track to EN | 9 min 43 s | captions skipped (SKIP_SOURCES) | transcript API (still the Arabic track) | EN summary + full translation (171 segments) | 25.5 (one 503, retried) | 0.0125 | not checked |
| 4 | GRLmXabAia8 (interview about Yemen) | AR | 51 min | auto-generated AR only | captions (ar, auto) | AR summary | 5.1 | 0.0056 | Checked by hand against the video: the 85% claim at 21:19 is in the video (correct). Qat phrase at 11:25 (auto-caption: "شجاع القات"): Not verified: I could not confirm by ear what the speaker says at 11:25, so the caption error is unconfirmed. |
| 4b | same | AR to EN | 51 min | same | captions | EN summary | 88.2 (three 503 errors, switched to fallback model) | 0.0055 | not checked |
| 5 | wd7_BB6LcEI (story of Prophet Yunus) | AR | 11 min 15 s | manual in 11 languages | first run used the English translation (bug, fixed); now captions (ar, manual) | AR summary | 8.9 after the fix (12.5 before) | 0.0023 after the fix (0.0026 before) | After the fix the run reports captions (ar, manual); summary not re-checked against the audio |
| 6 | RgaNgj_wcek (children's cartoon) | AR | 1 h 02 min | disabled | speech recognition (gemini-transcribe-1), first 180 s only | AR summary | 11.6 (excludes about 90 s download) | 0.0102 (ASR 0.0091 + LLM 0.0011) | Checked by hand against the audio: the key points at 00:02, 00:45, 01:48 and 02:19 match what is said in the first 3 minutes. |
| 7 | eY1WUZ7lvBM (instrumental music) | n/a | 2 h 15 min | only a Hindi auto track ("[संगीत]") | transcript API | none: rejected | n/a | n/a | Before the fix a summary was produced (bug); after: "no usable speech found (44 words in 134 min)" |
| 8 | aaaaaaaaaaa (nonexistent) | n/a | n/a | n/a | none | clear error "private, removed or inaccessible" | n/a | 0 | n/a |

## Fallback and failure tests

| Test | Result |
|---|---|
| Captions skipped (SKIP_SOURCES) on #1 | Transcript API returned the same 474 segments |
| Captions skipped and no API key | API fallback skipped cleanly, speech recognition used (video #6) |
| Campus network blocked by YouTube (RequestBlocked) | Captions failed with RequestBlocked (observed at 42, before the transcript API fallback existed). Not re-tested with the API fallback on that network |
| YouTube blocked direct captions again (2026-12-24, video #3b) | Captions failed with RequestBlocked, the chain switched to the transcript API, and the run finished normally |
| yt-dlp with deno, 3-minute download of #6 (2026-12-24) | deno was used, but YouTube refused: "Sign in to confirm you're not a bot". One attempt, no workaround |
| Search for an English video with captions disabled (2026-12-24) | Not possible: the caption check itself was blocked (RequestBlocked) on the first video tried. Stopped there |
| Speech recognition service returns 503 (local fake server, real SDK) | Before the fix: uncaught InternalServerError. After: "transcription failed (503)" and a clean stop |
| Offline test suite (`python -m pytest`) | 47 passed |
| Network down (DNS failure) | All three sources failed; one clear error listing each reason |
| Local synthetic English audio (macOS `say`, about 10 s) | Transcribed correctly through the speech recognition path; not a YouTube video, so it proves the path works but not accuracy |
| Empty audio file (0.01 s) | NoSpeech error, no transcript invented |
| Repeat request (cache) | Returned in 0.0 s, cost 0 |

## Requirement coverage, stated honestly

- Arabic and English: covered (#1 to #6).
- Videos with captions: covered. Without captions: one Arabic video (#6), only its first 3 minutes through speech recognition.
- Longer than 60 minutes: #2 (72 min, via captions). The 62-minute no-caption video (#6) was NOT fully processed.
- Not done: a real English video with captions disabled (English speech recognition tested only on synthetic local audio); full-length speech recognition on a 60+ minute video.

## Known limitations seen in testing

- LLM-chosen timestamps can point inside a section rather than at its start (validated to real transcript times, but not always the best moment).
- Auto-generated Arabic captions may contain errors that pass into the summary (one possible case, unconfirmed); the model also made Arabic spelling slips.
- Per-line translation of caption fragments can add words (line 200 of #1c).
- Full translation costs about 10x the summary; speech recognition costs about 8x the LLM stage.
- YouTube blocked requests from a shared campus network and refused audio downloads from a hotspot ("Sign in to confirm you're not a bot"). Browser cookies were deliberately not used.
- Speech filter threshold (under 3 words per minute) is a heuristic tested on two videos; sung lyrics would count as speech.
- Rows #1 to #7 were measured before 2026-12-24's cost fix: they leave out tokens from answers that were rejected and retried, and #4b uses the main model's price for the fallback model. Both are fixed in the code; the rows were not re-run.
- Supadata returned only an Arabic track (availableLangs: ['ar']) for -6H89G8Tn0E, although YouTube lists English (auto-generated) for the same video (checked by hand in the browser). Cause not found. The pipeline handled it by translating the Arabic text to English, at about $0.0125 instead of about $0.002.
