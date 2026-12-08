"""CLI.

    python -m freight_crawler list-sources
    python -m freight_crawler validate-config
    python -m freight_crawler run --source example --dry-run
    python -m freight_crawler run --all-enabled [--dry-run]
    python -m freight_crawler due                # sources due on this cron tick (JSON list)
    python -m freight_crawler health             # API health (needs FREIGHT_API_BASE_URL / FREIGHT_API_KEY)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import sys
from datetime import UTC, datetime
from pathlib import Path

from freight_crawler.clients.freight_api_client import FreightApiClient
from freight_crawler.core.checkpoint import ApiCheckpointStore, MemoryCheckpointStore
from freight_crawler.core.crawler_engine import CrawlerEngine, EngineOptions
from freight_crawler.core.logger import get_logger, setup_logging
from freight_crawler.core.scheduler import due_sources
from freight_crawler.core.source_registry import RegistryError, SourceRegistry
from freight_crawler.models.crawl_result import RunReport, RunStatus
from freight_crawler.settings import load_settings

log = get_logger("main")


def _summary_md(reports: list[RunReport]) -> str:
    rows = ["| Source | Status | Time (s) | Fetched | Valid | New | Updated | Duplicate | Expired | Filtered | Rejected | Retry | Errors |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in reports:
        s = r.stats()
        rows.append(f"| {r.source_id} | {r.status}{' (dry-run)' if r.dry_run else ''}{' · ' + r.error_code if r.error_code else ''} | "
                    f"{s['duration_ms'] / 1000:.1f} | {s['fetched']} | {s['valid']} | {s['inserted']} | {s['updated']} | "
                    f"{s['duplicate']} | {s['expired']} | {s['filtered']} | {s['rejected']} | {s['retryable']} | {s['errors']} |")
    return "\n".join(rows) + "\n"


async def _run(args, settings) -> int:
    registry = SourceRegistry.from_yaml(settings.sources_file, settings.sources_overlay_file)
    if args.all_enabled:
        ids = [s.source_id for s in registry.enabled() if not (s.test_only and not args.dry_run and not args.allow_test)]
    else:
        ids = [x.strip() for x in (args.source or "").split(",") if x.strip()]
    if not ids:
        log.warning("no_sources_to_run")
        return 0
    for sid in ids:
        registry.get(sid)

    api = None
    if settings.api_configured and not args.offline:
        api = FreightApiClient(settings.api_base_url, settings.api_key, timeout=settings.api_timeout_seconds,
                               max_batch=settings.api_batch_size)
    elif not args.dry_run:
        log.error("api_not_configured", fields={"hint": "set FREIGHT_API_BASE_URL and FREIGHT_API_KEY, or use --dry-run"})
        return 2
    store = ApiCheckpointStore(api) if api else MemoryCheckpointStore()
    engine = CrawlerEngine(registry, api, store, options=EngineOptions(
        dry_run=args.dry_run, max_parallel_sources=settings.max_parallel_sources, item_retry_rounds=settings.item_retry_rounds))
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, engine.request_stop)
        except NotImplementedError:  # Windows
            pass
    try:
        reports = await engine.run(ids)
    finally:
        if api:
            await api.close()

    md = _summary_md(reports)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### Crawler run\n\n" + md)
    if args.summary_file:
        Path(args.summary_file).write_text(json.dumps([{"source_id": r.source_id, "run_id": r.run_id, "status": str(r.status),
                                                       "error_code": r.error_code, **r.stats()} for r in reports], indent=2))
    print(md)
    bad = [r for r in reports if r.status in (RunStatus.FAILED, RunStatus.BLOCKED)]
    return 1 if bad else 0


def _health(settings, check_sources: bool) -> int:
    async def go():
        async with FreightApiClient(settings.api_base_url, settings.api_key) as c:
            return await c.health(), (await c.sources() if check_sources else {"sources": []})

    health, src = asyncio.run(go())
    problems = []
    now = datetime.now(UTC)
    for s in src["sources"]:
        interval = s.get("expected_interval_minutes")
        last = s.get("last_run_at")
        if interval and last and (now - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds() > max(3 * interval, 180) * 60:
            problems.append(f"{s['source_id']}: no run since {last}")
        if s.get("last_status") == "blocked":
            problems.append(f"{s['source_id']}: blocked ({s.get('last_error')})")
        if s.get("consecutive_zero_fetch"):
            problems.append(f"{s['source_id']}: several runs with 0 posts")
    lines = [f"API ok={health.get('ok')} version={health.get('api_version')} env={health.get('environment')}",
             *(f"- {s['source_id']}: last={s.get('last_status')} at {s.get('last_run_at')} success_rate_14d={s.get('success_rate_14d')}"
               for s in src["sources"]), *(f"PROBLEM {p}" for p in problems)]
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### Crawler health\n\n```\n" + "\n".join(lines) + "\n```\n")
    return 1 if (not health.get("ok") or problems) else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="freight-crawler")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--source", help="one source_id or a comma-separated list")
    g.add_argument("--all-enabled", action="store_true")
    r.add_argument("--dry-run", action="store_true", help="no writes: API validates only (or offline if no API)")
    r.add_argument("--offline", action="store_true", help="never call the API")
    r.add_argument("--allow-test", action="store_true", help="send test_only sources to a non-production API")
    r.add_argument("--summary-file")
    sub.add_parser("list-sources")
    sub.add_parser("validate-config")
    sub.add_parser("due")
    h = sub.add_parser("health")
    h.add_argument("--check-sources", action="store_true", help="exit 1 if a source is stale, blocked or keeps returning 0 posts")
    nb = sub.add_parser("needs-browser", help="print true if a selected source needs Playwright (options.browser)")
    nb.add_argument("--source")
    nb.add_argument("--all-enabled", action="store_true")
    args = p.parse_args(argv)
    settings = load_settings()
    setup_logging(settings.log_level)
    try:
        if args.cmd == "run":
            return asyncio.run(_run(args, settings))
        registry = SourceRegistry.from_yaml(settings.sources_file, settings.sources_overlay_file)
        if args.cmd == "validate-config":
            for s in registry.enabled():
                SourceRegistry.adapter_class(s)
            print(f"OK: {len(registry.all())} sources, {len(registry.enabled())} enabled")
            return 0
        if args.cmd == "list-sources":
            for s in registry.all():
                print(f"{s.source_id:24} {str(s.implementation_status):15} enabled={s.enabled!s:5} schedule={s.schedule:7} {s.source_name}")
            return 0
        if args.cmd == "due":
            print(json.dumps(due_sources(registry.all())))
            return 0
        if args.cmd == "needs-browser":
            sel = registry.enabled() if args.all_enabled else [registry.get(x.strip()) for x in (args.source or "").split(",") if x.strip()]
            print("true" if any(s.options.get("browser") for s in sel) else "false")
            return 0
        if args.cmd == "health":
            return _health(settings, args.check_sources)
    except RegistryError as e:
        log.error("registry_error", fields={"error": str(e)[:300]})
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
