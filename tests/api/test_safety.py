from fastapi import HTTPException

from tests.api.helpers import ApiTestCase

from api.routers.commands import DeviceCommand, send_device_command
from api.services.command_service import CommandBlocked, send_command


class GasLockoutTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.lamp = self.add_device("living-room-light", "OFF", type="light", room="living-room")
        self.buzzer = self.add_device("alarm-buzzer", "OFF", room="hallway")
        self.gas = self.add_device("gas-sensor", "NORMAL", type="sensor")

    def set_gas(self, state):
        self.add_device("gas-sensor", state, type="sensor")

    def test_on_allowed_without_gas_alarm(self):
        send_command(self.lamp, "ON", source="panel")
        self.assertEqual(self.published(), [("living-room-light", "ON")])

    def test_on_blocked_during_gas_alarm(self):
        self.set_gas("ALARM")
        with self.assertRaises(CommandBlocked):
            send_command(self.lamp, "ON", source="panel")
        self.assertEqual(self.published(), [])
        self.assertEqual(len(self.events("command_blocked")), 1)

    def test_off_and_buzzer_still_allowed_during_gas_alarm(self):
        self.set_gas("ALARM")
        send_command(self.lamp, "OFF", source="panel")
        send_command(self.buzzer, "OFF", source="panel")
        send_command(self.buzzer, "ON", source="panel")
        self.assertEqual(
            self.published(),
            [("living-room-light", "OFF"), ("alarm-buzzer", "OFF"), ("alarm-buzzer", "ON")],
        )

    def test_muting_is_logged(self):
        send_command(self.buzzer, "OFF", source="panel")
        self.assertEqual(self.events("mute")[0]["message"], "Alarm susturuldu (panel)")

    def test_rest_endpoint_returns_409(self):
        self.set_gas("ALARM")
        with self.assertRaises(HTTPException) as ctx:
            send_device_command("living-room-light", DeviceCommand(state="on"))
        self.assertEqual(ctx.exception.status_code, 409)


class QuakeLockoutTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.kombi = self.add_device("kombi", "OFF")
        self.lamp = self.add_device("living-room-light", "OFF", type="light", room="living-room")
        self.add_device("quake-sensor", "ALARM", type="sensor", room="hallway")

    def test_shutoff_device_cannot_be_turned_on(self):
        with self.assertRaises(CommandBlocked):
            send_command(self.kombi, "ON", source="panel")
        self.assertIn("deprem", self.events("command_blocked")[0]["message"])

    def test_other_devices_and_off_still_allowed(self):
        send_command(self.lamp, "ON", source="panel")
        send_command(self.kombi, "OFF", source="panel")
        self.assertEqual(self.published(), [("living-room-light", "ON"), ("kombi", "OFF")])
