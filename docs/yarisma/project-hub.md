# Project Hub metni (İngilizce)

Bu dosya Arduino Project Hub formuna alan alan yapıştırılacak metni içerir. Kılavuza göre Project Hub'daki her şey **İngilizce** olmalı.

Köşeli parantezli `[…]` yerler senin dolduracağın ya da ekleyeceğin şeyler: fotoğraf, video, ekip üyeleri, Robotistan bağlantıları. Yayınlamadan önce hepsini doldur ya da sil.

---

## Adım 2 · Başlık, tanıtım cümlesi, etiket

**Title**

```
T2chCore - Predictive Smart Home Assistant on Arduino UNO Q
```

**One-line description**

```
An offline smart home on the UNO Q that learns daily routines from mmWave presence radars, takes Edge Impulse voice commands and keeps gas and earthquake alarms running on the MCU.
```

**Tags:** home automation, IoT, edge AI, Arduino UNO Q, mmWave, Edge Impulse, MQTT

**Cover image:** [kapak görseli: maketin tamamı, panel ekranı yanında]

---

## Adım 3 · Ekip ve bileşenler

**Team members:** [Ad Soyad / Project Hub kullanıcı adı, …]

**Work attribution:** [Danışman hoca, destek veren kişiler. Yoksa boş bırak.]

**Devices & Components.** Gerçekten kullandığın parçaları ekle. Robotistan'da satılanlar için bağlantı **Robotistan ürün sayfası** olmalı.

| Component | Qty | Link |
|---|---|---|
| Arduino UNO Q (4 GB) | 1 | [Robotistan] |
| Arduino Modulino Movement | 1 | [Robotistan] |
| MQ-4 methane / natural gas sensor module | 1 | [Robotistan] |
| GL5528 photoresistor (LDR) | 1 | [Robotistan] |
| Rain / water detection sensor (plate + LM393 module) | 2 | [Robotistan] |
| 5 V active buzzer | 1 | [Robotistan] |
| S8050 NPN transistor | 1 | [Robotistan] |
| Push button | 3 | [Robotistan] |
| Resistors 10 kΩ ×2, 20 kΩ ×1, 1 kΩ ×1 | 4 | [Robotistan] |
| USB microphone | 1 | [Robotistan] |
| USB-C hub with power pass-through | 1 | [Robotistan] |
| ESP32 DevKitC | 4 | [Robotistan] |
| HLK-LD2410 24 GHz mmWave presence radar | 1 | [Robotistan] |
| HLK-PM01 230 V AC to 5 V DC module | 3 | [Robotistan] |
| 5 V 1-channel relay module (10 A) | 3 | [Robotistan] |
| 25 A modular contactor, 230 V coil | 1 | [Robotistan] |
| Fuse holders and fuses (1 A ×2, 16 A ×1) | 3 | [Robotistan] |
| Breadboard, jumper wires | – | [Robotistan] |

> Maketinde kullanmadığın parçaları (ör. kontaktör, kombi rölesi) listeden çıkar. Kılavuz "prototipte gerçekten kullanılmayan parçaları eklemeyin" diyor.

**Hardware & Tools:** Soldering iron, Multimeter, [3D yazıcı / lazer kesim kullandıysan ekle]

**Software & Tools:** Arduino App Lab, Arduino CLI, Arduino IDE (ESP32), Edge Impulse, Python, FastAPI, Docker, Eclipse Mosquitto, llama.cpp, SQLite, GitHub

---

## Adım 5 · Project Description

Aşağıdakini "Project Description" alanına yapıştır. Fotoğraf ve videoları işaretli yerlere ekle.

### The problem

Most smart homes are reactive: nothing happens until someone taps a button or says a command. The motion sensors they rely on are PIR sensors, which only see movement. Sit still to read a book or fall asleep and the room "empties", the lights switch off, the heating stops. Voice assistants that fix the button problem send what is said at home to a cloud server, need the internet and add delay.

There is a second gap: safety. A gas leak or an earthquake is the moment a smart home matters most, and it is also the moment Wi-Fi or a server may be down.

### Our solution

