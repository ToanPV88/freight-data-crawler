"""Loads config/sources.yaml and resolves adapter classes by dotted path, so new sources need no engine change."""

from __future__ import annotations

import importlib
from pathlib import Path

import yaml

from freight_crawler.core.base_adapter import BaseAdapter
from freight_crawler.models.source import SourceConfig


class RegistryError(Exception):
    pass


class SourceRegistry:
    def __init__(self, sources: list[SourceConfig]):
        ids = [s.source_id for s in sources]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise RegistryError(f"duplicate source_id: {sorted(dup)}")
        self._by_id = {s.source_id: s for s in sources}

    @classmethod
    def from_yaml(cls, path: str | Path, overlay: str | Path | None = None) -> SourceRegistry:
        """overlay: optional private file (not in Git) that overrides fields per source_id, e.g. options with
        non-public URLs. Use it for anything that must not be published."""
        data = yaml.safe_load(Path(path).read_text("utf-8")) or {}
        items = {s["source_id"]: s for s in data.get("sources", [])}
        if overlay and Path(overlay).exists():
            for s in (yaml.safe_load(Path(overlay).read_text("utf-8")) or {}).get("sources", []):
                items[s["source_id"]] = {**items.get(s["source_id"], {}), **s}
        try:
            return cls([SourceConfig(**s) for s in items.values()])
        except Exception as e:  # pydantic error has field names only
            raise RegistryError(str(e)) from None

    def all(self) -> list[SourceConfig]:
        return list(self._by_id.values())

    def get(self, source_id: str) -> SourceConfig:
        if source_id not in self._by_id:
            raise RegistryError(f"unknown source: {source_id}")
        return self._by_id[source_id]

    def enabled(self) -> list[SourceConfig]:
        return [s for s in self._by_id.values() if s.enabled]

    @staticmethod
    def adapter_class(cfg: SourceConfig) -> type[BaseAdapter]:
        if not cfg.adapter or ":" not in cfg.adapter:
            raise RegistryError(f"{cfg.source_id}: adapter must be 'module.path:ClassName'")
        mod_name, cls_name = cfg.adapter.split(":", 1)
        if not mod_name.startswith("freight_crawler.sources."):
            raise RegistryError(f"{cfg.source_id}: adapters must live in freight_crawler.sources")
        cls = getattr(importlib.import_module(mod_name), cls_name, None)
        if not (isinstance(cls, type) and issubclass(cls, BaseAdapter)):
            raise RegistryError(f"{cfg.source_id}: {cfg.adapter} is not a BaseAdapter")
        return cls
