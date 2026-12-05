import asyncio
import json
from contextlib import aclosing
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.scrapers.scraper_manager import ScraperManager
from app.models.bus import BusSearchResponse
from app.database.mongodb import searches_collection
from app.city_catalogue import find_city


router = APIRouter(
    prefix="/api/search",
    tags=["Bus Search"],
)

scraper_manager = ScraperManager()


# India has no daylight saving time, so a fixed +05:30 offset is
# correct when the system has no IANA timezone database (for example,
# Windows without the optional tzdata package).
try:
    INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30), name="IST")


def current_india_date() -> date:
    """Return today's date in India, independent of server timezone."""

    return datetime.now(INDIA_TIMEZONE).date()


# ================================================================
# Shared validation
# ================================================================

def validate_search_params(
    from_city: str,
    to_city: str,
    travel_date: str,
):

    try:

        parsed_travel_date = datetime.strptime(
            travel_date,
            "%Y-%m-%d",
        ).date()

    except ValueError:

        raise HTTPException(
            status_code=400,
            detail=(
                "travel_date must be in "
                "YYYY-MM-DD format"
            ),
        )

    if parsed_travel_date < current_india_date():

        raise HTTPException(
            status_code=400,
            detail="Travel date cannot be in the past",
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

    source = find_city(from_city)

    if source is None:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported source city: {from_city.strip()}. "
                "Please choose a city from the suggestions."
            ),
        )

    destination = find_city(to_city)

    if destination is None:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported destination city: {to_city.strip()}. "
                "Please choose a city from the suggestions."
            ),
        )

    if source["name"] == destination["name"]:
        raise HTTPException(
            status_code=400,
            detail=(
                "Source and destination cannot be the same city"
            ),
        )

    return source["name"], destination["name"]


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

    clean_from, clean_to = validate_search_params(
        from_city,
        to_city,
        travel_date,
    )

    # ============================================================
    # Run scrapers
    # ============================================================

    try:

        buses = await scraper_manager.search(
            from_city=clean_from,
            to_city=clean_to,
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
        clean_from,
        clean_to,
        travel_date,
        len(buses),
    )

    # ============================================================
    # Return response
    # ============================================================

    return BusSearchResponse(
        from_city=clean_from,
        to_city=clean_to,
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
      provider_started -> {"providers": ["redbus", "abhibus", "goibibo"]}
      provider_result  -> {"provider", "status", "count", "results", "error"}
      search_complete  -> {"total", "providers_completed",
                           "providers_with_results"}
      search_error     -> {"message"}
    """

    clean_from, clean_to = validate_search_params(
        from_city,
        to_city,
        travel_date,
    )

    async def event_generator():

        search_finished = False
        total_results = 0

        try:

            # Initial comment flushes headers/proxies immediately.
            yield ": connected\n\n"

            # aclosing() guarantees the manager generator is closed
            # (and its task-cancellation finally runs) when the
            # client disconnects, the stream errors, or the iterator
            # is otherwise abandoned early.
            async with aclosing(
                scraper_manager.stream_search(
                    from_city=clean_from,
                    to_city=clean_to,
                    travel_date=travel_date,
                )
            ) as event_stream:

                async for event in event_stream:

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
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
