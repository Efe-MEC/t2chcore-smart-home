from fastapi import APIRouter

from api.core.database import list_automations
from api.services.routine_service import learn_routines


router = APIRouter(prefix="/api/routines", tags=["Routines"])


def _minutes(hhmm: str) -> int:
    hour, minute = map(int, hhmm.split(":"))
    return hour * 60 + minute


def _matching_automations(routine: dict, automations: list[dict]) -> list[int]:
    """IDs of routine automations already made from (about) this routine."""
    result = []
    for automation in automations:
        if automation["kind"] != "routine":
            continue
        params = automation["params"]
        if params.get("room") != routine["room"]:
            continue
        if abs(_minutes(params["time"]) - _minutes(routine["time"])) <= routine["window_min"]:
            result.append(automation["id"])
    return result


@router.get("")
def get_routines() -> dict:
    """Routines learned from the last weeks of presence data."""
    learned = learn_routines()
    automations = list_automations()
    for routine in learned["routines"]:
        routine["automation_ids"] = _matching_automations(routine, automations)
    return learned
