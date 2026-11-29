from fastapi import APIRouter, Query

from api.core.database import list_events


router = APIRouter(prefix="/api/events", tags=["Events"])


@router.get("")
def get_events(limit: int = Query(default=50, ge=1, le=200)) -> dict:
    """Return the newest events first."""
    return {"events": list_events(limit)}
