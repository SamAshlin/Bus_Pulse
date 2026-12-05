"""Mocked tests for progressive (SSE) bus search.

Run from the backend directory:

    python -m unittest discover -s tests -v

The scrapers are replaced with in-memory fakes, so these tests never
launch a browser or contact a live travel site.
"""

import asyncio
import unittest

from app.scrapers.scraper_manager import ScraperManager


def make_bus(provider, operator, price):
    return {
        "provider": provider,
        "operator": operator,
        "bus_type": "AC Seater",
        "departure": "08:00",
        "arrival": "14:00",
        "duration": "6h",
        "price": price,
        "original_price": None,
        "seats_available": 10,
        "rating": 4.2,
        "review_count": 100,
        "source_url": "",
    }


class FakeScraper:
    def __init__(self, name, delay, results=None, error=False, exc=None):
        self.name = name
        self.delay = delay
        self.results = results or []
        self.error = error
        self.exc = exc

    async def search(self, from_city, to_city, travel_date):
        await asyncio.sleep(self.delay)

        if self.exc is not None:
            raise self.exc

        if self.error:
            raise RuntimeError(f"{self.name} internal failure detail")

        return list(self.results)


async def collect(manager):
    events = []

    async for event in manager.stream_search(
        "Chennai", "Coimbatore", "2026-12-05"
    ):
        events.append(event)

    return events


