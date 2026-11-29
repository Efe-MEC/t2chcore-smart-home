"""Checks for python/sensor_gateway.py. Run with: python3 tests/test_sensor_gateway.py"""
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
logging.disable(logging.CRITICAL)  # the failing-call check logs an expected traceback
from sensor_gateway import SensorGateway, STALE_AFTER_SECONDS

pub, calls, t = [], [], [0.0]
def last(dev): return json.loads([p for tp, p, r in pub if tp == f"home/{dev}/state"][-1])
g = SensorGateway(lambda tp, p, r: pub.append((tp, p, r)), lambda m, *a: calls.append((m, a)) or True, clock=lambda: t[0])

g.on_gas_update(812, False, True)
assert pub[0] == ("home/kitchen/gas-sensor/availability", "online", True), pub[0]
assert json.loads(pub[1][1])["state"] == "WARMUP"
g.on_gas_update(2500, True, False); assert last("kitchen/gas-sensor")["state"] == "ALARM"
assert sum(1 for p in pub if p[0].endswith("availability")) == 1  # no duplicate online

g.on_light_update(4095); assert last("living-room/light-sensor")["state"] == "100%"
g.on_leak_update(False, True); assert last("bathroom/water-leak") == {"state": "LEAK", "probes": [False, True]}
g.on_leak_update(False, False); assert last("bathroom/water-leak")["state"] == "DRY"
g.on_quake_update(0.0, False, False)
assert ("home/hallway/quake-sensor/availability", "offline", True) in pub
assert last("hallway/quake-sensor")["state"] == "NO_SENSOR"

g.on_alarm_event("gas", True); g.on_alarm_event("water", True)
assert last("hallway/alarm-buzzer") == {"state": "ON", "alarms": ["gas", "water"]}
g.on_alarm_event("gas", False); g.on_alarm_event("water", False)
assert last("hallway/alarm-buzzer")["state"] == "OFF"

g.on_command("home/hallway/alarm-buzzer/set", b'{"state":"OFF"}')
g.on_command("home/hallway/alarm-buzzer/set", b'{"state":"ON"}')
g.on_command("home/kitchen/gas-sensor/set", b'{"alarm_raw":2200,"clear_raw":1800}')
g.on_command("home/kitchen/gas-sensor/set", b'{"state":"ON"}')   # ignored
g.on_command("home/kitchen/gas-sensor/set", b'garbage')          # ignored
assert calls == [("mute_alarm", ()), ("buzzer_test", (1000,)), ("set_gas_thresholds", (2200, 1800))], calls

def boom(*a): raise TimeoutError("sketch down")
g2 = SensorGateway(lambda *a: None, boom)
g2.on_command("home/hallway/alarm-buzzer/set", b'{"state":"OFF"}')  # must not raise

t[0] = STALE_AFTER_SECONDS + 1
n = len(pub); g.check_stale()
off = [p for p in pub[n:] if p[1] == "offline"]
assert {p[0] for p in off} == {"home/kitchen/gas-sensor/availability", "home/living-room/light-sensor/availability", "home/bathroom/water-leak/availability"}, off
n = len(pub); g.on_mqtt_connected()
assert ("home/hallway/alarm-buzzer/availability", "online", True) in pub[n:]
print("all gateway checks passed")

# alarm state recovers from periodic reports even if alarm_event was missed
pub3 = []
g3 = SensorGateway(lambda tp, p, r: pub3.append((tp, p)), lambda *a: True)
g3.on_leak_update(True, False)
assert json.loads([p for t_, p in pub3 if t_.endswith("alarm-buzzer/state")][-1]) == {"state": "ON", "alarms": ["water"]}
n = len(pub3); g3.on_alarm_event("water", True)
assert len(pub3) == n  # duplicate event publishes nothing
g3.on_leak_update(False, False)
assert json.loads([p for t_, p in pub3 if t_.endswith("alarm-buzzer/state")][-1])["state"] == "OFF"
print("alarm sync checks passed")

