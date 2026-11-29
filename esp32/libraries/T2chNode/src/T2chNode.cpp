#include "T2chNode.h"

#include <ArduinoOTA.h>

namespace {
// Republish availability and state this often, so the dashboard recovers if a
// device is re-registered (which resets it to offline/unknown).
const unsigned long HEARTBEAT_MS = 60000;
const unsigned long MQTT_RETRY_MAX_MS = 60000;
const uint16_t MQTT_BUFFER_SIZE = 512;
}  // namespace

T2chNode* T2chNode::instance_ = nullptr;

void T2chNode::begin(const T2chNodeConfig& config, CommandHandler onCommand, StateBuilder buildState) {
  instance_ = this;
  config_ = config;
  onCommand_ = onCommand;
  buildState_ = buildState;

  base_ = String("home/") + config_.room + "/" + config_.deviceId;
  stateTopic_ = base_ + "/state";
  availabilityTopic_ = base_ + "/availability";
  setTopic_ = base_ + "/set";

  uint64_t mac = ESP.getEfuseMac();
  char suffix[7];
  snprintf(suffix, sizeof(suffix), "%06llx", (unsigned long long)(mac & 0xFFFFFF));
  clientId_ = String(config_.deviceId) + "-" + suffix;

  WiFi.mode(WIFI_STA);
  WiFi.setHostname(config_.deviceId);
  WiFi.setAutoReconnect(true);
  WiFi.begin(config_.wifiSsid, config_.wifiPassword);

  mqtt_.setServer(config_.mqttHost, config_.mqttPort);
  mqtt_.setBufferSize(MQTT_BUFFER_SIZE);
  mqtt_.setKeepAlive(30);
  mqtt_.setCallback(T2chNode::onMqttMessage);

  Serial.printf("[t2ch] %s starting, topic %s\n", config_.deviceId, base_.c_str());
}

void T2chNode::loop() {
  unsigned long now = millis();
  bool wifiUp = WiFi.status() == WL_CONNECTED;

  if (wifiUp != wasWifiConnected_) {
    wasWifiConnected_ = wifiUp;
    if (wifiUp) {
      Serial.printf("[t2ch] Wi-Fi connected, IP %s\n", WiFi.localIP().toString().c_str());
    } else {
      Serial.println("[t2ch] Wi-Fi lost, reconnecting");
    }
  }

  if (!wifiUp) return;

  startOtaOnce();
  ArduinoOTA.handle();

  ensureMqtt(now);
  if (!mqtt_.connected()) return;

  mqtt_.loop();

  if (now - lastHeartbeat_ >= HEARTBEAT_MS) {
    lastHeartbeat_ = now;
    mqtt_.publish(availabilityTopic_.c_str(), "online", true);
    publishState();
  }
}

void T2chNode::ensureMqtt(unsigned long now) {
  if (mqtt_.connected()) return;
  if (lastMqttAttempt_ != 0 && now - lastMqttAttempt_ < mqttRetryDelay_) return;
  lastMqttAttempt_ = now;

  const char* user = (config_.mqttUser && config_.mqttUser[0]) ? config_.mqttUser : nullptr;
  const char* pass = (config_.mqttPassword && config_.mqttPassword[0]) ? config_.mqttPassword : nullptr;

  Serial.printf("[t2ch] MQTT connecting to %s:%u\n", config_.mqttHost, config_.mqttPort);

  bool ok = mqtt_.connect(clientId_.c_str(), user, pass,
                          availabilityTopic_.c_str(), 1, true, "offline");
  if (!ok) {
    Serial.printf("[t2ch] MQTT failed, rc=%d, retry in %lus\n", mqtt_.state(), mqttRetryDelay_ / 1000);
    mqttRetryDelay_ = min(mqttRetryDelay_ * 2, MQTT_RETRY_MAX_MS);
    return;
  }

  mqttRetryDelay_ = 2000;
  Serial.println("[t2ch] MQTT connected");
  mqtt_.subscribe(setTopic_.c_str(), 1);
  mqtt_.publish(availabilityTopic_.c_str(), "online", true);
  lastHeartbeat_ = now;
  publishState();
}

void T2chNode::publishState() {
  if (!mqtt_.connected() || !buildState_) return;

  JsonDocument doc;
  buildState_(doc);

  char buffer[MQTT_BUFFER_SIZE];
  size_t length = serializeJson(doc, buffer, sizeof(buffer));
  if (length == 0 || length >= sizeof(buffer)) {
    Serial.println("[t2ch] state too large, not published");
    return;
  }
  mqtt_.publish(stateTopic_.c_str(), reinterpret_cast<const uint8_t*>(buffer), length, true);
}

bool T2chNode::mqttConnected() {
  return mqtt_.connected();
}

void T2chNode::onMqttMessage(char* topic, byte* payload, unsigned int length) {
  if (instance_) instance_->handleMessage(topic, payload, length);
}

void T2chNode::handleMessage(const char* topic, const byte* payload, unsigned int length) {
  if (setTopic_ != topic || !onCommand_) return;

  JsonDocument doc;
  DeserializationError error = deserializeJson(doc, payload, length);

  if (error || !doc.is<JsonObject>()) {
    // Accept a bare ON / OFF payload as well.
    String text;
    text.reserve(length);
    for (unsigned int i = 0; i < length; i++) text += static_cast<char>(payload[i]);
    text.trim();
    text.toUpperCase();
    if (text != "ON" && text != "OFF") {
      Serial.printf("[t2ch] ignoring command: %s\n", text.c_str());
      return;
    }
    doc.clear();
    doc["state"] = text;
  }

  onCommand_(doc.as<JsonObjectConst>());
}

void T2chNode::startOtaOnce() {
  if (otaStarted_) return;
  otaStarted_ = true;

  ArduinoOTA.setHostname(config_.deviceId);
  if (config_.otaPassword && config_.otaPassword[0]) {
    ArduinoOTA.setPassword(config_.otaPassword);
  }
  ArduinoOTA.onStart([]() { Serial.println("[t2ch] OTA update started"); });
  ArduinoOTA.onError([](ota_error_t error) { Serial.printf("[t2ch] OTA error %u\n", error); });
  ArduinoOTA.begin();
  Serial.println("[t2ch] OTA ready");
}
