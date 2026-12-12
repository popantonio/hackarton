"""One in-memory run per submission. Never share a response index across runs."""

from collections import Counter
from dataclasses import asdict
from threading import Lock
from typing import Protocol
from uuid import uuid4

from .contracts import Persona, Response, Scenario, read_panel
from .report import summarize


class ProviderError(Exception):
    """A provider could not deliver a batch. Details must stay out of reports."""


class ProviderUnavailable(Exception):
    """Stop issuing requests for this execution, e.g. after access is denied."""


class Provider(Protocol):
    name: str

    def respond(self, run_id: str, scenario: Scenario, batch: list[Persona]) -> list[dict]:
        ...


class SimulationRun:
    def __init__(self, panel: dict, scenario: Scenario, provider: Provider, *,
                 batch_size: int = 25, run_id: str | None = None):
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("Use a positive integer batch size.")
        self._counts, self._people = read_panel(panel)
        self._id = run_id or uuid4().hex
        self._scenario = scenario
        self._provider = provider
        self._batch_size = batch_size
        self._status = "pending"
        self._accepted: dict[str, Response] = {}
        self._failures: dict[str, str] = {}
        self._events = Counter(batch_attempts=0, provider_errors=0, invalid_rows=0, missing_rows=0,
                               duplicate_rows=0, unexpected_rows=0)
        self._worker = Lock()
        self._state = Lock()

    def report(self, *, details: bool = False) -> dict:
        """Snapshot progress even while a provider call is outstanding."""
        with self._state:
            rows = list(self._accepted.values())
            output = {
                "run_id": self._id,
                "scenario": asdict(self._scenario),
                "provider": self._provider.name,
                "status": self._status,
                "accounting": {
                    **self._events,
                    "accepted": len(rows),
                    "outstanding": len(self._people) - len(rows),
                    "failures": dict(Counter(self._failures.values())),
                },
                **summarize(self._counts, rows, self._scenario.price_eur),
            }
            if details:
                output["responses"] = [asdict(row) for row in rows]
                output["failures"] = self._failures.copy()
            return output

    def execute(self, *, retries: int = 1) -> dict:
        """Re-enter a failed run to try only unresolved IDs, retaining valid replies."""
        if type(retries) is not int or retries < 0:
            raise ValueError("Use a nonnegative integer retry count.")
        with self._worker:
            with self._state:
                remaining = [pid for pid in self._people if pid not in self._accepted]
                if remaining:
                    self._status = "pending"
            try:
                self._process(remaining, retries)
            except ProviderUnavailable:
                with self._state:
                    self._events["provider_errors"] += 1
                    for pid in remaining:
                        if pid not in self._accepted:
                            self._failures.setdefault(pid, "provider_unavailable")
            with self._state:
                self._status = "completed" if len(self._accepted) == len(self._people) else "failed"
            return self.report()

    def _process(self, remaining: list[str], retries: int) -> None:
        for start in range(0, len(remaining), self._batch_size):
            ids = remaining[start:start + self._batch_size]
            for _ in range(retries + 1):
                self._attempt(ids)
                ids = [pid for pid in ids if pid not in self._accepted]
                if not ids:
                    break

    def _attempt(self, ids: list[str]) -> None:
        batch = [self._people[pid] for pid in ids]
        with self._state:
            self._events["batch_attempts"] += 1
        try:
            result = self._provider.respond(self._id, self._scenario, batch)
        except (ProviderError, OSError):
            result = None
        with self._state:
            if not isinstance(result, list):
                self._events["provider_errors"] += 1
                self._failures.update(dict.fromkeys(ids, "provider_error"))
                return
            self._failures.update(dict.fromkeys(ids, "missing"))
            expected = set(ids)
            for row in result:
                self._record(row, expected)
            self._events["missing_rows"] += sum(self._failures.get(pid) == "missing" for pid in ids)

    def _record(self, row: object, expected: set[str]) -> None:
        if not isinstance(row, dict) or not isinstance(row.get("persona_id"), str):
            self._events["invalid_rows"] += 1
            return
        pid = row["persona_id"]
        if pid in self._accepted:
            self._events["duplicate_rows"] += 1
            return
        if pid not in expected:
            self._events["unexpected_rows"] += 1
            return
        try:
            response = Response(**row)
            if response.run_id != self._id or response.segment_id != self._people[pid].segment_id:
                raise ValueError("Mismatched run or segment.")
        except (TypeError, ValueError):
            self._events["invalid_rows"] += 1
            self._failures[pid] = "invalid"
            return
        self._accepted[pid] = response
        del self._failures[pid]
