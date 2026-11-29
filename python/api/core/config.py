
import os

from dotenv import load_dotenv


# Load environment variables without exposing secrets.
load_dotenv("/app/.env")


# Application
APP_TITLE = "UNO Q Smart Home API"


# Paths
STATIC_DIR = os.getenv(
    "STATIC_DIR",
    "/app/python/api/static",
)

DB_PATH = os.getenv(
    "SMART_HOME_DB",
    "/app/data/smart_home.db",
)


# MQTT configuration
MQTT_HOST = os.getenv(
    "MQTT_HOST",
    "127.0.0.1",
)

MQTT_PORT = int(
    os.getenv("MQTT_PORT", "1883")
)

MQTT_USERNAME = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")


# Local AI server configuration
AI_BASE_URL = os.getenv(
    "AI_BASE_URL",
    "http://llama-server:8081",
).rstrip("/")


# Local time for automations. The board runs on UTC.
APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Europe/Istanbul")

# Devices the gateway switches off during a gas or earthquake alarm
# ("room/id,room/id"). python/sensor_gateway.py reads the same variable from
# the shared .env; keep the two defaults identical.
SAFETY_SHUTOFF_DEVICES = os.getenv(
    "SAFETY_SHUTOFF_DEVICES",
    "kitchen/kombi,kitchen/kitchen-plug",
)

# Voice hub (python/main.py, keyword_spotting Brick): Edge Impulse keyword
# label -> scene in api/services/scene_service.py ("label=scene,label=scene").
VOICE_SCENES = os.getenv(
    "VOICE_SCENES",
    "hey_arduino=uyanma,uyanma_modu=uyanma,iyi_geceler=iyi_geceler",
)
