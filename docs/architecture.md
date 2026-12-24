# YouTube video summaries: production architecture

Labels used throughout: **Verified** (read on a cited public page), **Measured** (our own run, in [results.md](results.md)), **Assumption** (our judgment, not checked), **Pending** (waiting for hands-on tests of YouSumm). Web pages were checked on 2026-12-24.

## 1. How YouSumm probably works

Only public pages were used. The app was not installed or tested.

| Verified from public pages | Source |
|---|---|
| The user pastes a YouTube URL and gets a summary, key insights and a transcript. The site says "multiple AI models work together" | [Site][ys] |
| It extracts subtitles, "both auto-generated and custom", and answers questions from the transcription | [Google Play][yp] |
| It claims "10+ languages", naming English, Spanish, French, German and Japanese. Arabic is not named | [App Store][ya] |
| Free with in-app purchases, such as Pro at $5.99 and Unlimited at $9.99 (US store) | [App Store][ya] |
| Automated use of the app is prohibited | [Privacy document][yd] |
| The site's Terms, Privacy and Support links returned "404 Not Found" | [Site][ys] |

**Assumption, the likely workflow:** URL → fetch existing captions → language model writes the summary → store the result. The subtitle wording suggests captions are the main source. The pages do not say what happens without captions.

**Pending my observations:** behaviour for a captioned English video, an Arabic video without captions, a removed video and a 72-minute video ([checklist](yousumm-observations.md)).

## 2. Fallback chain

| Order | Source | Speed | Reliability | Cost per 15-minute video |
|---|---|---|---|---|
| 1 | YouTube captions, manual before automatic | 4 to 9 s including the summary (Measured) | Blocked on a campus network and again on 2026-12-24 (Measured) | $0 |
| 2 | Transcript API (Supadata) | 4 s including the summary (Measured, one run) | Worked while our network was blocked (Measured) | about $0.0016 on the $47 plan |
| 3 | Speech recognition | 12 s for 3 minutes of audio, excluding a 90 s download (Measured) | The model worked; the download was blocked at least twice (Measured) | about $0.048 |

The order goes from cheapest and fastest to most expensive. Each step covers a different failure: step 2 helps when YouTube blocks our servers, and step 3 helps when no captions exist. Private or removed videos stop the chain at once. A transcript with almost no spoken words is rejected before the language model sees it.

**In production, start at step 2.** We expect cloud servers to be blocked as our networks were (Assumption), and step 1 has a terms-of-service problem (section 7).

## 3. Videos without captions

**Getting the audio legally is the hard part, not transcribing it.** The proof of concept downloads audio with yt-dlp. It is used only for this small test and should not go to production: YouTube's terms forbid downloading and automated access without permission [[YouTube terms][yt]].

Options that can go to production:

1. **The user uploads audio or video they have the right to use.** Clearest option, and recommended first.
2. **The user connects their own channel.** The official API gives captions only to people who can edit the video [[API docs][yc]].
3. **A provider that transcribes from the URL**, such as Supadata's `generate` mode. Simple to add, but the provider must confirm in writing what permission it relies on.
4. **Otherwise, tell the user** that no transcript is available.

**Arabic quality is unproven.** In independent tests, Whisper large-v3 got about 16% of words wrong on broadcast Arabic but 56% on a Saudi dialect set [[paper][ar]]. We have not measured Gemini's Arabic accuracy. Before launch, an Arabic speaker should score three providers on the same clips. The app should label automatic transcripts and link each key point to its moment in the video.

## 4. Providers

[providers.md](providers.md) compares three transcript APIs and seven speech-to-text options. Recommendation: Supadata for transcripts and Gemini Transcribe 1 (paid tier) for speech, because both are tested here and competitively priced. The Arabic comparison above could change the speech choice.

## 5. Architecture

```mermaid
flowchart LR
    App[iOS app] --> API[API: sign-in, limits, URL check]
    API --> Cache[(Cache: video + language)]
    API --> Q[[Job queue]]
    Q --> T[Transcript worker]
    T --> TP[Transcript API]
    T -- no captions, user supplies audio --> S[Speech worker]
    S --> STT[Speech-to-text API]
    T --> L[Summary worker]
    S --> L
    L --> LLM[Main model, then fallback model]
    L --> DB[(Database: transcripts, summaries, job status)]
    DB --> Cache
    S --> Files[(Audio storage, deleted after use)]
    T & S & L -- temporary error: retry with delay --> Q
    Q -- retries used up --> DLQ[[Dead-letter queue]]
    T & S & L --> M[Monitoring: errors, time, cost, source used]
    DLQ --> M
```

- **Jobs, not long requests.** The API returns a job ID and the app shows progress, because speech recognition can take minutes.
- **Separate workers.** Slow speech jobs cannot delay videos with captions.
- **Retries.** Temporary errors (429, 5xx, timeouts) are retried with growing delays. Permanent ones, such as a removed video, are not. Jobs that keep failing go to the dead-letter queue for a person to check.
- **Cache.** One result per video and language. Two users asking at once share one job.
- **Alerts.** Share of requests answered by each source, error rate, 95th-percentile time, daily cost and dead-letter count.

