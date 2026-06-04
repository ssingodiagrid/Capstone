"""
llm/gemini.py — Gemini LLM Wrapper (Lazy Initialization)
──────────────────────────────────────────────────────────
Provides a LangChain-compatible `llm` object backed by Google Gemini.
Uses lazy initialization so tests can import without a real API key.

Usage:
    from llm.gemini import llm
    response = llm.invoke("Your prompt here")
    print(response.content)

Environment variables:
    GEMINI_API_KEY   — Google AI Studio API key
    GEMINI_MODEL     — model name (default: gemini-2.5-flash)
"""

import os
from dotenv import load_dotenv

load_dotenv()

_api_key = os.getenv("GEMINI_API_KEY", "")
_model   = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

_llm_instance = None


def _get_llm():
    """Lazy-initialize and cache the LLM instance."""
    global _llm_instance
    if _llm_instance is None:
        from langchain_google_genai import ChatGoogleGenerativeAI
        _llm_instance = ChatGoogleGenerativeAI(
            model=_model,
            google_api_key=_api_key,
            temperature=0.2,
            max_output_tokens=8192,
        )
    return _llm_instance


class _LazyLLM:
    """
    Proxy object that behaves like a LangChain LLM but defers construction
    until the first .invoke() call. This allows importing `llm` without
    a valid API key (e.g. during unit tests with mocked skills).
    """

    def invoke(self, prompt: str):
        return _get_llm().invoke(prompt)

    def __getattr__(self, name: str):
        return getattr(_get_llm(), name)


llm = _LazyLLM()
