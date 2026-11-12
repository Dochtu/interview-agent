"""Timing events for calculating latency percentiles and dependency failure rates."""

import logging
from contextlib import contextmanager
from functools import wraps
from time import perf_counter

from httpx import TimeoutException
from openai import APITimeoutError

logger = logging.getLogger("uvicorn.error.interview")


@contextmanager
def observe(operation: str):
    start = perf_counter()
    outcome = "ok"
    try:
        yield
    except (TimeoutError, TimeoutException, APITimeoutError):
        outcome = "timeout"
        raise
    except Exception as exc:
        status = getattr(exc, "status_code", None) or 500
        outcome = "timeout" if status in (408, 504) else "error" if status >= 500 else "rejected"
        raise
    finally:
        logger.info(
            "interview_metric operation=%s outcome=%s duration_ms=%.1f",
            operation, outcome, (perf_counter() - start) * 1000,
        )


def measure(operation: str):
    def decorate(func):
        @wraps(func)
        def run(*args, **kwargs):
            with observe(operation):
                return func(*args, **kwargs)
        return run
    return decorate


def invoke_chat(model, messages):
    with observe("llm.chat"):
        return model.invoke(messages)
