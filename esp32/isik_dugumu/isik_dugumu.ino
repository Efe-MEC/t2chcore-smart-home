// T2chCore ESP32 light node (schematic F: docs/semalar/F-esp32-isik.png).
//
//   GPIO26  relay module IN (switches the lamp's live wire)
//   GPIO27  wall push button to GND (local on/off, works without Wi-Fi)
//
// MQTT: home/<ROOM>/<DEVICE_ID>/state  {"state":"ON"|"OFF","source":"..."}
//       home/<ROOM>/<DEVICE_ID>/set    {"state":"ON"|"OFF"} or "TOGGLE"

#include <T2chIO.h>
#include <T2chNode.h>

#include "secrets.h"

// ---------------------------------------------------------------- device settings
// Must match the device registered on the dashboard.
const char* ROOM = "living-room";
const char* DEVICE_ID = "living-room-light";

const uint8_t PIN_RELAY = 26;
const uint8_t PIN_BUTTON = 27;
// false for "low level trigger" relay modules (relay on when IN is LOW).
const bool RELAY_ACTIVE_HIGH = true;

// ---------------------------------------------------------------- state
T2chNode node;
T2chRelay relay(PIN_RELAY, RELAY_ACTIVE_HIGH);
T2chButton button(PIN_BUTTON);

const char* lastSource = "boot";

void setLight(bool on, const char* source) {
  if (relay.isOn() == on) return;
  relay.set(on);
  lastSource = source;
  Serial.printf("light %s (%s)\n", on ? "ON" : "OFF", source);
  node.publishState();
}

void onCommand(JsonObjectConst command) {
  const char* state = command["state"] | "";
  String value = state;
  value.toUpperCase();

  if (value == "ON") setLight(true, "mqtt");
  else if (value == "OFF") setLight(false, "mqtt");
  else if (value == "TOGGLE") setLight(!relay.isOn(), "mqtt");
  else Serial.printf("unknown command state: %s\n", state);
}

void buildState(JsonDocument& doc) {
  doc["state"] = relay.isOn() ? "ON" : "OFF";
  doc["source"] = lastSource;
}

void setup() {
  // The lamp starts OFF after a power cut; nothing turns on unattended.
  relay.begin();
  button.begin();

  Serial.begin(115200);

  T2chNodeConfig config = {
      WIFI_SSID, WIFI_PASSWORD,
      MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASSWORD,
      OTA_PASSWORD,
      ROOM, DEVICE_ID,
  };
  node.begin(config, onCommand, buildState);
}

void loop() {
  if (button.pressed()) setLight(!relay.isOn(), "button");
  node.loop();
}
