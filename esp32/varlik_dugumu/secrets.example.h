// Copy this file to secrets.h (same folder) and fill in your values.
// secrets.h is in .gitignore and must never be committed.

#pragma once

#define WIFI_SSID "ev-wifi-adi"
#define WIFI_PASSWORD "wifi-sifresi"

// IP address of the UNO Q on your network (Mosquitto listens on port 1883).
#define MQTT_HOST "192.168.1.50"
#define MQTT_PORT 1883
#define MQTT_USER "mqtt-kullanici"
#define MQTT_PASSWORD "mqtt-sifresi"

// Password for over-the-air updates from the Arduino IDE / arduino-cli.
#define OTA_PASSWORD "ota-sifresi"
