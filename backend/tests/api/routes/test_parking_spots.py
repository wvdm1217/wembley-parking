from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import UserCreate
from app import crud
from tests.utils.utils import random_email, random_lower_string
from tests.utils.user import user_authentication_headers


def create_user_headers(client: TestClient, db: Session) -> dict[str, str]:
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    crud.create_user(session=db, user_create=user_in)
    return user_authentication_headers(client=client, email=email, password=password)


def test_create_parking_spot(
    client: TestClient, db: Session
) -> None:
    headers = create_user_headers(client, db)
    data = {
        "number": 101,
        "floor": 0,
        "description": "Near elevator",
    }
    response = client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        headers=headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["number"] == data["number"]
    assert content["floor"] == data["floor"]
    assert content["description"] == data["description"]
    assert "id" in content
    assert "owner_id" in content


def test_read_parking_spot_me(
    client: TestClient, db: Session
) -> None:
    headers = create_user_headers(client, db)
    
    # 1. Try to read (should not exist)
    response = client.get(
        f"{settings.API_V1_STR}/parking-spots/me",
        headers=headers,
    )
    assert response.status_code == 404

    # 2. Create one
    data = {"number": 102, "floor": -1, "description": "Test Spot"}
    client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        headers=headers,
        json=data,
    )
    
    # 3. Read again
    response = client.get(
        f"{settings.API_V1_STR}/parking-spots/me",
        headers=headers,
    )

    assert response.status_code == 200
    content = response.json()
    assert content["number"] == 102


def test_update_parking_spot_me(
    client: TestClient, db: Session
) -> None:
    headers = create_user_headers(client, db)
    
    # Create spot first
    data = {"number": 103, "floor": 0, "description": "Original"}
    client.post(
        f"{settings.API_V1_STR}/parking-spots/",
        headers=headers,
        json=data,
    )
    
    new_description = "Updated description"
    data = {"description": new_description}
    response = client.patch(
        f"{settings.API_V1_STR}/parking-spots/me",
        headers=headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["description"] == new_description
