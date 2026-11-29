// T2chCore Smart Home - UNO Q sensor and alarm board.
//
// Pin map (see docs/semalar/):
//   A0  MQ-4 analog output through a 10k/20k divider   (A)
//   A1  LDR / 10k divider midpoint                       (B)
//   D2  lower float switch, INPUT_PULLUP                 (C)
//   D3  upper float switch, INPUT_PULLUP                 (C)
//   D6  buzzer transistor base through 1k                (E)
//   D7  alarm mute button, INPUT_PULLUP                  (E)
//   Qwiic (Wire1)  Modulino Movement                     (D)
//
// Every alarm decision is made here, on the MCU, so the buzzer still sounds
// if the Linux side, Docker or MQTT is down. Python only receives reports.
//
// Bridge notifications sent to Python:
//   gas_update(raw:int, alarm:bool, warming_up:bool)
//   light_update(raw:int)
//   water_update(level:String "low"|"normal"|"high", alarm:bool)
//   quake_update(peak_g:float, alarm:bool, sensor_ok:bool)
//   alarm_event(type:String "gas"|"quake"|"water", active:bool)
//   alarm_muted(source:String "button")   only for the physical button;
//                                         mutes from Python are logged there
//
// Bridge methods Python can call:
//   mute_alarm() -> bool
//   buzzer_test(duration_ms:int) -> bool
//   set_gas_thresholds(alarm_raw:int, clear_raw:int) -> bool

#include <Arduino_RouterBridge.h>
#include <Arduino_Modulino.h>

// ---------------------------------------------------------------- pins
const int PIN_GAS = A0;
const int PIN_LDR = A1;
const int PIN_FLOAT_LOW = 2;
const int PIN_FLOAT_HIGH = 3;
const int PIN_BUZZER = 6;
const int PIN_MUTE = 7;

// ---------------------------------------------------------------- tuning
// ADC runs at 12 bits: 0..4095 over 0..3.3 V.
const int ADC_BITS = 12;

// MQ-4: ignore readings while the heater warms up after power-on.
const unsigned long GAS_WARMUP_MS = 3UL * 60UL * 1000UL;
// Starting thresholds in raw ADC counts. Calibrate: note the clean-air value
// reported in gas_update after a day of burn-in, then set the alarm well above it.
int gasAlarmRaw = 2000;
int gasClearRaw = 1700;
// The average must stay above the alarm threshold this long before the alarm starts.
const unsigned long GAS_CONFIRM_MS = 3000;

// Float switches: the pin level read when the float is under water.
// With INPUT_PULLUP a closed contact reads LOW. If your float closes when it
// drops (dry), change the value for that float to HIGH.
const int FLOAT_LOW_WET_LEVEL = LOW;
const int FLOAT_HIGH_WET_LEVEL = LOW;
// The level must be stable this long before it counts (ignores waves).
const unsigned long WATER_DEBOUNCE_MS = 2000;

// Earthquake detection (STA/LTA on the dynamic acceleration, in g).
const unsigned long QUAKE_SAMPLE_MS = 10;        // 100 Hz
const float QUAKE_GRAVITY_ALPHA = 0.01f;         // slow gravity tracker
const float QUAKE_STA_ALPHA = 0.10f;             // ~0.1 s short-term average
const float QUAKE_LTA_ALPHA = 0.002f;            // ~5 s long-term average
const float QUAKE_RATIO_ON = 4.0f;               // STA/LTA to start counting
const float QUAKE_MIN_STA_G = 0.015f;            // ignore tiny vibrations
const int QUAKE_TRIGGER_COUNT = 50;              // ~0.5 s of sustained shaking
const unsigned long QUAKE_HOLD_MS = 30000;       // keep the alarm this long after shaking stops
const unsigned long QUAKE_RETRY_MS = 5000;       // retry a missing sensor

// Mute button silences the current alarms for this long.
const unsigned long MUTE_MS = 5UL * 60UL * 1000UL;

// Report intervals to Python.
const unsigned long REPORT_GAS_MS = 2000;
const unsigned long REPORT_LIGHT_MS = 5000;
const unsigned long REPORT_WATER_MS = 5000;
const unsigned long REPORT_QUAKE_MS = 2000;