T2chCore is a smart home that runs entirely on one **Arduino UNO Q**, with no cloud:

- **It knows where people are, even when they are still.** mmWave radars (HLK-LD2410) on ESP32 nodes detect breathing-level micro-movement, so a person reading or sleeping is still "in the room".
- **It learns routines and acts on them.** Each room entry is logged. When someone enters the bedroom around 08:05 on most days, the system notices and offers to automate it: switch the light on when they walk in, or pre-heat the boiler 30 minutes before.
- **It listens offline.** An Edge Impulse keyword model runs on the UNO Q itself. Saying the wake-up keyword starts *Wake-up mode*; *Good night* switches the lights off. No audio leaves the board.
- **It guards the home on the microcontroller.** Gas (MQ-4), earthquake (accelerometer, STA/LTA) and flood (water leak) alarms are decided by the STM32 and ring a buzzer even when Linux, Docker or the network is down. During a gas or earthquake alarm the boiler and smart plug are switched off and nothing can be switched on.
- **It answers in Turkish.** A local language model (Qwen2.5-1.5B on llama.cpp) runs on the UNO Q for free chat; device control and sensor answers come from deterministic rules, so the model can never switch on a heater by mistake.

[VIDEO: 1–2 dakikalık demo. Odaya gir → ışık yanar; kitap okurken hareketsiz otur → ışık sönmez; çık → birkaç dakika sonra söner; sesli komut; gaz sensörüne çakmak gazı → buzzer ve kombi kapanır; panelde rutinler.]

### How it works

