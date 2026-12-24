"""Picks the language model from the settings. Changing models needs no change in the agents."""
from app.config import Settings
from app.llm.base import LLM
from app.llm.groq_client import GroqLLM
from app.llm.hf_client import HuggingFaceLLM


def make_llm(settings: Settings) -> LLM | None:
    """Return the chosen model, or None. Without one the app still runs on rules and search."""
    if settings.llm_provider == "huggingface":
        return HuggingFaceLLM(settings.hf_model)
    if settings.llm_provider == "groq" and settings.groq_api_key:
        return GroqLLM(settings.groq_api_key, settings.groq_model)
    return None
