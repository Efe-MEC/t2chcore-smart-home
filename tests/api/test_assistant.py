from tests.api.helpers import ApiTestCase

from api.services.command_intent_service import handle_natural_language_command
from api.services.device_query_service import answer_device_query


class CommandRoutingTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_device("kombi", "OFF", name="Kombi")
        self.add_device("kitchen-plug", "OFF", name="Mutfak Prizi")
        self.add_device("living-room-light", "OFF", type="light", room="living-room", name="Salon Lambası")
        self.add_device("gas-sensor", "NORMAL", type="sensor")

    def status(self, message):
        return handle_natural_language_command(message)["command"]["status"]

    def test_boiler_and_plug_are_found(self):
        self.assertEqual(self.status("kombiyi aç"), "sent")
        self.assertEqual(self.status("mutfak prizini kapat"), "sent")
        self.assertEqual(self.status("salon lambasını aç"), "sent")
        self.assertEqual(
            self.published(),
            [("kombi", "ON"), ("kitchen-plug", "OFF"), ("living-room-light", "ON")],
        )

    def test_offline_device_gets_no_command(self):
        self.add_device("kombi", "OFF", online=False, name="Kombi")
        self.assertEqual(self.status("kombiyi aç"), "offline")
        self.assertEqual(self.published(), [])

    def test_gas_alarm_blocks_assistant(self):
        self.add_device("gas-sensor", "ALARM", type="sensor")
        self.assertEqual(self.status("kombiyi aç"), "blocked")
        self.assertEqual(self.published(), [])


class SensorQuestionTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.add_device("gas-sensor", "NORMAL", type="sensor")
        self.add_device("water-leak", "LEAK", type="sensor", room="bathroom")
        self.add_device("quake-sensor", "NO_SENSOR", type="sensor", online=False, room="hallway")
        self.add_device("light-sensor", "23%", type="sensor", room="living-room")

    def answer(self, message):
        return answer_device_query(message)["answer"]

    def test_gas(self):
        self.assertIn("Gaz algılanmadı", self.answer("Gaz durumu ne?"))

    def test_water(self):
        self.assertIn("SU BASMASI", self.answer("Banyoda su sızıntısı var mı?"))

    def test_quake_without_sensor(self):
        self.assertIn("takılı değil", self.answer("Deprem sensörü çalışıyor mu?"))

    def test_light_level(self):
        self.assertIn("%23", self.answer("Ne kadar aydınlık?"))

    def test_alarm_summary(self):
        self.assertIn("Su basması algılandı", self.answer("Alarm var mı?"))

    def test_connectivity_question_still_works(self):
        self.assertIn("çevrimiçi", self.answer("Hangi cihazlar çevrimiçi?"))

    def test_unrelated_message_falls_through(self):
        self.assertIsNone(answer_device_query("Nasılsın?"))
