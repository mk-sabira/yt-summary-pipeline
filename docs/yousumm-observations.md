# YouSumm: hands-on checklist

**Status: not run yet.** Fill this in by using the app normally, by hand. YouSumm's published rules prohibit automated access and getting around limits, so stop if you reach a free limit and write that down.

First check that this is the app the assignment means: "Youtube Transcripts - YouSumm" by Daniel Triay Pons (App Store), published as Sargantana Studios on Google Play. I found no public page linking it to X14 Media.

App version: ______  Device: ______  Date: ______  Plan (free or paid): ______

| # | Test | Video |
|---|---|---|
| 1 | English with captions | https://www.youtube.com/watch?v=BrUKZ4ieH2Q |
| 2 | Arabic, captions disabled | https://www.youtube.com/watch?v=RgaNgj_wcek (62 minutes) |
| 3 | Removed or nonexistent video | https://www.youtube.com/watch?v=aaaaaaaaaaa |
| 4 | 72-minute video | https://www.youtube.com/watch?v=rK0C6Kyizg0 |

## Record for each test

| | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Seconds until the result | | | | |
| Result, or the exact error message | | | | |
| Transcript shown? In which language? | | | | |
| Can you choose Arabic output? | | | | |
| Timestamps shown? Do two of them match the video? | | | | |
| Does it say where the text came from? | | | | |
| Anything in the summary that is not in the video? | | | | |
| Limit or paywall reached? | | | | |

## What each result would suggest

These are clues, not proof.

- **Test 1:** if its transcript has the same mistakes and line breaks as YouTube's captions, it probably uses those captions.
- **Test 2:** a real transcript means it has speech recognition. An immediate error suggests captions only.
- **Test 3:** shows whether errors are clear, and whether it ever invents a summary.
- **Test 4:** check for key points from the last 15 minutes. If there are none, long transcripts may be cut.
- **Repeat test 1:** a much faster second result suggests a cache.

Afterwards, update section 1 of [architecture.md](architecture.md) and remove "Pending".