// ---------------------------------------------------------------- alarms
enum AlarmBit : uint8_t {
  ALARM_GAS = 1 << 0,
  ALARM_QUAKE = 1 << 1,
  ALARM_WATER = 1 << 2,
};

uint8_t activeAlarms = 0;
uint8_t mutedAlarms = 0;
unsigned long muteUntil = 0;

const char* alarmName(uint8_t bit) {
  switch (bit) {
    case ALARM_GAS: return "gas";
    case ALARM_QUAKE: return "quake";
    default: return "water";
  }
}

void setAlarm(uint8_t bit, bool on) {
  bool wasOn = activeAlarms & bit;
  if (on == wasOn) return;

  if (on) {
    activeAlarms |= bit;
  } else {
    activeAlarms &= ~bit;
    mutedAlarms &= ~bit;  // a cleared alarm sounds again if it comes back
  }

  Bridge.notify("alarm_event", String(alarmName(bit)), on);
  Monitor.print("alarm ");
  Monitor.print(alarmName(bit));
  Monitor.println(on ? " ON" : " OFF");
}

// ---------------------------------------------------------------- buzzer
// Patterns are on/off durations in ms, repeated. Priority: gas > quake > water.
const uint16_t PATTERN_GAS[] = {150, 150};
const uint16_t PATTERN_QUAKE[] = {800, 200, 200, 400};
const uint16_t PATTERN_WATER[] = {300, 1700};

const uint16_t* currentPattern = nullptr;
size_t currentPatternLen = 0;
size_t patternStep = 0;
unsigned long patternStepStart = 0;
unsigned long testUntil = 0;

void buzzerWrite(bool on) {
  digitalWrite(PIN_BUZZER, on ? HIGH : LOW);
}

void selectPattern(const uint16_t* pattern, size_t len, unsigned long now) {
  if (pattern == currentPattern) return;
  currentPattern = pattern;
  currentPatternLen = len;
  patternStep = 0;
  patternStepStart = now;
}

void updateBuzzer(unsigned long now) {
  if (muteUntil != 0 && (long)(now - muteUntil) >= 0) {
    mutedAlarms = 0;
    muteUntil = 0;
  }

  if (testUntil != 0) {
    if ((long)(now - testUntil) < 0) {
      buzzerWrite(true);
      return;
    }
    testUntil = 0;
  }

  uint8_t audible = activeAlarms & ~mutedAlarms;

  if (audible & ALARM_GAS) {
    selectPattern(PATTERN_GAS, 2, now);
  } else if (audible & ALARM_QUAKE) {
    selectPattern(PATTERN_QUAKE, 4, now);
  } else if (audible & ALARM_WATER) {
    selectPattern(PATTERN_WATER, 2, now);
  } else {
    currentPattern = nullptr;
    buzzerWrite(false);
    return;
  }

  while (now - patternStepStart >= currentPattern[patternStep]) {
    patternStepStart += currentPattern[patternStep];
    patternStep = (patternStep + 1) % currentPatternLen;
  }
  // Even steps are "on", odd steps are "off".
  buzzerWrite(patternStep % 2 == 0);
}

void muteActiveAlarms(unsigned long now) {
  if (activeAlarms == 0) return;
  mutedAlarms = activeAlarms;
  muteUntil = now + MUTE_MS;
  Monitor.println("alarms muted");
}

// ---------------------------------------------------------------- mute button
bool muteLastLevel = HIGH;
unsigned long muteLastChange = 0;

void updateMuteButton(unsigned long now) {
  bool level = digitalRead(PIN_MUTE);
  if (level != muteLastLevel && now - muteLastChange > 50) {
    muteLastChange = now;
    muteLastLevel = level;
    if (level == LOW && activeAlarms != 0) {
      muteActiveAlarms(now);
      Bridge.notify("alarm_muted", String("button"));
    }
  }
}

// ---------------------------------------------------------------- gas
float gasAverage = 0;
bool gasAverageReady = false;
unsigned long gasAboveSince = 0;
unsigned long gasLastSample = 0;
unsigned long gasLastReport = 0;

