"""Keeping vendor rate limits (Groq's free tier above all) from slowing or breaking the mic.

Two pieces of in-process state, shared by every LLM client the factory builds (a client is
built per request, so the state can't live on one):

- **Cool-down.** After a 429 that isn't cleared by the one short retry, that key and model
  is skipped for `max(retry-after, cooldown_s)` seconds, at most `MAX_COOL_S`. A skipped
  call fails at once with `RateLimitedError`, so the backup key, the backup model or the
  rules result takes over without another request to a vendor that just said no.
- **Answers cache.** The same prompt to the same model within `cache_s` gets the same
  answer without a call (temperature is 0 and the prompt holds today's date and the
  candidates, so a changed diary or day is a different prompt).

Privacy: keys are hashed, prompts are hashed for the cache key, and the cached answer
(JSON spans of what the lawyer said) stays in memory only, never logged or stored.
"""

import hashlib
import time
from collections import OrderedDict

MAX_COOL_S = 600.0
CACHE_SIZE = 256

_cooling: dict[str, float] = {}  # slot -> monotonic time it may be tried again
_answers: OrderedDict[str, tuple[float, str]] = OrderedDict()  # key -> (expires, answer)


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def slot(vendor: str, model: str, api_key: str) -> str:
    """Rate limits are per account and per model; the key itself is never kept."""
    return f"{vendor}|{model}|{_digest(api_key)[:16]}"


def cooling_for(where: str) -> float:
    """Seconds this slot must still be left alone (0 when it may be tried)."""
    until = _cooling.get(where)
    if until is None:
        return 0.0
    left = until - time.monotonic()
    if left <= 0:
        del _cooling[where]
        return 0.0
    return left


def cool(where: str, retry_after: float | None, cooldown_s: float) -> float:
    """Leave this slot alone for a while; returns how long."""
    seconds = min(MAX_COOL_S, max(retry_after or 0.0, cooldown_s))
    if seconds > 0:
        _cooling[where] = time.monotonic() + seconds
    return seconds


def cache_key(where: str, *prompt: str) -> str:
    return _digest(where, *prompt)


def cached(key: str) -> str | None:
    hit = _answers.get(key)
    if hit is None:
        return None
    expires, answer = hit
    if expires <= time.monotonic():
        del _answers[key]
        return None
    _answers.move_to_end(key)
    return answer


def remember(key: str, answer: str, cache_s: float) -> None:
    if cache_s <= 0:
        return
    _answers[key] = (time.monotonic() + cache_s, answer)
    _answers.move_to_end(key)
    while len(_answers) > CACHE_SIZE:
        _answers.popitem(last=False)


def reset() -> None:
    """Forget every cool-down and cached answer (tests)."""
    _cooling.clear()
    _answers.clear()
