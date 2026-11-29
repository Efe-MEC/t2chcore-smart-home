// T2chCore ESP32 boiler (kombi) thermostat node (schematic G: docs/semalar/G-esp32-kombi.png).
//
//   GPIO26        relay module IN; COM/NO go to the boiler's room-thermostat terminals
//   GPIO21/22     SHT31 temperature + humidity sensor (I2C SDA/SCL, address 0x44)
//
// The thermostat runs on the ESP32 itself, so heating keeps working with the
// last setpoint while Wi-Fi or MQTT is down. Mode and setpoint survive reboots.
//
// MQTT: home/<ROOM>/<DEVICE_ID>/state
//         {"state":"ON"|"OFF","heating":bool,"temperature":21.3,"humidity":45,
//          "setpoint":21.5,"sensor_ok":true,"frost_protection":false}
//       home/<ROOM>/<DEVICE_ID>/set
//         {"state":"ON"|"OFF"}, {"setpoint":22}, or both in one message.
//         "state" ON means thermostat mode is enabled, not that the burner is on.

#include <Adafruit_SHT31.h>
#include <Preferences.h>
#include <T2chIO.h>
#include <T2chNode.h>
#include <Wire.h>

#include "secrets.h"

// ---------------------------------------------------------------- device settings
const char* ROOM = "living-room";
const char* DEVICE_ID = "kombi-termostat";

const uint8_t PIN_RELAY = 26;
const uint8_t PIN_SDA = 21;
const uint8_t PIN_SCL = 22;
const uint8_t SHT31_ADDRESS = 0x44;
const bool RELAY_ACTIVE_HIGH = true;

const float DEFAULT_SETPOINT = 21.0f;
const float MIN_SETPOINT = 5.0f;
const float MAX_SETPOINT = 28.0f;
const float HYSTERESIS = 0.3f;               // heat below setpoint-0.3, stop above setpoint+0.3

// With the thermostat OFF, still heat if the room gets this cold (pipes freezing).
const float FROST_ON_C = 5.0f;
const float FROST_OFF_C = 7.0f;

// Protect the boiler from short cycling: thermostat-driven switching waits this long.
// Turning off because of a user command or sensor fault is immediate.
const unsigned long MIN_SWITCH_INTERVAL_MS = 3UL * 60UL * 1000UL;

const unsigned long SENSOR_READ_MS = 5000;
const unsigned long SENSOR_TIMEOUT_MS = 60000;  // no valid reading this long -> stop heating
const float PUBLISH_TEMP_DELTA = 0.1f;

// ---------------------------------------------------------------- state
T2chNode node;
T2chRelay relay(PIN_RELAY, RELAY_ACTIVE_HIGH);
Adafruit_SHT31 sht31;
Preferences prefs;

bool enabled = false;
float setpoint = DEFAULT_SETPOINT;

bool sensorFound = false;
bool sensorOk = false;
float temperature = NAN;
float humidity = NAN;
unsigned long lastValidReading = 0;
unsigned long lastSensorRead = 0;
unsigned long lastSensorRetry = 0;
float lastPublishedTemp = NAN;

bool frostActive = false;
unsigned long lastSwitch = 0;
bool everSwitched = false;

// ---------------------------------------------------------------- persistence
void saveSettings() {
  prefs.putBool("enabled", enabled);
  prefs.putFloat("setpoint", setpoint);
}

void loadSettings() {
  enabled = prefs.getBool("enabled", false);
  setpoint = prefs.getFloat("setpoint", DEFAULT_SETPOINT);
  if (isnan(setpoint) || setpoint < MIN_SETPOINT || setpoint > MAX_SETPOINT) {
    setpoint = DEFAULT_SETPOINT;
  }
}

// ---------------------------------------------------------------- relay control
void setHeating(bool on, bool force) {
  if (relay.isOn() == on) return;

  unsigned long now = millis();
  if (!force && everSwitched && now - lastSwitch < MIN_SWITCH_INTERVAL_MS) return;

  relay.set(on);
  lastSwitch = now;
  everSwitched = true;
  Serial.printf("heating %s\n", on ? "ON" : "OFF");
  node.publishState();
}

