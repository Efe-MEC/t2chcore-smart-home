// T2chCore ESP32 boiler (kombi) on/off node (schematic G: docs/semalar/G-esp32-kombi.png).
//
//   GPIO26  relay module IN; relay COM/NO go to the boiler's room-thermostat terminals
//
// Plain on/off: closing the contact asks the boiler to heat, opening it stops.
// The boiler's own controls still decide water temperature and burner cycling.
// The last state is restored after a power cut, like a wall switch.
//
// MQTT: home/<ROOM>/<DEVICE_ID>/state  {"state":"ON"|"OFF","source":"..."}
//       home/<ROOM>/<DEVICE_ID>/set    {"state":"ON"|"OFF"} or "TOGGLE"

#include <Preferences.h>
#include <T2chIO.h>
#include <T2chNode.h>

#include "secrets.h"

// ---------------------------------------------------------------- device settings
// Must match the device registered on the dashboard (type: switch).
const char* ROOM = "kitchen";
const char* DEVICE_ID = "kombi";

const uint8_t PIN_RELAY = 26;
const bool RELAY_ACTIVE_HIGH = true;

// true: after a power cut the boiler returns to its last state (heating keeps
// going while nobody is home). false: always start OFF.
const bool RESTORE_LAST_STATE = true;

// ---------------------------------------------------------------- state
T2chNode node;
T2chRelay relay(PIN_RELAY, RELAY_ACTIVE_HIGH);
Preferences prefs;

const char* lastSource = "boot";

void setBoiler(bool on, const char* source) {
  if (relay.isOn() == on) return;
  relay.set(on);
  lastSource = source;
  prefs.putBool("on", on);
  Serial.printf("boiler %s (%s)\n", on ? "ON" : "OFF", source);
  node.publishState();
}

void onCommand(JsonObjectConst command) {
  const char* state = command["state"] | "";
  String value = state;
  value.toUpperCase();

  if (value == "ON") setBoiler(true, "mqtt");
  else if (value == "OFF") setBoiler(false, "mqtt");
  else if (value == "TOGGLE") setBoiler(!relay.isOn(), "mqtt");
  else Serial.printf("unknown command state: %s\n", state);
}

void buildState(JsonDocument& doc) {
  doc["state"] = relay.isOn() ? "ON" : "OFF";
  doc["source"] = lastSource;
}

void setup() {
  relay.begin();
  Serial.begin(115200);

  prefs.begin("kombi", false);
  if (RESTORE_LAST_STATE && prefs.getBool("on", false)) {
    relay.set(true);
    lastSource = "restored";
  }

  T2chNodeConfig config = {
      WIFI_SSID, WIFI_PASSWORD,
      MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASSWORD,
      OTA_PASSWORD,
      ROOM, DEVICE_ID,
  };
  node.begin(config, onCommand, buildState);

  Serial.printf("boiler starts %s\n", relay.isOn() ? "ON" : "OFF");
}

void loop() {
  node.loop();
}
