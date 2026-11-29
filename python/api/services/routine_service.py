"""Learn daily routines from the presence log.

A routine is "someone enters this room at about the same time on most days".
The learner looks at the last LOOKBACK_DAYS of room entries (presence_log),
finds times of day that repeat on at least MIN_DAYS different days and on at
least MIN_SHARE of the days the system was running, and returns them. Nothing
is switched from here: the dashboard shows the routines and the user turns the
ones they like into "routine" automations (automation_service).
"""

from datetime import date, datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

from api.core.config import APP_TIMEZONE
from api.core.database import list_presence_entries
from api.services.sensor_status import room_name


LOOKBACK_DAYS = 14
# Entries within +/- this many minutes of each other count as the same habit.
WINDOW_MINUTES = 20
MIN_DAYS = 4
MIN_SHARE = 0.5
MAX_ROUTINES_PER_ROOM = 4


def _minutes(moment: datetime) -> int:
    return moment.hour * 60 + moment.minute


def format_minutes(minutes: int) -> str:
    minutes %= 24 * 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def learn_from_entries(entries: list[tuple[datetime, str]]) -> dict:
    """Find routines in (local time, room) room entries.

    Returns {"routines": [...], "observed_days": n}. Pure function, so the
    tests and the API share it.
    """
    observed_days = {moment.date() for moment, _ in entries}
    by_room: dict[str, list[tuple[date, int]]] = {}
    for moment, room in entries:
        by_room.setdefault(room, []).append((moment.date(), _minutes(moment)))

    routines = []
    for room, visits in by_room.items():
        remaining = list(visits)

        for _ in range(MAX_ROUTINES_PER_ROOM):
            best = None
            for _, center in remaining:
                close = [(day, minute) for day, minute in remaining if abs(minute - center) <= WINDOW_MINUTES]
                days = {day for day, _ in close}
                spread = max(minute for _, minute in close) - min(minute for _, minute in close)
                key = (len(days), -spread)
                if best is None or key > best[0]:
                    best = (key, close, days)

            if best is None:
                break

            _, close, days = best
            share = len(days) / max(1, len(observed_days))
            if len(days) < MIN_DAYS or share < MIN_SHARE:
                break

            # The first entry of each day around this time is the habit.
            first_per_day: dict[date, int] = {}
            for day, minute in close:
                first_per_day[day] = min(minute, first_per_day.get(day, minute))
            typical = round(median(first_per_day.values()))

            routines.append({
                "room": room,
                "room_name": room_name(room),
                "time": format_minutes(typical),
                "window_min": WINDOW_MINUTES,
                "days": len(days),
                "observed_days": len(observed_days),
                "share": round(share, 2),
                "weekdays_only": all(day.weekday() < 5 for day in days),
            })

            # Drop everything near this habit before looking for the next one.
            remaining = [(day, minute) for day, minute in remaining if abs(minute - typical) > 2 * WINDOW_MINUTES]

    routines.sort(key=lambda item: (item["time"], item["room"]))
    return {"routines": routines, "observed_days": len(observed_days)}


def learn_routines(now: datetime | None = None) -> dict:
    """Routines from the stored presence log, in APP_TIMEZONE."""
    zone = ZoneInfo(APP_TIMEZONE)
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=LOOKBACK_DAYS)).astimezone(timezone.utc).isoformat(timespec="seconds")

    entries = []
    for row in list_presence_entries(since):
        try:
            moment = datetime.fromisoformat(row["ts"]).astimezone(zone)
        except ValueError:
            continue
        entries.append((moment, row["room"]))

    result = learn_from_entries(entries)
    result.update({"lookback_days": LOOKBACK_DAYS, "min_days": MIN_DAYS})
    return result


def describe_routine(routine: dict) -> str:
    days = "hafta içi" if routine.get("weekdays_only") else "çoğu gün"
    return f"{routine['room_name']}: {days} ~{routine['time']}"
