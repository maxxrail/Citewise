"""Structured-output calls: JSON schema in, validated Pydantic model out.

Policy (CLAUDE.md): validate with Pydantic, retry once on failure (telling the model what
was wrong), then give up *without* raising, so one bad call can't crash a whole run. The
caller decides the fallback. Both attempts are cost-tracked by the provider layer.
"""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from citewise.providers.base import ChatProvider, JsonSchema, Message
from citewise.providers.budget import BudgetExceededError
from citewise.providers.pricing import UnpricedModelError

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


@lru_cache
def schema_for(model: type[BaseModel]) -> JsonSchema:
    """Strict JSON schema for a Pydantic model (raises if it isn't strict-compatible)."""
    return JsonSchema(name=model.__name__, schema=model.model_json_schema())


# HTTP statuses a retry can't fix: bad request (incl. "credit balance too low"), auth,
# permission, not found, unprocessable. 408/409/429/5xx are transient and the SDK has
# already retried those; one more attempt here is cheap insurance.
_NON_RETRYABLE = {400, 401, 403, 404, 422}


def is_retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    return not (isinstance(status, int) and status in _NON_RETRYABLE)


def _parse(model: type[T], parsed: dict | None, text: str) -> T:
    if parsed is not None:
        return model.model_validate(parsed)
    return model.model_validate_json(text)


def complete_structured(
    chat: ChatProvider,
    messages: list[Message],
    output: type[T],
    *,
    model: str,
    purpose: str,
    raise_on_budget: bool = False,
) -> T | None:
    """Return a validated `output`, or None after two failed attempts (logged as a warning).

    `raise_on_budget=True` re-raises BudgetExceededError instead of returning None, for
    callers that must not mistake "out of budget" for "the model failed".
    """
    schema = schema_for(output)
    attempt_messages = list(messages)
    error = ""
    last = ""
    for attempt in (1, 2):
        try:
            result = chat.complete(
                attempt_messages, model=model, purpose=purpose, json_schema=schema
            )
        except UnpricedModelError:
            raise  # configuration error: fail loudly before anything is spent
        except BudgetExceededError as exc:
            if raise_on_budget:
                raise
            log.error("%s: skipped, %s", purpose, exc)
            return None  # no retry: the next call would be refused too
        except Exception as exc:  # provider error after the SDK's own retries
            # The tracker already wrote an ok=False llm_calls row. Returning None lets the
            # caller's fallback run instead of rolling back everything paid for so far.
            error = f"{type(exc).__name__}: {exc}"[:1000]
            if not is_retryable(exc):
                # Seen live: a 400 "credit balance too low" was retried, billing nothing
                # but doubling the noise. The same request will fail the same way.
                log.error("%s: provider error, not retrying: %s", purpose, error)
                return None
            log.warning("%s: provider error (attempt %d): %s", purpose, attempt, error)
            last = "provider error"
            continue
        try:
            return _parse(output, result.parsed, result.text)
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            error = str(exc)[:1000]
            last = "invalid structured output"
            log.warning("%s: invalid structured output (attempt %d): %s", purpose, attempt, error)
            attempt_messages = [
                *messages,
                {"role": "assistant", "content": result.text[:4000]},
                {
                    "role": "user",
                    "content": f"That output failed validation: {error}\n"
                    "Return corrected JSON that matches the schema exactly.",
                },
            ]
    log.error("%s: giving up after 2 attempts (last: %s): %s", purpose, last, error)
    return None
