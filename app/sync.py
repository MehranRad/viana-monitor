"""One monitoring cycle: fetch from Viana, then save what is new."""
from dataclasses import dataclass

from app.api import ApiError, ViannaApi
from app.database import Database
from app.processor import process


@dataclass(frozen=True)
class SyncResult:
    baseline: bool
    fetched: int
    pages: int
    new_ids: list[int]


def sync(db: Database, api: ViannaApi, base_url: str) -> SyncResult:
    baseline = not db.has_baseline()
    stop_when = None
    # Stopping early is only safe if the baseline showed a newest-first order
    if not baseline and db.get_meta("newest_first") == "1":
        def stop_when(items):
            ids = [i["notificationId"] for i in items
                   if isinstance(i.get("notificationId"), int)]
            return bool(ids) and all(db.get(i) is not None for i in ids)

    # Everything is downloaded before writing, so a network error saves nothing
    items, meta = api.fetch_all(stop_when=stop_when)
    if baseline and len(items) + meta["skipped"] < (meta.get("totalCount") or 0):
        # A missed old item would later look new, so try again instead
        raise ApiError("Incomplete first fetch, nothing saved. Run again.")

    dates = [i.get("createDateTime") or "" for i in items]
    newest_first = all(a >= b for a, b in zip(dates, dates[1:]))
    was_baseline, new_ids = db.save(
        [process(item, base_url) for item in items], newest_first)
    return SyncResult(was_baseline, len(items), meta["pagesFetched"], new_ids)
