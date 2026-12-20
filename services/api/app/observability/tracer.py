from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from app.core.config import get_settings
from app.observability.logging import get_logger

logger = get_logger("devflow.langfuse")


class LangFuseTracer:
    """Thin optional wrapper around LangFuse; degrades cleanly when unconfigured."""

    def __init__(self) -> None:
        settings = get_settings()
        self.enabled = bool(settings.langfuse_public_key and settings.langfuse_secret_key)
        self._client = None
        if self.enabled:
            try:
                from langfuse import Langfuse  # type: ignore

                self._client = Langfuse(
                    public_key=settings.langfuse_public_key,
                    secret_key=settings.langfuse_secret_key,
                    host=settings.langfuse_host,
                )
            except Exception as exc:
                logger.warning("langfuse_init_failed", error=str(exc))
                self.enabled = False

    def trace_task(self, task_id: str, name: str, metadata: dict[str, Any] | None = None):
        if not self._client:
            return None
        try:
            return self._client.trace(id=task_id, name=name, metadata=metadata or {})
        except Exception as exc:
            logger.warning("langfuse_trace_failed", error=str(exc))
            return None

    @contextmanager
    def span(self, trace: Any, name: str, input_data: Any = None):
        span_obj = None
        if trace is not None:
            try:
                span_obj = trace.span(name=name, input=input_data)
            except Exception:
                span_obj = None
        try:
            yield span_obj
        finally:
            if span_obj is not None:
                try:
                    span_obj.end()
                except Exception:
                    pass

    def record_generation(
        self,
        trace: Any,
        name: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        cost_usd: float,
    ) -> None:
        if trace is None:
            return
        try:
            trace.generation(
                name=name,
                model=model,
                usage={
                    "input": prompt_tokens,
                    "output": completion_tokens,
                    "total": prompt_tokens + completion_tokens,
                    "unit": "TOKENS",
                },
                metadata={"latency_ms": latency_ms, "cost_usd": cost_usd},
            )
        except Exception as exc:
            logger.warning("langfuse_generation_failed", error=str(exc))


_tracer: LangFuseTracer | None = None


def get_tracer() -> LangFuseTracer:
    global _tracer
    if _tracer is None:
        _tracer = LangFuseTracer()
    return _tracer
