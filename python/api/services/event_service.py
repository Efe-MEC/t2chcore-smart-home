"""Event history: alarms, mutes, automation actions and blocked commands."""

import logging
from datetime import datetime, timezone

from api.core.database import insert_event
from api.services import device_service
from api.services.sensor_status import ALARM_END_MESSAGES, alarm_for


logger = logging.getLogger(__name__)

LEVELS = {"info", "warning", "alarm"}


def record_event(
    kind: str,
    message: str,
    level: str = "info",
    device_id: str | None = None,
) -> dict:
    """Store an event and push it to connected dashboards."""
    event = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind,
        "level": level if level in LEVELS else "info",
        "device_id": device_id,
        "message": message,
    }

    try:
        event = insert_event(event)
    except Exception:
        logger.exception("Could not store event: %s", message)

    logger.info("Event [%s] %s", event["level"], message)
    device_service.schedule_message_broadcast({"type": "event", "event": event})
    return event


def on_state_change(device_id: str, old_state: str | None, new_state: str) -> None:
    """Record alarm start/end when a safety sensor's state changes."""
    if old_state is not None and old_state.strip().upper() == new_state.strip().upper():
        return

    started = alarm_for(device_id, new_state)
    if started:
        level, message = started
        record_event("alarm_start", message, level, device_id)
        return

    if old_state is not None and alarm_for(device_id, old_state):
        record_event("alarm_end", ALARM_END_MESSAGES.get(device_id, "Alarm sona erdi"), "info", device_id)
