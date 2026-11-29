# T2chCore – Predictive Smart Home Assistant on Arduino UNO Q

A local, offline smart home built around the **Arduino UNO Q**. It learns the household's daily routines from **mmWave presence radars**, takes **voice commands** with an Edge Impulse model running on the board, answers questions with a **local LLM**, and guards the home with **gas, earthquake and water alarms** that keep working even if Linux crashes.

Nothing leaves the house: no cloud account, no internet connection is needed. The dashboard and the assistant are in Turkish.

> Arduino UNO Q Türkiye İnovasyon Proje Yarışması · Team **T2ch Core** · Category: IoT & Home Automation (with AI)

<!-- Cover image / demo video: add the Project Hub link here once published. -->

## What it does

| Feature | How |
|---|---|
| **Presence, even when you sit still** | HLK-LD2410 24 GHz mmWave radar on an ESP32 detects breathing-level micro-movement. A PIR sensor turns the lights off on someone reading or sleeping; this does not. |
| **Learns routines** | Every room entry is logged. Times of day that repeat on at least 4 days (and half of the observed days) in the last two weeks become routines, e.g. *"Bedroom, ~08:05, weekdays"*. One click turns a routine into an automation: switch on when you walk in, or N minutes before (pre-heat the boiler). |
| **Presence automations** | Light on when someone enters (optionally only when it is dark), off after the room has been empty for N minutes. |
| **Offline voice commands** | `keyword_spotting` Brick runs an Edge Impulse model on the UNO Q with a USB microphone. Keywords start scenes: *Uyanma modu* (wake-up: lights on), *İyi geceler* (good night: lights off). |
| **Local AI assistant** | Turkish chat on the dashboard. Rule-based parsers control devices and answer sensor questions; Qwen2.5-1.5B on llama.cpp (on the UNO Q) handles free chat. The LLM never switches devices. |
| **Safety alarms on the MCU** | MQ-4 gas, STA/LTA earthquake detection with an accelerometer, two floor water leak (flood) sensors. The STM32 decides alarms and drives the buzzer itself, so alarms work with Linux, Docker or Wi-Fi down. |
| **Safety interlock** | During a gas or earthquake alarm the boiler and the smart plug are switched off and nothing can be switched on (dashboard, assistant, automations and scenes all go through one guarded command path). |
| **Dashboard** | Live state over WebSocket, safety tiles and alarm banner, rooms, learned routines, automations, event history. Works on a phone, light and dark mode, no CDN. |

## Why the UNO Q

The project uses both halves of the board for what each does best:

- **STM32U585 MCU (Zephyr sketch):** real-time sensing and the alarm decisions: gas threshold with hysteresis and a 3 min sensor warm-up, 100 Hz accelerometer sampling with a STA/LTA earthquake trigger, debounced water leak sensors, buzzer patterns, physical mute button. Independent of Linux.
- **QRB2210 MPU (Debian Linux):** the App Lab gateway (Router Bridge → MQTT), Edge Impulse keyword spotting, Mosquitto, the FastAPI backend with SQLite, routine learning and the llama.cpp language model, all in Docker.
- **Router Bridge** connects them: the sketch sends `Bridge.notify` reports, Python calls back with `Bridge.call` (mute, buzzer test, gas thresholds).

## Architecture

```mermaid
flowchart LR
  subgraph UNOQ["Arduino UNO Q"]
    subgraph MCU["STM32 MCU · sketch/"]
      S[MQ-4 · LDR · leak sensors<br/>Modulino Movement] --> A[Alarm logic<br/>+ buzzer]
    end
    subgraph MPU["Linux MPU"]
      G[App Lab gateway<br/>python/main.py]
      K[Edge Impulse<br/>keyword spotting]
      M[(Mosquitto)]
      API[FastAPI + SQLite<br/>automations · routines]
      L[llama.cpp<br/>Qwen2.5-1.5B]
    end
    A -- Router Bridge --> G
    K --> G
    G -- MQTT --> M
    M <-- MQTT --> API
    API --> L
  end
  E1[ESP32 light] <-- MQTT/Wi-Fi --> M
  E2[ESP32 boiler] <-- MQTT/Wi-Fi --> M
  E3[ESP32 smart plug] <-- MQTT/Wi-Fi --> M
  E4[ESP32 + LD2410<br/>presence] -- MQTT/Wi-Fi --> M
  B[Browser dashboard] <-- HTTP / WebSocket --> API
```

Every device speaks the same MQTT contract:

| Topic | Payload |
|---|---|
| `home/<room>/<id>/state` | retained JSON with a `"state"` key (`ON`, `OFF`, `OCCUPIED`, `EMPTY`, `ALARM`, `23%`…) |
| `home/<room>/<id>/availability` | retained `online` / `offline` (MQTT last will) |
| `home/<room>/<id>/set` | command, `{"state":"ON"}` |
| `home/<room>/<id>/event` | one-off events (mute button, voice keyword) |

## Repository

| Path | Contents |
|---|---|
| `sketch/` | UNO Q MCU sketch (alarms, buzzer, Bridge) |
| `python/main.py`, `python/sensor_gateway.py` | App Lab app: Bridge → MQTT gateway and voice hub |
| `python/api/` | FastAPI backend and the dashboard (`static/`) |
| `esp32/` | ESP32 nodes: light, boiler, smart plug, mmWave presence, shared `T2chNode` library |
| `docs/semalar/` | Circuit diagrams A–I (PNG), also in `docs/devre-semalari.html` |
| `docs/malzeme-listesi.md` | Bill of materials |
| `tests/` | Gateway tests and 56 API tests |
| `docker-compose.yml`, `docker/` | API, Mosquitto and llama-server containers |

