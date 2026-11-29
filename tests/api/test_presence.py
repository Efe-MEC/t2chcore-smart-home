"""Presence log, routine learning, presence/routine automations, scenes and voice."""

from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from tests.api.helpers import ApiTestCase

from api.core import database
from api.services import presence_service, routine_service
from api.services.automation_service import AutomationEngine, describe, validate
from api.services.event_service import on_device_event
from api.services.device_query_service import answer_device_query
from api.services.command_intent_service import handle_natural_language_command
from api.services.scene_service import voice_scene_map

TZ = ZoneInfo("Europe/Istanbul")


def at(day, hhmm):
    hour, minute = map(int, hhmm.split(":"))
    return datetime(2026, 11, day, hour, minute, tzinfo=TZ)


class RoutineLearningTests(ApiTestCase):
    def test_repeated_entry_becomes_routine(self):
        # Nov 16-22 2026 is Mon-Sun. Bedroom ~08:00 on 6 of 7 days, plus noise.
        entries = [(at(day, f"08:0{day % 5}"), "bedroom") for day in range(16, 22)]
        entries += [(at(19, "14:30"), "bedroom"), (at(22, "11:00"), "kitchen")]

        result = routine_service.learn_from_entries(entries)

        self.assertEqual(result["observed_days"], 7)
        self.assertEqual(len(result["routines"]), 1)
        routine = result["routines"][0]
        self.assertEqual(routine["room"], "bedroom")
        self.assertEqual(routine["days"], 6)
        self.assertTrue("08:00" <= routine["time"] <= "08:04")
        self.assertTrue(routine["weekdays_only"] is False)  # Saturday the 21st is in it

    def test_weekday_only_habit(self):
        entries = [(at(day, "07:10"), "kitchen") for day in (16, 17, 18, 19, 20)]
        entries += [(at(21, "10:00"), "living-room"), (at(22, "10:30"), "living-room")]
        routines = routine_service.learn_from_entries(entries)["routines"]
        kitchen = [r for r in routines if r["room"] == "kitchen"]
        self.assertEqual(len(kitchen), 1)
        self.assertTrue(kitchen[0]["weekdays_only"])

    def test_too_few_days_is_not_a_routine(self):
        entries = [(at(day, "08:00"), "bedroom") for day in (16, 17, 18)]
        self.assertEqual(routine_service.learn_from_entries(entries)["routines"], [])

    def test_presence_changes_are_logged_once_per_entry(self):
        device = self.add_device("bedroom-presence", state="EMPTY", type="presence", room="bedroom")
        with mock.patch.object(presence_service.engine, "on_presence") as on_presence:
            presence_service.on_state_change({**device, "state": "OCCUPIED"}, "EMPTY")
            presence_service.on_state_change({**device, "state": "OCCUPIED"}, "OCCUPIED")
            presence_service.on_state_change({**device, "state": "EMPTY"}, "OCCUPIED")

        rows = database.list_presence_entries("2000-01-01")
        self.assertEqual([(r["room"], r["device_id"]) for r in rows], [("bedroom", "bedroom-presence")])
        self.assertEqual([c.args for c in on_presence.call_args_list], [("bedroom", True), ("bedroom", False)])

    def test_routines_endpoint_marks_existing_automation(self):
        from api.routers.routines import get_routines

        now = datetime.now(TZ).replace(hour=12, minute=0, second=0, microsecond=0)
        for back in range(1, 7):
            moment = (now - timedelta(days=back)).replace(hour=8, minute=5)
            database.insert_presence_entry(moment.isoformat(), "bedroom", "bedroom-presence")

        self.add_device("bedroom-light", type="light", room="bedroom")
        automation = database.insert_automation(
            "routine", "bedroom-light",
            validate("routine", {"room": "bedroom", "time": "08:10"}),
        )

        result = get_routines()
        self.assertEqual(len(result["routines"]), 1)
        self.assertEqual(result["routines"][0]["automation_ids"], [automation["id"]])


class PresenceAutomationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.now = at(23, "20:00")
        self.engine = AutomationEngine(clock=lambda: self.now)
        self.sensor = self.add_device("salon-presence", state="EMPTY", type="presence", room="living-room")
        self.lamp = self.add_device("salon-lamp", state="OFF", type="light", room="living-room")

    def set_presence(self, state):
        self.add_device("salon-presence", state=state, type="presence", room="living-room")
        self.engine.on_presence("living-room", state == "OCCUPIED")

    def test_on_when_entering_off_after_empty(self):
        database.insert_automation("presence", "salon-lamp", validate("presence", {"off_after_min": 5}))

        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [("salon-lamp", "ON")])

        self.add_device("salon-lamp", state="ON", type="light", room="living-room")
        self.set_presence("EMPTY")
        self.now += timedelta(minutes=4)
        self.engine.evaluate()
        self.assertEqual(len(self.published()), 1)

        self.now += timedelta(minutes=2)
        self.engine.evaluate()
        self.engine.evaluate()
        self.assertEqual(self.published(), [("salon-lamp", "ON"), ("salon-lamp", "OFF")])

    def test_still_person_keeps_light_on(self):
        """The radar reports OCCUPIED for someone reading; nothing switches off."""
        database.insert_automation("presence", "salon-lamp", validate("presence", {"off_after_min": 1}))
        self.add_device("salon-lamp", state="ON", type="light", room="living-room")
        self.set_presence("OCCUPIED")
        self.now += timedelta(hours=2)
        self.engine.evaluate()
        self.assertEqual(self.published(), [])

    def test_no_presence_sensor_never_switches_off(self):
        database.insert_automation("presence", "salon-lamp", validate("presence", {"off_after_min": 1}))
        self.add_device("salon-presence", state="EMPTY", online=False, type="presence", room="living-room")
        self.add_device("salon-lamp", state="ON", type="light", room="living-room")
        self.now += timedelta(hours=1)
        self.engine.evaluate()
        self.assertEqual(self.published(), [])

    def test_bright_room_skips_dark_only_rule(self):
        database.insert_automation("presence", "salon-lamp", validate("presence", {"dark_threshold": 30}))
        self.add_device("light-sensor", state="70%", type="sensor", room="living-room")
        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [])

        self.set_presence("EMPTY")
        self.add_device("light-sensor", state="10%", type="sensor", room="living-room")
        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [("salon-lamp", "ON")])

    def test_presence_on_is_blocked_during_gas_alarm(self):
        database.insert_automation("presence", "salon-lamp", validate("presence", {}))
        self.add_device("gas-sensor", state="ALARM", type="sensor")
        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [])
        self.assertTrue(self.events("command_blocked"))

    def test_routine_on_entry_inside_window_once_a_day(self):
        database.insert_automation("routine", "salon-lamp", validate("routine", {"room": "living-room", "time": "20:10"}))

        self.now = at(23, "19:30")
        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [], "outside the 20 min window")

        self.set_presence("EMPTY")
        self.now = at(23, "20:05")
        self.set_presence("OCCUPIED")
        self.assertEqual(self.published(), [("salon-lamp", "ON")])

        self.set_presence("EMPTY")
        self.now = at(23, "20:15")
        self.set_presence("OCCUPIED")
        self.assertEqual(len(self.published()), 1, "only once per day")

    def test_routine_lead_switches_on_before_usual_time(self):
        self.add_device("kombi", state="OFF", type="switch", room="kitchen")
        database.insert_automation(
            "routine", "kombi",
            validate("routine", {"room": "bedroom", "time": "07:00", "lead_min": 30, "weekdays_only": True}),
        )

        self.now = at(23, "06:29")  # Monday
        self.engine.evaluate()
        self.assertEqual(self.published(), [])
        self.now = at(23, "06:31")
        self.engine.evaluate()
        self.engine.evaluate()
        self.assertEqual(self.published(), [("kombi", "ON")])

        self.publish.reset_mock()
        self.now = at(28, "06:31")  # Saturday
        self.engine.evaluate()
        self.assertEqual(self.published(), [])

    def test_validation_and_description(self):
        with self.assertRaises(ValueError):
            validate("presence", {"off_after_min": 0})
        with self.assertRaises(ValueError):
            validate("routine", {"room": "Yatak Odası", "time": "08:00"})
        text = describe({"kind": "routine", "params": validate("routine", {"room": "bedroom", "time": "08:00", "lead_min": 15})})
        self.assertIn("Yatak odası", text)
        self.assertIn("15 dk önceden", text)


class SceneAndVoiceTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_device("salon-lamp", state="OFF", type="light", room="living-room")
        self.add_device("yatak-lamp", state="OFF", type="light", room="bedroom", online=False)
        self.add_device("kombi", state="OFF", type="switch", room="kitchen")

    def test_voice_keyword_runs_scene(self):
        on_device_event("voice-hub", {"kind": "keyword", "keyword": "hey_arduino"})
        self.assertEqual(self.published(), [("salon-lamp", "ON")])
        self.assertTrue(self.events("voice"))
        self.assertIn("Uyanma modu", self.events("scene")[0]["message"])

    def test_unknown_keyword_does_nothing(self):
        on_device_event("voice-hub", {"kind": "keyword", "keyword": "drop table"})
        self.assertEqual(self.published(), [])
        self.assertEqual(self.events(), [])

    def test_scene_map_ignores_unknown_scenes(self):
        self.assertEqual(voice_scene_map("a=uyanma, b=patlat ,c=iyi_geceler"), {"a": "uyanma", "c": "iyi_geceler"})

    def test_assistant_scene_phrases(self):
        result = handle_natural_language_command("İyi geceler")
        self.assertEqual(result["action"], "scene")
        self.assertEqual(self.published(), [("salon-lamp", "OFF")])
        self.assertIn("Çevrimdışı", result["answer"])
        self.assertIsNone(handle_natural_language_command("uyanma modu nedir"))

    def test_scene_is_blocked_during_gas_alarm(self):
        self.add_device("gas-sensor", state="ALARM", type="sensor")
        result = handle_natural_language_command("uyanma modu")
        self.assertEqual(result["command"]["status"], "blocked")
        self.assertEqual(self.published(), [])

    def test_presence_and_routine_questions(self):
        self.assertIn("varlık sensörü yok", answer_device_query("Evde kimse var mı?")["answer"])
        self.add_device("salon-presence", state="OCCUPIED", type="presence", room="living-room")
        self.assertIn("Salon", answer_device_query("Evde kimse var mı?")["answer"])
        self.assertIn("Henüz varlık verisi yok", answer_device_query("Rutinlerim neler?")["answer"])


class MidnightRoutineTests(ApiTestCase):
    def test_window_and_lead_wrap_around_midnight(self):
        now = [at(23, "23:50")]
        engine = AutomationEngine(clock=lambda: now[0])
        self.add_device("hall-presence", state="OCCUPIED", type="presence", room="hallway")
        self.add_device("hall-lamp", state="OFF", type="light", room="hallway")
        self.add_device("kombi", state="OFF", type="switch", room="kitchen")
        database.insert_automation("routine", "hall-lamp", validate("routine", {"room": "hallway", "time": "00:05"}))
        database.insert_automation("routine", "kombi", validate("routine", {"room": "hallway", "time": "00:10", "lead_min": 30}))

        engine.on_presence("hallway", True)  # 23:50 is 15 min before 00:05
        now[0] = at(23, "23:41")             # 29 min before 00:10
        engine.evaluate()
        self.assertEqual(sorted(self.published()), [("hall-lamp", "ON"), ("kombi", "ON")])
