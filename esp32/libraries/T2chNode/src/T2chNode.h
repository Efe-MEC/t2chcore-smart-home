// T2chNode - shared Wi-Fi, MQTT and OTA plumbing for T2chCore ESP32 nodes.
//
// MQTT contract (same as every device in the system):
//   home/<room>/<id>/state          retained JSON, always has a "state" key
//   home/<room>/<id>/availability   retained "online" | "offline" (LWT)
//   home/<room>/<id>/set            commands, e.g. {"state":"ON"}
//
// Networking never blocks loop(): the device keeps working (relay, button,
// thermostat) while Wi-Fi or the broker is down.

#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <functional>

struct T2chNodeConfig {
  const char* wifiSsid;
  const char* wifiPassword;
  const char* mqttHost;
  uint16_t mqttPort;
  const char* mqttUser;      // may be empty
  const char* mqttPassword;  // may be empty
  const char* otaPassword;   // empty disables the password (not recommended)
  const char* room;          // e.g. "living-room"
  const char* deviceId;      // e.g. "living-room-light"
};

class T2chNode {
 public:
  // Called with the parsed /set payload. A plain "ON"/"OFF" payload is
  // delivered as {"state": "ON"} so handlers only deal with objects.
  using CommandHandler = std::function<void(JsonObjectConst command)>;
  // Fills the state document; must set doc["state"].
  using StateBuilder = std::function<void(JsonDocument& doc)>;

  void begin(const T2chNodeConfig& config, CommandHandler onCommand, StateBuilder buildState);
  void loop();

  // Publish the current state now (call after every change).
  void publishState();

  bool mqttConnected();
  const String& baseTopic() const { return base_; }

 private:
  static void onMqttMessage(char* topic, byte* payload, unsigned int length);
  void handleMessage(const char* topic, const byte* payload, unsigned int length);
  void ensureMqtt(unsigned long now);
  void startOtaOnce();

  static T2chNode* instance_;

  T2chNodeConfig config_{};
  CommandHandler onCommand_;
  StateBuilder buildState_;

  WiFiClient wifiClient_;
  PubSubClient mqtt_{wifiClient_};

  String base_;
  String stateTopic_;
  String availabilityTopic_;
  String setTopic_;
  String clientId_;

  unsigned long lastMqttAttempt_ = 0;
  unsigned long mqttRetryDelay_ = 2000;
  unsigned long lastHeartbeat_ = 0;
  bool otaStarted_ = false;
  bool wasWifiConnected_ = false;
};