## Hardware

Full list with quantities: [`docs/malzeme-listesi.md`](docs/malzeme-listesi.md). Circuit diagrams:

| | Circuit | | Circuit |
|---|---|---|---|
| A | [MQ-4 gas → A0](docs/semalar/A-dogalgaz-mq4.png) | F | [ESP32 light relay](docs/semalar/F-esp32-isik.png) |
| B | [LDR → A1](docs/semalar/B-isik-ldr.png) | G | [ESP32 boiler relay](docs/semalar/G-esp32-kombi.png) |
| C | [Water leak sensors → D2/D3](docs/semalar/C-su-basmasi.png) | H | [ESP32 smart plug + contactor](docs/semalar/H-esp32-akilli-priz.png) |
| D | [Modulino Movement → Qwiic](docs/semalar/D-deprem-ivmeolcer.png) | I | [ESP32 + LD2410 presence](docs/semalar/I-esp32-varlik-ld2410.png) |
| E | [Buzzer (D6) + mute button (D7)](docs/semalar/E-alarm-buzzer.png) | | |

⚠️ Schematics F–H switch 230 V mains. Build them in a fused, closed, insulated enclosure with the breaker off, or have an electrician check them. The MQ-4 is an extra warning layer, not a replacement for a certified gas detector.

## Setup

Tested with Arduino App CLI 0.14.1 on a UNO Q (4 GB).

### 1. Secrets and MQTT account

```bash
cp .env.example .env        # then edit MQTT_USERNAME / MQTT_PASSWORD
mkdir -p .secrets/mosquitto data/api data/mosquitto
```

```bash
docker run --rm -v "$PWD/.secrets/mosquitto:/m" eclipse-mosquitto:2 mosquitto_passwd -c -b /m/passwd <MQTT_USERNAME> <MQTT_PASSWORD>
```

### 2. Language model (llama.cpp on the board)

The `llama-server` container uses the host's llama.cpp build and model:

```bash
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
cd ~/llama.cpp && cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_BLAS=ON -DGGML_BLAS_VENDOR=OpenBLAS && cmake --build build -j4 --target llama-server
```

Put `Qwen2.5-1.5B-Instruct-Q4_K_M.gguf` in `~/models/smart-home/`. Different paths: edit the volumes in `docker-compose.yml`.

### 3. Docker stack (API, Mosquitto, LLM)

```bash
docker compose up -d --build
```

Dashboard: `http://<board-ip>:8082/` · API docs: `/docs`. The compose project is called `t2chcore-smart-home-stack` on purpose: it must differ from the App Lab project name, or starting the App Lab app removes these containers.

### 4. UNO Q app (sketch + gateway)

```bash
arduino-app-cli app start ~/ArduinoApps/t2chcore-smart-home
```

This flashes the sketch and starts the gateway. Make it start after a power cut:

```bash
arduino-app-cli properties set default ~/ArduinoApps/t2chcore-smart-home
```

**Voice commands:** plug a USB microphone in (through a USB-C hub with power pass-through), then add the Brick to `app.yaml` and restart the app:

```yaml
bricks:
  - arduino:keyword_spotting
```

App Lab refuses to start an app that declares this Brick without a microphone, which would also stop the alarm gateway, so `app.yaml` ships without it. The stock model knows `hey_arduino`; train Turkish keywords (e.g. `uyanma_modu`, `iyi_geceler`) on Edge Impulse, set the Brick's `EI_KEYWORD_SPOTTING_MODEL` to the `.eim` file and list the labels in `VOICE_KEYWORDS`.

### 5. ESP32 nodes

See [`esp32/README.md`](esp32/README.md): register each device on the dashboard first (light, switch or *presence*), copy `secrets.example.h` to `secrets.h`, compile with `--library esp32/libraries/T2chNode`.

## Tests

```bash
python3 tests/test_sensor_gateway.py
```

```bash
docker run --rm -v "$PWD:/src:ro" -w /src -e PYTHONPATH=/src/python t2chcore-smart-home-smart-home-app:latest python -m unittest discover -s tests/api -t .
```

The API tests cover the safety interlocks, events, automations (schedule, dusk, presence, routine), routine learning, scenes, voice keywords and the assistant.

## Design decisions

- **Alarms on the MCU, not in Python.** A gas leak must ring the buzzer even if the Linux side is rebooting.
- **SQLite instead of MongoDB.** One file on the board, no extra server using RAM next to the LLM; the presence log is small (one row per room entry, 60 days kept).
- **Own dashboard instead of Streamlit.** Live WebSocket updates, works on phones and needs no internet (no CDN).
- **UNO Q instead of a separate Nano 33 BLE Sense.** The UNO Q runs the Edge Impulse model itself through the `keyword_spotting` Brick, so the voice hub needs no second board.
- **Routines are suggested, not applied silently.** The user confirms each learned routine before it controls a device.
- **The LLM never controls devices.** Commands come only from the rule-based parser, so a model hallucination cannot switch on a heater.

## License

<!-- Choose a license before publishing (e.g. MIT). -->
