# Provider evaluation

All prices and limits were read from the linked pages on **2026-12-24**. They are list prices in USD and can change.

How to read the labels:

- **Tested**: used in this project; see [results.md](results.md).
- **Documented**: stated by the vendor on the linked page. Not tested here.
- **Not found**: the pages checked did not say. This does not mean the feature is missing.

**Arabic accuracy: no provider was measured against a human reference transcript in this project.** Every vendor figure below is the vendor's own claim.

## 1. Transcript APIs (text that already exists on YouTube)

| | Supadata (tested) | TranscriptAPI.com | SearchAPI.io |
|---|---|---|---|
| Price | Pro $17 for 3,000 credits; Mega $47 for 30,000; Giga $297 for 300,000 per month [S1] | $5/month for 1,000 credits; extra $2.50 per 1,000 [T1] | $40/month for 10,000 searches; $100 for 35,000 [A1] |
| Cost of one transcript | 1 credit; AI-generated: 2 credits per minute [S2] | 1 credit [T1] | 1 search [A1] |
| Free tier | 100 credits/month [S1] | 100 credits, no card [T1] | 100 searches [A1] |
| Rate limit | 1 per second (free), 10 to 100 per second (paid) [S1] | 5,000 per minute [T1] | 20% of the monthly plan per hour [A1] |
| Arabic | Tested: returned Arabic tracks | Not found | `ar` appears in the documented language list [A2] |
| Videos without captions | Yes, in `generate` or `auto` mode [S2]; not tested | Not found | Not found |
| Maximum length | 12 hours and 750 MB for file URLs; AI generation over 20 minutes becomes an asynchronous job [S2] | Not found | Not found |
| Data use | German company. Job results deleted after 1 hour; request logs kept for the customer relationship; the policy does not mention AI training [S3] | Not checked | Not checked |
| Reliability | Answered in all our runs, including when YouTube blocked our own network. No uptime commitment found | Not tested | 99.9% SLA stated [A1]; not tested |

Two observations about Supadata from our tests:

- Supadata returned only an Arabic track (availableLangs: ['ar']) for -6H89G8Tn0E, although YouTube lists English (auto-generated) for the same video (checked by hand in the browser). Cause not found. The pipeline handled it by translating the Arabic text to English, at about $0.0125 instead of about $0.002.
- `native` mode only reads existing captions, so it helps when YouTube blocks us but not when captions are disabled.

**The official YouTube Data API is not a general alternative.** `captions.download` requires permission to edit the video [Y1], so it only works for videos the user owns. It costs 200 quota units and `captions.list` costs 50, from a default of 10,000 units per day [Y2].

**These services do not remove the legal question.** They access YouTube for us, by methods they do not fully describe. Ask each one in writing what permission it relies on.

## 2. Speech-to-text

| Provider and model | Price per audio minute | Free tier | Arabic | Longest audio | Word timestamps |
|---|---|---|---|---|---|
| **Gemini Transcribe 1** (tested) | about $0.0032 [G1] | Yes, but data is used to improve Google products [G1] | Egyptian Arabic (`ar-EG`) listed; no accuracy figure found [G2] | 8 hours; background mode recommended for long files [G2] | Yes, tested |
| OpenAI `gpt-transcribe` | $0.0045 [O1] | Not supported [O2] | Not mentioned on the pages checked [O2][O3] | 25 MB per file [O3] | Not documented; only `whisper-1`, which shuts down 2027-02-26 [O3] |
| Deepgram Nova-3 | $0.0048 one language, $0.0058 multilingual [D1]; see note | $200 credit [D1] | `ar` plus regional codes (Gulf, Egypt, Maghreb, Iraq) [D2] | 2 GB; 10 minutes of processing time [D3] | Not checked |
| AssemblyAI STT-3.7 | $0.0035 ($0.21/hour) [B1] | $50 credit [B1] | Supported. Vendor's own class for the older Universal-2: 10 to 25% word error rate [B2] | 10 hours, 5 GB [B3] | Not checked |
| ElevenLabs Scribe v3 | $0.0033 ($0.20/hour) [E1] | 4.5 hours [E1] | Vendor's own class for Scribe v2: 10 to 20% word error rate [E2] | 15 hours, 5 GB [E2] | Yes [E2] |
| Google Cloud STT V2 | $0.016; $0.003 for delayed batch [C1] | 60 minutes/month on V1 [C1] | `chirp_3` lists many Arabic locales [C2] | 1 hour; 20 minutes with word timestamps [C3] | Yes [C3] |
| Self-hosted faster-whisper | Server cost only; estimate below | Open source (MIT) [F1] | Independent results below | No API limit | Yes [F1] |

**Deepgram note:** the pricing page (checked 24 Dec 2026) shows Nova-3 at $0.0048 (one language) and $0.0058 (multilingual) per minute. These are streaming promo prices (its FAQ gives $0.29 per hour for streaming). The page says pre-recorded audio costs less, but I could not read the pre-recorded figure there. Deepgram has also published $0.0043 per minute for pre-recorded Nova-3. The table uses the streaming price as an upper bound.

