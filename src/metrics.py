import os
import time

from dotenv import load_dotenv

load_dotenv()


class Timer:
    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.seconds = round(time.perf_counter() - self.start, 2)


def estimate_cost(tokens_in: int, tokens_out: int) -> float:
    """USD estimate. Prices come from .env (per 1M tokens), default 0."""
    price_in = float(os.getenv("LLM_PRICE_IN_PER_M", "0"))
    price_out = float(os.getenv("LLM_PRICE_OUT_PER_M", "0"))
    return round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 6)


def estimate_asr_cost(minutes: float) -> float:
    """USD estimate for speech recognition. Rate per audio minute comes from .env."""
    price = float(os.getenv("ASR_PRICE_PER_MIN", "0"))
    return round(minutes * price, 6)
