"""In-memory LLM request budget: a per-session limit and a process-wide UTC daily ceiling."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from enum import StrEnum

import structlog
from openai.types.chat import ChatCompletionFunctionToolParam, ChatCompletionMessageParam

from dnd_simulator.llm.client import LlmClient, LlmResponse

logger = structlog.get_logger(domain="llm.budget")

SESSION_LIMIT_ENV = "DND_LLM_SESSION_LIMIT"
DAILY_LIMIT_ENV = "DND_LLM_DAILY_LIMIT"


class BudgetLimit(StrEnum):
    """Which ceiling refused a provider call."""

    SESSION = "session"
    DAILY = "daily"


class LlmBudgetExhaustedError(RuntimeError):
    """A provider call was refused before it was made because a limit is used up."""

    def __init__(self, limit: BudgetLimit) -> None:
        super().__init__(f"LLM {limit.value} limit exhausted")
        self.limit = limit


def _utc_today() -> date:
    return datetime.now(UTC).date()


class LlmBudget:
    """Thread-safe provider-call counters; ``None`` limits are unlimited and nothing is persisted."""

    def __init__(
        self,
        session_limit: int | None = None,
        daily_limit: int | None = None,
        today: Callable[[], date] = _utc_today,
    ) -> None:
        self._session_limit = session_limit
        self._daily_limit = daily_limit
        self._today = today
        self._lock = threading.Lock()
        self._session_used: dict[str, int] = {}
        self._day = today()
        self._daily_used = 0

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> LlmBudget:
        """Read both limits; raise ``ValueError`` naming the variable on a non-integer or negative value."""
        return cls(
            session_limit=_limit_from_env(environ, SESSION_LIMIT_ENV),
            daily_limit=_limit_from_env(environ, DAILY_LIMIT_ENV),
        )

    def charge(self, session_id: str) -> None:
        """Count one provider call for *session_id*, or raise ``LlmBudgetExhaustedError`` without counting."""
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day = today
                self._daily_used = 0
            session_used = self._session_used.get(session_id, 0)
            refused: BudgetLimit | None = None
            if self._session_limit is not None and session_used >= self._session_limit:
                refused = BudgetLimit.SESSION
            elif self._daily_limit is not None and self._daily_used >= self._daily_limit:
                refused = BudgetLimit.DAILY
            if refused is None:
                self._session_used[session_id] = session_used + 1
                self._daily_used += 1
                return
        logger.warning("llm_budget_exhausted", limit=refused.value, session_id=session_id)
        raise LlmBudgetExhaustedError(refused)


def _limit_from_env(environ: Mapping[str, str], name: str) -> int | None:
    raw = environ.get(name)
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a non-negative integer, got {raw!r}") from None
    if value < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {raw!r}")
    return value


class SessionLlmClient:
    """The provider seam for one game session: every call is charged to the budget before it is made."""

    def __init__(self, client: LlmClient, budget: LlmBudget, session_id: str) -> None:
        self._client = client
        self._budget = budget
        self._session_id = session_id

    def generate(
        self,
        messages: list[ChatCompletionMessageParam],
        *,
        max_tokens: int,
        temperature: float,
        timeout: float,
        max_retries: int,
    ) -> str:
        self._budget.charge(self._session_id)
        return self._client.generate(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )

    def generate_with_tools(
        self,
        messages: list[ChatCompletionMessageParam],
        tools: list[ChatCompletionFunctionToolParam],
    ) -> LlmResponse:
        self._budget.charge(self._session_id)
        return self._client.generate_with_tools(messages, tools)
