import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import EmailStr
from sqlalchemy import DateTime
from sqlmodel import Field, Relationship, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(timezone.utc)


# Enums
class Floor(int, Enum):
    GROUND = 0
    BASEMENT = -1


class AvailabilityStatus(str, Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


class BookingStatus(str, Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
    phone_number: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    phone_number: str = Field(max_length=255)
    building_code: str = Field(max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)  # type: ignore
    password: str | None = Field(default=None, min_length=8, max_length=128)
    phone_number: str | None = Field(default=None, max_length=255)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)
    phone_number: str | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),  # type: ignore
    )
    
    # Relationships
    parking_spot: Optional["ParkingSpot"] = Relationship(back_populates="owner", sa_relationship_kwargs={"uselist": False})
    bookings: list["Booking"] = Relationship(back_populates="user")


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# -- Parking Spot --

class ParkingSpotBase(SQLModel):
    number: int
    floor: Floor
    description: str | None = Field(default=None, max_length=255)


class ParkingSpotCreate(ParkingSpotBase):
    pass


class ParkingSpotUpdate(SQLModel):
    number: int | None = None
    floor: Floor | None = None
    description: str | None = Field(default=None, max_length=255)


class ParkingSpot(ParkingSpotBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False, unique=True)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )
    updated_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_column_kwargs={"onupdate": get_datetime_utc},
        sa_type=DateTime(timezone=True),
    )

    # Relationships
    owner: User = Relationship(back_populates="parking_spot")
    availabilities: list["Availability"] = Relationship(back_populates="spot", cascade_delete=True)
    bookings: list["Booking"] = Relationship(back_populates="spot", cascade_delete=True)


class ParkingSpotPublic(ParkingSpotBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None
    updated_at: datetime | None


# -- Availability --

class AvailabilityBase(SQLModel):
    start_time: datetime
    end_time: datetime
    status: AvailabilityStatus = Field(default=AvailabilityStatus.ACTIVE)


class AvailabilityCreate(SQLModel):
    start_time: datetime
    end_time: datetime


class AvailabilityUpdate(SQLModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    status: AvailabilityStatus | None = None


class Availability(AvailabilityBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    spot_id: uuid.UUID = Field(foreign_key="parkingspot.id", nullable=False)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )
    updated_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_column_kwargs={"onupdate": get_datetime_utc},
        sa_type=DateTime(timezone=True),
    )

    # Relationships
    spot: ParkingSpot = Relationship(back_populates="availabilities")
    bookings: list["Booking"] = Relationship(back_populates="availability")


class AvailabilityPublic(AvailabilityBase):
    id: uuid.UUID
    spot_id: uuid.UUID
    created_at: datetime | None
    updated_at: datetime | None


class AvailabilitiesPublic(SQLModel):
    data: list[AvailabilityPublic]
    count: int


# -- Booking --

class BookingBase(SQLModel):
    start_time: datetime
    end_time: datetime
    status: BookingStatus = Field(default=BookingStatus.ACTIVE)


class BookingCreate(SQLModel):
    spot_id: uuid.UUID
    start_time: datetime
    end_time: datetime


class BookingUpdate(SQLModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    status: BookingStatus | None = None


class Booking(BookingBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", nullable=False)
    spot_id: uuid.UUID = Field(foreign_key="parkingspot.id", nullable=False)
    availability_id: uuid.UUID = Field(foreign_key="availability.id", nullable=False)
    
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )
    updated_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_column_kwargs={"onupdate": get_datetime_utc},
        sa_type=DateTime(timezone=True),
    )

    # Relationships
    user: User = Relationship(back_populates="bookings")
    spot: ParkingSpot = Relationship(back_populates="bookings")
    availability: Availability = Relationship(back_populates="bookings")


class BookingPublic(BookingBase):
    id: uuid.UUID
    user_id: uuid.UUID
    spot_id: uuid.UUID
    availability_id: uuid.UUID
    created_at: datetime | None
    updated_at: datetime | None


class BookingResponse(BookingPublic):
    other_party_email: str | None = None
    other_party_name: str | None = None
    other_party_phone: str | None = None


class BookingsPublic(SQLModel):
    data: list[BookingResponse]
    count: int

# Generic Message
class Message(SQLModel):
    message: str


# JSON payload for authentication token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
