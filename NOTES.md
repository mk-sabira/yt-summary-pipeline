## Cost notes
- Model: gemini-3.5-flash-lite, paid price $0.30 / 1M input tokens, $2.50 / 1M output tokens (thinking tokens billed as output). Source: Google AI Studio pricing page, checked Dec 2026.
- Measured: ~7,200 input + ~320 output tokens for a 16-min video, about $0.003 per run.
- Rough projection (LLM only, 16-min videos): 500/day is about $1.5/day, about $45/month. Longer videos cost more, cache hits cost $0.
- Timestamp check: added validation that snaps key-point times to real transcript segment starts. Verified manually: matrix multiplication actually starts at 06:07, model still chose 06:47 (inside the explanation, not the start). Known limitation: validation guarantees a real timestamp, not the best one. Possible fix: numbered transcript blocks, model returns block IDs.

## Long video test
- Video: https://www.youtube.com/watch?v=rK0C6Kyizg0, duration: 1:12:06
- Source: captions, 1,126 segments, 24,198 input / 425 output tokens, 5.1 s, $0.0083
- Single-pass summary ran without errors at this length, but did not cover the last 15 minutes (about 24k tokens per hour, model context is 1M)
- Coverage check: Last key point at 57:04 of a 1:12:06 video, so about 15 minutes at the end are not covered. YouSumm's key points for the same video continue to 01:07:28. We have not checked the topics in that last part against the video ourselves.
- Known limitation: very long videos may be summarized unevenly in one pass; production design would use chunk-then-merge.
- Test videos so far (English, all with captions, source = captions): BrUKZ4ieH2Q (16 min, EN + AR output), rK0C6Kyizg0 (72 min, $0.0083), -6H89G8Tn0E (about 10 min children's story, $0.0019). Spot-checked key points against the video: matched.
- Hit a Gemini 503 "high demand" error during testing. Added retry with backoff plus fallback model (gemini-3.1-flash-lite). Known limitation: cost estimate uses main-model prices even when the fallback answers. (fixed 2026-12-24, see Small fixes)

## Arabic test (GRLmXabAia8, 51:19, YouTube auto-generated Arabic captions only)
- Source: captions. 849 segments, 14,787 in / ~450 out tokens, about $0.0055, 5 s (AR output).
- English output of the same video: main model returned 503 three times (retries 2 s, 4 s), fallback model answered, total 88 s. Cost estimate uses main-model prices even when the fallback answers. (fixed 2026-12-24)
- Possible caption error visible in the Arabic output ("شجاع القات", likely "شجر القات"). Garbage in, garbage out.
- Spot-check: Checked by hand against the video: the 85% claim at 21:19 is in the video (correct). Qat phrase at 11:25 (auto-caption: "شجاع القات"): Not verified: I could not confirm by ear what the speaker says at 11:25, so the caption error is unconfirmed.
- Different runs/languages pick different key points; the AR run included a numeric claim (85%) that the EN run did not.

## No-caption and manual-caption tests
- RgaNgj_wcek (Arabic, captions disabled): all three sources fail, clean one-line error (fallbacks 2 and 3 not built yet at this point).
- wd7_BB6LcEI (Arabic, 11 manual tracks + ar auto-generated): summarized from captions, 308 segments, ~$0.0026, but the output did not say which caption language was used. Possible issue: language preference list [en, ar] may pick a translated track.
- Environment: yt-dlp 2025.10.14, ffmpeg not installed at this point.

## Fallback chain verified (SKIP_SOURCES switch)
- Captions skipped -> transcript API (Supadata native mode) returned all 474 segments for BrUKZ4ieH2Q, same as direct captions. Times come in milliseconds.
- Captions skipped + no API key -> API fallback skipped cleanly, speech recognition (gemini-transcribe-1) transcribed RgaNgj_wcek (first 180 s). Automatic switching confirmed.
- Supadata free tier: 100 credits/month (verified on the pricing page, 24 Dec 2026); native mode only, so it helps when our IP is blocked but not when captions are disabled.
- Translation test (BrUKZ4ieH2Q, EN transcript -> AR, 474 segments, batches of 200): first run failed twice ("invalid output twice", cause not captured because the error message was uninformative); after improving the error message the same input translated successfully. So the failure is intermittent. Cause not established. The batch-level index check plus one retry is the guard; if the failure rate matters in production, use smaller batches and a stricter output schema.
- Known gap: tokens used by failed or retried LLM calls are not included in the cost estimate when a call ends in an error. (fixed 2026-12-24, see Small fixes)
- Translation language check handles Arabic and English only (script-based).
- Translation spot-check (EN->AR, BrUKZ4ieH2Q): 474/474 segments aligned; lines 0 and 400 faithful. Line 200 ("we pushed a column of the first") was rendered as "...of the matrix": the model filled in context that is not in the fragment. Captions split sentences arbitrarily, and per-line translation invites this kind of drift. Mitigation: translate sentence-level chunks with neighbouring context, or mark translation as machine-generated.
- Cost: full-transcript translation of a 16-min video cost about $0.035 and 37 s, versus about $0.003 and 6 s for the summary alone (about 10x). Production should make full translation optional or on-demand.


## Speech recognition cost (RgaNgj_wcek, first 180 s, Arabic, no captions)
- ASR about $0.0091 (about 2.9 audio min at an assumed $0.0032/min, from the pricing page; not verified against the actual bill) + LLM $0.0011 = $0.0102. ASR is about 8x the LLM cost for videos without captions.
- Processing time 11.6 s excludes the audio download (file cached on disk). The 3-min download took about 90 s at about 31 KiB/s, which would mean about 30 min for a 1-hour video. Audio acquisition is the slowest and most fragile step.

## English speech recognition path, local test (no YouTube)
- YouTube audio downloads were refused from the hotspot ("Sign in to confirm you're not a bot"), so the English ASR path was tested with a local file: macOS `say -v Samantha` -> ffmpeg -> audio/localtest.mp3 (about 10 s of synthetic speech).
- Result: gemini-transcribe-1 returned one segment (start 0.1 s) with the sentence transcribed correctly. This shows the upload / transcribe / parse path works for English. It does not measure accuracy on real speech, accents or noise.
- A first attempt with the default voice produced a 0.01 s file; the pipeline correctly raised NoSpeech ("No speech detected in the audio.") instead of inventing text.
- Total network failure (DNS resolution failed for www.youtube.com during a hotspot drop): captions, transcript API and audio download all failed; the pipeline returned one clear "could not get a transcript from any source" error with each source's reason, no crash and no summary.
- False-positive check of the speech filter: the matrix video (BrUKZ4ieH2Q, manual English captions) still processed normally after the filter was added. One video only.
- Cost observation (unexplained): the same matrix video cost about $0.0061 in one run versus about $0.0031 in earlier runs; likely an LLM retry, not confirmed.

## Speechless video finding (eY1WUZ7lvBM, 2h15 instrumental music, only a Hindi auto-caption track)
- Before the fix: captions rejected the Hindi track (unsupported language), Supadata returned 713 segments with only 13 distinct texts (mostly "[संगीत]", Hindi for "[Music]"), and the pipeline summarized this noise: violates the "no fabricated summary for speechless videos" requirement.
- Fix: a speech check in code before the LLM call: bracketed tags are stripped in any language, real words are counted, and the transcript is rejected at 0 words or under 3 words per minute. The threshold is a heuristic tested on one speechless and one speech video only.
- After the fix: "no usable speech found. Transcript has almost no spoken words (44 words in 134 min)". Matrix video (BrUKZ4ieH2Q) still processed normally.
- Translation language check also fixed: it had treated a Hindi transcript as already English because it only looked for Arabic script. Still reliable for Arabic/English only.
- Open question: sung lyrics count as speech under this rule (a song with lyrics would pass the check).

## yt-dlp with deno installed (2026-12-24)
- deno 2.9.10, yt-dlp 2026.12.12. One attempt at a 3-minute audio download of RgaNgj_wcek (same yt-dlp options as src/transcript/asr.py, run directly so the cached mp3 was not reused).
- yt-dlp now detects and uses deno ("Solving JS challenges using deno"). A different warning remains: its separate challenge solver script is not installed ("n challenge solving failed: Some (or all) formats may be missing"), so deno alone does not remove the JavaScript-related warnings.
- The download failed after about 3.5 s with "Sign in to confirm you're not a bot". Stopped there: no retry, no cookies, no proxy. Not established whether the missing solver script played any part in the block.

## Small fixes (2026-12-24)
- Cost: every answered LLM call is counted now, including answers we reject and retry. Google does not bill HTTP 4xx/5xx errors (https://aistudio.google.com/docs/billing, checked 2026-12-24), so those are correctly left out. A request that times out on our side may still be billed; that is not counted.
- Cost: the fallback model has its own prices (LLM_FALLBACK_PRICE_IN_PER_M, LLM_FALLBACK_PRICE_OUT_PER_M). If they are missing, the main model's price is used and a warning is logged.
- Cost: if summarizing fails, the log shows the estimated amount already spent.
- Timeouts: 60 s per LLM request and 600 s per speech request (both assumptions, set with LLM_TIMEOUT_SECONDS and ASR_TIMEOUT_SECONDS). An LLM timeout goes straight to the fallback model. Supadata already had a 60 s timeout.
- Bug fixed: speech recognition errors were never caught, because that part of the Gemini SDK raises different error classes. Shown with a local fake server returning 503: before, a crash after 5 requests (the SDK retries by itself); after, a clean "transcription failed (503)" after 3.
- Bug fixed: lost connections to Gemini crashed the summary step. They are now retried and then reported as "AI service unavailable".
- Bug fixed: runs with SKIP_SOURCES or ASR_MAX_SECONDS were cached, so a 3-minute transcript could later be returned as the full video. They no longer use the cache.
- Output: summary_model and translation_models show which model answered. A shortened speech run is labelled "first 180s only".
- Supadata: the requested language is now sent (`lang`), but this did not change the result for -6H89G8Tn0E. Supadata returned only an Arabic track (availableLangs: ['ar']) for -6H89G8Tn0E, although YouTube lists English (auto-generated) for the same video (checked by hand in the browser). Cause not found. The pipeline handled it by translating the Arabic text to English, at about $0.0125 instead of about $0.002.
- tools/check_captions.py now says when YouTube blocked the check, instead of "no captions, or video unavailable".
- Tested with 59 offline tests, the fake server, and two live runs (#3b and #3c in docs/results.md; 2 Supadata credits, about $0.025 of Gemini usage at list price).
- Not done: Google recommends background mode for recordings of 1 to 8 hours. The code uses one normal request, so a full-length run may time out.
- Every successful run now saves the full result to output/ (git-ignored); partial runs get a _partial name so they never overwrite a full result

## Price check
- Spot-checked Gemini, Supadata and Deepgram prices on 24 Dec 2026; matched, except the corrections made in providers.md.
