from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import Availability, AvailabilityCreate


def test_create_availability(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    # Ensure parking spot exists
    # Reuse parking spot logic or create one if needed
    spot_data = {"number": 201, "floor": 0, "description": "Availability Test Spot"}
    client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        json=spot_data,
        headers=superuser_token_headers,
    )
    
    start_time = datetime.now(timezone.utc) + timedelta(days=1)
    # Align to 15 mins?
    minute = start_time.minute - (start_time.minute % 15)
    start_time = start_time.replace(minute=minute, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=2)

    data = {
        "start_time": start_time.isoformat(),
        "end_time": end_time.isoformat(),
    }
    
    response = client.post(
        f"{settings.API_V1_STR}/availability/",
        headers=superuser_token_headers,
        json=data,
    )
    
    assert response.status_code == 200
    content = response.json()
    assert content["start_time"] is not None
    assert content["end_time"] is not None
    assert content["id"] is not None


def test_read_availabilities_me(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/availability/me",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert isinstance(content, list)
    # Should at least contain the one created above if run sequentially
