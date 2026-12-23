import os

from dotenv import load_dotenv
from google import genai

load_dotenv()

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def ask(prompt: str) -> tuple[str, int, int]:
    """Send a prompt to Gemini. Returns (text, input_tokens, output_tokens)."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is missing. Add it to your .env file.")
    client = genai.Client(api_key=key)
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    response = client.models.generate_content(model=model, contents=prompt)
    usage = response.usage_metadata
    return (
        response.text,
        usage.prompt_token_count or 0,
        usage.candidates_token_count or 0,
    )