void updateGas(unsigned long now) {
  if (now - gasLastSample < 100) return;
  gasLastSample = now;

  int raw = analogRead(PIN_GAS);
  if (!gasAverageReady) {
    gasAverage = raw;
    gasAverageReady = true;
  } else {
    gasAverage += 0.2f * (raw - gasAverage);  // ~0.5 s smoothing
  }

  bool warmingUp = now < GAS_WARMUP_MS;
  bool alarm = activeAlarms & ALARM_GAS;

  if (!warmingUp) {
    if (!alarm) {
      if (gasAverage >= gasAlarmRaw) {
        if (gasAboveSince == 0) gasAboveSince = now;
        if (now - gasAboveSince >= GAS_CONFIRM_MS) setAlarm(ALARM_GAS, true);
      } else {
        gasAboveSince = 0;
      }
    } else if (gasAverage <= gasClearRaw) {
      gasAboveSince = 0;
      setAlarm(ALARM_GAS, false);
    }
  }

  bool nowAlarm = activeAlarms & ALARM_GAS;
  if (now - gasLastReport >= REPORT_GAS_MS || nowAlarm != alarm) {
    gasLastReport = now;
    Bridge.notify("gas_update", (int)gasAverage, nowAlarm, warmingUp);
  }
}

// ---------------------------------------------------------------- light
unsigned long lightLastReport = 0;

void updateLight(unsigned long now) {
  if (now - lightLastReport < REPORT_LIGHT_MS) return;
  lightLastReport = now;

  // Average a few readings to smooth flicker from mains lighting.
  long sum = 0;
  for (int i = 0; i < 8; i++) sum += analogRead(PIN_LDR);
  Bridge.notify("light_update", (int)(sum / 8));
}

// ---------------------------------------------------------------- water
struct DebouncedInput {
  int pin;
  int stableLevel;
  int lastLevel;
  unsigned long lastChange;

  void read(unsigned long now) {
    int level = digitalRead(pin);
    if (level != lastLevel) {
      lastLevel = level;
      lastChange = now;
    } else if (level != stableLevel && now - lastChange >= WATER_DEBOUNCE_MS) {
      stableLevel = level;
    }
  }
};

DebouncedInput floatLow = {PIN_FLOAT_LOW, HIGH, HIGH, 0};
DebouncedInput floatHigh = {PIN_FLOAT_HIGH, HIGH, HIGH, 0};
unsigned long waterLastReport = 0;
String waterLevel = "";

void updateWater(unsigned long now) {
  floatLow.read(now);
  floatHigh.read(now);

  bool lowWet = floatLow.stableLevel == FLOAT_LOW_WET_LEVEL;
  bool highWet = floatHigh.stableLevel == FLOAT_HIGH_WET_LEVEL;

  String level;
  if (highWet) {
    level = "high";      // overflow
  } else if (!lowWet) {
    level = "low";       // tank almost empty
  } else {
    level = "normal";
  }

  bool alarm = level != "normal";
  setAlarm(ALARM_WATER, alarm);

  if (level != waterLevel || now - waterLastReport >= REPORT_WATER_MS) {
    waterLevel = level;
    waterLastReport = now;
    Bridge.notify("water_update", level, alarm);
  }
}

// ---------------------------------------------------------------- earthquake
ModulinoMovement movement;
bool movementOk = false;
unsigned long movementLastTry = 0;

float gravity = 1.0f;
float sta = 0;
float lta = 0;
int quakeCount = 0;
unsigned long quakeLastShake = 0;
float quakePeak = 0;
unsigned long quakeLastSample = 0;
unsigned long quakeLastReport = 0;
int quakeWarmupSamples = 0;

