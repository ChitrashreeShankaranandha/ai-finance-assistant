import os
from openai import OpenAI
from dotenv import load_dotenv

from src.core.telemetry import instrument_openai_client

load_dotenv()


def tracing_enabled() -> bool:
    """LangSmith tracing is on when LANGSMITH_TRACING=true and a key is set."""
    flag = (os.getenv("LANGSMITH_TRACING") or os.getenv("LANGCHAIN_TRACING_V2") or "").lower()
    key = os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")
    return flag == "true" and bool(key)


def get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY not found in .env file")
    client = OpenAI(api_key=api_key)

    # 1. LangSmith: every chat/embedding call becomes a span in the trace tree.
    if tracing_enabled():
        from langsmith.wrappers import wrap_openai
        client = wrap_openai(client)

    # 2. Local telemetry: tokens, $ cost and latency per call (no service needed).
    return instrument_openai_client(client)
