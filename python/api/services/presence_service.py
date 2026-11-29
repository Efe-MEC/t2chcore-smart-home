"""Presence sensors (mmWave radar nodes): log room entries, trigger automations.

Called from mqtt_service for every state message, in the MQTT network thread.
"""

import logging
from datetime import datetime, timezone

from api.core.database import insert_presence_entry
from api.services.automation_service import engine
from api.services.sensor_status import EMPTY, OCCUPIED, is_presence_device


logger = logging.getLogger(__name__)


def on_state_change(device: dict, old_state: str | None) -> None:
    if not is_presence_device(device):
        return

    new = str(device.get("state", "")).strip().upper()
    old = str(old_state or "").strip().upper()
    if new == old or new not in {OCCUPIED, EMPTY}:
        return

    room = str(device["room"])

    if new == OCCUPIED:
        try:
            insert_presence_entry(
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                room,
                str(device["id"]),
            )
        except Exception:
            logger.exception("Could not store presence entry for %s", device["id"])

    engine.on_presence(room, new == OCCUPIED)
