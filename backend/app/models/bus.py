from typing import Optional, List

from pydantic import BaseModel


class BusResult(BaseModel):

    provider: str

    operator: str

    bus_type: str

    departure: str

    arrival: str

    duration: str

    price: int

    original_price: Optional[int] = None

    seats_available: Optional[int] = None

    rating: Optional[float] = None

    review_count: Optional[int] = None

    source_url: Optional[str] = None


class BusSearchResponse(BaseModel):

    from_city: str

    to_city: str

    travel_date: str

    results: List[BusResult]

    total: int