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

            return {
                "provider_key": provider_key,
                "provider": provider_name,
                "status": "success",
                "results": results,
                "error": None,
            }

        except asyncio.TimeoutError:

            print(
                f"\n[Manager] {provider_name} timed out "
                f"after {PROVIDER_TIMEOUT_SECONDS:.0f}s"
            )

            return {
                "provider_key": provider_key,
                "provider": provider_name,
                "status": "error",
                "results": [],
                "error": "Scraping timed out",
            }

        except Exception as exc:

            print(
                f"\n[Manager] {provider_name} failed:"
            )

            print(exc)

            return {
                "provider_key": provider_key,
                "provider": provider_name,
                "status": "error",
                "results": [],
                "error": "Scraping failed",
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

        # ========================================================
        # Start every provider concurrently
        # ========================================================

        tasks = []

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

        # Let the frontend know which providers are in progress.

        for provider_key, provider_name, _ in providers:

            yield {
                "event": "provider_started",
                "data": {
                    "provider_key": provider_key,
                    "provider": provider_name,
                },
            }

        total_results = 0
        providers_completed = 0

        try:

            for finished in asyncio.as_completed(tasks):

                outcome = await finished

                providers_completed += 1

                provider_results = outcome["results"]

                total_results += len(provider_results)

                print(
                    f"[Manager] {outcome['provider']} finished "
                    f"({outcome['status']}, "
                    f"{len(provider_results)} results)"
                )

                yield {
                    "event": "provider_result",
                    "data": {
                        "provider_key": outcome["provider_key"],
                        "provider": outcome["provider"],
                        "status": outcome["status"],
                        "count": len(provider_results),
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
                },
            }

        finally:

            # Client disconnected or the stream was cancelled:
            # stop any provider tasks that are still pending.
            # The scrapers themselves close their browsers in a
            # finally block once their work finishes.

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