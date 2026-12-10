from __future__ import annotations

from datetime import datetime, timezone


def parse_notam_time(value: str | None) -> datetime | None:
    """YYMMDDHHMM 또는 PERM/…EST → aware UTC datetime. PERM → None(무한)."""
    if value is None:
        return None
    raw = value.strip().upper()
    if not raw:
        return None
    if raw.startswith("PERM"):
        return None
    raw = raw.replace("EST", "")
    if len(raw) < 10 or not raw[:10].isdigit():
        return None
    yy = int(raw[0:2])
    year = 2000 + yy if yy < 80 else 1900 + yy
    month = int(raw[2:4])
    day = int(raw[4:6])
    hour = int(raw[6:8])
    minute = int(raw[8:10])
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def time_ranges_overlap(
    query_start: datetime,
    query_end: datetime,
    notam_start: str | None,
    notam_end: str | None,
) -> bool:
    qs = ensure_aware(query_start)
    qe = ensure_aware(query_end)
    ns = parse_notam_time(notam_start) or datetime(1970, 1, 1, tzinfo=timezone.utc)
    ne = parse_notam_time(notam_end)
    if ne is None:
        # PERM / unknown end → treat as open-ended
        return ns <= qe
    return ns <= qe and ne >= qs
