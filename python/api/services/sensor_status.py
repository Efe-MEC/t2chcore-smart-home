"""How the UNO Q sensor states (published by python/sensor_gateway.py) are read.

Shared by the event log, the safety rules and the assistant so they agree on
what counts as an alarm.
"""

import re

from api.services.device_service import get_device, get_device_snapshot

GAS_ID = "gas-sensor"
QUAKE_ID = "quake-sensor"
WATER_ID = "water-tank"
LIGHT_ID = "light-sensor"
BUZZER_ID = "alarm-buzzer"
# Keyword spotting on the UNO Q (python/main.py) publishes as this device.
VOICE_ID = "voice-hub"

# device_id -> {state: (level, message)} for states that are alarms.
ALARM_STATES = {
    GAS_ID: {"ALARM": ("alarm", "Gaz algılandı")},
    QUAKE_ID: {"ALARM": ("alarm", "Sarsıntı algılandı")},
    WATER_ID: {
        "HIGH": ("alarm", "Su deposu taştı"),
        "LOW": ("warning", "Su deposu azaldı"),
    },
}

ALARM_END_MESSAGES = {
    GAS_ID: "Gaz alarmı sona erdi",
    QUAKE_ID: "Sarsıntı alarmı sona erdi",
    WATER_ID: "Su seviyesi normale döndü",
}

# Turkish room names, the same as ROOM_NAMES in static/js/devices.js.
ROOM_NAMES = {
    "living-room": "Salon",
    "bedroom": "Yatak odası",
    "kitchen": "Mutfak",
    "bathroom": "Banyo",
    "hallway": "Koridor",
    "balcony": "Balkon",
    "office": "Çalışma odası",
    "other": "Diğer",
}

# States published by the presence nodes (esp32/varlik_dugumu).
OCCUPIED = "OCCUPIED"
EMPTY = "EMPTY"

_PERCENT = re.compile(r"^\s*(\d{1,3})\s*%\s*$")


def normalized_state(device: dict | None) -> str:
    return str((device or {}).get("state", "unknown")).strip().upper()


def alarm_for(device_id: str, state: str) -> tuple[str, str] | None:
    """(level, message) if this state is an alarm for this device."""
    return ALARM_STATES.get(device_id, {}).get(state.strip().upper())


def gas_alarm_active() -> bool:
    return normalized_state(get_device(GAS_ID)) == "ALARM"


def quake_alarm_active() -> bool:
    return normalized_state(get_device(QUAKE_ID)) == "ALARM"


def light_percent(device: dict | None) -> int | None:
    """The light sensor reports "23%"; return 23, or None if unknown/offline."""
    if not device or device.get("online") is not True:
        return None
    match = _PERCENT.match(str(device.get("state", "")))
    return int(match.group(1)) if match else None


def describe(device_id: str, device: dict | None) -> str:
    """One Turkish sentence about a safety sensor, for the assistant."""
    if device is None:
        return "Bu sensör panelde kayıtlı değil."

    state = normalized_state(device)

    if device_id == QUAKE_ID and state == "NO_SENSOR":
        return "Deprem sensörü takılı değil, sarsıntı algılanamıyor."
    if device.get("online") is not True:
        return f"{device.get('name', device_id)} çevrimdışı, karttan veri gelmiyor."

    texts = {
        GAS_ID: {
            "NORMAL": "Gaz algılanmadı, durum normal.",
            "WARMUP": "Gaz sensörü ısınıyor; ilk birkaç dakika ölçüm yapmaz.",
            "ALARM": "GAZ ALGILANDI! Pencereleri aç, ateş yakma ve elektrik anahtarlarına dokunma.",
        },
        QUAKE_ID: {
            "NORMAL": "Sarsıntı yok, durum normal.",
            "ALARM": "SARSINTI ALGILANDI! Çök, kapan, tutun.",
        },
        WATER_ID: {
            "NORMAL": "Su deposu normal seviyede.",
            "LOW": "Su deposu azaldı, alt seviyenin altında.",
            "HIGH": "Su deposu taşma seviyesinde!",
        },
    }
    return texts.get(device_id, {}).get(state, f"Bilinmeyen durum: {state}.")


def room_name(room: str) -> str:
    return ROOM_NAMES.get(room, str(room).replace("-", " "))


def is_presence_device(device: dict | None) -> bool:
    """A presence node, registered or not yet (auto-created as "unknown")."""
    if not device:
        return False
    return device.get("type") == "presence" or normalized_state(device) in {OCCUPIED, EMPTY}


def room_occupancy(room: str) -> bool | None:
    """True if any online presence sensor in the room sees someone, False if
    all of them report empty, None if the room has no working presence sensor."""
    states = [
        normalized_state(device)
        for device in get_device_snapshot()
        if device.get("room") == room
        and device.get("online") is True
        and is_presence_device(device)
    ]
    states = [state for state in states if state in {OCCUPIED, EMPTY}]
    if not states:
        return None
    return OCCUPIED in states


def occupied_rooms() -> tuple[list[str], bool]:
    """(rooms someone is in, whether any presence sensor is online)."""
    rooms = set()
    any_sensor = False
    for device in get_device_snapshot():
        if device.get("online") is not True or not is_presence_device(device):
            continue
        any_sensor = True
        if normalized_state(device) == OCCUPIED:
            rooms.add(str(device.get("room")))
    return sorted(rooms), any_sensor
