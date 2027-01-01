import os

from langchain_google_genai import ChatGoogleGenerativeAI

from copilot_mirror.core.config import load_backend_env

load_backend_env()


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def create_model(
    temperature: float = 0.0,
    max_tokens: int = 2048,
) -> ChatGoogleGenerativeAI:
    api_key = _require_env("GEMINI_API_KEY")
    model_name = _require_env("GEMINI_MODEL")
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=temperature,
        max_output_tokens=max_tokens,
        timeout=30,
        max_retries=2,
    )
