"""Resilience primitives: circuit breaker, retry with backoff, health tracking.

Production real estate operations can't afford silent failures. A flaky Monday.com
API at 8 AM means missed deadlines. A Lofty outage means leads go unrouted.

This module provides:
- Per-service circuit breakers that fail fast when a service is down
- Exponential backoff with jitter for transient failures
- Health state persistence so the maintenance script can report on API health
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

T = TypeVar("T")


@dataclass
class CircuitState:
    """Tracks failure state for a single service."""
    service: str
    failures: int = 0
    last_failure: float = 0.0
    opened_at: float = 0.0
    state: str = "closed"  # closed, open, half-open

    # Thresholds
    failure_threshold: int = 5
    reset_timeout: float = 300.0  # 5 minutes


class CircuitBreaker:
    """Per-service circuit breaker.

    States:
        closed:    Normal operation. Failures increment counter.
        open:      Service is down. Calls fail immediately without hitting the service.
        half-open: After reset_timeout, one call is allowed through to test recovery.

    Usage:
        breaker = CircuitBreaker()

        try:
            result = breaker.call("monday", lambda: monday_api.query(...))
        except CircuitOpenError:
            # Service is down, handle gracefully
            ...
    """

    def __init__(self) -> None:
        self._circuits: dict[str, CircuitState] = {}

    def _get_circuit(self, service: str) -> CircuitState:
        if service not in self._circuits:
            self._circuits[service] = CircuitState(service=service)
        return self._circuits[service]

    def call(self, service: str, fn: Callable[[], T]) -> T:
        """Execute fn through the circuit breaker for the given service."""
        circuit = self._get_circuit(service)
        now = time.time()

        if circuit.state == "open":
            if now - circuit.opened_at >= circuit.reset_timeout:
                circuit.state = "half-open"
            else:
                raise CircuitOpenError(
                    f"Circuit open for {service} "
                    f"(failures: {circuit.failures}, "
                    f"resets in {int(circuit.reset_timeout - (now - circuit.opened_at))}s)"
                )

        try:
            result = fn()
            # Success: reset circuit
            circuit.failures = 0
            circuit.state = "closed"
            return result
        except Exception:
            circuit.failures += 1
            circuit.last_failure = now
            if circuit.failures >= circuit.failure_threshold:
                circuit.state = "open"
                circuit.opened_at = now
            raise

    def get_health(self) -> dict[str, dict[str, Any]]:
        """Return health state for all tracked services."""
        return {
            name: {
                "state": c.state,
                "failures": c.failures,
                "last_failure": datetime.fromtimestamp(c.last_failure, tz=timezone.utc).isoformat()
                if c.last_failure > 0 else None,
            }
            for name, c in self._circuits.items()
        }


class CircuitOpenError(Exception):
    """Raised when a circuit breaker is open."""
    pass


def retry_with_backoff(
    fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    jitter: bool = True,
    retryable: Callable[[Exception], bool] | None = None,
) -> T:
    """Retry a function with exponential backoff and optional jitter.

    Args:
        fn: The function to call.
        max_retries: Maximum number of retry attempts.
        base_delay: Initial delay in seconds.
        max_delay: Maximum delay between retries.
        jitter: Add random jitter to prevent thundering herd.
        retryable: Optional predicate to check if an exception is retryable.
                   Defaults to retrying all exceptions.

    Returns:
        The return value of fn on success.

    Raises:
        The last exception if all retries are exhausted.
    """
    last_exception = None

    for attempt in range(max_retries + 1):
        try:
            return fn()
        except Exception as e:
            last_exception = e
            if retryable and not retryable(e):
                raise
            if attempt == max_retries:
                raise

            delay = min(base_delay * (2 ** attempt), max_delay)
            if jitter:
                delay *= 0.5 + random.random()
            time.sleep(delay)

    raise last_exception  # type: ignore[misc]


@dataclass
class HealthTracker:
    """Persist API health state to disk for monitoring scripts."""

    path: Path = field(default_factory=lambda: Path("./data/api_health.json"))

    def record(self, service: str, success: bool, latency_ms: float = 0) -> None:
        """Record a service call result."""
        state = self._load()
        if service not in state:
            state[service] = {"successes": 0, "failures": 0, "last_check": None, "avg_latency_ms": 0}

        entry = state[service]
        if success:
            entry["successes"] += 1
        else:
            entry["failures"] += 1
        entry["last_check"] = datetime.now(timezone.utc).isoformat()
        if latency_ms > 0:
            entry["avg_latency_ms"] = (entry["avg_latency_ms"] + latency_ms) / 2

        self._save(state)

    def get_all(self) -> dict[str, Any]:
        """Return health state for all services."""
        return self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {}

    def _save(self, state: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, indent=2))