Already in the proof of concept: the chain, retries, fallback model, cache, speech check and cost tracking. The queue, workers, sign-in, storage and monitoring are design only.

## 6. Monthly cost at 500 videos per day

500 × 30 = 15,000 videos per month.

```
total = summaries + speech + transcript API + infrastructure
summaries = videos × $0.0030                       (Measured: 16-minute video)
speech    = videos × share without captions × minutes × $0.0032   (list price)
```

**Assumptions:** 15 minutes average length, no cache hits, $50 infrastructure, and paid list prices. The transcript API is Supadata's $47 plan, whose 30,000 credits cover one lookup per video [[pricing][sp]].

| Share without captions (Assumption) | Summaries | Speech | Transcript API | Infrastructure | **Total** |
|---|---|---|---|---|---|
| 10% | $45 | $72 | $47 | $50 | **$214** |
| 30% | $45 | $216 | $47 | $50 | **$358** |
| 60% | $45 | $432 | $47 | $50 | **$574** |

- **Speech decides the bill.** Doubling the average length doubles the speech cost and roughly doubles summaries.
- **Full translation is expensive:** about $0.032 extra per 16-minute video (Measured), or about $96 a month if 20% of videos need it (Assumption). Offer it on request.
- **Letting Supadata transcribe instead** costs 2 credits per minute. At 30% without captions that is 145,500 credits, about $287 on the $47 plan with top-ups. This replaces the $263 for speech plus transcript API.
- **Caching saves money** on summaries and speech in proportion to repeat requests. We have no data on how often videos repeat.
- Costs are estimates from token counts and list prices. They have not been checked against a bill.

## 7. Risks

| Risk | Evidence | Response |
|---|---|---|
| **YouTube blocks us** | Captions blocked on a campus network and again on 2026-12-24; audio downloads refused with "Sign in to confirm you're not a bot" (Measured) | Use a transcript API and keep a second one ready. No cookies, proxies or bot-check workarounds |
| **YouTube's terms** | Automated access and downloading need permission [[terms][yt]]. API developers may not scrape, or separate audio from video [[policies][yd2]] | Legal review before launch; user-supplied audio; written answers from providers |
| **App Store rejection** | See below | See below |
| **Poor Arabic** | 56% word error rate on one dialect set; spelling and caption errors in our own Arabic outputs (Measured) | Compare providers with an Arabic speaker; label automatic text |
| **Invented content** | An earlier version summarized a music video from noise (Measured, fixed). Translation added a word that was not in the source (Measured) | Speech check, timestamps tied to real segments, sampled human review. None of these prove a summary is true |
| **Provider outage or price change** | Gemini returned 503 several times (Measured) | Fallback model today; second speech provider before launch |
| **Wrong language from a transcript API** | A transcript API can return a different language track than YouTube offers (Measured: Supadata, one video) | Check the returned language on every request; translate, or try another source |

**App Store rules** ([Guidelines][ap], last updated 2026-10-16):

- **5.2.2:** the app must be permitted by a third-party service's terms, and Apple can ask for proof.
- **5.2.3:** no saving, converting or downloading media from sources such as YouTube without explicit authorization. The app must not offer YouTube audio downloads. Whether server-side extraction also counts is a question for legal review.
- **5.1.2(i):** say clearly when personal data goes to third-party AI, and get permission first.
- **5.1.1(i):** link a privacy policy in the app and the store listing.
- **3.1.1:** paid features must use in-app purchase.

YouTube summary apps are on the App Store today (Verified), but that does not show that they comply or that ours would be approved.

## 8. Next steps

Estimates are **Assumptions** for one full-time developer.

| Step | Time |
|---|---|
| Legal review of YouTube access and provider permissions (blocks launch) | Starts first; depends on the lawyer |
| Arabic comparison of three speech providers with an Arabic speaker | 1 week |
| API, queue, workers and database | 2 to 3 weeks |
| Audio upload and speech path, second transcript provider | 1 to 2 weeks |
| Monitoring, spending limits, load test at 500 videos per day | 1 week |
| iOS screens, consent, in-app purchase, TestFlight | 2 to 3 weeks |
| **Total, excluding legal review** | **7 to 10 weeks** |

**Decide first:** whether to support videos without captions at launch. Leaving them out removes the largest cost and the hardest legal question.

[ys]: https://yousumm.com
[yp]: https://play.google.com/store/apps/details?id=com.triay0.youtube_transcription
[ya]: https://apps.apple.com/us/app/id6478016236
[yd]: https://docs.google.com/document/d/1J8G_A40sDU3DVHihonNnzlzxcRjVu01Ym6k3qSTN8iA/edit
[yt]: https://www.youtube.com/t/terms
[yc]: https://developers.google.com/youtube/v3/docs/captions/download
[yd2]: https://developers.google.com/youtube/terms/developer-policies
[ar]: https://ar5iv.labs.arxiv.org/html/2412.13788
[sp]: https://supadata.ai/pricing
[ap]: https://developer.apple.com/app-store/review/guidelines/
