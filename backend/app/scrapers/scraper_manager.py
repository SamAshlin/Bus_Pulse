import asyncio
import os

from app.scrapers.redbus_scraper import RedBusScraper
from app.scrapers.abhibus_scraper import AbhiBusScraper
from app.scrapers.goibibo_scraper import GoibiboScraper


# Maximum time a single provider may take while streaming.
# Scrapers have their own page-level timeouts; this is a final safety net.

PROVIDER_TIMEOUT_SECONDS = float(
    os.getenv("SCRAPER_TIMEOUT_SECONDS", "300")
)


class ScraperManager:

    def __init__(self):

        # --------------------------------------------------------
        # Initialize all providers
        # --------------------------------------------------------

        self.redbus = RedBusScraper()

        self.abhibus = AbhiBusScraper()

        self.goibibo = GoibiboScraper()

    # ============================================================
    # Run scraper inside a separate thread
    #
    # Required for:
    #
    # Windows
    # Python 3.14
    # Playwright
    # Uvicorn
    #
    # Each scraper gets its own asyncio event loop.
    # ============================================================

    def _run_scraper_in_thread(
        self,
        scraper,
        from_city: str,
        to_city: str,
        travel_date: str,
    ):

        return asyncio.run(
            scraper.search(
                from_city,
                to_city,
                travel_date,
            )
        )

    # ============================================================
    # Run one scraper
    # ============================================================

    async def run_scraper(
        self,
        scraper,
        from_city: str,
        to_city: str,
        travel_date: str,
    ):

        return await asyncio.to_thread(
            self._run_scraper_in_thread,
            scraper,
            from_city,
            to_city,
            travel_date,
        )

    # ============================================================
    # Provider registry
    #
    # key            -> stable identifier used by the frontend
    # display name   -> human readable name for events / logs
    # scraper        -> scraper instance
    # ============================================================

    def get_providers(self):

        return (
            ("redbus", "RedBus", self.redbus),
            ("abhibus", "AbhiBus", self.abhibus),
            ("goibibo", "Goibibo", self.goibibo),
        )

    # ============================================================
    # Run one provider and always return a structured result.
    #
    # A provider failure is converted into an "error" result so
    # that it can never interrupt the other providers.
    # ============================================================

    async def _run_provider(
        self,
        provider_key: str,
        provider_name: str,
        scraper,
        from_city: str,
        to_city: str,
        travel_date: str,
    ):

        try:

            results = await asyncio.wait_for(
                self.run_scraper(
                    scraper,
                    from_city,
                    to_city,
                    travel_date,
                ),
                timeout=PROVIDER_TIMEOUT_SECONDS,
            )

            if not isinstance(results, list):
                results = []

            count = len(results)

            return {
                "provider": provider_key,
                "provider_name": provider_name,
                "status": "success" if count else "empty",
                "count": count,
                "results": results,
                "error": None,
            }

        except asyncio.TimeoutError:

            print(
                f"\n[Manager] {provider_name} timed out "
                f"after {PROVIDER_TIMEOUT_SECONDS:.0f}s"
            )

            return {
                "provider": provider_key,
                "provider_name": provider_name,
                "status": "error",
                "count": 0,
                "results": [],
                "error": "Provider search timed out",
            }

        except Exception as exc:

            print(
                f"\n[Manager] {provider_name} failed:"
            )

            # Internal details stay in the server log. The frontend
            # only receives a safe, provider-specific message.
            print(exc)

            # Playwright raises its own TimeoutError class, which is
            # not the built-in TimeoutError. Detect it by name so a
            # scraper timeout is still reported as a failure and never
            # confused with a successful zero-result search.
            is_timeout = (
                isinstance(exc, TimeoutError)
                or type(exc).__name__ == "TimeoutError"
            )

            return {
                "provider": provider_key,
                "provider_name": provider_name,
                "status": "error",
                "count": 0,
                "results": [],
                "error": (
                    "Provider search timed out"
                    if is_timeout
                    else "Provider search failed"
                ),
            }

    # ============================================================
    # Stream results progressively.
    #
    # All providers start concurrently. Every provider is emitted
    # exactly once, as soon as it finishes, using asyncio.as_completed.
    # The final "search_complete" event is emitted after all finish.
    # ============================================================

    async def stream_search(
        self,
        from_city: str,
        to_city: str,
        travel_date: str,
    ):

        print("\n")
        print("=" * 70)
        print("[Manager] Starting streaming bus search")
        print("=" * 70)

        print(
            f"[Manager] Route: "
            f"{from_city} -> {to_city}"
        )

        print(
            f"[Manager] Date: "
            f"{travel_date}"
        )

        providers = self.get_providers()

        provider_keys = [
            provider_key
            for provider_key, _, _ in providers
        ]

        # ========================================================
        # Start every provider concurrently
        #
        # Each task is wrapped by _run_provider(), which converts
        # a failure into a structured result. This keeps one
        # failing provider from interrupting the others.
        # ========================================================

        tasks = []

        # Everything that can yield lives inside the try block, so a
        # client disconnect at any yield (including the very first
        # one) still runs the cleanup below and cancels pending tasks.

        try:

            for provider_key, provider_name, scraper in providers:

                print(f"[Manager] Running {provider_name}...")

                tasks.append(
                    asyncio.create_task(
                        self._run_provider(
                            provider_key,
                            provider_name,
                            scraper,
                            from_city,
                            to_city,
                            travel_date,
                        )
                    )
                )

            # Let the frontend know that all providers are in progress.
            # This is a single event so the frontend can show every
            # provider as "searching" before any of them finishes.

            yield {
                "event": "provider_started",
                "data": {
                    "providers": provider_keys,
                },
            }

            total_results = 0
            providers_completed = 0
            providers_with_results = 0

            # asyncio.as_completed() yields each task as soon as it
            # finishes, so provider results are streamed in completion
            # order rather than provider order.

            for finished in asyncio.as_completed(tasks):

                outcome = await finished

                providers_completed += 1

                provider_results = outcome["results"]

                if provider_results:
                    providers_with_results += 1

                total_results += len(provider_results)

                print(
                    f"[Manager] {outcome['provider']} finished "
                    f"({outcome['status']}, "
                    f"{len(provider_results)} results)"
                )

                yield {
                    "event": "provider_result",
                    "data": {
                        "provider": outcome["provider"],
                        "status": outcome["status"],
                        "count": outcome["count"],
                        "results": provider_results,
                        "error": outcome["error"],
                    },
                }

            print("\n")
            print("=" * 70)
            print("[Manager] STREAMING SEARCH COMPLETE")
            print("=" * 70)

            print(
                f"[Manager] Total results: "
                f"{total_results}"
            )

            print("=" * 70)

            yield {
                "event": "search_complete",
                "data": {
                    "total": total_results,
                    "providers_completed": providers_completed,
                    "providers_with_results": providers_with_results,
                },
            }

        finally:

            # Client disconnected or the stream was cancelled:
            # request cancellation of any provider task that is still
            # pending. Note: cancelling the asyncio wrapper does NOT
            # forcibly stop work already running inside
            # asyncio.to_thread; each scraper still closes its browser
            # in its own finally block when its run completes.

            for task in tasks:

                if not task.done():
                    task.cancel()

    # ============================================================
    # Search all providers
    # ============================================================

    async def search(
        self,
        from_city: str,
        to_city: str,
        travel_date: str,
    ):

        print("\n")
        print("=" * 70)
        print("[Manager] Starting bus search")
        print("=" * 70)

        print(
            f"[Manager] Route: "
            f"{from_city} -> {to_city}"
        )

        print(
            f"[Manager] Date: "
            f"{travel_date}"
        )

        # ========================================================
        # Create scraper tasks
        # ========================================================

        print("\n[Manager] Running RedBus...")

        redbus_task = self.run_scraper(
            self.redbus,
            from_city,
            to_city,
            travel_date,
        )

        print("[Manager] Running AbhiBus...")

        abhibus_task = self.run_scraper(
            self.abhibus,
            from_city,
            to_city,
            travel_date,
        )

        print("[Manager] Running Goibibo...")

        goibibo_task = self.run_scraper(
            self.goibibo,
            from_city,
            to_city,
            travel_date,
        )

        # ========================================================
        # Run all three providers concurrently
        #
        # return_exceptions=True means:
        #
        # If Goibibo fails,
        # RedBus + AbhiBus can still return results.
        #
        # If AbhiBus fails,
        # RedBus + Goibibo can still return results.
        # ========================================================

        (
            redbus_results,
            abhibus_results,
            goibibo_results,
        ) = await asyncio.gather(
            redbus_task,
            abhibus_task,
            goibibo_task,
            return_exceptions=True,
        )

        # ========================================================
        # Handle RedBus failure
        # ========================================================

        if isinstance(
            redbus_results,
            Exception,
        ):

            print(
                "\n[Manager] RedBus failed:"
            )

            print(
                redbus_results
            )

            redbus_results = []

        # ========================================================
        # Handle AbhiBus failure
        # ========================================================

        if isinstance(
            abhibus_results,
            Exception,
        ):

            print(
                "\n[Manager] AbhiBus failed:"
            )

            print(
                abhibus_results
            )

            abhibus_results = []

        # ========================================================
        # Handle Goibibo failure
        # ========================================================

        if isinstance(
            goibibo_results,
            Exception,
        ):

            print(
                "\n[Manager] Goibibo failed:"
            )

            print(
                goibibo_results
            )

            goibibo_results = []

        # ========================================================
        # Combine results
        #
        # IMPORTANT:
        #
        # DO NOT deduplicate here.
        #
        # Example:
        #
        # RedBus:
        # IntrCity | 21:30 | ₹779
        #
        # AbhiBus:
        # IntrCity | 21:30 | ₹819
        #
        # Goibibo:
        # IntrCity | 21:30 | ₹799
        #
        # ALL THREE MUST REMAIN.
        # ========================================================

        all_results = (
            redbus_results
            + abhibus_results
            + goibibo_results
        )

        # ========================================================
        # Final logging
        # ========================================================

        print("\n")
        print("=" * 70)
        print("[Manager] SEARCH COMPLETE")
        print("=" * 70)

        print(
            f"[Manager] RedBus results: "
            f"{len(redbus_results)}"
        )

        print(
            f"[Manager] AbhiBus results: "
            f"{len(abhibus_results)}"
        )

        print(
            f"[Manager] Goibibo results: "
            f"{len(goibibo_results)}"
        )

        print(
            f"[Manager] Total results: "
            f"{len(all_results)}"
        )

        print("=" * 70)

        return all_results