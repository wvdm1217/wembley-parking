import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, List

from fastapi import APIRouter, HTTPException
from sqlmodel import select, col

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    Booking,
    BookingCreate,
    BookingPublic,
    BookingResponse,
    BookingUpdate,
    BookingStatus,
    Message,
    ParkingSpot,
    Availability,
    AvailabilityStatus,
    User,
)

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("/", response_model=BookingPublic)
def create_booking(
    *, session: SessionDep, current_user: CurrentUser, booking_in: BookingCreate
) -> Any:
    """
    Create a booking.
    """
    # 1. Basic Validation
    if booking_in.start_time >= booking_in.end_time:
        raise HTTPException(
            status_code=400,
            detail="Start time must be before end time.",
        )
    
    duration = booking_in.end_time - booking_in.start_time
    if duration < timedelta(minutes=30):
        raise HTTPException(
            status_code=400,
            detail="Minimum booking duration is 30 minutes.",
        )
    
    if booking_in.start_time.minute % 15 != 0 or booking_in.end_time.minute % 15 != 0:
        raise HTTPException(
            status_code=400,
            detail="Bookings must start and end on 15-minute intervals.",
        )

    # 2. Get Spot and Availability
    # We need to lock the Availability row to prevent race conditions
    # Postgres specific: WITH FOR UPDATE
    # But SqlModel usually works with session.exec().
    # We can use session.exec(select(...).with_for_update())
    
    spot = session.get(ParkingSpot, booking_in.spot_id)
    if not spot:
        raise HTTPException(status_code=404, detail="Parking spot not found")
        
    if spot.owner_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="You cannot book your own parking spot.",
        )
    
    # Check availability
    # Use select for update on Availability to lock it
    statement = select(Availability).where(
        Availability.spot_id == booking_in.spot_id,
        Availability.status == AvailabilityStatus.ACTIVE,
        col(Availability.start_time) <= booking_in.start_time,
        col(Availability.end_time) >= booking_in.end_time,
    ).with_for_update()
    
    availability = session.exec(statement).first()
    
    if not availability:
        raise HTTPException(
            status_code=400,
            detail="Selected time is not available.",
        )

    # Check for overlapping bookings
    existing_bookings = session.exec(
        select(Booking).where(
            Booking.spot_id == booking_in.spot_id,
            Booking.status == BookingStatus.ACTIVE,
            col(Booking.start_time) < booking_in.end_time,
            col(Booking.end_time) > booking_in.start_time,
        )
    ).all()
    
    if existing_bookings:
         raise HTTPException(
            status_code=409,
            detail="Parking spot is already booked for this time.",
        )

    # Create Booking
    booking = Booking(
        user_id=current_user.id,
        spot_id=booking_in.spot_id,
        availability_id=availability.id,
        start_time=booking_in.start_time,
        end_time=booking_in.end_time,
        status=BookingStatus.ACTIVE,
    )
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return booking


@router.get("/me", response_model=List[BookingResponse])
def read_bookings_me(
    session: SessionDep, current_user: CurrentUser
) -> Any:
    """
    List bookings made by the current user (Borrower view).
    Includes Spot Owner's contact info.
    """
    # Eager load spot and owner
    bookings = session.exec(
        select(Booking)
        .where(Booking.user_id == current_user.id)
        .order_by(Booking.start_time)
    ).all()
    
    results = []
    for booking in bookings:
        # Assuming eager load or lazy load works
        spot = booking.spot
        owner = spot.owner if spot else None
        
        # Populate response
        response = BookingResponse.model_validate(booking)
        if owner and booking.status == BookingStatus.ACTIVE:
             response.other_party_name = owner.full_name
             response.other_party_email = owner.email
             response.other_party_phone = owner.phone_number
             
        results.append(response)
        
    return results


@router.get("/incoming", response_model=List[BookingResponse])
def read_bookings_incoming(
    session: SessionDep, current_user: CurrentUser
) -> Any:
    """
    List bookings made on the user's spot (Owner view).
    Includes Borrower's contact info.
    """
    if not current_user.parking_spot:
        return []
        
    bookings = session.exec(
        select(Booking)
        .where(Booking.spot_id == current_user.parking_spot.id)
        .order_by(Booking.start_time)
    ).all()
    
    results = []
    for booking in bookings:
        borrower = booking.user
        
        response = BookingResponse.model_validate(booking)
        if borrower and booking.status == BookingStatus.ACTIVE:
            response.other_party_name = borrower.full_name
            response.other_party_email = borrower.email
            response.other_party_phone = borrower.phone_number
            
        results.append(response)

    return results


@router.patch("/{booking_id}", response_model=BookingPublic)
def update_booking(
    *, session: SessionDep, current_user: CurrentUser, booking_id: uuid.UUID, booking_in: BookingUpdate
) -> Any:
    """
    Update start/end times.
    """
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    if booking.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to update this booking")

    # Update logic with validation
    new_start = booking_in.start_time or booking.start_time
    new_end = booking_in.end_time or booking.end_time
    
    if new_start >= new_end:
        raise HTTPException(status_code=400, detail="Start time must be before end time")
    
    # Check availability again for new times
    # (Checking against original availability ID)
    availability = session.get(Availability, booking.availability_id)
    if not availability or availability.status != AvailabilityStatus.ACTIVE:
         raise HTTPException(status_code=400, detail="Availability no longer valid")

    if new_start < availability.start_time or new_end > availability.end_time:
         raise HTTPException(status_code=400, detail="New time is outside of availability window")

    # Check for overlaps (excluding self)
    existing_bookings = session.exec(
        select(Booking).where(
            Booking.spot_id == booking.spot_id,
            Booking.id != booking.id,
            Booking.status == BookingStatus.ACTIVE,
            col(Booking.start_time) < new_end,
            col(Booking.end_time) > new_start,
        )
    ).all()
    
    if existing_bookings:
         raise HTTPException(
            status_code=409,
            detail="Updated time overlaps with another booking.",
        )
        
    update_data = booking_in.model_dump(exclude_unset=True)
    booking.sqlmodel_update(update_data)
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return booking


@router.delete("/{booking_id}", response_model=Message)
def delete_booking(
    *, session: SessionDep, current_user: CurrentUser, booking_id: uuid.UUID
) -> Any:
    """
    Cancel a booking.
    """
    booking = session.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    if booking.user_id != current_user.id:
        # Also allow owner to cancel?
        # Requirements say: "Users can cancel a booking at any time." (implies borrower)
        # "Issues are to be resolved personally"
        # Let's start with borrower only.
        pass
        
    if booking.user_id != current_user.id:
         # Check if it's the owner of the spot
        spot = session.get(ParkingSpot, booking.spot_id)
        if not spot or spot.owner_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")

    booking.status = BookingStatus.CANCELLED
    session.add(booking)
    session.commit()
    return Message(message="Booking cancelled successfully")