class StreamingSearchTests(unittest.IsolatedAsyncioTestCase):
    def build_manager(self, redbus, abhibus, goibibo):
        manager = ScraperManager()
        manager.redbus = redbus
        manager.abhibus = abhibus
        manager.goibibo = goibibo
        return manager

    async def test_results_stream_in_completion_order(self):
        manager = self.build_manager(
            FakeScraper(
                "redbus",
                0.05,
                [make_bus("redbus", "Red One", 500)],
            ),
            FakeScraper(
                "abhibus",
                0.35,
                [make_bus("abhibus", "Abhi One", 600)],
            ),
            FakeScraper(
                "goibibo",
                0.20,
                [make_bus("goibibo", "Go One", 700)],
            ),
        )

        events = await collect(manager)

        started = [e for e in events if e["event"] == "provider_started"]
        results = [e for e in events if e["event"] == "provider_result"]
        complete = [e for e in events if e["event"] == "search_complete"]

        self.assertEqual(len(started), 1)
        self.assertEqual(
            started[0]["data"]["providers"],
            ["redbus", "abhibus", "goibibo"],
        )
        self.assertEqual(
            [e["data"]["provider"] for e in results],
            ["redbus", "goibibo", "abhibus"],
        )
        self.assertEqual(
            [e["data"]["count"] for e in results],
            [1, 1, 1],
        )
        self.assertEqual(
            complete,
            [
                {
                    "event": "search_complete",
                    "data": {
                        "total": 3,
                        "providers_completed": 3,
                        "providers_with_results": 3,
                    },
                }
            ],
        )

    async def test_zero_result_provider_still_completes(self):
        manager = self.build_manager(
            FakeScraper(
                "redbus",
                0.05,
                [make_bus("redbus", "Red One", 500)],
            ),
            FakeScraper("abhibus", 0.10, []),
            FakeScraper("goibibo", 0.15, []),
        )

        events = await collect(manager)
        results = {
            e["data"]["provider"]: e["data"]
            for e in events
            if e["event"] == "provider_result"
        }

        self.assertEqual(results["abhibus"]["status"], "empty")
        self.assertEqual(results["abhibus"]["count"], 0)
        self.assertEqual(results["abhibus"]["results"], [])
        self.assertIsNone(results["abhibus"]["error"])

        complete = [e for e in events if e["event"] == "search_complete"][0]
        self.assertEqual(complete["data"]["total"], 1)
        self.assertEqual(complete["data"]["providers_completed"], 3)
        self.assertEqual(complete["data"]["providers_with_results"], 1)

    async def test_provider_failure_is_isolated(self):
        manager = self.build_manager(
            FakeScraper(
                "redbus",
                0.05,
                [make_bus("redbus", "Red One", 500)],
            ),
            FakeScraper("abhibus", 0.10, error=True),
            FakeScraper(
                "goibibo",
                0.15,
                [make_bus("goibibo", "Go One", 700)],
            ),
        )

        events = await collect(manager)
        results = {
            e["data"]["provider"]: e["data"]
            for e in events
            if e["event"] == "provider_result"
        }

        self.assertEqual(results["abhibus"]["status"], "error")
        self.assertEqual(results["abhibus"]["count"], 0)
        self.assertEqual(results["abhibus"]["results"], [])
        self.assertNotIn("internal failure detail", results["abhibus"]["error"])
        self.assertEqual(results["redbus"]["count"], 1)
        self.assertEqual(results["goibibo"]["count"], 1)

        complete = [e for e in events if e["event"] == "search_complete"][0]
        self.assertEqual(complete["data"]["total"], 2)
        self.assertEqual(complete["data"]["providers_completed"], 3)
        self.assertEqual(complete["data"]["providers_with_results"], 2)

    async def test_all_providers_fail(self):
        manager = self.build_manager(
            FakeScraper("redbus", 0.05, error=True),
            FakeScraper("abhibus", 0.10, error=True),
            FakeScraper("goibibo", 0.15, error=True),
        )

        events = await collect(manager)
        results = [e for e in events if e["event"] == "provider_result"]

        self.assertEqual(len(results), 3)
        self.assertTrue(
            all(e["data"]["status"] == "error" for e in results)
        )

        complete = [e for e in events if e["event"] == "search_complete"][0]
        self.assertEqual(
            complete["data"],
            {
                "total": 0,
                "providers_completed": 3,
                "providers_with_results": 0,
            },
        )

    async def test_legacy_search_still_combines_results(self):
        manager = self.build_manager(
            FakeScraper(
                "redbus",
                0.0,
                [make_bus("redbus", "Red One", 500)],
            ),
            FakeScraper(
                "abhibus",
                0.0,
                [make_bus("abhibus", "Abhi One", 600)],
            ),
            FakeScraper(
                "goibibo",
                0.0,
                [make_bus("goibibo", "Go One", 700)],
            ),
        )

        buses = await manager.search(
            "Chennai", "Coimbatore", "2026-12-05"
        )

        self.assertEqual(len(buses), 3)
        self.assertEqual(
            {bus["provider"] for bus in buses},
            {"redbus", "abhibus", "goibibo"},
        )

    async def test_timeout_reported_as_error_distinct_from_empty(self):
        class PlaywrightTimeoutError(Exception):
            pass

        PlaywrightTimeoutError.__name__ = "TimeoutError"

        manager = self.build_manager(
            FakeScraper(
                "redbus",
                0.05,
                exc=PlaywrightTimeoutError("Page.goto: Timeout 60000ms exceeded."),
            ),
            FakeScraper(
                "abhibus",
                0.02,
                [make_bus("abhibus", "Abhi One", 600)],
            ),
            FakeScraper(
                "goibibo",
                0.08,
                results=[],
            ),
        )

        events = await collect(manager)
        results = {
            e["data"]["provider"]: e["data"]
            for e in events
            if e["event"] == "provider_result"
        }

        self.assertEqual(results["abhibus"]["status"], "success")
        self.assertEqual(results["abhibus"]["count"], 1)

        self.assertEqual(results["goibibo"]["status"], "empty")
        self.assertEqual(results["goibibo"]["count"], 0)
        self.assertIsNone(results["goibibo"]["error"])

        self.assertEqual(results["redbus"]["status"], "error")
        self.assertEqual(results["redbus"]["count"], 0)
        self.assertEqual(results["redbus"]["results"], [])
        self.assertEqual(results["redbus"]["error"], "Provider search timed out")

        complete = [e for e in events if e["event"] == "search_complete"][0]
        self.assertEqual(
            complete["data"],
            {
                "total": 1,
                "providers_completed": 3,
                "providers_with_results": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
