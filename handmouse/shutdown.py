# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Shutdown in a fixed order, with a report. Pure logic.

Each step must be bounded on its own (for example `camera.close(timeout)`): this
class runs steps one after another, never lets one failing step stop the
others, and reports honestly what worked and what did not.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StepResult:
    name: str
    ok: bool
    seconds: float
    detail: Optional[str] = None


@dataclass(frozen=True)
class ShutdownReport:
    steps: Tuple[StepResult, ...]

    @property
    def ok(self) -> bool:
        return all(step.ok for step in self.steps)

    @property
    def failed(self) -> Tuple[StepResult, ...]:
        return tuple(step for step in self.steps if not step.ok)

    def step(self, name: str) -> Optional[StepResult]:
        return next((s for s in self.steps if s.name == name), None)


class ShutdownCoordinator:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._steps: List[Tuple[str, Callable[[], Optional[bool]], float]] = []

    def add(self, name: str, action: Callable[[], Optional[bool]], budget_s: float = 2.0) -> None:
        """Add a step. It succeeds if it returns None or True and does not raise;
        returning False means "could not finish". `budget_s` is what it is allowed to take."""
        self._steps.append((name, action, budget_s))

    def run(self) -> ShutdownReport:
        results: List[StepResult] = []
        for name, action, budget in self._steps:
            started = self._clock()
            ok, detail = True, None
            try:
                if action() is False:
                    ok, detail = False, "did not finish"
            except Exception as exc:  # the next steps must still run
                ok, detail = False, type(exc).__name__
            seconds = self._clock() - started
            if ok and seconds > budget:
                detail = f"slow ({seconds:.1f}s, budget {budget:.1f}s)"
            results.append(StepResult(name, ok, seconds, detail))
            if not ok:
                logger.error("Shutdown step '%s' failed: %s", name, detail)
        return ShutdownReport(tuple(results))
