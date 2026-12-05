import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.scrapers.scraper_manager import ScraperManager
from app.models.bus import BusSearchResponse
from app.database.mongodb import searches_collection


router = APIRouter(
    prefix="/api/search",
    tags=["Bus Search"],
)

scraper_manager = ScraperManager()


# ================================================================
# Shared validation
# ================================================================

def validate_search_params(
    from_city: str,
    to_city: str,
    travel_date: str,
):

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


# ================================================================
# SSE + MongoDB helpers
# ================================================================

def format_sse_event(event: str, data: dict) -> str:

    payload = json.dumps(
        data,
        ensure_ascii=False,
        default=str,
    )

    return f"event: {event}\ndata: {payload}\n\n"


def log_search(
    from_city: str,
    to_city: str,
    travel_date: str,
    result_count: int,
):

    try:

        searches_collection.insert_one(
            {
                "from_city": from_city,
                "to_city": to_city,
                "travel_date": travel_date,
                "result_count": result_count,
                "created_at": datetime.utcnow(),
            }
        )

    except Exception as e:

        # MongoDB logging should not break the search
        print(
            f"[MongoDB] Failed to log search: {e}"
        )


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
    # Validate request
    # ============================================================

    validate_search_params(
        from_city,
        to_city,
        travel_date,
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

    log_search(
        from_city.strip(),
        to_city.strip(),
        travel_date,
        len(buses),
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


@router.get("/buses/stream")
async def stream_buses(
    request: Request,
    from_city: str = Query(..., alias="from"),
    to_city: str = Query(..., alias="to"),
    travel_date: str = Query(...),
):
    """
    Progressive bus search using Server-Sent Events.

    Events:
      provider_started -> {"provider_key", "provider"}
      provider_result  -> {"provider_key", "provider", "status",
                           "count", "results", "error"}
      search_complete  -> {"total", "providers_completed"}
      search_error     -> {"message"}
    """

    validate_search_params(
        from_city,
        to_city,
        travel_date,
    )

    clean_from = from_city.strip()
    clean_to = to_city.strip()

    async def event_generator():

        search_finished = False
        total_results = 0

        try:

            # Initial comment flushes headers/proxies immediately.
            yield ": connected\n\n"

            async for event in scraper_manager.stream_search(
                from_city=clean_from,
                to_city=clean_to,
                travel_date=travel_date,
            ):

                event_name = event["event"]
                event_data = event["data"]

                if event_name == "provider_result":
                    total_results += event_data.get(
                        "count", 0
                    )

                if event_name == "search_complete":
                    search_finished = True
                    total_results = event_data.get(
                        "total", total_results
                    )

                if await request.is_disconnected():
                    print(
                        "[SSE] Client disconnected, "
                        "stopping stream"
                    )
                    break

                yield format_sse_event(
                    event_name,
                    event_data,
                )

        except asyncio.CancelledError:

            # The client went away; let the manager's finally
            # block cancel pending provider tasks.
            raise

        except Exception as e:

            print(
                f"[SSE] Search stream failed: {e}"
            )

            yield format_sse_event(
                "search_error",
                {"message": "Bus search failed"},
            )

        finally:

            # Log metadata exactly once, after every provider
            # finished. Never let a MongoDB problem break the
            # stream, and never block the event loop for it.

            if search_finished:

                try:

                    await asyncio.wait_for(
                        asyncio.to_thread(
                            log_search,
                            clean_from,
                            clean_to,
                            travel_date,
                            total_results,
                        ),
                        timeout=5,
                    )

                except Exception as e:

                    print(
                        f"[MongoDB] Search logging "
                        f"did not complete: {e}"
                    )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
