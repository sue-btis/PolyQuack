from dataclasses import dataclass

from polyquack.ingestion.service import FUNDING_DEADLINE_AFTER_HOUR_MS
from polyquack.status import GapInterval, latest_readings, recent_gaps
from polyquack.storage.db import Database, Target
from polyquack.times import HOUR_MS, MINUTE_MS, floor_to, from_iso

STALE_AFTER_MS = 15 * MINUTE_MS
SOURCE_KIND_OF_GAP = {"funding": "funding", "book_snapshot": "book", "price": "price"}


@dataclass(frozen=True)
class Source:
    platform: str
    kind: str
    latest_ms: int | None
    stale: bool
    gaps: list[GapInterval]


def is_stale(kind: str, latest_ms: int | None, now_ms: int) -> bool:
    if latest_ms is None:
        return True
    if kind == "funding":
        hour_ms = floor_to(latest_ms + HOUR_MS // 2, HOUR_MS)
        return now_ms > hour_ms + HOUR_MS + FUNDING_DEADLINE_AFTER_HOUR_MS
    return now_ms - latest_ms > STALE_AFTER_MS


def gather_sources(db: Database, targets: list[Target], now_ms: int) -> list[Source]:
    sources: list[Source] = []
    for platform in dict.fromkeys(t.platform for t in targets):
        latest: dict[str, list[int]] = {"funding": [], "book": [], "price": []}
        gaps: dict[str, dict[tuple[str, str, str, str | None, str], GapInterval]] = {
            "funding": {},
            "book": {},
            "price": {},
        }
        for target in (t for t in targets if t.platform == platform):
            readings = latest_readings(db, target.instrument_id)
            for kind, row in (
                ("funding", readings.funding),
                ("book", readings.book),
                ("price", readings.price),
            ):
                if row is not None:
                    latest[kind].append(from_iso(row[0]))
            for gap in recent_gaps(db, target.instrument_id, now_ms):
                key = (gap.kind, gap.starts_at, gap.ends_at, gap.cause, gap.status)
                gaps[SOURCE_KIND_OF_GAP[gap.kind]].setdefault(key, gap)
        for kind, moments in latest.items():
            latest_ms = max(moments, default=None)
            sources.append(
                Source(
                    platform,
                    kind,
                    latest_ms,
                    is_stale(kind, latest_ms, now_ms),
                    sorted(gaps[kind].values(), key=lambda g: g.starts_at),
                )
            )
    return sources
