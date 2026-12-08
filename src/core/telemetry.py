"""
Telemetry for AI Finance Assistant: per-request cost, token and latency capture.

Every OpenAI call made through `get_openai_client()` and every LangChain
`ChatOpenAI` call that carries `telemetry_callbacks()` is recorded into the
active `RunRecorder` (a context variable), so a single user request can be
summarised as: which agent ran, how many LLM calls it took, tokens, $ cost,
and wall-clock latency per step.

This works with or without LangSmith. LangSmith gives you the trace tree;
this module gives you numbers you can aggregate in the eval runner and the
dashboard without any external service.
"""

from __future__ import annotations

import contextvars
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

# USD per 1M tokens: (input, output). Update when OpenAI pricing changes.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini":            (0.15, 0.60),
    "gpt-4o":                 (2.50, 10.00),
    "text-embedding-3-small": (0.02, 0.00),
    "text-embedding-3-large": (0.13, 0.00),
    "text-embedding-ada-002": (0.10, 0.00),
}


def _price_for(model: str) -> tuple[float, float]:
    """Match dated model ids (e.g. 'gpt-4o-mini-2024-07-18') to a price row."""
    model = (model or "").lower()
    for name in sorted(MODEL_PRICING_PER_1M, key=len, reverse=True):
        if model.startswith(name):
            return MODEL_PRICING_PER_1M[name]
    return (0.0, 0.0)


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    price_in, price_out = _price_for(model)
    return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000


@dataclass
class LLMCall:
    name:              str
    model:             str
    prompt_tokens:     int
    completion_tokens: int
    latency_ms:        float
    cost_usd:          float


@dataclass
class RunRecorder:
    """Collects everything that happened during one request."""
    started_at:  float = field(default_factory=time.perf_counter)
    ended_at:    Optional[float] = None
    llm_calls:   list[LLMCall] = field(default_factory=list)
    retrievals:  list[dict[str, Any]] = field(default_factory=list)
    steps:       dict[str, float] = field(default_factory=dict)  # step -> ms

    # ── recording ────────────────────────────────────────────
    def record_llm_call(self, name: str, model: str, prompt_tokens: int,
                        completion_tokens: int, latency_ms: float) -> None:
        self.llm_calls.append(LLMCall(
            name=name,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            cost_usd=estimate_cost_usd(model, prompt_tokens, completion_tokens),
        ))

    def record_retrieval(self, query: str, docs: list[dict[str, Any]]) -> None:
        self.retrievals.append({
            "query":  query,
            "titles": [d.get("title") for d in docs],
            "scores": [round(float(d.get("score", 0.0)), 4) for d in docs],
            "texts":  [d.get("text", "") for d in docs],
        })

    # ── summary ──────────────────────────────────────────────
    @property
    def total_latency_ms(self) -> float:
        end = self.ended_at if self.ended_at is not None else time.perf_counter()
        return (end - self.started_at) * 1000

    def summary(self) -> dict[str, Any]:
        return {
            "latency_ms":        round(self.total_latency_ms, 1),
            "llm_calls":         len(self.llm_calls),
            "prompt_tokens":     sum(c.prompt_tokens for c in self.llm_calls),
            "completion_tokens": sum(c.completion_tokens for c in self.llm_calls),
            "cost_usd":          round(sum(c.cost_usd for c in self.llm_calls), 6),
            "llm_latency_ms":    round(sum(c.latency_ms for c in self.llm_calls), 1),
            "calls_by_name":     _count_by(self.llm_calls),
            "steps_ms":          {k: round(v, 1) for k, v in self.steps.items()},
        }


