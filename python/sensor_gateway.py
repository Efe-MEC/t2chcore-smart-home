"""Translate UNO Q sketch reports into the smart-home MQTT contract.

This module has no Arduino or paho imports so it can be tested on its own.
`main.py` wires it to the Router Bridge and to the MQTT client.

MQTT contract (same as every other device in the system):
    home/<room>/<device_id>/state          JSON, retained, has a "state" key
    home/<room>/<device_id>/availability   "online" | "offline", retained
    home/<room>/<device_id>/set            commands to the device
    home/<room>/<device_id>/event          one-off events, not retained
                                           (alarm-buzzer: {"kind":"mute","source":"button"})
"""

import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Callable


logger = logging.getLogger(__name__)

ADC_MAX = 4095  # the sketch reads the ADC at 12 bits

# A sensor that has not reported for this long is marked offline.
STALE_AFTER_SECONDS = 20
# Availability and the buzzer state are republished this often, so a device
# re-registered on the dashboard (which resets it to offline) recovers.
HEARTBEAT_SECONDS = 30


@dataclass(frozen=True)
class Device:
    room: str
    device_id: str

    @property
    def base(self) -> str:
        return f"home/{self.room}/{self.device_id}"


def _device(env_name: str, default_room: str, device_id: str) -> Device:
    room = os.getenv(env_name, default_room).strip() or default_room
    return Device(room, device_id)


# Rooms can be changed with environment variables in .env without code changes.
GAS = _device("GAS_SENSOR_ROOM", "kitchen", "gas-sensor")
LIGHT = _device("LIGHT_SENSOR_ROOM", "living-room", "light-sensor")
# Two floor water leak sensors; either one wet means LEAK.
LEAK = _device("WATER_LEAK_ROOM", "bathroom", "water-leak")
QUAKE = _device("QUAKE_SENSOR_ROOM", "hallway", "quake-sensor")
BUZZER = _device("ALARM_BUZZER_ROOM", "hallway", "alarm-buzzer")
# Keyword spotting (Edge Impulse model, USB microphone on the UNO Q).
VOICE = _device("VOICE_HUB_ROOM", "hallway", "voice-hub")

SENSORS = (GAS, LIGHT, LEAK, QUAKE)
ALARM_TYPES = ("gas", "quake", "water")

# Safety interlock: while one of these alarms is active, the devices below get
# an OFF command when the alarm starts and again with every heartbeat, so a
# boiler or heater switched back on during the alarm is turned off again.
SHUTOFF_ALARMS = ("gas", "quake")


def _shutoff_devices() -> tuple[Device, ...]:
    """Parse SAFETY_SHUTOFF_DEVICES="room/id,room/id" (empty string disables).

    The API reads the same variable (api/core/config.py) to refuse ON commands
    for these devices during an earthquake alarm; keep the defaults identical.
    """
    raw = os.getenv("SAFETY_SHUTOFF_DEVICES", "kitchen/kombi,kitchen/kitchen-plug")
    devices = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        room, _, device_id = item.partition("/")
        if not room or not device_id:
            logger.warning("Ignoring bad SAFETY_SHUTOFF_DEVICES entry: %s", item)
            continue
        devices.append(Device(room, device_id))
    return tuple(devices)


SHUTOFF_DEVICES = _shutoff_devices()

Publish = Callable[[str, str, bool], None]
Call = Callable[..., object]


