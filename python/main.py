"""App Lab entry point: UNO Q sensor gateway (Router Bridge -> MQTT).

App Lab runs this file and flashes sketch/ to the MCU. It does not start the
web API; the API, Mosquitto and the model server run from docker-compose.yml.

The App Lab container reaches the host through the `msgpack-rpc-router`
alias (host-gateway), and Mosquitto publishes port 1883 on the host.
"""

import logging
import os
import time

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

from arduino.app_utils import App, Bridge

from sensor_gateway import BUZZER, SensorGateway


# App Lab mounts the app folder at /app, so the shared .env is available.
load_dotenv("/app/.env")

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("sensor-gateway")

# MQTT_HOST in .env points at the Docker service name, which this container
# cannot resolve, so the gateway has its own setting.
MQTT_HOST = os.getenv("GATEWAY_MQTT_HOST", "msgpack-rpc-router")
MQTT_PORT = int(os.getenv("GATEWAY_MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")


client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    client_id="uno-q-sensor-gateway",
)
if MQTT_USERNAME and MQTT_PASSWORD:
    client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

# If the gateway dies, the broker marks the alarm buzzer (the board) offline.
client.will_set(f"{BUZZER.base}/availability", "offline", qos=1, retain=True)
client.reconnect_delay_set(min_delay=1, max_delay=30)


def publish(topic: str, payload: str, retain: bool) -> None:
    # paho queues messages while disconnected and sends them after reconnect.
    client.publish(topic, payload, qos=1, retain=retain)


def call_mcu(method: str, *params):
    return Bridge.call(method, *params, timeout=3)


gateway = SensorGateway(publish=publish, call=call_mcu)


def on_connect(client, userdata, flags, reason_code, properties) -> None:
    if reason_code.is_failure:
        logger.error("MQTT connection failed: %s", reason_code)
        return
    logger.info("MQTT connected to %s:%s", MQTT_HOST, MQTT_PORT)
    for topic in gateway.command_topics():
        client.subscribe(topic, qos=1)
    gateway.on_mqtt_connected()


def on_disconnect(client, userdata, flags, reason_code, properties) -> None:
    logger.warning("MQTT disconnected: %s", reason_code)


def on_message(client, userdata, msg) -> None:
    gateway.on_command(msg.topic, msg.payload)


client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_message = on_message

# Names must match the Bridge.notify calls in sketch/sketch.ino.
Bridge.provide("gas_update", gateway.on_gas_update)
Bridge.provide("light_update", gateway.on_light_update)
Bridge.provide("water_update", gateway.on_water_update)
Bridge.provide("quake_update", gateway.on_quake_update)
Bridge.provide("alarm_event", gateway.on_alarm_event)
Bridge.provide("alarm_muted", gateway.on_alarm_muted)

client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
client.loop_start()


def loop() -> None:
    gateway.check_stale()
    time.sleep(1)


App.run(user_loop=loop)
