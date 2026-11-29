from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from api.core.database import (
    delete_automation,
    insert_automation,
    list_automations,
    update_automation,
)
from api.services.automation_service import KINDS, describe, validate
from api.services.device_service import get_device
from api.services.sensor_status import BUZZER_ID


router = APIRouter(prefix="/api/automations", tags=["Automations"])

CONTROLLABLE_TYPES = {"light", "switch"}


class AutomationCreate(BaseModel):
    kind: str
    device_id: str
    params: dict = Field(default_factory=dict)


class AutomationUpdate(BaseModel):
    enabled: bool


def _with_description(automation: dict) -> dict:
    return {**automation, "description": describe(automation)}


@router.get("")
def get_automations() -> dict:
    return {"automations": [_with_description(item) for item in list_automations()]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_automation(payload: AutomationCreate) -> dict:
    kind = payload.kind.strip().lower()
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail="Bilinmeyen otomasyon türü.")

    device = get_device(payload.device_id.strip())
    if device is None:
        raise HTTPException(status_code=404, detail="Cihaz bulunamadı.")
    if device["id"] == BUZZER_ID:
        raise HTTPException(status_code=400, detail="Alarm buzzer'ı için otomasyon kurulamaz.")
    if device.get("type") not in CONTROLLABLE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Otomasyon yalnızca aydınlatma ve anahtar/priz türündeki cihazlar için kurulabilir.",
        )

    try:
        params = validate(kind, payload.params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    automation = insert_automation(kind, device["id"], params)
    return {"status": "created", "automation": _with_description(automation)}


@router.patch("/{automation_id}")
def set_automation_enabled(automation_id: int, payload: AutomationUpdate) -> dict:
    automation = update_automation(automation_id, enabled=payload.enabled)
    if automation is None:
        raise HTTPException(status_code=404, detail="Otomasyon bulunamadı.")
    return {"status": "updated", "automation": _with_description(automation)}


@router.delete("/{automation_id}")
def remove_automation(automation_id: int) -> dict:
    if not delete_automation(automation_id):
        raise HTTPException(status_code=404, detail="Otomasyon bulunamadı.")
    return {"status": "deleted", "id": automation_id}