from sensor_gateway import HEARTBEAT_SECONDS
pub4, t4 = [], [0.0]
g4 = SensorGateway(lambda tp, p, r: pub4.append((tp, p)), lambda *a: True, clock=lambda: t4[0])
g4.on_gas_update(800, False, False)
t4[0] = HEARTBEAT_SECONDS + 1; g4.on_gas_update(800, False, False); n = len(pub4); g4.check_stale()
assert ("home/kitchen/gas-sensor/availability", "online") in pub4[n:], pub4[n:]
assert any(t_ == "home/hallway/alarm-buzzer/state" for t_, _ in pub4[n:])
print("heartbeat checks passed")

# safety shutoff: gas/quake alarms switch the configured devices off, water does not
from sensor_gateway import Device
pub5, t5 = [], [0.0]
plug, kombi = Device("kitchen", "kitchen-plug"), Device("kitchen", "kombi")
g5 = SensorGateway(lambda tp, p, r: pub5.append((tp, p, r)), lambda *a: True,
                   clock=lambda: t5[0], shutoff_devices=(kombi, plug))
def offs(): return [(tp, r) for tp, p, r in pub5 if tp.endswith("/set") and json.loads(p) == {"state": "OFF"}]

g5.on_leak_update(True, True)
assert offs() == [], "water alarm must not switch devices off"
g5.on_gas_update(2500, True, False)
assert offs() == [("home/kitchen/kombi/set", False), ("home/kitchen/kitchen-plug/set", False)], offs()
n = len(offs()); g5.on_gas_update(2500, True, False)
assert len(offs()) == n, "ongoing alarm does not resend on every report"
t5[0] = HEARTBEAT_SECONDS + 1; g5.on_gas_update(2500, True, False); g5.check_stale()
assert len(offs()) == n + 2, "heartbeat resends OFF while the alarm is active"
g5.on_gas_update(800, False, False); n = len(offs())
t5[0] = 2 * HEARTBEAT_SECONDS + 2; g5.on_gas_update(800, False, False); g5.check_stale()
assert len(offs()) == n, "no OFF after the alarm clears"
g5.on_quake_update(0.3, True, True)
assert len(offs()) == n + 2, "quake alarm also switches devices off"
print("safety shutoff checks passed")

# physical mute button: one non-retained event on the buzzer's event topic
pub6 = []
g6 = SensorGateway(lambda tp, p, r: pub6.append((tp, p, r)), lambda *a: True)
g6.on_alarm_muted("button")
assert pub6 == [("home/hallway/alarm-buzzer/event", '{"kind": "mute", "source": "button"}', False)], pub6
print("mute event checks passed")

# Voice hub: nothing is published until main.py reports the status; then the
# status survives reconnects and keywords go out as non-retained events.
pub7 = []
g7 = SensorGateway(publish=lambda t, p, r: pub7.append((t, p, r)), call=lambda *a: None)
g7.on_mqtt_connected()
assert not any("voice-hub" in t for t, _, _ in pub7)
g7.set_voice_status("NO_MIC", ["hey_arduino"])
assert ("home/hallway/voice-hub/availability", "online", True) in pub7
assert json.loads([p for t, p, r in pub7 if t == "home/hallway/voice-hub/state"][-1])["state"] == "NO_MIC"
pub7.clear()
g7.set_voice_status("LISTENING", ["hey_arduino"])
g7.on_mqtt_connected()
states = [json.loads(p)["state"] for t, p, r in pub7 if t == "home/hallway/voice-hub/state"]
assert states == ["LISTENING", "LISTENING"], states
g7.on_keyword("hey_arduino")
assert pub7[-1] == ("home/hallway/voice-hub/event", json.dumps({"kind": "keyword", "keyword": "hey_arduino"}), False)
print("voice hub checks passed")