class SensorGateway:
    """Keeps the latest sensor state and publishes it in the MQTT format."""

    def __init__(
        self,
        publish: Publish,
        call: Call,
        clock=time.monotonic,
        shutoff_devices: tuple[Device, ...] | None = None,
    ):
        self._publish = publish
        self._call = call
        self._clock = clock
        self._lock = threading.Lock()
        self._last_seen: dict[Device, float] = {}
        self._online: dict[Device, bool] = {}
        self._active_alarms: set[str] = set()
        self._last_heartbeat = clock()
        self._shutoff_devices = SHUTOFF_DEVICES if shutoff_devices is None else shutoff_devices
        # None until main.py reports whether keyword spotting could start.
        self._voice_state: dict | None = None

    # ------------------------------------------------------------ helpers
    def _publish_json(self, device: Device, payload: dict) -> None:
        self._publish(
            f"{device.base}/state",
            json.dumps(payload, ensure_ascii=False),
            True,
        )

    def _set_online(self, device: Device, online: bool) -> None:
        if self._online.get(device) == online:
            return
        self._online[device] = online
        self._publish(
            f"{device.base}/availability",
            "online" if online else "offline",
            True,
        )

    def _seen(self, device: Device, online: bool = True) -> None:
        with self._lock:
            self._last_seen[device] = self._clock()
            self._set_online(device, online)

    # ------------------------------------------------------------ Bridge notifications
    def on_gas_update(self, raw, alarm, warming_up) -> None:
        raw = int(raw)
        if alarm:
            state = "ALARM"
        elif warming_up:
            state = "WARMUP"
        else:
            state = "NORMAL"
        self._seen(GAS)
        self._publish_json(GAS, {
            "state": state,
            "raw": raw,
            "alarm": bool(alarm),
            "warming_up": bool(warming_up),
        })
        self._sync_alarm("gas", bool(alarm))

    def on_light_update(self, raw) -> None:
        raw = int(raw)
        percent = round(max(0, min(raw, ADC_MAX)) * 100 / ADC_MAX)
        self._seen(LIGHT)
        self._publish_json(LIGHT, {
            "state": f"{percent}%",
            "raw": raw,
            "percent": percent,
        })

    def on_leak_update(self, wet1, wet2) -> None:
        probes = [bool(wet1), bool(wet2)]
        alarm = any(probes)
        self._seen(LEAK)
        self._publish_json(LEAK, {
            "state": "LEAK" if alarm else "DRY",
            "probes": probes,
        })
        self._sync_alarm("water", alarm)

    def on_quake_update(self, peak_g, alarm, sensor_ok) -> None:
        sensor_ok = bool(sensor_ok)
        if not sensor_ok:
            state = "NO_SENSOR"
        elif alarm:
            state = "ALARM"
        else:
            state = "NORMAL"
        self._seen(QUAKE, online=sensor_ok)
        self._publish_json(QUAKE, {
            "state": state,
            "peak_g": round(float(peak_g), 4),
            "alarm": bool(alarm),
        })
        self._sync_alarm("quake", bool(alarm))

    def on_alarm_event(self, alarm_type, active) -> None:
        alarm_type = str(alarm_type)
        if alarm_type not in ALARM_TYPES:
            logger.warning("Unknown alarm type from sketch: %s", alarm_type)
            return
        self._sync_alarm(alarm_type, bool(active))

    def _sync_alarm(self, alarm_type: str, active: bool) -> None:
        """Track active alarms from events and from the periodic reports.

        The periodic reports also carry the alarm flag, so an alarm_event that
        was sent before the gateway was listening is corrected within seconds.
        """
        with self._lock:
            if active == (alarm_type in self._active_alarms):
                return
            if active:
                self._active_alarms.add(alarm_type)
            else:
                self._active_alarms.discard(alarm_type)
            alarms = sorted(self._active_alarms)

        logger.warning("Alarm %s: %s", "started" if active else "cleared", alarm_type)
        if active and alarm_type in SHUTOFF_ALARMS:
            self._shut_off(alarm_type)
        self.publish_buzzer(alarms)

    def on_alarm_muted(self, source) -> None:
        """The physical mute button was pressed on the board."""
        logger.info("Alarm muted on the board (%s)", source)
        self._publish(
            f"{BUZZER.base}/event",
            json.dumps({"kind": "mute", "source": str(source)}),
            False,
        )

    # ------------------------------------------------------------ voice hub
    def set_voice_status(self, state: str, keywords: list[str]) -> None:
        """LISTENING when keyword spotting runs, NO_MIC when it could not start,
        DISABLED when the keyword_spotting Brick is not in app.yaml."""
        self._voice_state = {"state": state, "keywords": list(keywords)}
        self._publish_voice()

    def _publish_voice(self) -> None:
        if self._voice_state is None:
            return
        self._publish(f"{VOICE.base}/availability", "online", True)
        self._publish_json(VOICE, self._voice_state)

    def on_keyword(self, keyword: str) -> None:
        """A keyword was heard; the API maps it to a scene (VOICE_SCENES)."""
        logger.info("Keyword detected: %s", keyword)
        self._publish(
            f"{VOICE.base}/event",
            json.dumps({"kind": "keyword", "keyword": str(keyword)}),
            False,
        )

    def publish_buzzer(self, alarms: list[str] | None = None) -> None:
        if alarms is None:
            with self._lock:
                alarms = sorted(self._active_alarms)
        self._publish_json(BUZZER, {
            "state": "ON" if alarms else "OFF",
            "alarms": alarms,
        })

    # ------------------------------------------------------------ MQTT commands
    def command_topics(self) -> list[str]:
        return [f"{BUZZER.base}/set", f"{GAS.base}/set"]

    def on_command(self, topic: str, payload: bytes) -> None:
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Ignoring non-JSON command on %s", topic)
            return
        if not isinstance(data, dict):
            logger.warning("Ignoring command that is not an object on %s", topic)
            return

        try:
            if topic == f"{BUZZER.base}/set":
                self._buzzer_command(data)
            elif topic == f"{GAS.base}/set":
                self._gas_command(data)
        except Exception:
            # Bridge.call raises on timeout or when the sketch is not running.
            logger.exception("Command on %s failed", topic)

    def _buzzer_command(self, data: dict) -> None:
        # The dashboard's ON/OFF button maps to: OFF = mute, ON = short test beep.
        state = str(data.get("state", "")).strip().upper()
        if state == "OFF":
            self._call("mute_alarm")
            logger.info("Alarms muted from MQTT")
        elif state == "ON":
            self._call("buzzer_test", 1000)
            logger.info("Buzzer test from MQTT")
        else:
            logger.warning("Unknown buzzer command: %s", data)

    def _gas_command(self, data: dict) -> None:
        alarm_raw = data.get("alarm_raw")
        clear_raw = data.get("clear_raw")
        if not isinstance(alarm_raw, int) or not isinstance(clear_raw, int):
            logger.warning("Gas command needs integer alarm_raw and clear_raw: %s", data)
            return
        accepted = self._call("set_gas_thresholds", alarm_raw, clear_raw)
        logger.info("Gas thresholds %s/%s accepted=%s", alarm_raw, clear_raw, accepted)

    # ------------------------------------------------------------ connection lifecycle
    def on_mqtt_connected(self) -> None:
        """Republish what we know after a (re)connect."""
        with self._lock:
            known = dict(self._online)
            self._online.clear()
            for device, online in known.items():
                self._set_online(device, online)
        self._publish(f"{BUZZER.base}/availability", "online", True)
        self.publish_buzzer()
        self._publish_voice()

    def _shut_off(self, reason: str) -> None:
        # Not retained: a retained OFF would switch the device off again on
        # every reconnect long after the alarm is over.
        for device in self._shutoff_devices:
            self._publish(f"{device.base}/set", json.dumps({"state": "OFF"}), False)
            logger.warning("Safety shutoff (%s): %s", reason, device.base)

    def check_stale(self) -> None:
        now = self._clock()
        with self._lock:
            for device, last in self._last_seen.items():
                if now - last > STALE_AFTER_SECONDS:
                    self._set_online(device, False)
        if now - self._last_heartbeat >= HEARTBEAT_SECONDS:
            self._last_heartbeat = now
            with self._lock:
                shutoff_alarm = next(
                    (a for a in SHUTOFF_ALARMS if a in self._active_alarms), None
                )
            if shutoff_alarm:
                self._shut_off(shutoff_alarm)
            self.on_mqtt_connected()
