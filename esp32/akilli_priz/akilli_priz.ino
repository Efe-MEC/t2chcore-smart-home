// T2chCore ESP32 smart plug node (schematic H: docs/semalar/H-esp32-akilli-priz.png).
//
//   GPIO26  relay module IN -> relay drives the 230 V contactor coil (KM1)
//   GPIO27  optional push button to GND (local on/off)
//
// MQTT: home/<ROOM>/<DEVICE_ID>/state  {"state":"ON"|"OFF","source":"...","auto_off_in_s":N}
//       home/<ROOM>/<DEVICE_ID>/set    {"state":"ON"|"OFF"} or "TOGGLE"

#include <T2chIO.h>
#include <T2chNode.h>

#include "secrets.h"

// ---------------------------------------------------------------- device settings
const char* ROOM = "kitchen";
const char* DEVICE_ID = "kitchen-plug";

const uint8_t PIN_RELAY = 26;
const uint8_t PIN_BUTTON = 27;
const bool RELAY_ACTIVE_HIGH = true;

// Turn the plug off automatically after this many minutes (0 = never).
// Useful for heaters or kettles that should not stay on forgotten.
const unsigned long AUTO_OFF_MINUTES = 0;

// ---------------------------------------------------------------- state
T2chNode node;
T2chRelay relay(PIN_RELAY, RELAY_ACTIVE_HIGH);
T2chButton button(PIN_BUTTON);

const char* lastSource = "boot";
unsigned long onSince = 0;

void setPlug(bool on, const char* source) {
  if (relay.isOn() == on) return;
  relay.set(on);
  lastSource = source;
  onSince = on ? millis() : 0;
  Serial.printf("plug %s (%s)\n", on ? "ON" : "OFF", source);
  node.publishState();
}

void onCommand(JsonObjectConst command) {
  const char* state = command["state"] | "";
  String value = state;
  value.toUpperCase();

  if (value == "ON") setPlug(true, "mqtt");
  else if (value == "OFF") setPlug(false, "mqtt");
  else if (value == "TOGGLE") setPlug(!relay.isOn(), "mqtt");
  else Serial.printf("unknown command state: %s\n", state);
}

void buildState(JsonDocument& doc) {
  doc["state"] = relay.isOn() ? "ON" : "OFF";
  doc["source"] = lastSource;
  if (AUTO_OFF_MINUTES > 0 && relay.isOn()) {
    unsigned long elapsed = (millis() - onSince) / 1000;
    unsigned long limit = AUTO_OFF_MINUTES * 60;
    doc["auto_off_in_s"] = elapsed < limit ? limit - elapsed : 0;
  }
}

void setup() {
  // The plug starts OFF after a power cut; loads never start unattended.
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
  if (button.pressed()) setPlug(!relay.isOn(), "button");

  if (AUTO_OFF_MINUTES > 0 && relay.isOn() &&
      millis() - onSince >= AUTO_OFF_MINUTES * 60UL * 1000UL) {
    setPlug(false, "auto-off");
  }

  node.loop();
}
