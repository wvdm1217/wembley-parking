import uuid
from datetime import datetime, timezone
from typing import Any, List

from fastapi import APIRouter, HTTPException, Query
from sqlmodel import select, col

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    Availability,
    AvailabilityCreate,
    AvailabilityPublic,
    AvailabilityUpdate,
    AvailabilityStatus,
    BookingStatus,
    Message,
    ParkingSpot,
    User,
)

router = APIRouter(prefix="/availability", tags=["availability"])


@router.post("/", response_model=AvailabilityPublic)
def create_availability(
    *, session: SessionDep, current_user: CurrentUser, availability_in: AvailabilityCreate
) -> Any:
    """
    Create a new availability window.
    """
    if not current_user.parking_spot:
        raise HTTPException(
            status_code=400,
            detail="User does not have a registered parking spot.",
        )

    # Basic validation: start < end
    if availability_in.start_time >= availability_in.end_time:
        raise HTTPException(
            status_code=400,
            detail="Start time must be before end time.",
        )
    
    # Check for overlaps with existing active availability for the same spot
    statement = select(Availability).where(
        Availability.spot_id == current_user.parking_spot.id,
        Availability.status == AvailabilityStatus.ACTIVE,
        col(Availability.start_time) < availability_in.end_time,
        col(Availability.end_time) > availability_in.start_time,
    )
    existing = session.exec(statement).first()
    if existing:
         raise HTTPException(
            status_code=400,
            detail="Availability overlaps with an existing window.",
        )

    availability = Availability.model_validate(
        availability_in, update={"spot_id": current_user.parking_spot.id}
    )
    session.add(availability)
    session.commit()
    session.refresh(availability)
    return availability


@router.get("/me", response_model=List[AvailabilityPublic])
def read_availabilities_me(
    session: SessionDep, current_user: CurrentUser
) -> Any:
    """
    List all availability windows created by the user.
    """
    if not current_user.parking_spot:
        return []
    
    statement = select(Availability).where(
        Availability.spot_id == current_user.parking_spot.id
    ).order_by(Availability.start_time)
    availabilities = session.exec(statement).all()
    return availabilities


@router.get("/search", response_model=List[AvailabilityPublic])
def search_availabilities(
    *,
    session: SessionDep,
    start_time: datetime,
    end_time: datetime,
) -> Any:
    """
    Search for available spots.
    Returns effective availability (subtracting existing bookings).
    """
    # This implementation is simplified and might need refinement for "Effective Availability" logic
    # The requirement says: "Search results must return **Effective Availability**. This means taking the raw `Availability` windows and *subtracting* any existing `Active` bookings to show only the truly free time chunks."
    
    # 1. Get all active availabilities within the range
    statement = select(Availability).where(
        Availability.status == AvailabilityStatus.ACTIVE,
        col(Availability.start_time) < end_time,
        col(Availability.end_time) > start_time,
    )
    raw_availabilities = session.exec(statement).all()
    
    effective_availabilities = []

    for av in raw_availabilities:
        # Find bookings for this availability
        # We need to subtract bookings from the availability window
        # This is a bit complex. For now, let's just return raw availabilities if they don't have overlapping bookings,
        # or split them?
        # A simpler approach for MVP might be to just filtering out fully booked slots,
        # but the requirement says "subtracting".
        
        # Let's interact with bookings.
        # We need a list of active bookings for this availability
        # Booking has availability_id? Yes.
        
        bookings = [b for b in av.bookings if b.status == BookingStatus.ACTIVE]
        bookings.sort(key=lambda x: x.start_time)
        
        # Calculate free time chunks
        current_start = max(av.start_time, start_time)
        search_end = min(av.end_time, end_time)
        
        if current_start >= search_end:
            continue

        # We need to iterate through bookings and carve out free slots
        # Bookings might be outside the search range, but inside availability range.
        
        # Simplified algorithm:
        # 1. Start with the full availability window (clamped to search range)
        # 2. Subtract each booking interval.
        
        free_slots = []
        temp_start = av.start_time # Start with the full availability
        
        if not bookings:
             # Check if it overlaps with search range
            overlap_start = max(temp_start, start_time)
            overlap_end = min(av.end_time, end_time)
            if overlap_start < overlap_end:
                 # Construct a temporary Availability object for the result
                 # Note: The search results should probably be a new model or just re-use AvailabilityPublic?
                 # Requirements say "Returns: List of available periods matching the criteria."
                 # For now reusing AvailabilityPublic but the IDs might be misleading if we split chunks.
                 # Let's populate it with the original ID but modified start/end?
                 # Or better, just return the chunks.
                 # The user app likely expects to book a specific slot.
                 # Actually, if we return modified start/end, the ID is still valid for booking if we allow partial booking.
                 
                 effective_availabilities.append(
                     AvailabilityPublic(
                         id=av.id,
                         spot_id=av.spot_id,
                         start_time=overlap_start,
                         end_time=overlap_end,
                         status=av.status,
                         created_at=av.created_at,
                         updated_at=av.updated_at
                     )
                 )
            continue

        # With bookings
        # Iterate bookings sorted by time
        available_cursor = av.start_time
        
        for booking in bookings:
            # If there is a gap between cursor and booking start
            if available_cursor < booking.start_time:
                # Add gap as free slot
                gap_start = max(available_cursor, start_time)
                gap_end = min(booking.start_time, end_time)
                if gap_start < gap_end:
                     effective_availabilities.append(
                        AvailabilityPublic(
                            id=av.id,
                            spot_id=av.spot_id,
                            start_time=gap_start,
                            end_time=gap_end,
                            status=av.status,
                            created_at=av.created_at,
                            updated_at=av.updated_at
                        )
                    )
            # Advance cursor
            available_cursor = max(available_cursor, booking.end_time)
            
        # Check for remaining time after last booking
        if available_cursor < av.end_time:
            gap_start = max(available_cursor, start_time)
            gap_end = min(av.end_time, end_time)
            if gap_start < gap_end:
                effective_availabilities.append(
                    AvailabilityPublic(
                        id=av.id,
                        spot_id=av.spot_id,
                        start_time=gap_start,
                        end_time=gap_end,
                        status=av.status,
                        created_at=av.created_at,
                        updated_at=av.updated_at
                    )
                )

    return effective_availabilities


