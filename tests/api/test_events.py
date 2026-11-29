from tests.api.helpers import ApiTestCase

from api.services.event_service import on_state_change


class AlarmEventTests(ApiTestCase):
    def test_gas_alarm_start_and_end(self):
        on_state_change("gas-sensor", "NORMAL", "ALARM")
        on_state_change("gas-sensor", "ALARM", "ALARM")
        on_state_change("gas-sensor", "ALARM", "NORMAL")

        events = list(reversed(self.events()))
        self.assertEqual([e["kind"] for e in events], ["alarm_start", "alarm_end"])
        self.assertEqual(events[0]["level"], "alarm")
        self.assertEqual(events[0]["message"], "Gaz algılandı")

    def test_water_low_is_a_warning_and_high_an_alarm(self):
        on_state_change("water-tank", "NORMAL", "LOW")
        on_state_change("water-tank", "LOW", "HIGH")

        levels = [e["level"] for e in reversed(self.events("alarm_start"))]
        self.assertEqual(levels, ["warning", "alarm"])

    def test_ordinary_changes_are_not_logged(self):
        on_state_change("light-sensor", "20%", "40%")
        on_state_change("gas-sensor", "WARMUP", "NORMAL")
        on_state_change("living-room-light", "OFF", "ON")
        self.assertEqual(self.events(), [])

    def test_first_report_of_an_alarm_is_logged(self):
        on_state_change("quake-sensor", None, "ALARM")
        self.assertEqual(self.events()[0]["message"], "Sarsıntı algılandı")
