from datetime import datetime
from zoneinfo import ZoneInfo

from tests.api.helpers import ApiTestCase

from api.core.database import insert_automation, list_automations
from api.services.automation_service import AutomationEngine, validate

TZ = ZoneInfo("Europe/Istanbul")


class Clock:
    def __init__(self, text):
        self.now = datetime.fromisoformat(text).replace(tzinfo=TZ)

    def __call__(self):
        return self.now

    def set(self, text):
        self.now = datetime.fromisoformat(text).replace(tzinfo=TZ)


class ScheduleTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_device("kombi", "OFF", name="Kombi")
        insert_automation("schedule", "kombi", {"time": "06:30", "state": "ON"})
        self.clock = Clock("2026-12-01T06:29:00")
        self.engine = AutomationEngine(clock=self.clock)

    def test_runs_once_at_time(self):
        self.engine.evaluate()
        self.assertEqual(self.published(), [])
        self.clock.set("2026-12-01T06:30:10")
        self.engine.evaluate()
        self.clock.set("2026-12-01T06:31:00")
        self.engine.evaluate()
        self.assertEqual(self.published(), [("kombi", "ON")])
        self.assertEqual(list_automations()[0]["last_run"], "2026-12-01")

    def test_runs_again_next_day(self):
        self.clock.set("2026-12-01T06:30:00"); self.engine.evaluate()
        self.clock.set("2026-12-02T06:30:30"); self.engine.evaluate()
        self.assertEqual(len(self.published()), 2)

    def test_late_start_within_grace_still_runs(self):
        self.clock.set("2026-12-01T06:34:00"); self.engine.evaluate()
        self.assertEqual(len(self.published()), 1)

    def test_too_late_is_skipped(self):
        self.clock.set("2026-12-01T07:00:00"); self.engine.evaluate()
        self.assertEqual(self.published(), [])

    def test_offline_device_is_logged_not_commanded(self):
        self.add_device("kombi", "OFF", online=False, name="Kombi")
        self.clock.set("2026-12-01T06:30:00"); self.engine.evaluate()
        self.assertEqual(self.published(), [])
        self.assertIn("çevrimdışı", self.events("automation_skipped")[0]["message"])

    def test_gas_alarm_blocks_schedule(self):
        self.add_device("gas-sensor", "ALARM", type="sensor")
        self.clock.set("2026-12-01T06:30:00"); self.engine.evaluate()
        self.assertEqual(self.published(), [])
        self.assertEqual(len(self.events("command_blocked")), 1)

    def test_disabled_automation_does_nothing(self):
        from api.core.database import update_automation
        update_automation(list_automations()[0]["id"], enabled=False)
        self.clock.set("2026-12-01T06:30:00"); self.engine.evaluate()
        self.assertEqual(self.published(), [])


class DuskTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_device("living-room-light", "OFF", type="light", room="living-room", name="Salon Lambası")
        insert_automation("dusk", "living-room-light", {"threshold": 20})
        self.engine = AutomationEngine(clock=Clock("2026-12-01T17:00:00"))

    def light(self, percent):
        self.add_device("light-sensor", f"{percent}%", type="sensor", room="living-room")
        self.engine.evaluate()

    def test_needs_sustained_darkness_and_fires_once(self):
        self.light(15); self.light(15)
        self.assertEqual(self.published(), [])
        self.light(15)
        self.assertEqual(self.published(), [("living-room-light", "ON")])
        self.light(10); self.light(5)
        self.assertEqual(len(self.published()), 1)

    def test_flicker_around_threshold_does_not_trigger(self):
        self.light(15); self.light(25); self.light(15); self.light(25)
        self.assertEqual(self.published(), [])

    def test_rearms_after_it_gets_bright(self):
        for _ in range(3): self.light(10)
        self.light(25)  # above threshold but within the margin: no re-arm
        for _ in range(3): self.light(10)
        self.assertEqual(len(self.published()), 1)
        self.light(40)  # clearly bright: re-armed
        for _ in range(3): self.light(10)
        self.assertEqual(len(self.published()), 2)

    def test_offline_sensor_is_ignored(self):
        self.add_device("light-sensor", "5%", type="sensor", online=False)
        for _ in range(5): self.engine.evaluate()
        self.assertEqual(self.published(), [])


class ValidationTests(ApiTestCase):
    def test_validation(self):
        self.assertEqual(validate("schedule", {"time": "07:05", "state": "off"}), {"time": "07:05", "state": "OFF"})
        self.assertEqual(validate("dusk", {"threshold": "30"}), {"threshold": 30})
        for kind, params in [
            ("schedule", {"time": "7:5", "state": "ON"}),
            ("schedule", {"time": "25:00", "state": "ON"}),
            ("schedule", {"time": "07:00", "state": "MAYBE"}),
            ("dusk", {"threshold": 0}),
            ("dusk", {"threshold": "abc"}),
            ("weekly", {}),
        ]:
            with self.assertRaises(ValueError, msg=(kind, params)):
                validate(kind, params)


class AutomationTargetTests(ApiTestCase):
    def test_buzzer_and_sensors_are_rejected(self):
        from fastapi import HTTPException
        from api.routers.automations import AutomationCreate, create_automation

        self.add_device("alarm-buzzer", "OFF", room="hallway")
        self.add_device("light-sensor", "20%", type="sensor")
        for device_id in ("alarm-buzzer", "light-sensor", "missing"):
            with self.assertRaises(HTTPException, msg=device_id):
                create_automation(AutomationCreate(kind="schedule", device_id=device_id, params={"time": "07:00", "state": "ON"}))
