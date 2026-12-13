"""Central review queue (03_analysis/review/queue.json). Every stage appends doubts here.

    from lib import review
    review.add(root, stage="edit_plan", kind="ambiguous_take", severity="medium",
               clip="A001-3fa2c1", words=[412, 468], question="Take 2 or Take 3?",
               options=[{"key": "a", "label": "Take 2", "default": True, "apply": [...]}, ...],
               evidence={"transcript": "...", "scores": {"a": .71, "b": .66}},
               confidence=0.55, refs=["c012"], dedupe_key="take:A001:412")

Items whose `confidence` >= review.auto_accept_above are resolved silently to the default option
(status "auto_resolved") and logged; they never reach the human.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import config as C
from . import io_atomic
from .schemas import ReviewItem, ReviewQueue

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
OPEN = {"pending", "deferred"}


def load(root: Path) -> ReviewQueue:
    data = io_atomic.read_json(C.Paths(root).queue)
    return ReviewQueue.model_validate(data) if data else ReviewQueue()


def save(root: Path, q: ReviewQueue) -> None:
    io_atomic.write_json(C.Paths(root).queue, q.model_dump(mode="json", exclude_none=True))


def default_option(item: ReviewItem):
    for o in item.options:
        if o.default:
            return o
    return item.options[0] if item.options else None


def add(root: Path, *, cfg: dict | None = None, **fields: Any) -> ReviewItem:
    """Append (or update, if dedupe_key matches an open item) a review item. Returns the stored item."""
    cfg = cfg if cfg is not None else C.load_project(root)
    q = load(root)
    item = ReviewItem.model_validate({k: v for k, v in fields.items() if v is not None})
    if item.options and not any(o.default for o in item.options):
        item.options[0].default = True
    item.created_at = item.created_at or time.strftime("%Y-%m-%dT%H:%M:%S")

    if item.dedupe_key:
        for i, existing in enumerate(q.items):
            if existing.dedupe_key == item.dedupe_key:
                if existing.status in OPEN:          # refresh an open doubt in place, keep its id
                    item.id = existing.id
                    item.status = existing.status
                    q.items[i] = item
                    save(root, q)
                return q.items[i]                    # already decided -> never ask again

    item.id = item.id or f"r{q.next_id:03d}"
    q.next_id += 1
    thr = C.get(cfg, "review.auto_accept_above", 0.92)
    if item.confidence is not None and thr is not None and item.confidence >= thr and item.severity != "high":
        opt = default_option(item)
        item.status = "auto_resolved"
        item.resolution = {"key": opt.key if opt else None, "by": "auto", "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    q.items.append(item)
    save(root, q)
    return item


def counts(root: Path) -> dict[str, Any]:
    q = load(root)
    out: dict[str, Any] = {"pending": 0, "deferred": 0, "resolved_unapplied": 0, "by_severity": {}, "by_stage": {}}
    for it in q.items:
        if it.status in OPEN:
            out[it.status] += 1
            out["by_severity"][it.severity] = out["by_severity"].get(it.severity, 0) + 1
            out["by_stage"][it.stage] = out["by_stage"].get(it.stage, 0) + 1
        elif it.status in ("resolved", "auto_resolved"):
            out["resolved_unapplied"] += 1
    out["pending_high"] = sum(1 for it in q.items if it.status in OPEN and it.severity == "high")
    return out


def sorted_open(q: ReviewQueue, include_deferred: bool = False) -> list[ReviewItem]:
    want = OPEN if include_deferred else {"pending"}
    items = [it for it in q.items if it.status in want]
    return sorted(items, key=lambda it: (SEVERITY_ORDER[it.severity], it.stage, it.id))


def mark_obsolete(root: Path, stage: str, keep_keys: set[str] | None = None) -> int:
    """When a stage re-runs, open items it produced that were not re-raised become obsolete."""
    q = load(root)
    n = 0
    for it in q.items:
        if it.stage == stage and it.status in OPEN and (keep_keys is None or it.dedupe_key not in keep_keys):
            it.status = "obsolete"
            n += 1
    if n:
        save(root, q)
    return n
