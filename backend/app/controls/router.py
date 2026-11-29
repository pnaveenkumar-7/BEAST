from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.controls.schemas import ControlStateResponse, ControlStateUpdate
from app.controls.service import get_control_state, to_response, update_controls
from app.database.models import User
from app.database.session import get_db

router = APIRouter(prefix="/system/controls", tags=["system"])


@router.get("", response_model=ControlStateResponse)
def read_controls(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ControlStateResponse:
    return to_response(get_control_state(db))


@router.put("", response_model=ControlStateResponse)
def write_controls(
    payload: ControlStateUpdate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ControlStateResponse:
    return update_controls(
        db,
        owner.id,
        payload,
        correlation_id=request.state.correlation_id,
    )
