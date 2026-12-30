"""The ageing buckets: which range of days a receivable falls into.

One rule, used by every board that ages money, so two boards cannot disagree about
where the 30-day line is.
"""

from __future__ import annotations

AGING_BUCKETS = ((7, "0-7"), (14, "8-14"), (30, "15-30"))


def aging_bucket(days_open: int) -> str:
    """Which ageing bucket a job falls into."""
    for limit, label in AGING_BUCKETS:
        if days_open < limit:
            return label
    return "31+"
