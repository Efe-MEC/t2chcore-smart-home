"""Event history: alarms, mutes, automation actions and blocked commands."""

import logging
from datetime import datetime, timezone

from api.core.database import insert_event
from api.services import device_service
from api.services.sensor_status import ALARM_END_MESSAGES, BUZZER_ID, VOICE_ID, alarm_for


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


# One-off device events published on home/<room>/<id>/event. Only known
# kinds are accepted, and the message text is ours, not the sender's.
DEVICE_EVENTS = {
    (BUZZER_ID, "mute"): ("mute", "Alarm susturuldu (kart butonu)", "info"),
}


def on_voice_keyword(keyword: str) -> None:
    """An Edge Impulse keyword heard by the UNO Q voice hub: run its scene."""
    # Imported here: scene_service -> command_service -> event_service.
    from api.services.scene_service import SCENES, run_scene, voice_scene_map

    scene = voice_scene_map().get(keyword.strip().lower())
    if scene is None:
        logger.warning("Voice keyword without a scene: %r", keyword)
        return
    record_event("voice", f"Sesli komut algılandı: {SCENES[scene][0]}", "info", VOICE_ID)
    run_scene(scene, "sesli komut")


def on_device_event(device_id: str, payload: dict) -> None:
    if device_id == VOICE_ID and payload.get("kind") == "keyword":
        on_voice_keyword(str(payload.get("keyword", "")))
        return

    known = DEVICE_EVENTS.get((device_id, str(payload.get("kind", ""))))
    if known is None:
        logger.warning("Ignoring unknown device event from %s: %s", device_id, payload)
        return
    kind, message, level = known
    record_event(kind, message, level, device_id)
