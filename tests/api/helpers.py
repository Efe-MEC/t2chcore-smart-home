"""Shared setup for the API tests: a throwaway SQLite DB and an in-memory device registry.

Run from the repo root inside the API image (it has fastapi, paho and tzdata):
    docker run --rm -v "$PWD:/src:ro" -w /src -e PYTHONPATH=/src/python \\
        t2chcore-smart-home-smart-home-app:latest python -m unittest discover -s tests/api -t .
"""

import os
import tempfile
import unittest
from unittest import mock

_db_dir = tempfile.mkdtemp(prefix="t2c-test-")
os.environ["SMART_HOME_DB"] = os.path.join(_db_dir, "test.db")
os.environ["APP_TIMEZONE"] = "Europe/Istanbul"

from api.core import database  # noqa: E402
from api.services import device_service  # noqa: E402


class ApiTestCase(unittest.TestCase):
    """Fresh database and device list per test; MQTT publishing is mocked."""

    def setUp(self):
        if os.path.exists(os.environ["SMART_HOME_DB"]):
            os.remove(os.environ["SMART_HOME_DB"])
        database.init_db()
        with device_service.devices_lock:
            device_service.devices.clear()

        self.publish = mock.patch(
            "api.services.command_service.publish_device_command",
            return_value={"topic": "x", "payload": "y"},
        ).start()
        self.addCleanup(mock.patch.stopall)

    def add_device(self, device_id, state="unknown", online=True, type="switch", room="kitchen", name=None):
        device = {
            "id": device_id,
            "name": name or device_id,
            "type": type,
            "room": room,
            "online": online,
            "state": state,
        }
        with device_service.devices_lock:
            device_service.devices[device_id] = device
        database.save_device(device)
        return device

    def events(self, kind=None):
        rows = database.list_events(200)
        return [row for row in rows if kind is None or row["kind"] == kind]

    def published(self):
        return [(call.kwargs["device_id"], call.kwargs["state"]) for call in self.publish.call_args_list]
