"""Home automations, evaluated every EVALUATE_SECONDS and on presence changes.

Kinds:
  schedule  every day at "HH:MM" send ON or OFF to a device
            params: {"time": "06:30", "state": "ON"}
  dusk      when the light sensor stays below a threshold, turn a device ON once
            per evening; re-armed when it gets brighter again
            params: {"threshold": 20}
  presence  the device's room has an mmWave presence sensor: turn the device ON
            when someone enters (optionally only when it is dark) and OFF once
            the room has been empty for a while
            params: {"off_after_min": 5, "dark_threshold": 0}  (0 = always)
  routine   made from a learned routine (routine_service): around the usual
            time, turn the device ON when someone enters the room (lead_min 0),
            or lead_min minutes before the usual time (e.g. warm up the boiler)
            params: {"room": "bedroom", "time": "08:05", "window_min": 20,
                     "lead_min": 0, "weekdays_only": false}
"""

import asyncio
import logging
import re
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from api.core.config import APP_TIMEZONE
from api.core.database import list_automations, update_automation
from api.services.command_service import CommandBlocked, send_command
from api.services.device_service import get_device
from api.services.event_service import record_event
from api.services.sensor_status import LIGHT_ID, light_percent, room_name, room_occupancy


logger = logging.getLogger(__name__)

EVALUATE_SECONDS = 20
# A schedule missed by a short outage (restart, MQTT hiccup) still runs within this window.
SCHEDULE_GRACE_MINUTES = 5
# Dusk: readings below the threshold needed in a row before switching on (~1 min).
DUSK_CONFIRM_COUNT = 3
# Dusk re-arms only when it gets clearly brighter, so dusk flicker does not retrigger.
DUSK_REARM_MARGIN = 10

KINDS = {"schedule", "dusk", "presence", "routine"}
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
ROOM_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _int_param(params: dict, name: str, default: int, low: int, high: int, message: str) -> int:
    try:
        value = int(params.get(name, default))
    except (TypeError, ValueError) as exc:
        raise ValueError(message) from exc
    if not low <= value <= high:
        raise ValueError(message)
    return value


def local_now() -> datetime:
    return datetime.now(ZoneInfo(APP_TIMEZONE))


def validate(kind: str, params: dict) -> dict:
    """Return clean params or raise ValueError with a Turkish message."""
    if kind == "schedule":
        time_text = str(params.get("time", "")).strip()
        state = str(params.get("state", "")).strip().upper()
        if not TIME_PATTERN.match(time_text):
            raise ValueError("Saat SS:DD biçiminde olmalı, örn. 06:30.")
        if state not in {"ON", "OFF"}:
            raise ValueError("Eylem ON veya OFF olmalı.")
        return {"time": time_text, "state": state}

    if kind == "dusk":
        try:
            threshold = int(params.get("threshold", 20))
        except (TypeError, ValueError) as exc:
            raise ValueError("Eşik 1 ile 90 arasında bir sayı olmalı.") from exc
        if not 1 <= threshold <= 90:
            raise ValueError("Eşik 1 ile 90 arasında olmalı.")
        return {"threshold": threshold}

    if kind == "presence":
        return {
            "off_after_min": _int_param(params, "off_after_min", 5, 1, 120, "Kapanma süresi 1 ile 120 dakika arasında olmalı."),
            "dark_threshold": _int_param(params, "dark_threshold", 0, 0, 90, "Işık eşiği 0 ile 90 arasında olmalı (0: her zaman)."),
        }

    if kind == "routine":
        time_text = str(params.get("time", "")).strip()
        room = str(params.get("room", "")).strip()
        if not TIME_PATTERN.match(time_text):
            raise ValueError("Saat SS:DD biçiminde olmalı, örn. 06:30.")
        if not ROOM_PATTERN.match(room):
            raise ValueError("Geçersiz oda.")
        return {
            "room": room,
            "time": time_text,
            "window_min": _int_param(params, "window_min", 20, 5, 60, "Pencere 5 ile 60 dakika arasında olmalı."),
            "lead_min": _int_param(params, "lead_min", 0, 0, 120, "Önceden açma süresi 0 ile 120 dakika arasında olmalı."),
            "weekdays_only": bool(params.get("weekdays_only", False)),
        }

    raise ValueError("Bilinmeyen otomasyon türü.")


