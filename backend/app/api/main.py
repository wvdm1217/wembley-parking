from fastapi import APIRouter

from app.api.routes import availability, bookings, login, parking_spots, private, users, utils
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(parking_spots.router)
api_router.include_router(availability.router)
api_router.include_router(bookings.router)


if settings.ENVIRONMENT == "local":
    api_router.include_router(private.router)
