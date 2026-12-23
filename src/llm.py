import logging
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from .transcript.base import LLMUnavailable

load_dotenv()
log = logging.getLogger("llm")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK = "gemini-3.1-flash-lite"
RETRY_CODES = {429, 500, 502, 503, 504}  # temporary problems: wait and retry
ATTEMPTS_PER_MODEL = 3


def _models() -> list[str]:
    primary = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK)
    return [primary] if primary == fallback else [primary, fallback]


def ask(prompt: str, json_mode: bool = False) -> tuple[str, int, int]:
    """Send a prompt to Gemini. Returns (text, input_tokens, output_tokens)."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")
    client = genai.Client(api_key=key)
    config = (
        types.GenerateContentConfig(response_mime_type="application/json")
        if json_mode
        else None
    )

    last_error = None
    for model in _models():
        for attempt in range(ATTEMPTS_PER_MODEL):
            try:
                response = client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
            except errors.APIError as e:
                last_error = e
                if e.code in RETRY_CODES and attempt < ATTEMPTS_PER_MODEL - 1:
                    wait = 2 * 2**attempt
                    log.warning("%s error %s, retrying in %ss", model, e.code, wait)
                    time.sleep(wait)
                    continue
                log.warning("%s failed (%s), switching model", model, e.code)
                break  # give up on this model, try the next one
            usage = response.usage_metadata
            tokens_in = usage.prompt_token_count or 0
            # Thinking tokens are billed as output, so count them too.
            tokens_out = (usage.candidates_token_count or 0) + (
                usage.thoughts_token_count or 0
            )
            log.info("answered by model: %s", model)
            return response.text, tokens_in, tokens_out
    raise LLMUnavailable(f"All models failed. Last error: {last_error}")
