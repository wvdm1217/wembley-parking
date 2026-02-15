import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    ParkingSpot,
    ParkingSpotCreate,
    ParkingSpotPublic,
    ParkingSpotUpdate,
    Message,
)

router = APIRouter(prefix="/parking-spots", tags=["parking-spots"])


@router.post("/", response_model=ParkingSpotPublic)
def create_parking_spot(
    *, session: SessionDep, current_user: CurrentUser, spot_in: ParkingSpotCreate
) -> Any:
    """
    Create/Register the user's parking spot.
    """
    if current_user.parking_spot:
        raise HTTPException(
            status_code=400,
            detail="User already has a parking spot registered.",
        )
    
    spot = ParkingSpot.model_validate(spot_in, update={"owner_id": current_user.id})
    session.add(spot)
    session.commit()
    session.refresh(spot)
    return spot


@router.get("/me", response_model=ParkingSpotPublic)
def read_parking_spot_me(
    session: SessionDep, current_user: CurrentUser
) -> Any:
    """
    Retrieve details of the user's own spot.
    """
    if not current_user.parking_spot:
        raise HTTPException(
            status_code=404,
            detail="No parking spot found for the current user.",
        )
    return current_user.parking_spot


@router.patch("/me", response_model=ParkingSpotPublic)
def update_parking_spot_me(
    *, session: SessionDep, current_user: CurrentUser, spot_in: ParkingSpotUpdate
) -> Any:
    """
    Update details (floor, number, description) of the user's own spot.
    """
    if not current_user.parking_spot:
        raise HTTPException(
            status_code=404,
            detail="No parking spot found for the current user.",
        )
    
    spot_data = spot_in.model_dump(exclude_unset=True)
    current_user.parking_spot.sqlmodel_update(spot_data)
    session.add(current_user.parking_spot)
    session.commit()
    session.refresh(current_user.parking_spot)
    return current_user.parking_spot
