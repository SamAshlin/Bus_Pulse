from fastapi import APIRouter

from app.city_catalogue import get_supported_cities


router = APIRouter(
    prefix="/api/cities",
    tags=["Cities"],
)


@router.get("")
async def list_supported_cities():

    cities = get_supported_cities()

    return {
        "cities": cities,
        "total": len(cities),
    }
