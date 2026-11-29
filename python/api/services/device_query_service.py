"""Deterministic Turkish responses for sensor and device connectivity questions."""

import unicodedata

from api.services.device_service import get_device, get_device_snapshot
from api.services.sensor_status import (
    GAS_ID,
    LIGHT_ID,
    QUAKE_ID,
    WATER_ID,
    alarm_for,
    describe,
    light_percent,
    normalized_state,
)


def _normalize(text: str) -> str:
    """Normalize Turkish text for simple intent and device-name matching."""
    text = text.lower().translate(str.maketrans({"ı": "i"}))
    text = unicodedata.normalize("NFKD", text)
    return "".join(char for char in text if not unicodedata.combining(char))


SENSOR_TOPICS = (
    (GAS_ID, ("gaz", "dogalgaz")),
    (QUAKE_ID, ("deprem", "sarsinti")),
    (WATER_ID, ("su depo", "depo", "su seviye", "tasma", "su azal")),
)
LIGHT_TERMS = ("isik seviye", "aydinlik", "karanlik", "isik sensor", "isik ne kadar", "isik yuzde")
SUMMARY_TERMS = ("alarm var", "alarm durumu", "guvenlik", "guvende", "her sey yolunda", "tehlike")


def answer_sensor_query(text: str) -> dict | None:
    """Answer questions about the UNO Q safety and light sensors."""
    sentences = []

    if any(term in text for term in SUMMARY_TERMS):
        active = []
        for device_id, _ in SENSOR_TOPICS:
            device = get_device(device_id)
            if device and device.get("online") is True:
                alarm = alarm_for(device_id, normalized_state(device))
                if alarm:
                    active.append(alarm[1])
        if active:
            sentences.append("Aktif uyarılar: " + ", ".join(active) + ".")
        else:
            sentences.append("Şu anda aktif bir alarm yok.")

    for device_id, terms in SENSOR_TOPICS:
        if any(term in text for term in terms):
            sentences.append(describe(device_id, get_device(device_id)))

    if any(term in text for term in LIGHT_TERMS):
        percent = light_percent(get_device(LIGHT_ID))
        if percent is None:
            sentences.append("Işık sensöründen veri gelmiyor.")
        else:
            feel = "karanlık" if percent < 20 else "loş" if percent < 50 else "aydınlık"
            sentences.append(f"Işık seviyesi %{percent}, ortam {feel}.")

    if not sentences:
        return None

    return {"answer": " ".join(dict.fromkeys(sentences)), "model": "sensor-status"}


def answer_device_query(message: str) -> dict | None:
    """Answer sensor and connectivity questions from the live device snapshot."""
    text = _normalize(message)

    sensor_answer = answer_sensor_query(text)
    if sensor_answer is not None:
        return sensor_answer

    status_terms = (
        "cevrimici",
        "cevrimdisi",
        "online",
        "offline",
        "bagli mi",
        "baglanti durumu",
        "baglantisi var mi",
        "hangi cihazlar",
        "cihazlarin durumu",
        "cihaz durumu",
    )

    if not any(term in text for term in status_terms):
        return None

    devices = get_device_snapshot()

    if not devices:
        return {
            "answer": "Henüz kayıtlı bir akıllı ev cihazı bulunmuyor.",
            "model": "device-status",
        }

    online_devices = [
        device for device in devices
        if device.get("online") is True
    ]
    offline_devices = [
        device for device in devices
        if device.get("online") is not True
    ]

    # If a particular device is mentioned, answer for that device.
    for device in devices:
        name = _normalize(str(device.get("name", "")))
        device_id = _normalize(str(device.get("id", "")))

        if (name and name in text) or (device_id and device_id in text):
            device_name = device.get("name", "Cihaz")

            if device.get("online") is True:
                answer = f"{device_name} şu anda çevrimiçi."
            else:
                answer = (
                    f"{device_name} şu anda çevrimdışı veya bağlantısı "
                    "doğrulanmamış."
                )

            return {"answer": answer, "model": "device-status"}

    if online_devices:
        names = ", ".join(
            str(device.get("name", "İsimsiz cihaz"))
            for device in online_devices
        )
        answer = f"Şu anda çevrimiçi olan cihazlar: {names}."
    else:
        answer = "Şu anda kayıtlı hiçbir cihaz çevrimiçi değil."

    if offline_devices:
        names = ", ".join(
            str(device.get("name", "İsimsiz cihaz"))
            for device in offline_devices
        )
        answer += f" Çevrimdışı veya bağlantısı doğrulanmamış cihazlar: {names}."

    return {"answer": answer, "model": "device-status"}
