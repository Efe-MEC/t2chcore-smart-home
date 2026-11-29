# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A local, Turkish-language smart-home dashboard for the Arduino UNO Q. The project has two runtimes that share this folder:

- **Docker Compose stack** (`docker-compose.yml`): the FastAPI dashboard/API, Mosquitto and llama-server. The API image starts `uvicorn api.app:app` directly and never uses `python/main.py`.
- **App Lab app** (`app.yaml`): `sketch/sketch.ino` runs on the MCU as the sensor and alarm board, and `python/main.py` is the **sensor gateway** and optional **voice hub**. It receives `Bridge.notify` reports and republishes them to Mosquitto using the normal MQTT contract.

### UNO Q sensor board (sketch + gateway)

- **Pins:** MQ-4 gas on A0 (through a 10k/20k divider), LDR on A1, two water leak sensors (LM393 module DO, LOW when wet) on D2/D3, buzzer transistor on D6, mute button on D7, Modulino Movement on Qwiic (`Wire1`). The schematics are in `docs/semalar/*.png` and `docs/devre-semalari.html`, which has the same drawings as inline SVG.
- **Alarm logic lives in the sketch.** The sketch decides gas, earthquake (STA/LTA) and water leak alarms (alarm type `water`) and drives the buzzer itself, so alarms work while Linux, Docker or MQTT are down. Python only forwards reports.
- **Bridge names must match on both sides.** The sketch notifies `gas_update`, `light_update`, `leak_update`, `quake_update`, `alarm_event` and `alarm_muted` (physical button only), and provides `mute_alarm`, `buzzer_test` and `set_gas_thresholds`. They are listed at the top of `sketch.ino`.
- **MQTT mapping** is in `python/sensor_gateway.py`. That file has no Arduino imports, so it can be tested on the host.
  - The devices are `gas-sensor`, `light-sensor`, `water-leak` (`DRY`/`LEAK`, either probe wet), `quake-sensor` and `alarm-buzzer`. Their rooms can be overridden with `*_ROOM` env vars.
  - On `alarm-buzzer/set`, `OFF` mutes the alarms and `ON` plays a 1 s test beep.
  - `gas-sensor/set` takes `{"alarm_raw", "clear_raw"}`.
- **Safety interlock:** in `sensor_gateway.py`, a gas or earthquake alarm sends a non-retained `{"state":"OFF"}` to every device in `SAFETY_SHUTOFF_DEVICES`. The default is `kitchen/kombi,kitchen/kitchen-plug`; set it to an empty string to disable the interlock. The command is sent when the alarm starts and again every 30 s heartbeat while it lasts. Water alarms do not trigger it.
- **Voice hub (optional):** `main.py` starts the `arduino:keyword_spotting` Brick (Edge Impulse model, USB microphone, fully offline) and publishes each keyword as `home/hallway/voice-hub/event` `{"kind":"keyword","keyword":...}`. The API maps keywords to scenes with `VOICE_SCENES`; the gateway listens for `VOICE_KEYWORDS` (default `hey_arduino`, the only label of the stock model).
  - **`app.yaml` ships with `bricks: []` on purpose.** App Lab refuses to start an app that declares `keyword_spotting` when no microphone is plugged in ("no microphone device found"), which would also stop the sensor gateway. Add the Brick only when a USB mic is connected.
  - `voice-hub` state is `LISTENING`, `NO_MIC` (Brick declared, but the mic or runner failed) or `DISABLED` (Brick not declared, detected by the `ei-keyword-spot-runner` host not resolving). A custom Turkish model is set with the Brick's `EI_KEYWORD_SPOTTING_MODEL` variable.
- **Boot:** this app is the App Lab default (`arduino-app-cli properties set default <app_path>`), so the sketch and gateway start after a power cut.
- **Gateway networking:** App Lab mounts this folder at `/app`, so the gateway reads `/app/.env` for the MQTT credentials. It reaches the host's Mosquitto via the `msgpack-rpc-router` host-gateway alias. Set `GATEWAY_MQTT_HOST`/`GATEWAY_MQTT_PORT` to change this. `MQTT_HOST` in `.env` is the Docker service name and is not usable from App Lab.
- **Compile the sketch** without touching `.cache/`:
  ```bash
  arduino-cli compile -b arduino:zephyr:unoq --profile default --build-path /tmp/t2c-build sketch
  ```
- **Run on the board:** `arduino-app-cli app start ~/ArduinoApps/t2chcore-smart-home`. It flashes the sketch and starts the gateway, and stops any other App Lab app. Then watch `app logs … --follow` and `arduino-app-cli monitor`.

## Running

```bash
docker compose up -d --build          # build and start all three services
docker compose logs -f smart-home-app # FastAPI logs
docker compose up -d --build smart-home-app # apply any Python/static change (code is COPY'd into the image; restart alone is not enough)
```

