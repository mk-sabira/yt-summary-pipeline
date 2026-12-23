import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def ask(prompt: str, json_mode: bool = False) -> tuple[str, int, int]:
    """Send a prompt to Gemini. Returns (text, input_tokens, output_tokens)."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")
    client = genai.Client(api_key=key)
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    config = (
        types.GenerateContentConfig(response_mime_type="application/json")
        if json_mode
        else None
    )
    response = client.models.generate_content(
        model=model, contents=prompt, config=config
    )
    usage = response.usage_metadata
    tokens_in = usage.prompt_token_count or 0
    # Thinking tokens are billed as output, so count them too.
    tokens_out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    return response.text, tokens_in, tokens_out