**Data use for speech audio**

| Provider | Policy found |
|---|---|
| Gemini | Free tier: used to improve products. Paid tier: not used [G1] |
| OpenAI | API data not used for training by default; no retention for the transcription endpoint [O4] |
| Deepgram | Opt out per request with `mip_opt_out=true` [D4] |
| AssemblyAI | Free accounts cannot opt out of model improvement; paid accounts can [B4] |
| ElevenLabs | Used to train models unless the account opts out [E3] |
| Google Cloud | Not used beyond providing the service unless you opt in to data logging [C4] |
| Self-hosted | Audio stays on our own servers |

**Reliability.** Only Gemini was tested. The Gemini text models returned 503 "high demand" several times, and the pipeline recovered by retrying and changing model. We have not made enough calls to give a failure rate for any provider.

### Independent evidence on Arabic

The Open Universal Arabic ASR Leaderboard paper (December 2024) tested open models on five Arabic datasets [R1]:

| Model | Average word error rate | Saudi dialect set (SADA) | MGB-2 (broadcast) |
|---|---|---|---|
| Whisper large-v3 | 29.87% | 55.96% | 16.26% |
| Whisper large-v3-turbo | 33.30% | 60.36% | 17.75% |

Arabic dialects are much harder than broadcast Arabic. The paper covers open models only, so it says nothing about Gemini, Scribe or the other paid services. I found no independent Arabic comparison of those.

### Self-hosting estimate

- The project's own benchmark transcribes 13 minutes in 63 seconds with large-v2 on an RTX 3070 Ti [F1], about 12 times faster than real time.
- A rented RTX A5000 is listed at $0.27/hour [P1]. **Assumption:** it performs like the benchmark card.
- Fully busy, that is about $0.0004 per audio minute. Left on all month, it is about $194 regardless of use, plus the work of running it.

## 3. Recommendation

1. **Existing captions first**, manual before automatic. Lowest cost and fastest in our tests.
2. **A transcript API second.** Supadata, because it is tested here and worked while YouTube blocked our network.
3. **Speech recognition third: Gemini Transcribe 1 on the paid tier.** It is tested here, among the cheapest listed, accepts long audio, and returns the word timestamps that key points need. It should only receive audio we are allowed to process; see [architecture.md](architecture.md).

**Before launch, compare Gemini, Scribe v3 and Deepgram Nova-3 on the same Arabic clips**, covering several dialects and checked by an Arabic speaker. Their prices are close enough that accuracy should decide. If audio must not leave our servers, add self-hosted Whisper to the comparison.

OpenAI ranks lower here because timestamps are not documented for its current model. Google Cloud ranks lower because of the 20-minute limit with word timestamps.

## Sources (all checked 2026-12-24)

- [S1] https://supadata.ai/pricing
- [S2] https://docs.supadata.ai/get-transcript
- [S3] https://supadata.ai/legal/privacy
- [T1] https://transcriptapi.com/pricing
- [A1] https://www.searchapi.io/pricing
- [A2] https://www.searchapi.io/docs/youtube-transcripts
- [Y1] https://developers.google.com/youtube/v3/docs/captions/download
- [Y2] https://developers.google.com/youtube/v3/determine_quota_cost
- [G1] https://aistudio.google.com/docs/pricing
- [G2] https://ai.google.dev/gemini-api/docs/transcribe
- [O1] https://developers.openai.com/api/docs/pricing
- [O2] https://developers.openai.com/api/docs/models/gpt-transcribe
- [O3] https://developers.openai.com/api/docs/guides/speech-to-text
- [O4] https://developers.openai.com/api/docs/guides/your-data
- [D1] https://deepgram.com/pricing
- [D2] https://developers.deepgram.com/docs/models-languages-overview
- [D3] https://developers.deepgram.com/docs/pre-recorded-audio
- [D4] https://developers.deepgram.com/docs/the-deepgram-model-improvement-partnership-program
- [B1] https://www.assemblyai.com/pricing
- [B2] https://www.assemblyai.com/docs/pre-recorded-audio/supported-languages
- [B3] https://www.assemblyai.com/docs/faq/are-there-any-limits-on-file-size-or-file-duration-for-files-submitted-to-the-api
- [B4] https://www.assemblyai.com/docs/data-retention-and-model-training (opened) and https://www.assemblyai.com/docs/data-controls.md (the free-account rule; read through a search result, not opened directly)
- [E1] https://elevenlabs.io/pricing/api
- [E2] https://elevenlabs.io/docs/overview/capabilities/speech-to-text
- [E3] https://elevenlabs.io/privacy-policy
- [C1] https://cloud.google.com/speech-to-text/pricing
- [C2] https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages
- [C3] https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3
- [C4] https://docs.cloud.google.com/speech-to-text/docs/data-usage-faq
- [F1] https://github.com/SYSTRAN/faster-whisper
- [P1] https://www.runpod.io/pricing
- [R1] https://ar5iv.labs.arxiv.org/html/2412.13788 (arXiv:2412.13788)
