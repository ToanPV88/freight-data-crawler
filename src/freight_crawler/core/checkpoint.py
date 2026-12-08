"""Checkpoint storage. Production checkpoints live in the website database via the API (never in Git or on the runner).

A checkpoint is a small JSON object chosen by the adapter (e.g. newest posted_at seen, last external_id). It is saved
only after every item up to that point was accepted by the API (inserted/updated/duplicate/expired/filtered) or
rejected as invalid. If any item is retryable, the checkpoint is NOT advanced, so the next run re-reads them
(the API deduplicates, so re-sending is safe). Saves use optimistic locking (expected_version) so two concurrent runs
cannot overwrite each other.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class CheckpointConflict(Exception):
    pass


@dataclass
class Checkpoint:
    source_id: str
    version: int
    data: dict[str, Any] | None


class CheckpointStore(Protocol):
    async def load(self, source_id: str) -> Checkpoint: ...

    async def save(self, source_id: str, data: dict[str, Any], expected_version: int, run_id: str) -> int: ...


class MemoryCheckpointStore:
    """For dry-run and tests. Lost when the process ends (by design)."""

    def __init__(self, initial: dict[str, dict[str, Any]] | None = None):
        self._data: dict[str, tuple[int, dict[str, Any]]] = {k: (1, v) for k, v in (initial or {}).items()}

    async def load(self, source_id: str) -> Checkpoint:
        v, d = self._data.get(source_id, (0, None))
        return Checkpoint(source_id, v, d)

    async def save(self, source_id: str, data: dict[str, Any], expected_version: int, run_id: str) -> int:
        cur = self._data.get(source_id, (0, None))[0]
        if cur != expected_version:
            raise CheckpointConflict(f"expected {expected_version}, current {cur}")
        self._data[source_id] = (cur + 1, data)
        return cur + 1


class ApiCheckpointStore:
    def __init__(self, client):  # FreightApiClient
        self.client = client

    async def load(self, source_id: str) -> Checkpoint:
        r = await self.client.get_checkpoint(source_id)
        return Checkpoint(source_id, int(r.get("version") or 0), r.get("checkpoint"))

    async def save(self, source_id: str, data: dict[str, Any], expected_version: int, run_id: str) -> int:
        r = await self.client.save_checkpoint(source_id, data, expected_version, run_id)
        return int(r["version"])