def _count_by(calls: list[LLMCall]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in calls:
        out[c.name] = out.get(c.name, 0) + 1
    return out


_current: contextvars.ContextVar[Optional[RunRecorder]] = contextvars.ContextVar(
    "finance_run_recorder", default=None
)


def current_recorder() -> Optional[RunRecorder]:
    return _current.get()


@contextmanager
def record_run() -> Iterator[RunRecorder]:
    """Use around one request: `with record_run() as rec: ...; rec.summary()`."""
    rec = RunRecorder()
    token = _current.set(rec)
    try:
        yield rec
    finally:
        rec.ended_at = time.perf_counter()
        _current.reset(token)


@contextmanager
def timed_step(name: str) -> Iterator[None]:
    """Time a named pipeline step (security, graph, output check...)."""
    start = time.perf_counter()
    try:
        yield
    finally:
        rec = _current.get()
        if rec is not None:
            rec.steps[name] = rec.steps.get(name, 0.0) + (time.perf_counter() - start) * 1000


# ── OpenAI SDK instrumentation ────────────────────────────────

def _caller_name(default: str) -> str:
    """Name the call after the module that made it (e.g. 'tax_education_agent')."""
    import inspect
    for frame in inspect.stack()[2:8]:
        module = frame.frame.f_globals.get("__name__", "")
        if module.startswith("src.") and not module.startswith("src.core.openai_client"):
            return module.rsplit(".", 1)[-1]
    return default


def instrument_openai_client(client: Any) -> Any:
    """Wrap chat.completions.create and embeddings.create to record usage."""
    chat_create = client.chat.completions.create
    embed_create = client.embeddings.create

    def chat_create_recorded(*args: Any, **kwargs: Any) -> Any:
        name = _caller_name("chat")
        start = time.perf_counter()
        resp = chat_create(*args, **kwargs)
        rec = _current.get()
        if rec is not None:
            usage = getattr(resp, "usage", None)
            rec.record_llm_call(
                name=name,
                model=getattr(resp, "model", None) or kwargs.get("model", ""),
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        return resp

    def embed_create_recorded(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        resp = embed_create(*args, **kwargs)
        rec = _current.get()
        if rec is not None:
            usage = getattr(resp, "usage", None)
            rec.record_llm_call(
                name="embedding",
                model=getattr(resp, "model", None) or kwargs.get("model", ""),
                prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                completion_tokens=0,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        return resp

    client.chat.completions.create = chat_create_recorded
    client.embeddings.create = embed_create_recorded
    return client


# ── LangChain instrumentation (ChatOpenAI in the workflow) ────

def telemetry_callbacks(name: str = "langchain") -> list:
    """Callbacks to pass to ChatOpenAI(callbacks=...) so its usage is recorded."""
    try:
        from langchain_core.callbacks import BaseCallbackHandler
    except ImportError:  # pragma: no cover
        return []

    class _TelemetryHandler(BaseCallbackHandler):
        def __init__(self) -> None:
            self._starts: dict[Any, float] = {}

        def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
            self._starts[run_id] = time.perf_counter()

        def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
            self._starts[run_id] = time.perf_counter()

        def on_llm_end(self, response, *, run_id, **kwargs):
            rec = _current.get()
            start = self._starts.pop(run_id, None)
            if rec is None:
                return
            out = response.llm_output or {}
            usage = out.get("token_usage") or {}
            model = out.get("model_name", "")
            if not usage:  # newer langchain: usage lives on the message
                try:
                    msg = response.generations[0][0].message
                    um = getattr(msg, "usage_metadata", None) or {}
                    usage = {"prompt_tokens": um.get("input_tokens", 0),
                             "completion_tokens": um.get("output_tokens", 0)}
                    model = model or msg.response_metadata.get("model_name", "")
                except (IndexError, AttributeError):
                    usage = {}
            rec.record_llm_call(
                name=name,
                model=model,
                prompt_tokens=usage.get("prompt_tokens", 0) or 0,
                completion_tokens=usage.get("completion_tokens", 0) or 0,
                latency_ms=((time.perf_counter() - start) * 1000) if start else 0.0,
            )

    return [_TelemetryHandler()]
