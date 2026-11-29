"""The single path for sending ON/OFF commands, with the safety rules applied.

Used by the REST endpoint, the assistant and automations, so all three obey
the same rules and leave the same trail in the event log.
"""

from api.core.config import SAFETY_SHUTOFF_DEVICES
from api.services.event_service import record_event
from api.services.mqtt_service import publish_device_command
from api.services.sensor_status import BUZZER_ID, gas_alarm_active, quake_alarm_active


class CommandBlocked(Exception):
    """The command was refused by a safety rule; str(exc) is shown to the user."""


GAS_BLOCK_MESSAGE = (
    "Gaz alarmı sürerken hiçbir cihaz açılamaz. "
    "Kıvılcım riskine karşı elektrikli cihazlara dokunma, ortamı havalandır."
)


QUAKE_BLOCK_MESSAGE = (
    "Deprem alarmı sürerken bu cihaz açılamaz. "
    "Sarsıntı bitip alarm kalkınca tekrar dene."
)

# Device IDs from "room/id,room/id"; the gateway turns these off during gas
# and earthquake alarms, so the API must not turn them back on meanwhile.
SHUTOFF_DEVICE_IDS = {
    item.partition("/")[2].strip()
    for item in SAFETY_SHUTOFF_DEVICES.split(",")
    if item.partition("/")[2].strip()
}


def block_reason(device_id: str, state: str) -> str | None:
    """Why this command must not be sent right now, or None if it may."""
    # The buzzer is not a mains device; muting and testing stay allowed.
    if device_id == BUZZER_ID:
        return None

    if state != "ON":
        return None

    if gas_alarm_active():
        return GAS_BLOCK_MESSAGE

    if device_id in SHUTOFF_DEVICE_IDS and quake_alarm_active():
        return QUAKE_BLOCK_MESSAGE

    return None


def send_command(device: dict, state: str, source: str) -> dict:
    """Publish an ON/OFF command. Raises CommandBlocked or RuntimeError (MQTT)."""
    device_id = str(device["id"])
    name = str(device.get("name") or device_id)

    reason = block_reason(device_id, state)
    if reason:
        record_event(
            "command_blocked",
            f"{name} açılmadı ({source}): {'gaz' if reason == GAS_BLOCK_MESSAGE else 'deprem'} alarmı sürüyor",
            "warning",
            device_id,
        )
        raise CommandBlocked(reason)

    published = publish_device_command(room=str(device["room"]), device_id=device_id, state=state)

    if device_id == BUZZER_ID:
        record_event(
            "mute" if state == "OFF" else "buzzer_test",
            f"Alarm susturuldu ({source})" if state == "OFF" else f"Buzzer test edildi ({source})",
            "info",
            device_id,
        )

    return published
