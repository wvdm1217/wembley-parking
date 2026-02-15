import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import UserCreate
from tests.utils.utils import random_email, random_lower_string
from tests.utils.user import user_authentication_headers


def create_user_headers(client: TestClient, db: Session) -> dict[str, str]:
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    crud.create_user(session=db, user_create=user_in)
    return user_authentication_headers(client=client, email=email, password=password)


def test_create_booking(
    client: TestClient, db: Session
) -> None:
    # 1. Create a spot owner
    owner_headers = create_user_headers(client, db)
    
    spot_data = {"number": 301, "floor": 0, "description": "Booking Test Spot"}
    spot_res = client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        json=spot_data,
        headers=owner_headers,
    )
    assert spot_res.status_code == 200
    spot_id = spot_res.json()["id"]

    # 2. Create availability (as owner)
    # Use UTC explicitly and round to 15 mins
    now = datetime.now(timezone.utc)
    start_time = now + timedelta(days=2)
    minute = start_time.minute - (start_time.minute % 15)
    start_time = start_time.replace(minute=minute, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=4)

    av_data = {
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
    }
    av_res = client.post(
        f"{settings.API_V1_STR}/availability/",
        headers=owner_headers,
        json=av_data,
    )
    assert av_res.status_code == 200

    # 3. Create borrower
    borrower_headers = create_user_headers(client, db)
    
    # 4. Book it (as borrower)
    # Book first hour
    booking_start = start_time
    booking_end = start_time + timedelta(hours=1)
    
    booking_data = {
        "spot_id": spot_id,
        "start_time": booking_start.isoformat(),
        "end_time": booking_end.isoformat(),
    }
    
    res = client.post(
        f"{settings.API_V1_STR}/bookings/",
        headers=borrower_headers,
        json=booking_data,
    )
    assert res.status_code == 200
    booking = res.json()
    assert booking["status"] == "active"
    assert booking["spot_id"] == spot_id


def test_read_bookings_me(
    client: TestClient, db: Session
) -> None:
    # Requires existing booking setup.
    # Reuse similar logic.
    owner_headers = create_user_headers(client, db)
    spot_data = {"number": 302, "floor": 0, "description": "Me Test Spot"}
    spot_res = client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        json=spot_data,
        headers=owner_headers,
    )
    spot_id = spot_res.json()["id"]
    
    # Availability
    now = datetime.now(timezone.utc)
    start_time = now + timedelta(days=3)
    minute = start_time.minute - (start_time.minute % 15)
    start_time = start_time.replace(minute=minute, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=4)
    
    av_data = {
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
    }
    client.post(
        f"{settings.API_V1_STR}/availability/",
        headers=owner_headers,
        json=av_data,
    )
    
    # Borrower
    borrower_headers = create_user_headers(client, db)

    booking_start = start_time
    booking_end = start_time + timedelta(hours=1)
    booking_data = {
        "spot_id": spot_id,
        "start_time": booking_start.isoformat(),
        "end_time": booking_end.isoformat(),
    }
    client.post(
        f"{settings.API_V1_STR}/bookings/",
        headers=borrower_headers,
        json=booking_data,
    )
    
    # Check bookings/me as BORROWER
    res = client.get(f"{settings.API_V1_STR}/bookings/me", headers=borrower_headers)
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 1
    # Check owner email in response
    assert data[0]["other_party_email"] is not None
