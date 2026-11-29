// Small I/O helpers shared by the T2chCore ESP32 nodes.

#pragma once

#include <Arduino.h>

// A relay output that knows its module's active level.
// Many cheap relay modules switch ON when the input is LOW ("low level trigger").
class T2chRelay {
 public:
  T2chRelay(uint8_t pin, bool activeHigh) : pin_(pin), activeHigh_(activeHigh) {}

  void begin() {
    // Set the OFF level before enabling the output so the relay never clicks at boot.
    digitalWrite(pin_, activeHigh_ ? LOW : HIGH);
    pinMode(pin_, OUTPUT);
    on_ = false;
  }

  void set(bool on) {
    on_ = on;
    digitalWrite(pin_, (on == activeHigh_) ? HIGH : LOW);
  }

  bool isOn() const { return on_; }

 private:
  uint8_t pin_;
  bool activeHigh_;
  bool on_ = false;
};

// A push button to GND with INPUT_PULLUP. pressed() is true once per press.
class T2chButton {
 public:
  explicit T2chButton(uint8_t pin) : pin_(pin) {}

  void begin() {
    pinMode(pin_, INPUT_PULLUP);
    stable_ = digitalRead(pin_);
    last_ = stable_;
  }

  bool pressed() {
    int level = digitalRead(pin_);
    unsigned long now = millis();

    if (level != last_) {
      last_ = level;
      changedAt_ = now;
      return false;
    }
    if (level != stable_ && now - changedAt_ >= 40) {
      stable_ = level;
      return stable_ == LOW;
    }
    return false;
  }

 private:
  uint8_t pin_;
  int stable_ = HIGH;
  int last_ = HIGH;
  unsigned long changedAt_ = 0;
};