def describe(automation: dict) -> str:
    params = automation["params"]
    kind = automation["kind"]
    if kind == "schedule":
        action = "aç" if params["state"] == "ON" else "kapat"
        return f"Her gün {params['time']}'de {action}"
    if kind == "presence":
        text = f"Odada biri varken aç, boşalınca {params['off_after_min']} dk sonra kapat"
        if params.get("dark_threshold"):
            text += f" (ışık %{params['dark_threshold']} altındaysa)"
        return text
    if kind == "routine":
        days = "hafta içi" if params.get("weekdays_only") else "her gün"
        where = room_name(params["room"])
        if params.get("lead_min"):
            return f"Öğrenilen rutin: {where} ~{params['time']} ({days}), {params['lead_min']} dk önceden aç"
        return f"Öğrenilen rutin: {where} ~{params['time']} ({days}), odaya girince aç"
    return f"Işık %{params['threshold']} altına düşünce aç"


def _minutes_between(now: datetime, hhmm: str) -> float:
    """Signed minutes from today's HH:MM to now (positive: now is later)."""
    hour, minute = map(int, hhmm.split(":"))
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return (now - due).total_seconds() / 60


def _clock_offset(now: datetime, hhmm: str) -> float:
    """Like _minutes_between, but on a 24 h circle (-720..720), so 23:50 is
    10 minutes before 00:00 rather than 23 h 50 min after it."""
    return (_minutes_between(now, hhmm) + 720) % 1440 - 720


