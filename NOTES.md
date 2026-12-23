checked 3 of 8 key points, both correct
## Cost notes
- Model: gemini-3.5-flash-lite, paid price $0.30 / 1M input tokens, $2.50 / 1M output tokens (thinking tokens billed as output). Source: Google AI Studio pricing page, checked Dec 2026.
- Measured: ~7,200 input + ~320 output tokens for a 16-min video, about $0.003 per run.
- Rough projection (LLM only, 16-min videos): 500/day is about $1.5/day, about $45/month. Longer videos cost more, cache hits cost $0.
- Timestamp check: added validation that snaps key-point times to real transcript segment starts. Verified manually: matrix multiplication actually starts at 06:07, model still chose 06:47 (inside the explanation, not the start). Known limitation: validation guarantees a real timestamp, not the best one. Possible fix: numbered transcript blocks, model returns block IDs.