void runThermostat() {
  if (!sensorOk) {
    frostActive = false;
    setHeating(false, true);
    return;
  }

  if (enabled) {
    frostActive = false;
    if (temperature <= setpoint - HYSTERESIS) setHeating(true, false);
    else if (temperature >= setpoint + HYSTERESIS) setHeating(false, false);
    return;
  }

  // Thermostat OFF: only frost protection may heat.
  if (!frostActive && temperature <= FROST_ON_C) frostActive = true;
  else if (frostActive && temperature >= FROST_OFF_C) frostActive = false;
  setHeating(frostActive, !frostActive);
}

// ---------------------------------------------------------------- sensor
void readSensor(unsigned long now) {
  if (!sensorFound) {
    if (now - lastSensorRetry >= SENSOR_TIMEOUT_MS || lastSensorRetry == 0) {
      lastSensorRetry = now;
      sensorFound = sht31.begin(SHT31_ADDRESS);
      Serial.println(sensorFound ? "SHT31 found" : "SHT31 not found");
    }
  }

  if (sensorFound && now - lastSensorRead >= SENSOR_READ_MS) {
    lastSensorRead = now;
    float t = sht31.readTemperature();
    float h = sht31.readHumidity();
    if (!isnan(t) && t > -20.0f && t < 60.0f) {
      temperature = t;
      humidity = h;
      lastValidReading = now;
    }
  }

  bool ok = lastValidReading != 0 && now - lastValidReading < SENSOR_TIMEOUT_MS;
  if (ok != sensorOk) {
    sensorOk = ok;
    Serial.println(ok ? "sensor OK" : "sensor lost, heating stopped");
    if (!ok) sensorFound = false;  // try begin() again
    node.publishState();
  }

  if (sensorOk && (isnan(lastPublishedTemp) || fabsf(temperature - lastPublishedTemp) >= PUBLISH_TEMP_DELTA)) {
    node.publishState();
  }
}

// ---------------------------------------------------------------- MQTT
void onCommand(JsonObjectConst command) {
  bool changed = false;

  if (command["state"].is<const char*>()) {
    String value = command["state"].as<const char*>();
    value.toUpperCase();
    if (value == "ON" || value == "OFF") {
      bool wanted = value == "ON";
      if (wanted != enabled) {
        enabled = wanted;
        changed = true;
      }
    }
  }

  if (command["setpoint"].is<float>()) {
    float wanted = constrain(command["setpoint"].as<float>(), MIN_SETPOINT, MAX_SETPOINT);
    if (fabsf(wanted - setpoint) >= 0.05f) {
      setpoint = wanted;
      changed = true;
    }
  }

  if (!changed) {
    node.publishState();  // echo current state so the sender sees the result
    return;
  }

  saveSettings();
  Serial.printf("thermostat %s, setpoint %.1f\n", enabled ? "ON" : "OFF", setpoint);

  // A user turning the thermostat off stops the boiler immediately.
  if (!enabled && !frostActive) setHeating(false, true);
  runThermostat();
  node.publishState();
}

void buildState(JsonDocument& doc) {
  doc["state"] = enabled ? "ON" : "OFF";
  doc["heating"] = relay.isOn();
  doc["setpoint"] = round(setpoint * 10) / 10.0;
  doc["sensor_ok"] = sensorOk;
  doc["frost_protection"] = frostActive;
  if (sensorOk) {
    doc["temperature"] = round(temperature * 10) / 10.0;
    doc["humidity"] = round(humidity);
    lastPublishedTemp = temperature;
  }
}

// ---------------------------------------------------------------- setup / loop
void setup() {
  relay.begin();  // boiler off until the first valid reading
  Serial.begin(115200);

  prefs.begin("kombi", false);
  loadSettings();

  Wire.begin(PIN_SDA, PIN_SCL);

  T2chNodeConfig config = {
      WIFI_SSID, WIFI_PASSWORD,
      MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASSWORD,
      OTA_PASSWORD,
      ROOM, DEVICE_ID,
  };
  node.begin(config, onCommand, buildState);

  Serial.printf("thermostat %s, setpoint %.1f\n", enabled ? "ON" : "OFF", setpoint);
}

void loop() {
  unsigned long now = millis();
  readSensor(now);
  runThermostat();
  node.loop();
}