class AutomationEngine:
    def __init__(self, clock=local_now):
        self._clock = clock
        # evaluate() runs in a worker thread, on_presence() in the MQTT thread.
        self._lock = threading.RLock()
        # automation id -> {"dark_count": int, "fired": bool}
        self._dusk_state: dict[int, dict] = {}
        # room -> when it became empty
        self._empty_since: dict[str, datetime] = {}
        # automation id -> the empty period it already switched off for
        self._presence_off_for: dict[int, datetime] = {}

    def evaluate(self) -> None:
        with self._lock:
            self._evaluate()

    def _evaluate(self) -> None:
        now = self._clock()
        light = light_percent(get_device(LIGHT_ID))

        active_ids = set()
        for automation in list_automations():
            if not automation["enabled"]:
                continue
            active_ids.add(automation["id"])
            try:
                if automation["kind"] == "schedule":
                    self._evaluate_schedule(automation, now)
                elif automation["kind"] == "dusk":
                    self._evaluate_dusk(automation, light)
                elif automation["kind"] == "presence":
                    self._evaluate_presence_off(automation, now)
                elif automation["kind"] == "routine" and automation["params"].get("lead_min"):
                    self._evaluate_routine_lead(automation, now)
            except Exception:
                logger.exception("Automation %s failed", automation["id"])

        # Forget the state of deleted or disabled automations.
        for state in (self._dusk_state, self._presence_off_for):
            for automation_id in list(state):
                if automation_id not in active_ids:
                    del state[automation_id]

    # ------------------------------------------------------------ presence

    def on_presence(self, room: str, occupied: bool) -> None:
        """A presence sensor in `room` changed; react at once, not on the next tick."""
        with self._lock:
            now = self._clock()
            if not occupied:
                if room_occupancy(room) is not True:
                    self._empty_since.setdefault(room, now)
                return

            self._empty_since.pop(room, None)
            light = light_percent(get_device(LIGHT_ID))

            for automation in list_automations():
                if not automation["enabled"]:
                    continue
                try:
                    if automation["kind"] == "presence":
                        self._presence_entered(automation, room, light)
                    elif automation["kind"] == "routine" and not automation["params"].get("lead_min"):
                        self._routine_entered(automation, room, now)
                except Exception:
                    logger.exception("Automation %s failed", automation["id"])

    def _presence_entered(self, automation: dict, room: str, light: int | None) -> None:
        device = get_device(automation["device_id"])
        if device is None or device.get("room") != room:
            return
        threshold = automation["params"].get("dark_threshold") or 0
        # Unknown light level counts as dark: better a lamp on than a person in the dark.
        if threshold and light is not None and light >= threshold:
            return
        if str(device.get("state", "")).upper() == "ON":
            return
        self._run(automation, "ON")

    def _evaluate_presence_off(self, automation: dict, now: datetime) -> None:
        device = get_device(automation["device_id"])
        if device is None:
            return
        room = device.get("room")
        if room_occupancy(room) is not False:
            # Occupied, or no working presence sensor: never switch off blindly.
            self._empty_since.pop(room, None)
            return

        since = self._empty_since.setdefault(room, now)
        if now - since < timedelta(minutes=automation["params"]["off_after_min"]):
            return
        if self._presence_off_for.get(automation["id"]) == since:
            return
        self._presence_off_for[automation["id"]] = since
        if str(device.get("state", "")).upper() == "ON":
            self._run(automation, "OFF")

    # ------------------------------------------------------------ routines

    def _routine_day_ok(self, automation: dict, now: datetime) -> bool:
        if automation.get("last_run") == now.date().isoformat():
            return False
        return not (automation["params"].get("weekdays_only") and now.weekday() >= 5)

    def _routine_entered(self, automation: dict, room: str, now: datetime) -> None:
        params = automation["params"]
        if params["room"] != room or not self._routine_day_ok(automation, now):
            return
        if abs(_clock_offset(now, params["time"])) > params["window_min"]:
            return
        update_automation(automation["id"], last_run=now.date().isoformat())
        self._run(automation, "ON")

    def _evaluate_routine_lead(self, automation: dict, now: datetime) -> None:
        params = automation["params"]
        if not self._routine_day_ok(automation, now):
            return
        minutes_late = _clock_offset(now, params["time"]) + params["lead_min"]
        if not 0 <= minutes_late <= SCHEDULE_GRACE_MINUTES:
            return
        update_automation(automation["id"], last_run=now.date().isoformat())
        self._run(automation, "ON")

    def _evaluate_schedule(self, automation: dict, now: datetime) -> None:
        hour, minute = map(int, automation["params"]["time"].split(":"))
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        today = now.date().isoformat()

        if automation.get("last_run") == today:
            return
        minutes_late = (now - due).total_seconds() / 60
        if not 0 <= minutes_late <= SCHEDULE_GRACE_MINUTES:
            return

        update_automation(automation["id"], last_run=today)
        self._run(automation, automation["params"]["state"])

    def _evaluate_dusk(self, automation: dict, light: int | None) -> None:
        state = self._dusk_state.setdefault(automation["id"], {"dark_count": 0, "fired": False})
        if light is None:
            return

        threshold = automation["params"]["threshold"]

        if light >= threshold + DUSK_REARM_MARGIN:
            state["dark_count"] = 0
            state["fired"] = False
            return

        if light >= threshold:
            state["dark_count"] = 0
            return

        state["dark_count"] += 1
        if not state["fired"] and state["dark_count"] >= DUSK_CONFIRM_COUNT:
            state["fired"] = True
            self._run(automation, "ON")

    def _run(self, automation: dict, command_state: str) -> None:
        device = get_device(automation["device_id"])
        label = describe(automation)

        if device is None:
            record_event("automation_skipped", f"Otomasyon atlandı: {automation['device_id']} kayıtlı değil ({label})", "warning")
            return

        name = device.get("name") or device["id"]

        if device.get("online") is not True:
            record_event("automation_skipped", f"Otomasyon atlandı: {name} çevrimdışı ({label})", "warning", device["id"])
            return

        try:
            send_command(device, command_state, source="otomasyon")
        except CommandBlocked:
            return  # send_command already logged it
        except RuntimeError:
            record_event("automation_skipped", f"Otomasyon atlandı: MQTT bağlantısı yok ({name})", "warning", device["id"])
            return

        action = "açıldı" if command_state == "ON" else "kapatıldı"
        record_event("automation", f"{name} {action} (otomasyon: {label})", "info", device["id"])


engine = AutomationEngine()


async def run_forever() -> None:
    """Background task started from the API lifespan."""
    while True:
        try:
            await asyncio.to_thread(engine.evaluate)
        except Exception:
            logger.exception("Automation evaluation failed")
        await asyncio.sleep(EVALUATE_SECONDS)
