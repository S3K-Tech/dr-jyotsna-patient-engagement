"""Allowed clinic visit times in Asia/Kolkata.

Existing stored times are not rewritten. Create and reschedule must land inside
these blocks:

- 08:00–10:00: only 08:00 may start
- 10:00–11:00: only 10:00 may start
- 11:00–15:00: starts every 15 minutes, ending by 15:00
- 15:00–18:30: closed
- 18:30–21:00: starts every 15 minutes, ending by 21:00
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

SLOT_MINUTES = 15
CLINIC_TZ = ZoneInfo("Asia/Kolkata")

TWO_HOUR_START = 8 * 60
TWO_HOUR_END = 10 * 60
ONE_HOUR_START = 10 * 60
ONE_HOUR_END = 11 * 60
AFTERNOON_START = 11 * 60
AFTERNOON_END = 15 * 60
EVENING_START = 18 * 60 + 30
EVENING_END = 21 * 60

CLINIC_HOURS_MESSAGE = "Choose a clinic appointment time."


def _starts(block_start: int, block_end: int, every: int) -> frozenset[int]:
    return frozenset(range(block_start, block_end, every))


BLOCKS: tuple[tuple[int, int, frozenset[int]], ...] = (
    (TWO_HOUR_START, TWO_HOUR_END, frozenset({TWO_HOUR_START})),
    (ONE_HOUR_START, ONE_HOUR_END, frozenset({ONE_HOUR_START})),
    (AFTERNOON_START, AFTERNOON_END, _starts(AFTERNOON_START, AFTERNOON_END, SLOT_MINUTES)),
    (EVENING_START, EVENING_END, _starts(EVENING_START, EVENING_END, SLOT_MINUTES)),
)


def _clinic_minutes(value: datetime) -> tuple[int, int]:
    local = value.astimezone(CLINIC_TZ)
    return local.hour * 60 + local.minute, local.date().toordinal()


def next_valid_start(from_time: datetime, duration_minutes: int = 30) -> datetime:
    """Forward-scan to the next allowed start. Used by tests that book 'now + N'."""
    local = from_time.astimezone(CLINIC_TZ).replace(second=0, microsecond=0)
    local -= timedelta(minutes=local.minute % SLOT_MINUTES)
    duration = max(duration_minutes, SLOT_MINUTES)
    for _ in range(8 * 24 * 4):
        if is_valid_clinic_visit(local, local + timedelta(minutes=duration)):
            return local
        local += timedelta(minutes=SLOT_MINUTES)
    raise ValueError("No clinic appointment start is available.")


def is_valid_clinic_visit(start: datetime, end: datetime) -> bool:
    start_minute, start_day = _clinic_minutes(start)
    end_minute, end_day = _clinic_minutes(end)
    if end_day != start_day or end_minute <= start_minute:
        return False
    for block_start, block_end, starts in BLOCKS:
        if start_minute in starts and start_minute >= block_start and end_minute <= block_end:
            return True
    return False
