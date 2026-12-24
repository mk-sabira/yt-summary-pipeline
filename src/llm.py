import logging
import os
import time

import httpx2  # HTTP library used inside google-genai; its network errors are not wrapped
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from .metrics import Usage
from .transcript.base import LLMUnavailable

load_dotenv()
log = logging.getLogger("llm")

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK = "gemini-3.1-flash-lite"
RETRY_CODES = {429, 500, 502, 503, 504}  # temporary problems: wait and retry
ATTEMPTS_PER_MODEL = 3
TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS") or 60)  # per request


def _models() -> list[str]:
    primary = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK)
    return [primary] if primary == fallback else [primary, fallback]


def ask(prompt: str, usage: Usage, json_mode: bool = False) -> str:
    """Send a prompt to Gemini and return the text. The answering model and its tokens
    are added to `usage`. Calls that end in an API error report no tokens."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")
    client = genai.Client(
        api_key=key,
        http_options=types.HttpOptions(timeout=int(TIMEOUT_SECONDS * 1000)),
    )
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
            except httpx2.TimeoutException as e:
                # Waiting again could take just as long, so go to the next model.
                last_error = f"no answer within {TIMEOUT_SECONDS:.0f}s ({type(e).__name__})"
                log.warning("%s timed out, switching model", model)
                break
            except (errors.APIError, httpx2.TransportError) as e:
                last_error = e
                code = getattr(e, "code", None) or type(e).__name__
                temporary = code in RETRY_CODES or isinstance(e, httpx2.TransportError)
                if temporary and attempt < ATTEMPTS_PER_MODEL - 1:
                    wait = 2 * 2**attempt
                    log.warning("%s error %s, retrying in %ss", model, code, wait)
                    time.sleep(wait)
                    continue
                log.warning("%s failed (%s), switching model", model, code)
                break  # give up on this model, try the next one
            meta = response.usage_metadata
            tokens_in = (meta.prompt_token_count or 0) if meta else 0
            # Thinking tokens are billed as output, so count them too.
            tokens_out = (
                (meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)
                if meta
                else 0
            )
            usage.add(model, tokens_in, tokens_out)
            log.info("answered by model: %s", model)
            return response.text or ""
    raise LLMUnavailable(f"All models failed. Last error: {last_error}")
