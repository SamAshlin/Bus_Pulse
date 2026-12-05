import asyncio

from app.scrapers.redbus_scraper import RedBusScraper
from app.scrapers.abhibus_scraper import AbhiBusScraper
from app.scrapers.goibibo_scraper import GoibiboScraper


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