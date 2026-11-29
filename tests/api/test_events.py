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

    def test_water_leak_is_an_alarm(self):
        on_state_change("water-leak", "DRY", "LEAK")
        on_state_change("water-leak", "LEAK", "DRY")

        events = list(reversed(self.events()))
        self.assertEqual([(e["kind"], e["level"]) for e in events], [("alarm_start", "alarm"), ("alarm_end", "info")])
        self.assertEqual(events[0]["message"], "Su basması algılandı")

    def test_ordinary_changes_are_not_logged(self):
        on_state_change("light-sensor", "20%", "40%")
        on_state_change("gas-sensor", "WARMUP", "NORMAL")
        on_state_change("living-room-light", "OFF", "ON")
        self.assertEqual(self.events(), [])

    def test_first_report_of_an_alarm_is_logged(self):
        on_state_change("quake-sensor", None, "ALARM")
        self.assertEqual(self.events()[0]["message"], "Sarsıntı algılandı")


class DeviceEventTopicTests(ApiTestCase):
    """home/<room>/<id>/event messages arriving through the MQTT callback."""

    def deliver(self, topic, payload):
        from types import SimpleNamespace
        from api.services.mqtt_service import on_message
        on_message(None, None, SimpleNamespace(topic=topic, payload=payload.encode()))

    def test_board_mute_button_is_logged(self):
        self.deliver("home/hallway/alarm-buzzer/event", '{"kind": "mute", "source": "button"}')
        self.assertEqual(self.events("mute")[0]["message"], "Alarm susturuldu (kart butonu)")

    def test_unknown_or_bad_events_are_ignored(self):
        self.deliver("home/hallway/alarm-buzzer/event", '{"kind": "reboot"}')
        self.deliver("home/kitchen/kombi/event", '{"kind": "mute"}')
        self.deliver("home/hallway/alarm-buzzer/event", "not json")
        self.assertEqual(self.events(), [])
