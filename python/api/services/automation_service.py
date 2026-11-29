"""Simple home automations evaluated by the API every EVALUATE_SECONDS.

Two kinds:
  schedule  every day at "HH:MM" send ON or OFF to a device
            params: {"time": "06:30", "state": "ON"}
  dusk      when the light sensor stays below a threshold, turn a device ON once
            per evening; re-armed when it gets brighter again
            params: {"threshold": 20}
"""

import asyncio
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from api.core.config import APP_TIMEZONE
from api.core.database import list_automations, update_automation
from api.services.command_service import CommandBlocked, send_command
from api.services.device_service import get_device
from api.services.event_service import record_event
from api.services.sensor_status import LIGHT_ID, light_percent


logger = logging.getLogger(__name__)

EVALUATE_SECONDS = 20
# A schedule missed by a short outage (restart, MQTT hiccup) still runs within this window.
SCHEDULE_GRACE_MINUTES = 5
# Dusk: readings below the threshold needed in a row before switching on (~1 min).
DUSK_CONFIRM_COUNT = 3
# Dusk re-arms only when it gets clearly brighter, so dusk flicker does not retrigger.
DUSK_REARM_MARGIN = 10

KINDS = {"schedule", "dusk"}
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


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

    raise ValueError("Bilinmeyen otomasyon türü.")


def describe(automation: dict) -> str:
    params = automation["params"]
    if automation["kind"] == "schedule":
        action = "aç" if params["state"] == "ON" else "kapat"
        return f"Her gün {params['time']}'de {action}"
    return f"Işık %{params['threshold']} altına düşünce aç"


class AutomationEngine:
    def __init__(self, clock=local_now):
        self._clock = clock
        # automation id -> {"dark_count": int, "fired": bool}
        self._dusk_state: dict[int, dict] = {}

    def evaluate(self) -> None:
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
            except Exception:
                logger.exception("Automation %s failed", automation["id"])

        # Forget dusk state of deleted or disabled automations.
        for automation_id in list(self._dusk_state):
            if automation_id not in active_ids:
                del self._dusk_state[automation_id]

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