The dashboard is at `http://<board>:8082/` (host 8082 → container 8080). The OpenAPI docs are at `/docs`. To run the API outside Docker, use `uvicorn api.app:app --app-dir python`. Before you do, override the container paths in `STATIC_DIR` and `SMART_HOME_DB` and set `MQTT_HOST`, because the defaults in `api/core/config.py` point at `/app/...`.

Tests (no pytest needed, no linters or CI):

```bash
python3 tests/test_sensor_gateway.py
```

```bash
docker run --rm -v "$PWD:/src:ro" -w /src -e PYTHONPATH=/src/python t2chcore-smart-home-smart-home-app:latest python -m unittest discover -s tests/api -t .
```

The second command runs the API tests (`tests/api/`) inside the API image, which has fastapi, paho and tzdata; rebuild the image first if `requirements.txt` changed. `tests/api/helpers.py` points the DB at a temp file and mocks MQTT publishing. Run a single module with `python -m unittest tests.api.test_automations`.

The compose project is named `t2chcore-smart-home-stack` on purpose. App Lab uses the folder name `t2chcore-smart-home` as its own compose project. If the two names match, `arduino-app-cli app start` removes the stack's containers as orphans.

Compose services (`docker-compose.yml`):
- `smart-home-app`: FastAPI/uvicorn (`api.app:app`, app dir `python/`).
- `mosquitto`: MQTT broker on port 1883 that requires authentication. Its password file is `.secrets/mosquitto/passwd`, and its data lives in `data/mosquitto`.
- `llama-server`: llama.cpp OpenAI-compatible server on port 8081, internal to the network only. The binaries and model are bind-mounted from the host (`/home/arduino/llama.cpp/build/bin` and `/home/arduino/models/smart-home/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf`), so the image only provides the runtime libs.

Secrets (`MQTT_USERNAME`, `MQTT_PASSWORD`, etc.) are in `.env`, which both the app and mosquitto load. `.env`, `.secrets/` and `data/` are gitignored. The API's SQLite DB lives on the host at `data/api/smart_home.db`, mounted at `/app/data`, so it survives container rebuilds.

## Competition submission

`docs/yarisma/` holds the paste-ready Arduino Project Hub text (English, `project-hub.md`) and the maker.robotistan.com blog and e-mail (Turkish, `maker-robotistan.md`). `python3 scripts/paketle.py` builds `dist/` (gitignored) with the guide's `t2chcore_*` file names: App Lab zip, code zip, schematics, BOM `.xlsx` generated from `docs/malzeme-listesi.md`, and a bundle that also takes photos/videos from `dist/medya/`. The archives come from `git archive HEAD`, so commit before packaging; secrets can never get in.

## ESP32 nodes (`esp32/`)

Arduino sketches for the light (`isik_dugumu`), boiler (`kombi_dugumu`), smart plug (`akilli_priz`) and mmWave presence (`varlik_dugumu`, HLK-LD2410 OUT pin on GPIO25, publishes `OCCUPIED`/`EMPTY`) nodes. The first three are plain on/off relays; the boiler node only opens and closes the boiler's room-thermostat contact, with no temperature control. They share `esp32/libraries/T2chNode`, which handles Wi-Fi, MQTT (LWT on `availability`, retained JSON `state`, `set` commands), a 60 s state heartbeat and ArduinoOTA. It also has `T2chRelay` and `T2chButton`.

- Credentials go in each sketch's `secrets.h`, copied from `secrets.example.h`. These files are gitignored.
- `ROOM`, `DEVICE_ID` and the relay active level are constants at the top of each sketch.
- The board has no ESP32 core installed and no disk space for one, so these sketches cannot be compiled here. Compile with `--library esp32/libraries/T2chNode`; `esp32/README.md` has the full steps.
- Relay and button logic must keep working without Wi-Fi or MQTT. Do not block in `loop()`.
- Register each node on the dashboard as `light`, `switch` or `presence` before it first publishes. The assistant only sends commands to `light`/`switch` devices (`command_intent_service.py`), and devices that publish without being registered are auto-created as `unknown`.

## Architecture

**Imports** are rooted at `python/`, for example `from api.services.device_service import ...`.

**Device state flow**:
- `device_service` holds an in-memory `devices` dict guarded by a `threading.RLock`. The SQLite table in `core/database.py` mirrors it as write-through.
- `mqtt_service` runs paho's network thread and subscribes to `home/<room>/<device_id>/state`, `.../availability` and `.../event`. `event` carries one-off, non-retained events; only kinds whitelisted in `event_service.DEVICE_EVENTS` are logged (today: the board's physical mute button).
- Incoming messages update and persist the device. Topic room/id are authoritative, while registered `name`/`type` are preserved. Unknown devices are auto-created with type `unknown`.
- `schedule_device_broadcast()` then hands the push to the FastAPI event loop (`device_service.main_loop`, set in the lifespan) via `run_coroutine_threadsafe`. Keep this thread boundary in mind: MQTT callbacks must never `await`.
- WebSocket `/ws` sends `{"type": "devices", "devices": [...]}` on connect and on every update.

