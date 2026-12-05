import asyncio
import re
from datetime import datetime
from urllib.parse import quote

from playwright.async_api import async_playwright

from app.config import PLAYWRIGHT_HEADLESS
from .base_scraper import BaseBusScraper


class AbhiBusScraper(BaseBusScraper):

    provider_name = "abhibus"

    BASE_URL = "https://www.abhibus.com/"

    AUTOCOMPLETE_URL = (
        "https://www.abhibus.com/"
        "wap/abus-autocompleter/api/v1/results"
    )

    MAX_BUSES = 30

    RESULT_SELECTOR = (
        "div.container.card.service.light.rounded-md"
    )

    # ============================================================
    # MAIN SEARCH
    # ============================================================

    async def search(
        self,
        from_city,
        to_city,
        travel_date,
    ):

        print()
        print("=" * 70)
        print("[AbhiBus] Starting scraper")
        print("=" * 70)

        print(
            f"[AbhiBus] Route: "
            f"{from_city} -> {to_city}"
        )

        print(
            f"[AbhiBus] Date: {travel_date}"
        )

        async with async_playwright() as p:

            browser = await p.chromium.launch(
                headless=PLAYWRIGHT_HEADLESS,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-http2",
                ],
            )

            context = await browser.new_context(
                viewport={
                    "width": 1366,
                    "height": 768,
                },
                locale="en-IN",
                timezone_id="Asia/Kolkata",
                user_agent=(
                    "Mozilla/5.0 "
                    "(Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 "
                    "(KHTML, like Gecko) "
                    "Chrome/140.0.0.0 "
                    "Safari/537.36"
                ),
            )

            page = await context.new_page()

            # Hide webdriver flag.
            await page.add_init_script(
                """
                Object.defineProperty(
                    navigator,
                    'webdriver',
                    {
                        get: () => undefined
                    }
                );
                """
            )

            try:

                # ====================================================
                # 1. RESOLVE SOURCE CITY
                # ====================================================

                print()
                print(
                    "[AbhiBus] Resolving source city..."
                )

                source = await self.resolve_city(
                    page,
                    from_city,
                )

                print(
                    "[AbhiBus] Source resolved:"
                )

                print(source)

                # ====================================================
                # 2. RESOLVE DESTINATION CITY
                # ====================================================

                print()
                print(
                    "[AbhiBus] Resolving destination city..."
                )

                destination = await self.resolve_city(
                    page,
                    to_city,
                )

                print(
                    "[AbhiBus] Destination resolved:"
                )

                print(destination)

                # ====================================================
                # 3. BUILD SEARCH URL
                # ====================================================

                search_url = self.build_search_url(
                    source,
                    destination,
                    travel_date,
                )

                print()
                print(
                    "[AbhiBus] Search URL:"
                )

                print(search_url)

                # ====================================================
                # 4. OPEN SEARCH PAGE
                # ====================================================

                print()
                print(
                    "[AbhiBus] Opening search results..."
                )

                await page.goto(
                    search_url,
                    wait_until="domcontentloaded",
                    timeout=60000,
                )

                print(
                    "[AbhiBus] Search page loaded:"
                )

                print(page.url)

                # Give React time to render.
                await page.wait_for_timeout(
                    5000
                )

                # ====================================================
                # 5. WAIT FOR RESULT CARDS
                # ====================================================

                try:

                    await page.locator(
                        self.RESULT_SELECTOR
                    ).first.wait_for(
                        state="visible",
                        timeout=20000,
                    )

                    print(
                        "[AbhiBus] Bus result cards "
                        "detected."
                    )

                except Exception:

                    print(
                        "[AbhiBus] No result card "
                        "detected immediately."
                    )

                    # Give the page more time.
                    await page.wait_for_timeout(
                        5000
                    )

                # ====================================================
                # 6. SCROLL + EXTRACT
                # ====================================================

                results = await self.extract_results(
                    page
                )

                print()
                print("=" * 70)

                print(
                    "[AbhiBus] Extraction finished."
                )

                print(
                    f"[AbhiBus] Returning "
                    f"{len(results)} buses."
                )

                print("=" * 70)

                return results

            except Exception as e:

                print()
                print(
                    "[AbhiBus] Scraper failed:"
                )

                print(e)

                try:

                    print(
                        "[AbhiBus] Current URL:"
                    )

                    print(page.url)

                except Exception:
                    pass

                raise

            finally:

                await browser.close()

                print(
                    "[AbhiBus] Browser closed"
                )

    # ============================================================
    # CITY RESOLUTION
    # ============================================================

    async def resolve_city(
        self,
        page,
        city,
    ):

        city = str(city).strip()

        if not city:

            raise ValueError(
                "City cannot be empty"
            )

        print(
            f"[AbhiBus] Looking up city: {city}"
        )

        # --------------------------------------------------------
        # Call AbhiBus autocomplete API
        # --------------------------------------------------------

        response = await page.request.get(
            self.AUTOCOMPLETE_URL,
            params={
                "s": city,
            },
            timeout=15000,
        )

        if not response.ok:

            raise Exception(
                f"AbhiBus autocomplete failed "
                f"for '{city}' "
                f"with HTTP {response.status}"
            )

        data = await response.json()

        if not isinstance(data, list):

            raise Exception(
                f"Unexpected autocomplete "
                f"response for '{city}': "
                f"{data}"
            )

        if not data:

            raise Exception(
                f"AbhiBus could not find "
                f"city '{city}'"
            )

        # --------------------------------------------------------
        # Find the best city match
        # --------------------------------------------------------

        normalized_query = self.normalize_city(
            city
        )

        candidates = []

        for item in data:

            if not isinstance(
                item,
                dict,
            ):
                continue

            item_city = self.normalize_city(
                item.get("city")
                or ""
            )

            label = self.normalize_city(
                item.get("label")
                or ""
            )

            display_text = self.normalize_city(
                item.get("display_text")
                or ""
            )

            alias_type = str(
                item.get("alias_type")
                or ""
            ).lower()

            # Exact city-name match.
            if (
                item_city
                == normalized_query
            ):

                score = 100

            elif (
                label
                == normalized_query
            ):

                score = 95

            elif (
                display_text
                == normalized_query
            ):

                score = 90

            elif (
                normalized_query
                in item_city
            ):

                score = 70

            elif (
                normalized_query
                in label
            ):

                score = 60

            elif (
                normalized_query
                in display_text
            ):

                score = 50

            else:

                continue

            # Prefer actual City records.
            if alias_type == "city":
                score += 20

            candidates.append(
                (
                    score,
                    item,
                )
            )

        if not candidates:

            raise Exception(
                f"AbhiBus returned suggestions "
                f"but none matched city "
                f"'{city}'."
            )

        # Highest score first.
        candidates.sort(
            key=lambda x: x[0],
            reverse=True,
        )

        selected = candidates[0][1]

        city_id = selected.get(
            "id"
        )

        if city_id is None:

            raise Exception(
                f"AbhiBus city result for "
                f"'{city}' has no ID."
            )

        resolved_city = (
            selected.get("city")
            or selected.get("display_text")
            or selected.get("label")
            or city
        )

        print(
            f"[AbhiBus] City resolved: "
            f"{city} -> "
            f"{resolved_city} "
            f"(id={city_id})"
        )

        return {
            "id": int(city_id),
            "city": str(resolved_city),
            "label": str(
                selected.get("label")
                or resolved_city
            ),
            "display_text": str(
                selected.get("display_text")
                or resolved_city
            ),
            "state": str(
                selected.get(
                    "state_name"
                )
                or ""
            ),
        }

    # ============================================================
    # NORMALIZE CITY
    # ============================================================

    @staticmethod
    def normalize_city(value):

        if value is None:
            return ""

        value = str(value)

        value = (
            value
            .strip()
            .lower()
        )

        value = re.sub(
            r"\s+",
            " ",
            value,
        )

        return value

    # ============================================================
    # SLUGIFY CITY
    # ============================================================

    @staticmethod
    def slugify_city(city):

        city = str(city).strip()

        # Replace &, / etc.
        city = re.sub(
            r"[^\w\s-]",
            "",
            city,
            flags=re.UNICODE,
        )

        city = re.sub(
            r"[\s_]+",
            "-",
            city,
        )

        city = re.sub(
            r"-+",
            "-",
            city,
        )

        return city.strip(
            "-"
        ).lower()

    # ============================================================
    # BUILD SEARCH URL
    # ============================================================

    def build_search_url(
        self,
        source,
        destination,
        travel_date,
    ):

        # --------------------------------------------------------
        # Validate date
        # --------------------------------------------------------

        try:

            date_obj = datetime.strptime(
                str(travel_date),
                "%Y-%m-%d",
            )

        except ValueError:

            raise ValueError(
                "travel_date must be "
                "YYYY-MM-DD"
            )

        date_string = date_obj.strftime(
            "%d-%m-%Y"
        )

        # --------------------------------------------------------
        # City slugs
        # --------------------------------------------------------

        source_slug = self.slugify_city(
            source["city"]
        )

        destination_slug = (
            self.slugify_city(
                destination["city"]
            )
        )

        # --------------------------------------------------------
        # Build AbhiBus URL
        # --------------------------------------------------------

        url = (
            f"{self.BASE_URL}"
            f"bus_search/"
            f"{quote(source_slug)}/"
            f"{source['id']}/"
            f"{quote(destination_slug)}/"
            f"{destination['id']}/"
            f"{date_string}/O"
        )

        return url

    # ============================================================
    # EXTRACT RESULTS
    # ============================================================

    async def extract_results(
        self,
        page,
    ):

        print()
        print(
            "[AbhiBus] Extracting bus results..."
        )

        unique_buses = {}

        max_scroll_attempts = 15

        previous_count = 0

        no_new_rounds = 0

        # ========================================================
        # SCROLL LOOP
        # ========================================================

        for round_number in range(
            max_scroll_attempts
        ):

            print()
            print(
                f"[AbhiBus] Extraction round "
                f"{round_number + 1}"
            )

            cards = page.locator(
                self.RESULT_SELECTOR
            )

            card_count = await cards.count()

            print(
                f"[AbhiBus] Cards currently "
                f"in DOM: {card_count}"
            )

            # ----------------------------------------------------
            # Extract cards
            # ----------------------------------------------------

            for i in range(card_count):

                if (
                    len(unique_buses)
                    >= self.MAX_BUSES
                ):
                    break

                card = cards.nth(i)

                try:

                    if not await card.is_visible():
                        continue

                    result = (
                        await self.extract_bus_card(
                            card,
                            page.url,
                        )
                    )

                    if not result:
                        continue

                    # ------------------------------------------------
                    # Deduplicate ONLY inside AbhiBus
                    # ------------------------------------------------

                    unique_key = (
                        f"{result['operator']}|"
                        f"{result['departure']}|"
                        f"{result['arrival']}|"
                        f"{result['price']}"
                    ).lower()

                    if (
                        unique_key
                        in unique_buses
                    ):
                        continue

                    unique_buses[
                        unique_key
                    ] = result

                    print(
                        f"[AbhiBus] Bus "
                        f"{len(unique_buses)}: "
                        f"{result['operator']} | "
                        f"{result['departure']} -> "
                        f"{result['arrival']} | "
                        f"₹{result['price']} | "
                        f"{result['seats_available']} seats | "
                        f"rating="
                        f"{result['rating']}"
                    )

                except Exception as e:

                    print(
                        f"[AbhiBus] Failed to "
                        f"parse card {i + 1}: "
                        f"{e}"
                    )

                    continue

            # ----------------------------------------------------
            # Maximum reached
            # ----------------------------------------------------

            current_count = (
                len(unique_buses)
            )

            print(
                f"[AbhiBus] Unique buses: "
                f"{current_count}/"
                f"{self.MAX_BUSES}"
            )

            if (
                current_count
                >= self.MAX_BUSES
            ):

                print(
                    "[AbhiBus] Maximum "
                    f"{self.MAX_BUSES} buses reached."
                )

                break

            # ----------------------------------------------------
            # Detect no progress
            # ----------------------------------------------------

            if (
                current_count
                == previous_count
            ):

                no_new_rounds += 1

            else:

                no_new_rounds = 0

            previous_count = (
                current_count
            )

            if no_new_rounds >= 2:

                print(
                    "[AbhiBus] No new buses "
                    "detected after scrolling."
                )

                break

            # ----------------------------------------------------
            # Scroll
            # ----------------------------------------------------

            print(
                "[AbhiBus] Scrolling..."
            )

            try:

                await page.mouse.wheel(
                    0,
                    1000,
                )

            except Exception:

                await page.evaluate(
                    """
                    () => {
                        window.scrollBy(
                            0,
                            1000
                        );
                    }
                    """
                )

            await page.wait_for_timeout(
                1800
            )

        # ========================================================
        # FINAL RESULTS
        # ========================================================

        results = list(
            unique_buses.values()
        )

        results = results[
            :self.MAX_BUSES
        ]

        return results

    # ============================================================
    # EXTRACT ONE BUS CARD
    # ============================================================

    async def extract_bus_card(
        self,
        card,
        source_url,
    ):

        operator = await self.safe_text(
            card,
            "span.title",
        )

        bus_type = await self.safe_text(
            card,
            "div.bus-type-chip__text span",
        )

        departure = await self.safe_text(
            card,
            "span.departure-time",
        )

        arrival = await self.safe_text(
            card,
            "span.arrival-time",
        )

        source = await self.safe_text(
            card,
            "div.source-name",
        )

        destination = await self.safe_text(
            card,
            "div.destination-name",
        )

        duration = await self.safe_text(
            card,
            "div.travel-time span",
        )

        fare_text = await self.safe_text(
            card,
            "span.fare",
        )

        original_fare_text = (
            await self.safe_text(
                card,
                "strike",
            )
        )

        seats_text = await self.safe_text(
            card,
            "div.seat-info",
        )

        rating_text = await self.safe_text(
            card,
            "div.service-rating",
        )

        # --------------------------------------------------------
        # Parse
        # --------------------------------------------------------

        price = self.parse_price(
            fare_text
        )

        original_price = (
            self.parse_price(
                original_fare_text
            )
        )

        seats_available = (
            self.parse_integer(
                seats_text
            )
        )

        rating = self.parse_float(
            rating_text
        )

        # --------------------------------------------------------
        # Ignore completely invalid cards
        # --------------------------------------------------------

        if (
            not operator
            and not departure
            and not arrival
        ):

            return None

        # --------------------------------------------------------
        # Fallback price
        # --------------------------------------------------------

        if price is None:

            price = original_price

        # --------------------------------------------------------
        # Result
        # --------------------------------------------------------

        return {
            "provider": self.provider_name,

            "operator": (
                operator
                or "Unknown"
            ),

            "bus_type": (
                bus_type
                or ""
            ),

            "departure": (
                departure
                or ""
            ),

            "arrival": (
                arrival
                or ""
            ),

            "duration": (
                duration
                or ""
            ),

            "price": (
                int(price)
                if price is not None
                else 0
            ),

            "original_price": (
                int(original_price)
                if original_price is not None
                else None
            ),

            "seats_available": (
                seats_available
            ),

            "rating": rating,

            "source": source,

            "destination": destination,

            "source_url": source_url,
        }

    # ============================================================
    # SAFE TEXT
    # ============================================================

    async def safe_text(
        self,
        parent,
        selector,
    ):

        try:

            locator = parent.locator(
                selector
            )

            if (
                await locator.count()
                == 0
            ):
                return None

            text = (
                await locator
                .first
                .inner_text()
            )

            if not text:
                return None

            return text.strip()

        except Exception:

            return None

    # ============================================================
    # PARSE PRICE
    # ============================================================

    @staticmethod
    def parse_price(value):

        if not value:
            return None

        try:

            match = re.search(
                r"\d[\d,]*(?:\.\d+)?",
                str(value),
            )

            if not match:
                return None

            return float(
                match.group(0)
                .replace(",", "")
            )

        except Exception:

            return None

    # ============================================================
    # PARSE INTEGER
    # ============================================================

    @staticmethod
    def parse_integer(value):

        if not value:
            return None

        try:

            match = re.search(
                r"\d[\d,]*",
                str(value),
            )

            if not match:
                return None

            return int(
                match.group(0)
                .replace(",", "")
            )

        except Exception:

            return None

    # ============================================================
    # PARSE FLOAT
    # ============================================================

    @staticmethod
    def parse_float(value):

        if not value:
            return None

        try:

            match = re.search(
                r"\d+(?:\.\d+)?",
                str(value),
            )

            if not match:
                return None

            return float(
                match.group(0)
            )

        except Exception:

            return None


# =================================================================
# DIRECT TEST
# =================================================================

async def inspect(
    from_city,
    to_city,
    travel_date,
):

    scraper = AbhiBusScraper()

    try:

        results = await scraper.search(
            from_city,
            to_city,
            travel_date,
        )

        print()
        print("=" * 70)
        print("FINAL ABHIBUS RESULTS")
        print("=" * 70)

        for i, bus in enumerate(
            results,
            start=1,
        ):

            print()
            print(
                f"{i}. "
                f"{bus['operator']} | "
                f"{bus['departure']} -> "
                f"{bus['arrival']} | "
                f"₹{bus['price']} | "
                f"{bus['seats_available']} seats | "
                f"rating={bus['rating']}"
            )

        print()
        print(
            f"Total buses returned: "
            f"{len(results)}"
        )

    except Exception as e:

        print()
        print(
            "Scraper failed:"
        )

        print(e)


if __name__ == "__main__":

    asyncio.run(
        inspect(
            "Madurai",
            "Coimbatore",
            "2026-09-30",
        )
    )