void updateQuake(unsigned long now) {
  if (!movementOk) {
    if (now - movementLastTry >= QUAKE_RETRY_MS || movementLastTry == 0) {
      movementLastTry = now;
      movementOk = movement.begin();
      Monitor.println(movementOk ? "Modulino Movement found" : "Modulino Movement missing");
      quakeWarmupSamples = 0;
    }
  } else if (now - quakeLastSample >= QUAKE_SAMPLE_MS) {
    quakeLastSample = now;

    if (movement.update() == 1) {
      float x = movement.getX();
      float y = movement.getY();
      float z = movement.getZ();
      float magnitude = sqrtf(x * x + y * y + z * z);

      if (quakeWarmupSamples < 200) {
        // Let the averages settle for 2 s after start or reconnect.
        gravity = quakeWarmupSamples == 0 ? magnitude : gravity + 0.05f * (magnitude - gravity);
        quakeWarmupSamples++;
        sta = 0;
        lta = 0.002f;
      } else {
        gravity += QUAKE_GRAVITY_ALPHA * (magnitude - gravity);
        float dynamic = fabsf(magnitude - gravity);

        sta += QUAKE_STA_ALPHA * (dynamic - sta);
        bool alarm = activeAlarms & ALARM_QUAKE;
        // Freeze the long-term average while shaking so it does not swallow the event.
        if (!alarm && quakeCount == 0) lta += QUAKE_LTA_ALPHA * (dynamic - lta);
        float ratio = sta / (lta > 0.0005f ? lta : 0.0005f);

        if (dynamic > quakePeak) quakePeak = dynamic;

        bool shaking = ratio >= QUAKE_RATIO_ON && sta >= QUAKE_MIN_STA_G;
        if (shaking) {
          quakeLastShake = now;
          if (quakeCount < QUAKE_TRIGGER_COUNT) quakeCount++;
        } else if (quakeCount > 0) {
          quakeCount--;
        }

        if (!alarm && quakeCount >= QUAKE_TRIGGER_COUNT) {
          setAlarm(ALARM_QUAKE, true);
        } else if (alarm && now - quakeLastShake >= QUAKE_HOLD_MS) {
          quakeCount = 0;
          setAlarm(ALARM_QUAKE, false);
        }
      }
    }
  }

  bool alarm = activeAlarms & ALARM_QUAKE;
  if (now - quakeLastReport >= REPORT_QUAKE_MS) {
    quakeLastReport = now;
    Bridge.notify("quake_update", quakePeak, alarm, movementOk);
    quakePeak = 0;
  }
}

// ---------------------------------------------------------------- Bridge methods
bool bridgeMuteAlarm() {
  muteActiveAlarms(millis());
  return activeAlarms != 0;
}

bool bridgeBuzzerTest(int durationMs) {
  if (durationMs <= 0 || durationMs > 5000) return false;
  testUntil = millis() + durationMs;
  return true;
}

bool bridgeSetGasThresholds(int alarmRaw, int clearRaw) {
  int maxRaw = (1 << ADC_BITS) - 1;
  if (alarmRaw <= 0 || alarmRaw > maxRaw || clearRaw <= 0 || clearRaw >= alarmRaw) {
    return false;
  }
  gasAlarmRaw = alarmRaw;
  gasClearRaw = clearRaw;
  Monitor.print("gas thresholds ");
  Monitor.print(alarmRaw);
  Monitor.print(" / ");
  Monitor.println(clearRaw);
  return true;
}

// ---------------------------------------------------------------- setup / loop
void setup() {
  pinMode(PIN_BUZZER, OUTPUT);
  buzzerWrite(false);
  pinMode(PIN_MUTE, INPUT_PULLUP);
  pinMode(PIN_FLOAT_LOW, INPUT_PULLUP);
  pinMode(PIN_FLOAT_HIGH, INPUT_PULLUP);
  analogReadResolution(ADC_BITS);

  Bridge.begin();
  Monitor.begin();

  // provide_safe runs the handlers in the loop thread, so they can touch
  // alarm state without locks.
  Bridge.provide_safe("mute_alarm", bridgeMuteAlarm);
  Bridge.provide_safe("buzzer_test", bridgeBuzzerTest);
  Bridge.provide_safe("set_gas_thresholds", bridgeSetGasThresholds);

  Modulino.begin(Wire1);

  Monitor.println("T2chCore sensor board started");
}

void loop() {
  unsigned long now = millis();

  updateMuteButton(now);
  updateGas(now);
  updateLight(now);
  updateWater(now);
  updateQuake(now);
  updateBuzzer(now);
}