**Commands** go out on `home/<room>/<device_id>/set` with payload `{"state": "ON"|"OFF"}` at QoS 1. The API only publishes: the device's actual state comes back later through `.../state`.
- Every command goes through `command_service.send_command()`, whether it comes from the REST endpoint (`POST /api/devices/{id}/command`), the assistant or automations. Do not call `mqtt_service.publish_device_command` directly from new code.
- `send_command()` refuses ON for every device except `alarm-buzzer` while `gas-sensor` is `ALARM`.
- During a `quake-sensor` `ALARM` it refuses ON only for the devices in `SAFETY_SHUTOFF_DEVICES`. These are the same devices the gateway keeps switching off, so the two layers never fight.
- It also logs mutes and blocked commands to the event log.

**Events and automations:**
- `event_service.on_state_change`, called from `mqtt_service.on_message`, writes alarm start/end rows to the `events` table and pushes `{"type":"event"}` over the WebSocket.
- `sensor_status.py` is the one place that says which sensor states are alarms.
- `automation_service` runs every 20 s as a lifespan task. Rule kinds: `schedule` (daily at HH:MM), `dusk` (light sensor below a threshold), `presence` (ON when someone enters the device's room, OFF after the room has been empty for N minutes) and `routine` (made from a learned routine: ON on entry inside the time window, or `lead_min` before it).
- **Presence and routines:** `mqtt_service.state_listeners` (registered in the lifespan, to avoid an import cycle) calls `presence_service.on_state_change` in the MQTT thread. It logs each EMPTY→OCCUPIED change to `presence_log` and calls `engine.on_presence()` so presence rules react at once. `AutomationEngine` holds a lock because it runs in both the worker and the MQTT thread. A device counts as presence if its type is `presence` or it reports `OCCUPIED`/`EMPTY` (`sensor_status.is_presence_device`). A room with no online presence sensor is never switched off.
- `routine_service.learn_from_entries` (pure, tested) finds times of day that repeat on ≥4 days and ≥50 % of the observed days in the last 14 days; `GET /api/routines` returns them. Nothing is automated until the user converts a routine on the dashboard.
- `scene_service` (`uyanma` → all lights ON, `iyi_geceler` → all lights OFF) runs through `send_command`, so the safety rules apply. Triggered by voice keywords and by assistant phrases (`SCENE_PHRASES`).
- Times are in `APP_TIMEZONE` (default `Europe/Istanbul`, because the board runs on UTC).
- `database.get_db()` is a context manager that commits and closes; keep using `with get_db() as connection:`.

**AI assistant** (`POST /api/ai/chat` in `routers/ai.py`) tries three handlers in order, and the first non-`None` result wins:
1. `command_intent_service.handle_natural_language_command`: scene phrases first, then a rule-based Turkish intent parser. It ASCII-folds text and matches the `TYPE_ALIASES`, `ROOM_ALIASES` and `ON_/OFF_PATTERNS` tables, then publishes over MQTT. To support new phrasings or rooms, edit these tables.
2. `device_query_service.answer_device_query`: rule-based answers about the safety sensors, the light level, active alarms, which rooms are occupied, learned routines and device connectivity.
3. `ai_service.chat_with_ai`: free chat via llama-server `/v1/chat/completions`, with a Turkish `SYSTEM_PROMPT` and a device snapshot as context.

The LLM never controls devices. Only handler 1 does. Errors are mapped as follows: a `ValueError` becomes 422 and a `RuntimeError` becomes 503.

**Frontend** (`python/api/static/`) is vanilla ES modules with no build step:
- `index.html` holds all the markup; `css/app.css` holds all styles (light and dark via `prefers-color-scheme`). No external fonts or CDNs, because the panel must work on a LAN without internet.
- `devices.js` renders everything from the device list. The UNO Q devices (`gas-sensor`, `quake-sensor`, `water-leak`, `alarm-buzzer`) go to the safety section and the alarm banner, and their state strings are interpreted in `safetyStatus()`. The backend reads the same strings in `sensor_status.py`, so change both together. All other devices are grouped by room; `sensor` devices show their value, other types get an ON/OFF switch that is disabled while offline.
- The WebSocket pushes the full device list every few seconds, so cards are re-rendered often. UI state that must survive a re-render (delete confirmation, focus) is kept in module variables, not in the DOM.
- `routines.js` shows learned routines and turns one into a `routine` automation. Presence and voice-hub states get Turkish labels from `STATE_LABELS` in `devices.js`.
- `api.js` wraps `fetch`, `websocket.js` handles live updates, and `assistant.js` holds the chat UI plus browser `SpeechRecognition` voice input (that one uses the browser's cloud service; the offline path is the voice hub).
- Static files are copied into the image, so frontend changes need `docker compose up -d --build smart-home-app`.

## Conventions

- User-facing strings (API error details, UI text, AI prompts) are in **Turkish**. Keep them that way.
- Device IDs are kebab-case (e.g. `living-room-light`), and room keys match `ROOM_ALIASES` keys. `init_db()` seeds this one device when the table is empty.
