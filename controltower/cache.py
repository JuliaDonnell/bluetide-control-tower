"""Last-good store and Aviationstack request budget.

The last-good store keeps ONLY values that were genuinely retrieved from a live source
during this deployment. It is a runtime file (data/last_good.json, git-ignored). On
Streamlit Community Cloud the file survives while the app container runs and is lost
when the app restarts or redeploys; nothing is ever synthesized to fill it.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _atomic_write(path: Path, payload: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    os.replace(tmp, path)


class LastGoodStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._data = self._load()

    def _load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, ind_id: str):
        return self._data.get(ind_id)

    def put(self, ind_id: str, obs: dict) -> bool:
        """Store only genuine live observations with a value."""
        if not obs or obs.get("source_kind") != "live" or obs.get("value") is None or obs.get("error"):
            return False
        prev = self._data.get(ind_id)
        if prev and prev.get("retrieved") == obs.get("retrieved"):
            return True          # already stored; avoid rewriting the file on every page view
        self._data[ind_id] = obs
        try:
            _atomic_write(self.path, self._data)
        except OSError:
            pass  # read-only filesystem: keep in memory only
        return True


class AviationstackBudget:
    """Protects the 100-requests/month free allowance. Counts are per calendar month (UTC)."""

    def __init__(self, path: Path, monthly_cap: int = 60, min_interval_hours: float = 4.0):
        self.path = Path(path)
        self.monthly_cap = int(monthly_cap)
        self.min_interval = timedelta(hours=float(min_interval_hours))
        self._d = self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _month_key(self, now):
        return now.strftime("%Y-%m")

    def used(self, now=None) -> int:
        now = now or datetime.now(timezone.utc)
        return int(self._d.get(self._month_key(now), 0))

    def can_call(self, now=None):
        now = now or datetime.now(timezone.utc)
        if self.used(now) >= self.monthly_cap:
            return False, f"Monthly safety cap reached ({self.monthly_cap} requests). Resets next month."
        last = self._d.get("last_call")
        if last:
            try:
                last_dt = datetime.fromisoformat(last)
                if now - last_dt < self.min_interval:
                    nxt = last_dt + self.min_interval
                    return False, f"Last request was under {self.min_interval.total_seconds()/3600:.0f} h ago; next allowed after {nxt:%Y-%m-%d %H:%M} UTC."
            except ValueError:
                pass
        return True, ""

    def record(self, now=None):
        now = now or datetime.now(timezone.utc)
        k = self._month_key(now)
        self._d[k] = self.used(now) + 1
        self._d["last_call"] = now.isoformat()
        try:
            _atomic_write(self.path, self._d)
        except OSError:
            pass
