"""Scenes: one phrase or keyword switches several devices.

Started by the voice hub (Edge Impulse keyword on the UNO Q, see
event_service.on_device_event) or by the assistant ("uyanma modu").
Every command goes through command_service, so the safety rules apply.
"""

from api.core.config import VOICE_SCENES
from api.services.command_service import CommandBlocked, send_command
from api.services.device_service import get_device_snapshot
from api.services.event_service import record_event


# scene -> (Turkish label, device type, state)
SCENES = {
    "uyanma": ("Uyanma modu", "light", "ON"),
    "iyi_geceler": ("İyi geceler", "light", "OFF"),
}


def voice_scene_map(raw: str = VOICE_SCENES) -> dict[str, str]:
    """Parse "keyword=scene,keyword=scene"; unknown scenes are dropped."""
    mapping = {}
    for item in raw.split(","):
        keyword, _, scene = item.partition("=")
        keyword, scene = keyword.strip().lower(), scene.strip().lower()
        if keyword and scene in SCENES:
            mapping[keyword] = scene
    return mapping


def run_scene(scene: str, source: str) -> dict:
    """Send the scene's commands to every matching online device.

    Returns {"label", "sent": [names], "skipped": [names], "blocked": reason|None}.
    """
    label, device_type, state = SCENES[scene]
    sent, skipped = [], []
    blocked = None

    devices = sorted(
        (device for device in get_device_snapshot() if device.get("type") == device_type),
        key=lambda device: str(device.get("name", "")),
    )

    for device in devices:
        name = str(device.get("name") or device["id"])
        if device.get("online") is not True:
            skipped.append(name)
            continue
        try:
            send_command(device, state, source=source)
            sent.append(name)
        except CommandBlocked as exc:
            blocked = str(exc)
            break
        except RuntimeError:
            skipped.append(name)

    if blocked is None:
        detail = f"{len(sent)} cihaz" if sent else "uygun çevrimiçi cihaz yok"
        record_event("scene", f"{label} çalıştı ({source}): {detail}", "info")

    return {"scene": scene, "label": label, "sent": sent, "skipped": skipped, "blocked": blocked}


def scene_answer(result: dict) -> str:
    """One Turkish sentence about a scene run, for the assistant."""
    if result["blocked"]:
        return result["blocked"]
    parts = []
    if result["sent"]:
        action = "açma" if SCENES[result["scene"]][2] == "ON" else "kapatma"
        parts.append(f"{result['label']}: {', '.join(result['sent'])} için {action} komutu gönderildi.")
    else:
        parts.append(f"{result['label']}: komut gönderilecek çevrimiçi cihaz yok.")
    if result["skipped"]:
        parts.append(f"Çevrimdışı olduğu için atlananlar: {', '.join(result['skipped'])}.")
    return " ".join(parts)
