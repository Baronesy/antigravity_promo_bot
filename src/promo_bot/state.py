"""Persistent deduplication store backed by data/seen_offers.json."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from promo_bot.models import Offer


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc).replace(microsecond=0)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def merge_state_dicts(local_data: dict[str, Any], remote_data: dict[str, Any]) -> dict[str, Any]:
    """Merges two seen-offers JSON dicts, keeping the most recent notification per offer_id."""
    local_items = dict((local_data or {}).get("items") or {})
    remote_items = dict((remote_data or {}).get("items") or {})
    merged: dict[str, dict[str, Any]] = {}

    for offer_id in set(local_items) | set(remote_items):
        loc = local_items.get(offer_id)
        rem = remote_items.get(offer_id)
        if loc and not rem:
            merged[offer_id] = dict(loc)
        elif rem and not loc:
            merged[offer_id] = dict(rem)
        elif loc and rem:
            loc_dt = _parse_iso(loc.get("last_notified_at"))
            rem_dt = _parse_iso(rem.get("last_notified_at"))
            newest = dict(rem) if (rem_dt and (not loc_dt or rem_dt >= loc_dt)) else dict(loc)

            loc_first = _parse_iso(loc.get("first_seen_at"))
            rem_first = _parse_iso(rem.get("first_seen_at"))
            if loc_first and rem_first:
                newest["first_seen_at"] = min(loc_first, rem_first).isoformat()
            elif loc.get("first_seen_at") or rem.get("first_seen_at"):
                newest["first_seen_at"] = loc.get("first_seen_at") or rem.get("first_seen_at")
            merged[offer_id] = newest

    return {"version": 1, "items": merged}


class SeenOffersStore:
    """Manages data/seen_offers.json to prevent duplicate alerts across runs."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._items: dict[str, dict[str, Any]] = {}

    def load(self) -> dict[str, dict[str, Any]]:
        """Loads seen items from disk or initializes an empty store."""
        if not self.path.exists():
            self._items = {}
            return self._items

        content = self.path.read_text(encoding="utf-8").strip()
        if not content:
            self._items = {}
            return self._items

        data = json.loads(content)
        raw_items = data.get("items") if isinstance(data, dict) else {}
        self._items = dict(raw_items) if isinstance(raw_items, dict) else {}
        return self._items

    def evaluate(
        self,
        offer: Offer,
        retention_days: int,
        price_drop_percent: float,
        now: datetime | None = None,
    ) -> tuple[bool, bool, float | None]:
        """Returns (should_notify, is_price_drop, previous_price)."""
        entry = self._items.get(offer.offer_id)
        if not entry:
            return True, False, None

        prev_price_raw = entry.get("last_price")
        prev_price = float(prev_price_raw) if prev_price_raw is not None else None
        last_dt = _parse_iso(entry.get("last_notified_at"))
        current_dt = _utc_now(now)

        if last_dt is None or (current_dt - last_dt) >= timedelta(days=max(1, retention_days)):
            return True, False, prev_price

        if (
            offer.price is not None
            and offer.price > 0
            and prev_price is not None
            and prev_price > 0
            and price_drop_percent > 0
        ):
            threshold = prev_price * (1.0 - (price_drop_percent / 100.0))
            if offer.price <= round(threshold, 2):
                return True, True, prev_price

        return False, False, prev_price

    def mark_notified(
        self,
        offer: Offer,
        rule_names: list[str],
        now: datetime | None = None,
    ) -> None:
        """Records or updates an offer after a notification is sent."""
        ts = _utc_now(now).isoformat()
        existing = self._items.get(offer.offer_id) or {}
        first_seen = existing.get("first_seen_at") or ts
        self._items[offer.offer_id] = {
            "offer_id": offer.offer_id,
            "source_name": offer.source_name,
            "title": offer.title,
            "url": offer.url,
            "store": offer.store,
            "last_price": offer.price,
            "rules": list(rule_names),
            "first_seen_at": first_seen,
            "last_notified_at": ts,
        }

    def prune(self, max_age_days: int, now: datetime | None = None) -> int:
        """Deletes entries older than max_age_days and returns the count removed."""
        current_dt = _utc_now(now)
        cutoff = current_dt - timedelta(days=max(1, max_age_days))
        to_delete: list[str] = []
        for offer_id, entry in self._items.items():
            dt = _parse_iso(entry.get("last_notified_at"))
            if dt is not None and dt < cutoff:
                to_delete.append(offer_id)
        for offer_id in to_delete:
            del self._items[offer_id]
        return len(to_delete)

    def remove(self, offer_id: str) -> bool:
        """Removes a specific offer from history."""
        if offer_id in self._items:
            del self._items[offer_id]
            return True
        return False

    def clear(self) -> None:
        """Clears all in-memory history entries."""
        self._items.clear()

    def list_items(self) -> list[dict[str, Any]]:
        """Returns entries sorted from most recently notified to oldest."""
        return sorted(
            (dict(v) for v in self._items.values()),
            key=lambda item: item.get("last_notified_at") or "",
            reverse=True,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializes current state into a dictionary."""
        return {"version": 1, "items": dict(self._items)}

    def save(self) -> None:
        """Atomically writes state to disk as formatted JSON."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".seen_", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