[GÖRSEL: mimari diyagram. README'deki diyagramın ekran görüntüsü]

**The UNO Q does two jobs at once:**

| Side | What runs there |
|---|---|
| **STM32U585 MCU** (Zephyr sketch) | Reads the gas sensor, LDR, two water leak sensors and the Modulino Movement accelerometer at 100 Hz. Decides gas, earthquake and flood alarms, plays buzzer patterns, handles the mute button. |
| **QRB2210 MPU** (Linux) | App Lab gateway (Router Bridge → MQTT), Edge Impulse keyword spotting, Mosquitto MQTT broker, FastAPI backend with SQLite, routine learner, automations, llama.cpp language model, web dashboard. |

The two halves talk over the **Router Bridge**: the sketch streams readings with `Bridge.notify`; Python mutes the alarm or runs a buzzer test with `Bridge.call`.

**Every device speaks one MQTT contract:** `home/<room>/<id>/state` (retained JSON), `.../availability` (online/offline, last will), `.../set` (commands) and `.../event` (one-off events). The ESP32 nodes (light, boiler, smart plug, presence radar) connect over Wi-Fi to the broker on the UNO Q.

**Earthquake detection.** The sketch removes gravity with a slow filter, then compares a short-term average of the shaking (≈0.1 s) to a long-term average (≈5 s). When the ratio stays above 4 for half a second, the alarm starts. This STA/LTA method is what seismometers use; it ignores slow tilts and single knocks.

**Routine learning.** For each room the backend looks at the last 14 days of room entries and finds times of day that repeat within ±20 minutes on at least 4 different days and on at least half of the days with data. The typical time is the median of each day's first entry. Routines that only happen Monday–Friday are marked as weekday routines.

**Presence automations.** When the radar reports someone entering, the light is switched on at once (optionally only when the light sensor says it is dark). When the room has been empty for N minutes, it is switched off. A room without a working radar is never switched off blindly.

**One guarded command path.** The dashboard, the assistant, automations, scenes and voice commands all send commands through the same function, which refuses "ON" during a gas alarm and refuses the boiler and plug during an earthquake alarm. The gateway also keeps sending "OFF" to those devices every 30 s while the alarm lasts.

### Building it

1. **Sensor board on the UNO Q.** [FOTOĞRAF] MQ-4 through a 10 k/20 k divider to A0 (the module outputs up to 5 V, the MCU pins are 3.3 V), LDR divider to A1, two water leak sensor modules (LM393, sensing plates on the floor) to D2/D3, Modulino Movement on the Qwiic connector, buzzer through an S8050 transistor on D6, mute button on D7.
2. **ESP32 relay nodes.** [FOTOĞRAF] Each node is powered from mains by an HLK-PM01 and switches a relay: light, boiler room-thermostat contact (dry contact, the boiler keeps its own control) and a smart plug through a 25 A contactor for heavy loads.
3. **Presence node.** [FOTOĞRAF] LD2410 powered from the ESP32's 5 V pin, OUT pin to GPIO25. Mounted 1–1.5 m high, facing the room.
4. **Voice hub.** [FOTOĞRAF] USB microphone on the UNO Q through a USB-C hub.
5. **Model house.** [FOTOĞRAF: maket]

### Connections

All circuit diagrams are in the Downloadable files and in the repository (`docs/semalar/`, schematics A–I).

[GÖRSEL: A–E şemaları] [GÖRSEL: F–I şemaları]

| Pin | Connection |
|---|---|
| A0 | MQ-4 analog output via 10 kΩ / 20 kΩ divider |
| A1 | LDR / 10 kΩ divider |
| D2 / D3 | Water leak sensor modules (DO, LOW when wet) |
| D6 | Buzzer driver transistor (1 kΩ base resistor) |
| D7 | Mute button to GND |
| Qwiic | Modulino Movement (LSM6DSOX) |
| ESP32 GPIO26 / 27 | Relay input / local push button |
| ESP32 GPIO25 | LD2410 OUT |

### Software

- **Sketch (`sketch/`):** non-blocking loop, alarm logic with hysteresis and a 3-minute gas sensor warm-up, buzzer patterns by priority (gas > earthquake > flood), 5-minute mute.
- **App Lab gateway (`python/main.py`):** forwards Bridge reports to MQTT, marks sensors offline after 20 s without data, runs the safety shutoff, starts keyword spotting.
- **Backend (`python/api/`):** FastAPI, SQLite, MQTT client, WebSocket push, automations engine, routine learner, scenes, event history, Turkish assistant.
- **ESP32 (`esp32/`):** shared `T2chNode` library for Wi-Fi, MQTT with last will, a 60 s state heartbeat and over-the-air updates. Relays and buttons keep working without Wi-Fi.
- **Dashboard:** vanilla JavaScript, no build step, no CDN, works offline on the LAN.

[GÖRSEL: panel ekran görüntüsü: güvenlik kartları, odalar, öğrenilen rutinler]

### Tests

- **Automated tests:** 56 backend tests (safety interlocks, presence and routine automations, routine learning, scenes, voice keywords, assistant answers) and the gateway tests all pass.
- **Hardware tests:** [Doldur: ör. "Çakmak gazıyla gaz alarmı X saniyede çaldı", "Masayı sarsınca deprem alarmı", "Hareketsiz 20 dakika oturduk, ışık sönmedi", "Wi-Fi kapalıyken duvar butonu çalıştı", "Linux yeniden başlarken buzzer çaldı".]
- **Routine learning:** [Doldur: kaç gün veri toplandı, hangi rutinler çıktı, ekran görüntüsü.]

### Result

T2chCore turns the UNO Q into a private home hub: it notices when people are in a room even if they don't move, learns when they usually arrive, reacts to offline voice commands and keeps its safety alarms on the microcontroller where they cannot be taken down by a software crash. Everything runs on one board, in one house, without the cloud.

**Next steps:** a Turkish keyword model with more commands, one presence radar per room, a backup of the routine data.

---

## Adım 6 · Code

- **ADD A LINK OR EMBED:** `https://github.com/Efe-MEC/t2chcore-smart-home` (depo herkese açık olmalı)
- **ADD ARDUINO APP (.ZIP):** `dist/t2chcore_app_lab.zip` (`python3 scripts/paketle.py` ile oluşur)

## Adım 7 · Downloadable files

`dist/` klasöründen: dokuz şema (`t2chcore_devre_semasi_a_dogalgaz_mq4.png` … `t2chcore_devre_semasi_i_esp32_varlik_ld2410.png`) ve `t2chcore_bom.xlsx`

**Documentation:** demo videosunun herkese açık bağlantısı (YouTube vb.)
