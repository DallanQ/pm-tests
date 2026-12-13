"""A small record of what happened, shown on /stats and used to fill in the probe results."""

from __future__ import annotations

import contextvars
import json
import os
import threading
import time
from collections import Counter, deque
from typing import Any

# Set per HTTP request by middleware in main.py, so tool handlers can say who called.
current_caller: contextvars.ContextVar[str] = contextvars.ContextVar("current_caller", default="")

MAX_EVENTS = 4000


def classify_caller(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "claude" in ua or "anthropic" in ua:
        return "claude"
    if "openai" in ua or "chatgpt" in ua:
        return "chatgpt"
    if "mozilla" in ua:
        return "browser"
    return "other" if ua else "unknown"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[k], 1)


class Stats:
    def __init__(self, data_dir: str):
        self._lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
        self._patch_outcomes: Counter[str] = Counter()
        self._path = os.path.join(data_dir, "stats.json")
        self._started = time.time()
        self._load()

    def _load(self) -> None:
        try:
            with open(self._path, encoding="utf-8") as fh:
                saved = json.load(fh)
        except (OSError, ValueError):
            return
        self._events.extend(saved.get("events", [])[-MAX_EVENTS:])
        self._patch_outcomes.update(saved.get("patch_outcomes", {}))

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._path) or ".", exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"events": list(self._events), "patch_outcomes": dict(self._patch_outcomes)}, fh)
            os.replace(tmp, self._path)
        except OSError:
            pass

    def record(self, kind: str, **data: Any) -> None:
        user_agent = current_caller.get()
        event = {
            "ts": round(time.time(), 3),
            "kind": kind,
            "caller": classify_caller(user_agent),
            "user_agent": user_agent[:160],
            **data,
        }
        with self._lock:
            self._events.append(event)
            self._save()

    def record_patch(self, outcome: str) -> None:
        with self._lock:
            self._patch_outcomes[outcome] += 1
            self._save()

    def clear(self) -> None:
        with self._lock:
            self._events.clear()
            self._patch_outcomes.clear()
            self._save()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            events = list(self._events)
            outcomes = dict(self._patch_outcomes)
        tools: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for e in events:
            if e["kind"] == "tool":
                tools.setdefault((e["caller"], e["tool"]), []).append(e)
        tool_rows = []
        for (caller, tool), rows in sorted(tools.items()):
            ms = [r["ms"] for r in rows if "ms" in r]
            tool_rows.append(
                {
                    "caller": caller,
                    "tool": tool,
                    "calls": len(rows),
                    "errors": sum(1 for r in rows if not r.get("ok", True)),
                    "server_ms_median": _percentile(ms, 50),
                    "server_ms_p95": _percentile(ms, 95),
                }
            )
        # Outcomes are recorded as "<mode>/<outcome>". A miss is anything that was refused.
        by_mode: dict[str, dict[str, Any]] = {}
        for key, count in outcomes.items():
            mode, _, outcome = key.rpartition("/")
            row = by_mode.setdefault(mode or "strict", {"outcomes": {}, "total": 0, "misses": 0})
            row["outcomes"][outcome] = row["outcomes"].get(outcome, 0) + count
            row["total"] += count
            if outcome not in {"matched", "matched_tolerant"}:
                row["misses"] += count
        for row in by_mode.values():
            row["miss_rate"] = round(row["misses"] / row["total"], 3) if row["total"] else None
        total = sum(row["total"] for row in by_mode.values())
        misses = sum(row["misses"] for row in by_mode.values())
        return {
            "since": self._started,
            "tool_summary": tool_rows,
            "patch_outcomes": outcomes,
            "patch_by_mode": by_mode,
            "patch_miss_rate": round(misses / total, 3) if total else None,
            "client_reports": [e for e in events if e["kind"] == "client_report"][-60:],
            "recent_events": events[-150:],
        }
