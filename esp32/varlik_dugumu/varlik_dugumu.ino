// T2chCore ESP32 presence node with an HLK-LD2410 mmWave radar
// (schematic I: docs/semalar/I-esp32-varlik-ld2410.png).
//
//   GPIO25  LD2410 OUT pin (3.3 V logic, HIGH while someone is in range)
//   5V/GND  LD2410 VCC/GND
//
// Unlike a PIR sensor the LD2410 also sees a person who sits still or sleeps
// (breathing is enough), so the room does not go "empty" while someone reads.
//
// MQTT: home/<ROOM>/<DEVICE_ID>/state  {"state":"OCCUPIED"|"EMPTY","since_s":...}
// The node takes no commands; register it on the dashboard as "Varlık sensörü".
// The API logs every EMPTY -> OCCUPIED change and learns routines from them.

#include <T2chNode.h>

#include "secrets.h"

// ---------------------------------------------------------------- device settings
// Must match the device registered on the dashboard. Put the radar in the
// same room as the light it should control.
const char* ROOM = "living-room";
const char* DEVICE_ID = "living-room-presence";

const uint8_t PIN_RADAR_OUT = 25;

// The room counts as empty only after the radar has seen nobody for this long.
// The LD2410's own "no-one duration" (default 5 s) is added on top.
const unsigned long EMPTY_HOLD_MS = 30UL * 1000;
// Short HIGH blips shorter than this are ignored (noise, a pet passing the door).
const unsigned long OCCUPIED_CONFIRM_MS = 1500;

// ---------------------------------------------------------------- state
T2chNode node;

bool occupied = false;
unsigned long changedAt = 0;   // when `occupied` last changed
unsigned long rawSince = 0;    // when the radar pin last changed
int rawLevel = LOW;

void onCommand(JsonObjectConst command) {
  // A sensor: nothing to switch. Commands are ignored on purpose.
  (void)command;
}

void buildState(JsonDocument& doc) {
  doc["state"] = occupied ? "OCCUPIED" : "EMPTY";
  doc["since_s"] = (millis() - changedAt) / 1000;
}

void setOccupied(bool value) {
  occupied = value;
  changedAt = millis();
  Serial.printf("room %s\n", value ? "OCCUPIED" : "EMPTY");
  node.publishState();
}

void updateRadar() {
  unsigned long now = millis();
  int level = digitalRead(PIN_RADAR_OUT);

  if (level != rawLevel) {
    rawLevel = level;
    rawSince = now;
  }

  unsigned long stableFor = now - rawSince;

  if (!occupied && rawLevel == HIGH && stableFor >= OCCUPIED_CONFIRM_MS) {
    setOccupied(true);
  } else if (occupied && rawLevel == LOW && stableFor >= EMPTY_HOLD_MS) {
    setOccupied(false);
  }
}

void setup() {
  // The LD2410 OUT pin is push-pull; a pull-down keeps the input defined if
  // the wire comes loose (reads as "empty", never as a ghost occupant).
  pinMode(PIN_RADAR_OUT, INPUT_PULLDOWN);
  rawLevel = digitalRead(PIN_RADAR_OUT);
  rawSince = millis();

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
  updateRadar();
  node.loop();
}
