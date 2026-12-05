from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.scrapers.scraper_manager import ScraperManager
from app.models.bus import BusSearchResponse
from app.database.mongodb import searches_collection


router = APIRouter(
    prefix="/api/search",
    tags=["Bus Search"],
)

scraper_manager = ScraperManager()


@router.get(
    "/buses",
    response_model=BusSearchResponse,
)
async def search_buses(
    from_city: str = Query(..., alias="from"),
    to_city: str = Query(..., alias="to"),
    travel_date: str = Query(...),
):

    # ============================================================
    # Validate date
    # ============================================================

    try:

        datetime.strptime(
            travel_date,
            "%Y-%m-%d",
        )

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail=(
                "travel_date must be in "
                "YYYY-MM-DD format"
            ),
        )

    # ============================================================
    # Validate cities
    # ============================================================

    if not from_city.strip():
        raise HTTPException(
            status_code=400,
            detail="Source city is required",
        )

    if not to_city.strip():
        raise HTTPException(
            status_code=400,
            detail="Destination city is required",
        )

    # ============================================================
    # Run scrapers
    # ============================================================

    try:

        buses = await scraper_manager.search(
            from_city=from_city.strip(),
            to_city=to_city.strip(),
            travel_date=travel_date,
        )

    except Exception as e:

        print(
            f"[API] Search failed: {e}"
        )

        raise HTTPException(
            status_code=500,
            detail="Bus search failed",
        )

    # ============================================================
    # Store search metadata
    # ============================================================

    try:

        searches_collection.insert_one(
            {
                "from_city": from_city.strip(),
                "to_city": to_city.strip(),
                "travel_date": travel_date,
                "result_count": len(buses),
                "created_at": datetime.utcnow(),
            }
        )

    except Exception as e:

        # MongoDB logging should not break the search
        print(
            f"[MongoDB] Failed to log search: {e}"
        )

    # ============================================================
    # Return response
    # ============================================================

    return BusSearchResponse(
        from_city=from_city.strip(),
        to_city=to_city.strip(),
        travel_date=travel_date,
        results=buses,
        total=len(buses),
    )