@router.patch("/{availability_id}", response_model=AvailabilityPublic)
def update_availability(
    *, session: SessionDep, current_user: CurrentUser, availability_id: uuid.UUID, availability_in: AvailabilityUpdate
) -> Any:
    """
    Update start/end times.
    Constraint: Cannot update if it creates a conflict or if the new window excludes existing active bookings.
    """
    availability = session.get(Availability, availability_id)
    if not availability:
        raise HTTPException(status_code=404, detail="Availability not found")
    
    # Check ownership (through spot)
    spot = session.get(ParkingSpot, availability.spot_id)
    if not spot or spot.owner_id != current_user.id:
         raise HTTPException(status_code=403, detail="Not authorized to update this availability")

    # Update logic
    # Check for active bookings
    active_bookings = [b for b in availability.bookings if b.status == BookingStatus.ACTIVE]
    
    new_start = availability_in.start_time or availability.start_time
    new_end = availability_in.end_time or availability.end_time
    
    if new_start >= new_end:
        raise HTTPException(status_code=400, detail="Start time must be before end time")

    for booking in active_bookings:
        if booking.start_time < new_start or booking.end_time > new_end:
            raise HTTPException(
                status_code=400, 
                detail="Cannot update availability to exclude existing bookings."
            )

    # Check for overlaps with other availabilities of the same spot
    # (Exclude current availability from check)
    statement = select(Availability).where(
        Availability.spot_id == spot.id,
        Availability.id != availability.id,
        Availability.status == AvailabilityStatus.ACTIVE,
        col(Availability.start_time) < new_end,
        col(Availability.end_time) > new_start,
    )
    existing = session.exec(statement).first()
    if existing:
         raise HTTPException(
            status_code=400,
            detail="Availability overlaps with another existing window.",
        )

    # Apply updates
    update_data = availability_in.model_dump(exclude_unset=True)
    availability.sqlmodel_update(update_data)
    session.add(availability)
    session.commit()
    session.refresh(availability)
    return availability


@router.delete("/{availability_id}", response_model=Message)
def delete_availability(
    *, session: SessionDep, current_user: CurrentUser, availability_id: uuid.UUID
) -> Any:
    """
    Cancel an availability window (Validates no active bookings exist).
    """
    availability = session.get(Availability, availability_id)
    if not availability:
        raise HTTPException(status_code=404, detail="Availability not found")

    spot = session.get(ParkingSpot, availability.spot_id)
    if not spot or spot.owner_id != current_user.id:
         raise HTTPException(status_code=403, detail="Not authorized to delete this availability")

    # Check for active bookings
    active_bookings = [b for b in availability.bookings if b.status == BookingStatus.ACTIVE]
    if active_bookings:
        raise HTTPException(
            status_code=400, 
            detail="Cannot cancel availability with active bookings."
        )

    # Soft delete or hard delete? Requirement says "Cancel", implies status update or delete.
    # Endpoint is DELETE, so maybe hard delete or status=CANCELLED?
    # Model has AvailabilityStatus.CANCELLED.
    # Let's set status to CANCELLED.
    
    availability.status = AvailabilityStatus.CANCELLED
    session.add(availability)
    session.commit()
    return Message(message="Availability cancelled successfully")

