# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A local, Turkish-language smart-home dashboard for the Arduino UNO Q. It lives in `~/ArduinoApps/` and has an `app.yaml`, but **it does not run as a regular App Lab app**: there are no Bricks, `python/main.py` does not call `App.run()`, and the sketch (`sketch/sketch.ino`) is an empty stub. The MCU and Router Bridge are not used. The real runtime is the Docker Compose stack.

## Running

```bash
docker compose up -d --build          # build and start all three services
docker compose logs -f smart-home-app # FastAPI logs
docker compose restart smart-home-app # pick up Python/static changes (code is COPY'd, so rebuild if deps change)
```

The dashboard is at `http://<board>:8082/` (host 8082 → container 8080). The OpenAPI docs are at `/docs`. You can also run the app outside Docker with `python python/main.py` (reads `API_HOST`/`API_PORT`). Before you do, override the container paths in `STATIC_DIR` and `SMART_HOME_DB` and set `MQTT_HOST`, because the defaults in `api/core/config.py` point at `/app/...`.

There are no tests, linters, or CI in this repo.

Compose services (`docker-compose.yml`):
- `smart-home-app`: FastAPI/uvicorn (`api.app:app`, app dir `python/`).
- `mosquitto`: MQTT broker on port 1883 that requires authentication. Its password file is `.secrets/mosquitto/passwd`, and its data lives in `data/mosquitto`.
- `llama-server`: llama.cpp OpenAI-compatible server on port 8081, internal to the network only. The binaries and model are bind-mounted from the host (`/home/arduino/llama.cpp/build/bin` and `/home/arduino/models/smart-home/Qwen2.5-1.5B-Instruct-Q4_K_M.gguf`), so the image only provides the runtime libs.

Secrets (`MQTT_USERNAME`, `MQTT_PASSWORD`, etc.) are in `.env`, which both the app and mosquitto load. `.env`, `.secrets/` and `data/` (SQLite DB `data/smart_home.db`) are gitignored.

## Architecture

**Imports** are rooted at `python/`, for example `from api.services.device_service import ...`.

**Device state flow**:
- `device_service` holds an in-memory `devices` dict guarded by a `threading.RLock`. The SQLite table in `core/database.py` mirrors it as write-through.
- `mqtt_service` runs paho's network thread and subscribes to `home/<room>/<device_id>/state` and `.../availability`.
- Incoming messages update and persist the device. Topic room/id are authoritative, while registered `name`/`type` are preserved. Unknown devices are auto-created with type `unknown`.
- `schedule_device_broadcast()` then hands the push to the FastAPI event loop (`device_service.main_loop`, set in the lifespan) via `run_coroutine_threadsafe`. Keep this thread boundary in mind: MQTT callbacks must never `await`.
- WebSocket `/ws` sends `{"type": "devices", "devices": [...]}` on connect and on every update.

**Commands** go out on `home/<room>/<device_id>/set` with payload `{"state": "ON"|"OFF"}` at QoS 1 (`mqtt_service.publish_device_command`). The REST entry point is `POST /api/devices/{id}/command`. The API only publishes: the device's actual state comes back later through `.../state`.

**AI assistant** (`POST /api/ai/chat` in `routers/ai.py`) tries three handlers in order, and the first non-`None` result wins:
1. `command_intent_service.handle_natural_language_command`: a rule-based Turkish intent parser. It ASCII-folds text and matches the `TYPE_ALIASES`, `ROOM_ALIASES` and `ON_/OFF_PATTERNS` tables, then publishes over MQTT. To support new phrasings or rooms, edit these tables.
2. `device_query_service.answer_device_query`: rule-based answers about current device state.
3. `ai_service.chat_with_ai`: free chat via llama-server `/v1/chat/completions`, with a Turkish `SYSTEM_PROMPT` and a device snapshot as context.

The LLM never controls devices. Only handler 1 does. Errors are mapped as follows: a `ValueError` becomes 422 and a `RuntimeError` becomes 503.

**Frontend** (`python/api/static/`) is vanilla ES modules with no build step:
- `index.html` loads `js/app.js`, which injects the HTML fragments from `partials/` through `html-loader.js`.
- `api.js` wraps `fetch`, `websocket.js` handles live updates, and `assistant.js` holds the chat UI plus browser `SpeechRecognition` voice input.
- CSS is split per concern under `css/`.

## Conventions

- User-facing strings (API error details, UI text, AI prompts) are in **Turkish**. Keep them that way.
- Device IDs are kebab-case (e.g. `living-room-light`), and room keys match `ROOM_ALIASES` keys. `init_db()` seeds this one device when the table is empty.
