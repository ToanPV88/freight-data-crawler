"""Crawler engine: runs one, several or all enabled sources, isolates failures, reports every run.

Pipeline per source:
    fetch (pages, newest first) -> details -> parse -> normalize/model -> validate -> classify -> in-run dedupe
    -> batch import (API) -> retry only retryable items -> checkpoint (only after a complete, fully accepted run)
    -> run report

Safety:
- A failing source never stops the others (each run is isolated; errors become a FAILED/BLOCKED report).
- AccessBlocked (CAPTCHA, login wall, robots, 403/429 from the source) stops that adapter immediately: status BLOCKED.
- Timeout per source, graceful shutdown on SIGTERM/SIGINT (no checkpoint is advanced on interruption, so nothing is
  lost: the next run re-reads and the API deduplicates).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from freight_crawler.clients.freight_api_client import FreightApiClient
from freight_crawler.core.base_adapter import AccessBlocked, BaseAdapter
from freight_crawler.core.checkpoint import CheckpointConflict, CheckpointStore, MemoryCheckpointStore
from freight_crawler.core.logger import get_logger
from freight_crawler.core.retry import PermanentError, RetryableError, backoff_delay, retry_async
from freight_crawler.core.source_registry import SourceRegistry
from freight_crawler.models.crawl_result import RawPost, RunReport, RunStatus
from freight_crawler.models.freight_lead import Flag, FreightLead, LeadType
from freight_crawler.models.source import RUNNABLE, SourceConfig
from freight_crawler.processors import validator
from freight_crawler.processors.classifier import Classifier, RuleBasedClassifier
from freight_crawler.processors.deduplicator import Deduplicator, fingerprint

log = get_logger("engine")
OK_STATUSES = {"inserted", "updated", "duplicate", "expired", "filtered", "rejected"}


@dataclass
class EngineOptions:
    dry_run: bool = False
    max_parallel_sources: int = 3
    item_retry_rounds: int = 2
    report_runs: bool = True


def make_run_id(source_id: str) -> str:
    gh = os.environ.get("GITHUB_RUN_ID")
    if gh:
        return f"{source_id}-gh{gh}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
    return f"{source_id}-{datetime.now(UTC):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"


class CrawlerEngine:
    def __init__(
        self,
        registry: SourceRegistry,
        api: FreightApiClient | None,
        checkpoints: CheckpointStore | None = None,
        classifier: Classifier | None = None,
        options: EngineOptions | None = None,
        sleep=asyncio.sleep,
    ):
        self.registry = registry
        self.api = api
        self.options = options or EngineOptions()
        self.checkpoints = checkpoints or MemoryCheckpointStore()
        self.classifier = classifier or RuleBasedClassifier()
        self.stop_event = asyncio.Event()
        self._sleep = sleep

    def request_stop(self) -> None:
        log.warning("shutdown_requested")
        self.stop_event.set()

    # ---------- public ----------
    async def run(self, source_ids: list[str]) -> list[RunReport]:
        sem = asyncio.Semaphore(self.options.max_parallel_sources)

        async def guarded(sid: str) -> RunReport:
            async with sem:
                return await self.run_source(self.registry.get(sid))

        return list(await asyncio.gather(*(guarded(s) for s in source_ids)))

    async def run_source(self, cfg: SourceConfig) -> RunReport:
        report = RunReport(cfg.source_id, make_run_id(cfg.source_id), self.options.dry_run)
        slog = log.bind(source=cfg.source_id, run_id=report.run_id, dry_run=self.options.dry_run)
        if not cfg.enabled or cfg.implementation_status not in RUNNABLE:
            report.status, report.error_code = RunStatus.FAILED, "source_not_runnable"
            report.finished_at = datetime.now(UTC)
            slog.error("source_not_runnable", fields={"status": str(cfg.implementation_status), "enabled": cfg.enabled})
            return report
        await self._report(report, cfg, slog)
        adapter: BaseAdapter | None = None
        try:
            adapter = SourceRegistry.adapter_class(cfg)(cfg)
            await asyncio.wait_for(self._run_adapter(adapter, cfg, report, slog), timeout=cfg.timeout_seconds)
        except AccessBlocked as e:
            report.status, report.error_code, report.error_message = RunStatus.BLOCKED, e.code, "adapter stopped"
            slog.error("source_blocked", fields={"code": e.code})
        except TimeoutError:
            report.status, report.error_code = RunStatus.FAILED, "timeout"
            slog.error("source_timeout", fields={"timeout_s": cfg.timeout_seconds})
        except asyncio.CancelledError:
            report.status, report.error_code = RunStatus.FAILED, "cancelled"
        except (RetryableError, PermanentError) as e:
            report.status, report.error_code = RunStatus.FAILED, str(e)[:60]
            slog.error("source_failed", fields={"error": str(e)[:120]})
        except Exception as e:  # noqa: BLE001 - one source must never stop the others
            report.status, report.error_code = RunStatus.FAILED, type(e).__name__
            slog.exception("source_crashed")
        finally:
            if adapter:
                try:
                    await adapter.close()
                except Exception:  # noqa: BLE001, S110
                    pass
            report.finished_at = datetime.now(UTC)
            await self._report(report, cfg, slog)
            slog.info("run_finished", fields={"status": str(report.status), **report.stats()})
        return report

    # ---------- internals ----------
    async def _run_adapter(self, adapter: BaseAdapter, cfg: SourceConfig, report: RunReport, slog) -> None:
        await adapter.initialize()
        problems = adapter.validate_config()
        if problems:
            raise PermanentError("config:" + ";".join(problems)[:100])
        if not await adapter.health_check():
            raise RetryableError("source_health_check_failed")
        await adapter.authenticate()

        ck = await self.checkpoints.load(cfg.source_id)
        dedupe = Deduplicator()
        detail_sem = asyncio.Semaphore(cfg.concurrency)
        processed: list[RawPost] = []
        cursor: str | None = None
        complete = False
        all_accepted = True

        for _page in range(cfg.max_pages):
            if self.stop_event.is_set():
                break
            page = await retry_async(lambda c=cursor: adapter.fetch_listings(c, ck.data), attempts=3, sleep=self._sleep)
            report.pages += 1
            fresh = [p for p in page.posts if not adapter.is_seen(p, ck.data)]
            reached_checkpoint = len(fresh) < len(page.posts)
            report.fetched += len(page.posts)

            async def detail(p: RawPost) -> RawPost:
                async with detail_sem:
                    return await retry_async(lambda: adapter.fetch_details(p), attempts=3, sleep=self._sleep)

            detailed = await asyncio.gather(*(detail(p) for p in fresh))
            leads: list[FreightLead] = []
            for post in detailed:
                lead = self._build_lead(adapter, post, report, slog)
                if lead is None:
                    continue
                verdict = validator.check(lead, cfg.max_age_hours)
                if not verdict.ok:
                    report.outcome.expired += 1 if verdict.code in ("expired", "too_old") else 0
                    report.invalid += 0 if verdict.code in ("expired", "too_old") else 1
                    continue
                if dedupe.seen(lead):
                    report.local_duplicates += 1
                    continue
                leads.append(lead)
            report.valid += len(leads)
            if leads and not await self._send(cfg, report, leads, slog):
                all_accepted = False
            processed.extend(fresh)
            if reached_checkpoint or page.next_cursor is None:
                complete = True
                break
            cursor = page.next_cursor
        else:
            slog.warning("max_pages_reached", fields={"max_pages": cfg.max_pages})
            complete = True  # freshness first: older backlog beyond max_pages is skipped deliberately

        if self.stop_event.is_set():
            report.status, report.error_code = RunStatus.PARTIAL, "interrupted"
            return
        report.status = RunStatus.SUCCESS if all_accepted and report.invalid == 0 and not report.outcome.rejected else RunStatus.PARTIAL
        if complete and all_accepted and not self.options.dry_run:
            new = adapter.next_checkpoint(ck.data, processed)
            if new is not None and new != ck.data:
                try:
                    await self.checkpoints.save(cfg.source_id, new, ck.version, report.run_id)
                    report.checkpoint_saved = True
                except CheckpointConflict:
                    report.status, report.error_code = RunStatus.PARTIAL, "checkpoint_conflict"
                    slog.warning("checkpoint_conflict")

    def _build_lead(self, adapter: BaseAdapter, post: RawPost, report: RunReport, slog) -> FreightLead | None:
        try:
            fields = adapter.parse(post)
            report.parsed += 1
            lead = adapter.to_lead(post, fields)
        except (ValidationError, ValueError, KeyError, TypeError) as e:
            report.invalid += 1
            # field names only: values may contain personal data
            where = [".".join(map(str, er["loc"])) for er in e.errors()] if isinstance(e, ValidationError) else []
            slog.warning("item_invalid", fields={"external_id": post.external_id, "error": type(e).__name__, "fields": where})
            return None
        text = " ".join(x for x in (lead.title, lead.content) if x)
        c = self.classifier.classify(text)
        updates: dict[str, Any] = {"fingerprint": lead.fingerprint or fingerprint(lead)}
        if lead.lead_type == LeadType.UNKNOWN:
            updates["lead_type"] = c.lead_type
            updates["confidence_score"] = lead.confidence_score if lead.confidence_score is not None else c.confidence
        flags = list(dict.fromkeys([*lead.flags, *c.flags]))
        if lead.lead_type == LeadType.CARGO_REQUEST and c.lead_type == LeadType.ADVERTISEMENT and Flag.SUSPICIOUS not in flags:
            flags.append(Flag.SUSPICIOUS)
        updates["flags"] = flags
        return lead.model_copy(update=updates)

    async def _send(self, cfg: SourceConfig, report: RunReport, leads: list[FreightLead], slog) -> bool:
        """Send leads; re-send only items the API marked retryable. Returns True if every item reached a final state."""
        if self.api is None:  # offline dry-run: validate locally only
            report.sent += len(leads)
            return True
        pending = [ld.to_api_item() for ld in leads]
        for round_no in range(self.options.item_retry_rounds + 1):
            responses = await self.api.import_items(
                cfg.source_id, report.run_id, pending, dry_run=self.options.dry_run,
                max_age_hours=cfg.max_age_hours, test=cfg.test_only,
            )
            report.sent += len(pending)
            retry_items: list[dict[str, Any]] = []
            for batch, resp in zip(_chunks(pending, self.api.max_batch), responses, strict=True):
                final = dict(resp)
                final["retryable_count"] = 0  # counted once, below, if still failing at the end
                final["errors"] = [e for e in resp.get("errors", []) if not e.get("retryable")]
                report.outcome.add(final)
                for r in resp.get("results", []):
                    if r.get("status") == "retryable":
                        retry_items.append(batch[r["index"]])
            if not retry_items:
                return True
            slog.warning("items_retryable", fields={"count": len(retry_items), "round": round_no + 1})
            pending = retry_items
            report.outcome.received -= len(retry_items)  # will be received again
            await self._sleep(backoff_delay(round_no + 1, base=2.0, cap=20.0))
        report.outcome.retryable += len(pending)
        report.outcome.errors.extend({"external_id": p.get("external_id"), "code": "retry_exhausted", "retryable": True} for p in pending)
        return False

    async def _report(self, report: RunReport, cfg: SourceConfig, slog) -> None:
        if self.api is None or self.options.dry_run or not self.options.report_runs:
            return
        payload = {
            "source_id": cfg.source_id, "run_id": report.run_id, "status": str(report.status),
            "started_at": report.started_at.isoformat(), "dry_run": report.dry_run,
            "finished_at": report.finished_at.isoformat() if report.finished_at else None,
            "stats": report.stats(cfg.interval_minutes), "error_code": report.error_code,
            "error_message": report.error_message,
        }
        try:
            await self.api.report_run(payload)
        except Exception as e:  # noqa: BLE001 - reporting must not break the run
            slog.warning("run_report_failed", fields={"error": str(e)[:80]})


def _chunks(items: list, n: int):
    for i in range(0, len(items), n):
        yield items[i : i + n]
