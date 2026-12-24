import logging
import os
import time
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("metrics")


class Timer:
    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.seconds = round(time.perf_counter() - self.start, 2)


@dataclass
class Usage:
    """Every answered LLM call, including answers we then rejected (they are billed too).

    It is passed into the LLM functions and filled in as calls happen, so the tokens
    are still known when a later step raises an exception."""

    calls: list = field(default_factory=list)  # (model, tokens_in, tokens_out)

    def add(self, model: str, tokens_in: int, tokens_out: int) -> None:
        self.calls.append((model, tokens_in, tokens_out))

    @property
    def tokens_in(self) -> int:
        return sum(c[1] for c in self.calls)

    @property
    def tokens_out(self) -> int:
        return sum(c[2] for c in self.calls)

    @property
    def models(self) -> list[str]:
        """Models that answered, in order of first use."""
        return list(dict.fromkeys(c[0] for c in self.calls))

    @property
    def cost(self) -> float:
        return round(sum(estimate_cost(*c) for c in self.calls), 6)


def _prices(model: str) -> tuple[float, float]:
    """USD per 1M input and output tokens for this model, from .env."""
    main = (
        float(os.getenv("LLM_PRICE_IN_PER_M") or 0),
        float(os.getenv("LLM_PRICE_OUT_PER_M") or 0),
    )
    fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")
    if model != fallback_model or model == os.getenv("GEMINI_MODEL"):
        return main
    price_in = os.getenv("LLM_FALLBACK_PRICE_IN_PER_M")
    price_out = os.getenv("LLM_FALLBACK_PRICE_OUT_PER_M")
    if not price_in or not price_out:
        log.warning("No fallback model price set; using the main model's price for %s", model)
        return main
    return float(price_in), float(price_out)


def estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    """USD estimate for one call. Prices come from .env (per 1M tokens), default 0."""
    price_in, price_out = _prices(model)
    return tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out


def estimate_asr_cost(minutes: float) -> float:
    """USD estimate for speech recognition. Rate per audio minute comes from .env."""
    price = float(os.getenv("ASR_PRICE_PER_MIN") or 0)
    return round(minutes * price, 6)
