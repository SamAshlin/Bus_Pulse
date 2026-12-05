import re
from datetime import datetime
from typing import List, Optional

from playwright.async_api import async_playwright

from app.config import PLAYWRIGHT_HEADLESS
from app.models.bus import BusResult
from app.scrapers.base_scraper import BaseBusScraper


class GoibiboScraper(BaseBusScraper):

    provider_name = "goibibo"

    BASE_URL = "https://www.goibibo.com/bus/"

    MAX_BUSES = 30

    # ============================================================
    # MAIN SEARCH
    # ============================================================

    async def search(
        self,
        from_city: str,
        to_city: str,
        travel_date: str
    ) -> List[BusResult]:

        print()
        print("=" * 60)
        print("[Goibibo] Starting scraper...")
        print("=" * 60)

        print(
            f"[Goibibo] Searching "
            f"{from_city} -> {to_city} "
            f"on {travel_date}"
        )

        results = []

        # ========================================================
        # PLAYWRIGHT
        # ========================================================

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

            # Hide webdriver property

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

                # =================================================
                # 1. OPEN GOIBIBO
                # =================================================

                print(
                    "[Goibibo] Opening website..."
                )

                await page.goto(
                    self.BASE_URL,
                    wait_until="domcontentloaded",
                    timeout=60000,
                )

                await page.wait_for_timeout(
                    3000
                )

                print(
                    "[Goibibo] Homepage loaded:",
                    page.url
                )

                # =================================================
                # 2. SELECT SOURCE
                # =================================================

                print(
                    f"[Goibibo] Selecting source: "
                    f"{from_city}"
                )

                source = page.get_by_placeholder(
                    "Enter Source",
                    exact=True
                )

                await source.wait_for(
                    state="visible",
                    timeout=15000
                )

                await source.click()

                await source.fill(
                    from_city
                )

                await page.wait_for_timeout(
                    1200
                )

                await self.select_city(
                    page,
                    from_city,
                    source
                )

                print(
                    f"[Goibibo] Source selected: "
                    f"{from_city}"
                )

                # =================================================
                # 3. SELECT DESTINATION
                # =================================================

                print(
                    f"[Goibibo] Selecting destination: "
                    f"{to_city}"
                )

                # Re-find because Goibibo re-renders
                # the destination input.

                destination = page.get_by_placeholder(
                    "Enter Destination",
                    exact=True
                )

                await destination.wait_for(
                    state="visible",
                    timeout=15000
                )

                await destination.click()

                await destination.fill(
                    to_city
                )

                await page.wait_for_timeout(
                    1200
                )

                await self.select_city(
                    page,
                    to_city,
                    destination
                )

                print(
                    f"[Goibibo] Destination selected: "
                    f"{to_city}"
                )

                # =================================================
                # 4. SELECT DATE
                # =================================================

                print(
                    f"[Goibibo] Selecting date: "
                    f"{travel_date}"
                )

                await self.select_date(
                    page,
                    travel_date
                )

                print(
                    f"[Goibibo] Date selected: "
                    f"{travel_date}"
                )

                # =================================================
                # 5. SEARCH BUS
                # =================================================

                print(
                    "[Goibibo] Clicking Search Bus..."
                )

                search_button = page.locator(
                    'button[data-testid="searchBusBtn"]'
                )

                await search_button.wait_for(
                    state="visible",
                    timeout=15000
                )

                await search_button.click()

                print(
                    "[Goibibo] Search button clicked."
                )

                # =================================================
                # 6. WAIT FOR RESULTS
                # =================================================

                await page.wait_for_timeout(
                    5000
                )

                try:

                    await page.wait_for_load_state(
                        "domcontentloaded",
                        timeout=15000
                    )

                except Exception:
                    pass

                print(
                    "[Goibibo] Results URL:",
                    page.url
                )
                if "/bus/search" not in page.url.lower():
                    raise RuntimeError(
                        "Goibibo did not navigate to the bus results page. "
                        f"Current URL: {page.url}"
                    )

                # Give React time to render cards.

                await page.wait_for_timeout(
                    3000
                )

                # =================================================
                # 7. SCROLL RESULTS
                # =================================================

                await self.scroll_results(
                    page
                )

                # =================================================
                # 8. EXTRACT
                # =================================================

                results = await self.extract_results(
                    page
                )

                print()
                print(
                    f"[Goibibo] Returning "
                    f"{len(results)} buses."
                )

                return results

            except Exception as e:

                print()
                print(
                    f"[Goibibo] Search failed: {e}"
                )

                try:

                    print(
                        "[Goibibo] Current URL:",
                        page.url
                    )

                except Exception:
                    pass

                # Propagate the failure so the manager can report this
                # provider as failed. Returning an empty list here would
                # make a timeout or crash look like a successful search
                # that simply found no buses.
                raise

            finally:

                await browser.close()

                print(
                    "[Goibibo] Browser closed"
                )

    # ============================================================
    # CITY SELECTION
    # ============================================================

    async def select_city(self, page, city: str, input_locator):
        """Resolve a city from Goibibo autocomplete without guessing.

        The input remains the source of truth. Known aliases (for example,
        Tuticorin/Thoothukudi) are tried in order; any other city is searched
        by its supplied name and matched against the actual autocomplete.
        """
        aliases = {
            "tuticorin": ["Tuticorin", "Thoothukudi"],
            "thoothukudi": ["Thoothukudi", "Tuticorin"],
            "bombay": ["Bombay", "Mumbai"],
            "mumbai": ["Mumbai", "Bombay"],
            "calcutta": ["Calcutta", "Kolkata"],
            "kolkata": ["Kolkata", "Calcutta"],
            "madras": ["Madras", "Chennai"],
            "chennai": ["Chennai", "Madras"],
            "bengaluru": ["Bengaluru", "Bangalore"],
            "bangalore": ["Bangalore", "Bengaluru"],
        }
        requested = " ".join(str(city).strip().split())
        candidates = [requested]
        for alias in aliases.get(requested.casefold(), []):
            if alias.casefold() not in {item.casefold() for item in candidates}:
                candidates.append(alias)

        print(f"[Goibibo] City candidates for '{requested}': {candidates}")

        for candidate in candidates:
            await input_locator.wait_for(state="visible", timeout=10000)
            await input_locator.click()
            await input_locator.fill("")
            await input_locator.fill(candidate)
            await page.wait_for_timeout(1200)

            options = page.locator('[role="option"]')
            try:
                await options.first.wait_for(state="visible", timeout=5000)
            except Exception:
                print(f"[Goibibo] No autocomplete options for '{candidate}'")
                continue

            count = await options.count()
            option_texts = []
            for i in range(count):
                try:
                    text = clean_text(await options.nth(i).inner_text())
                    if text:
                        option_texts.append((options.nth(i), text))
                except Exception:
                    continue

            wanted = candidate.casefold()
            # Prefer an exact city or a city followed by its state.
            selected = next(
                ((option, text) for option, text in option_texts
                 if text.casefold() == wanted
                 or text.casefold().startswith(wanted + ",")),
                None,
            )
            # Providers commonly append state/country details; partial match
            # is allowed only when it starts with the requested city name.
            if selected is None:
                selected = next(
                    ((option, text) for option, text in option_texts
                     if text.casefold().startswith(wanted + " ")),
                    None,
                )

            if selected:
                option, text = selected
                print(f"[Goibibo] Selecting autocomplete option: {text}")
                await option.click()
                await page.wait_for_timeout(400)
                print(f"[Goibibo] City resolved: {requested} -> {text}")
                return text

            print(
                f"[Goibibo] No safe match for '{candidate}'. Options: "
                f"{[text for _, text in option_texts[:8]]}"
            )

        raise ValueError(
            f"Goibibo could not resolve city '{requested}'. Tried: {candidates}. "
            "Check the spelling or use the city name shown by Goibibo autocomplete."
        )

    # ============================================================
    # DATE SELECTION
    #
    # THIS IS BASED ON THE ACTUAL DOM YOU UPLOADED.
    #
    # Goibibo calendar:
    #
    # <p class="dcalendarstyles__MonthNamePara...">
    #     October 2026
    # </p>
    #
    # <ul class="dcalendarstyles__DateWrapDiv...">
    #     <li><span>1</span></li>
    #     <li><span>2</span></li>
    #     ...
    # </ul>
    #
    # ============================================================

    async def select_date(
        self,
        page,
        travel_date: str
    ):

        target = datetime.strptime(
            travel_date,
            "%Y-%m-%d"
        )

        target_day = str(
            target.day
        )

        target_month = target.strftime(
            "%B"
        )

        target_year = str(
            target.year
        )

        target_month_year = (
            f"{target_month} {target_year}"
        )

        print(
            f"[Goibibo] Target calendar month: "
            f"{target_month_year}"
        )

        # ========================================================
        # DATE INPUT
        # ========================================================

        date_input = page.locator(
            'input[data-testid="openCheckinCalendar"]'
        )

        await date_input.wait_for(
            state="visible",
            timeout=15000
        )

        current_value = await date_input.input_value()

        print(
            f"[Goibibo] Current date value: "
            f"{current_value}"
        )

        # --------------------------------------------------------
        # If already selected
        # --------------------------------------------------------

        try:

            current_date = datetime.strptime(
                current_value,
                "%b %d, %Y"
            )

            if (
                current_date.date()
                == target.date()
            ):

                print(
                    "[Goibibo] Requested date "
                    "already selected."
                )

                return

        except Exception:

            pass

        # ========================================================
        # OPEN CALENDAR
        # ========================================================

        await date_input.click()

        await page.wait_for_timeout(
            700
        )

        # ========================================================
        # LOCATE CALENDAR
        # ========================================================

        calendar = page.locator(
            "div[class*='dcalendarstyles__CalendarWrapDiv']"
        )

        await calendar.wait_for(
            state="visible",
            timeout=10000
        )

        print(
            "[Goibibo] Calendar opened."
        )

        # ========================================================
        # FIND CURRENT MONTH
        # ========================================================

        month_label = calendar.locator(
            "p[class*='dcalendarstyles__MonthNamePara']"
        )

        await month_label.wait_for(
            state="visible",
            timeout=5000
        )

        # ========================================================
        # NAVIGATE TO TARGET MONTH
        # ========================================================

        for _ in range(24):

            current_month_text = clean_text(
                await month_label.inner_text()
            )

            print(
                f"[Goibibo] Calendar showing: "
                f"{current_month_text}"
            )

            if (
                current_month_text.lower()
                == target_month_year.lower()
            ):

                break

            # ----------------------------------------------------
            # Parse displayed month
            # ----------------------------------------------------

            try:

                displayed_month = datetime.strptime(
                    current_month_text,
                    "%B %Y"
                )

            except ValueError:

                raise ValueError(
                    "Could not understand "
                    f"Goibibo calendar month: "
                    f"{current_month_text}"
                )

            # ----------------------------------------------------
            # Determine direction
            # ----------------------------------------------------

            if displayed_month < target:

                # RIGHT / NEXT arrow

                next_arrow = calendar.locator(
                    "div[class*='MonthChangeRightArrowDiv']"
                )

                await next_arrow.click(
                    force=True
                )

            else:

                # LEFT / PREVIOUS arrow

                previous_arrow = calendar.locator(
                    "div[class*='MonthChangeLeftArrowDiv']"
                )

                await previous_arrow.click(
                    force=True
                )

            await page.wait_for_timeout(
                300
            )

        else:

            raise ValueError(
                f"Could not navigate to "
                f"{target_month_year}"
            )

        # ========================================================
        # FIND TARGET DAY
        # ========================================================

        date_list = calendar.locator(
            "ul[class*='dcalendarstyles__DateWrapDiv']"
        )

        await date_list.wait_for(
            state="visible",
            timeout=5000
        )

        # All actual date <li> elements.

        date_items = date_list.locator(
            "li"
        )

        count = await date_items.count()

        print(
            f"[Goibibo] Calendar date cells: "
            f"{count}"
        )

        # --------------------------------------------------------
        # Find exact day
        # --------------------------------------------------------

        target_item = None

        for i in range(count):

            item = date_items.nth(i)

            try:

                text = clean_text(
                    await item.inner_text()
                )

            except Exception:

                continue

            if text != target_day:

                continue

            # ----------------------------------------------------
            # Ignore empty/disabled previous-month cells.
            #
            # The inspected DOM showed previous dates as:
            #
            # style="opacity: 0.4; color: grey;"
            #
            # We only want a normal selectable cell.
            # ----------------------------------------------------

            style = (
                await item.get_attribute(
                    "style"
                )
                or ""
            )

            class_name = (
                await item.get_attribute(
                    "class"
                )
                or ""
            )

            style_lower = style.lower()

            # Disabled cells in inspected DOM have
            # opacity 0.4 and grey.

            if (
                "opacity: 0.4" in style_lower
                or "color: grey" in style_lower
            ):

                continue

            target_item = item

            print(
                f"[Goibibo] Found target day "
                f"{target_day} "
                f"(class='{class_name}', "
                f"style='{style}')"
            )

            break

        if target_item is None:

            raise ValueError(
                f"Could not find selectable "
                f"day {target_day} in "
                f"{target_month_year}"
            )

        # ========================================================
        # CLICK TARGET DAY
        # ========================================================

        # Click the span because the actual DOM is:
        #
        # <li>
        #     <span>2</span>
        # </li>

        target_span = target_item.locator(
            "span"
        )

        if await target_span.count() > 0:

            await target_span.first.click(
                force=True
            )

        else:

            await target_item.click(
                force=True
            )

        await page.wait_for_timeout(
            700
        )

        # ========================================================
        # VERIFY
        # ========================================================

        new_value = await date_input.input_value()

        print(
            f"[Goibibo] Date after selection: "
            f"{new_value}"
        )

        # Expected:
        #
        # Oct 2, 2026

        expected_value = target.strftime(
            "%b %-d, %Y"
        ) if not __import__("sys").platform.startswith(
            "win"
        ) else target.strftime(
            "%b %#d, %Y"
        )

        # Windows strftime can be inconsistent with %#d,
        # so use a second normalized comparison.

        normalized_new = clean_text(
            new_value
        ).lower()

        expected_full = target.strftime(
            "%B %d, %Y"
        ).lower()

        expected_short = target.strftime(
            "%b %d, %Y"
        ).lower()

        # Remove leading zero from day.

        expected_full = re.sub(
            r"\b0(\d)\b",
            r"\1",
            expected_full
        )

        expected_short = re.sub(
            r"\b0(\d)\b",
            r"\1",
            expected_short
        )

        if (
            normalized_new == expected_full
            or normalized_new == expected_short
        ):

            print(
                "[Goibibo] Date selected "
                "successfully."
            )

            return

        # The click itself is authoritative if calendar
        # closed and the input changed.

        if normalized_new != clean_text(
            current_value
        ).lower():

            print(
                "[Goibibo] Date input changed "
                "after calendar selection."
            )

            return

        raise ValueError(
            f"Date selection could not be "
            f"verified for {travel_date}"
        )

    # ============================================================
    # SCROLL RESULTS
    # ============================================================

    async def scroll_results(
        self,
        page
    ):

        print(
            "[Goibibo] Scrolling results..."
        )

        for _ in range(5):

            await page.mouse.wheel(
                0,
                1200
            )

            await page.wait_for_timeout(
                700
            )

        await page.evaluate(
            """
            () => window.scrollTo(
                0,
                0
            )
            """
        )

        await page.wait_for_timeout(
            500
        )

    # ============================================================
    # EXTRACT RESULTS
    # ============================================================

    async def extract_results(self, page):
        """
        Extract bus results from Goibibo result cards.

        Each SELECT SEAT button belongs to a bus card.
        The complete card is available at ancestor level 6:
            SrpActiveCardstyles__ActivepcardInnerLayoutDiv
        """

        print("[Goibibo] Extracting bus results...")

        buses = []

        buttons = page.get_by_role(
            "button",
            name="SELECT SEAT",
            exact=True
        )

        count = await buttons.count()

        print(f"[Goibibo] SELECT SEAT buttons found: {count}")

        for index in range(min(count, self.MAX_BUSES)):

            try:
                button = buttons.nth(index)

                # ---------------------------------------------------------
                # Find the actual complete bus card.
                #
                # SELECT SEAT is nested several levels inside the card.
                # The complete information is at:
                #
                # SrpActiveCardstyles__ActivepcardInnerLayoutDiv
                # ---------------------------------------------------------

                card = button.locator(
                    "xpath=ancestor::div[contains(@class, "
                    "'SrpActiveCardstyles__ActivepcardInnerLayoutDiv')][1]"
                )

                if await card.count() == 0:
                    print(f"[Goibibo] Could not find card {index + 1}")
                    continue

                text = await card.inner_text()

                print(
                    f"[Goibibo] Parsing card {index + 1}: "
                    f"{text[:100].replace(chr(10), ' | ')}"
                )

                # ---------------------------------------------------------
                # Extract operator
                # ---------------------------------------------------------

                operator_el = card.locator(
                    "div[class*='BusOperatorName']"
                )

                if await operator_el.count() > 0:
                    operator = (await operator_el.first.inner_text()).strip()
                else:
                    # Fallback: first meaningful line of card
                    lines = [
                        line.strip()
                        for line in text.splitlines()
                        if line.strip()
                    ]

                    operator = lines[0] if lines else ""

                # ---------------------------------------------------------
                # Bus type
                # ---------------------------------------------------------

                bus_type_el = card.locator(
                    "div[class*='BusType'], "
                    "p[class*='BusType'], "
                    "span[class*='BusType']"
                )

                if await bus_type_el.count() > 0:
                    bus_type = (
                        await bus_type_el.first.inner_text()
                    ).strip()
                else:
                    lines = [
                        line.strip()
                        for line in text.splitlines()
                        if line.strip()
                    ]

                    bus_type = ""

                    if len(lines) > 1:
                        bus_type = lines[1]

                # ---------------------------------------------------------
                # Departure / Arrival
                # ---------------------------------------------------------

                time_elements = card.locator(
                    "p[class*='Time'], "
                    "div[class*='Time'], "
                    "span[class*='Time']"
                )

                times = []

                for i in range(await time_elements.count()):

                    value = (
                        await time_elements.nth(i).inner_text()
                    ).strip()

                    if re.fullmatch(
                        r"\d{1,2}:\d{2}",
                        value
                    ):
                        times.append(value)

                # Fallback: extract HH:MM directly from card text
                if len(times) < 2:

                    times = re.findall(
                        r"\b\d{1,2}:\d{2}\b",
                        text
                    )

                departure = times[0] if len(times) >= 1 else ""
                arrival = times[1] if len(times) >= 2 else ""

                # ---------------------------------------------------------
                # Duration
                # ---------------------------------------------------------

                duration_match = re.search(
                    r"\b\d+h(?:\s*\d+m)?\b",
                    text,
                    re.IGNORECASE
                )

                duration = (
                    duration_match.group(0)
                    if duration_match
                    else ""
                )

                # ---------------------------------------------------------
                # Price
                #
                # Card contains:
                #
                # ₹969
                # ₹1069
                #
                # First price = current price
                # Second price = original/strike price
                # ---------------------------------------------------------

                price_matches = re.findall(
                    r"₹\s*([\d,]+)",
                    text
                )

                if not price_matches:
                    print(
                        f"[Goibibo] Could not find price "
                        f"for card {index + 1}"
                    )
                    continue

                price = int(
                    price_matches[0].replace(",", "")
                )

                original_price = None

                if len(price_matches) >= 2:
                    original_price = int(
                        price_matches[1].replace(",", "")
                    )

                # ---------------------------------------------------------
                # Rating
                #
                # Example:
                #
                # 4.9
                # /5
                # 1258 Ratings
                # ---------------------------------------------------------

                rating = None

                rating_match = re.search(
                    r"\b([0-5](?:\.\d)?)\s*/\s*5\b",
                    text
                )

                if rating_match:
                    rating = float(
                        rating_match.group(1)
                    )

                # ---------------------------------------------------------
                # Review count
                # ---------------------------------------------------------

                review_count = None

                review_match = re.search(
                    r"([\d,]+)\s+Ratings?",
                    text,
                    re.IGNORECASE
                )

                if review_match:
                    review_count = int(
                        review_match.group(1).replace(",", "")
                    )

                # ---------------------------------------------------------
                # Seats
                #
                # Example:
                #
                # Total 29 seats left
                # ---------------------------------------------------------

                seats_available = None

                seats_match = re.search(
                    r"Total\s+([\d,]+)\s+seats?\s+left",
                    text,
                    re.IGNORECASE
                )

                if seats_match:
                    seats_available = int(
                        seats_match.group(1).replace(",", "")
                    )

                # ---------------------------------------------------------
                # Validate required fields
                # ---------------------------------------------------------

                if not operator:
                    print(
                        f"[Goibibo] Missing operator "
                        f"for card {index + 1}"
                    )
                    continue

                if not departure or not arrival:
                    print(
                        f"[Goibibo] Missing times "
                        f"for card {index + 1}"
                    )
                    continue

                # ---------------------------------------------------------
                # Build result
                # ---------------------------------------------------------

                bus = {
                    "provider": self.provider_name,
                    "operator": operator,
                    "bus_type": bus_type,
                    "departure": departure,
                    "arrival": arrival,
                    "duration": duration,
                    "price": price,
                    "original_price": original_price,
                    "seats_available": seats_available,
                    "rating": rating,
                    "review_count": review_count,
                    "source_url": page.url,
                }

                # ---------------------------------------------------------
                # Deduplicate ONLY inside Goibibo
                # ---------------------------------------------------------

                duplicate_key = (
                    f"{operator.lower()}|"
                    f"{departure}|"
                    f"{arrival}|"
                    f"{price}"
                )

                existing_keys = {
                    f"{b['operator'].lower()}|"
                    f"{b['departure']}|"
                    f"{b['arrival']}|"
                    f"{b['price']}"
                    for b in buses
                }

                if duplicate_key in existing_keys:
                    continue

                buses.append(bus)

                print(
                    f"[Goibibo] {len(buses)}. "
                    f"{operator} | "
                    f"{departure} -> {arrival} | "
                    f"₹{price} | "
                    f"{seats_available} seats | "
                    f"Rating: {rating}"
                )

            except Exception as e:

                print(
                    f"[Goibibo] Error parsing card "
                    f"{index + 1}: {e}"
                )

        print(
            f"[Goibibo] Successfully extracted "
            f"{len(buses)} buses."
        )

        return buses

    # ============================================================
    # PARSE CARD
    # ============================================================

    def parse_card_text(
        self,
        text: str
    ) -> Optional[BusResult]:

        if not text:
            return None

        # ========================================================
        # CLEAN LINES
        # ========================================================

        lines = [
            clean_text(line)
            for line in text.splitlines()
            if clean_text(line)
        ]

        if not lines:
            return None

        # ========================================================
        # OPERATOR
        # ========================================================

        ignored = {
            "SELECT SEAT",
            "LIVE TRACKING",
            "BOARDING & DROPPING POINTS",
            "AMENITIES, POLICIES & BUS DETAILS",
            "GO DEAL APPLIED",
            "FILLING FAST",
        }

        operator = ""

        for line in lines:

            upper = line.upper()

            if upper in ignored:
                continue

            if (
                "RATING" in upper
                or "SEATS" in upper
                or "₹" in line
            ):
                continue

            if re.fullmatch(
                r"\d+(?:\.\d+)?\s*/5",
                line
            ):
                continue

            operator = line

            break

        if not operator:
            return None

        # ========================================================
        # BUS TYPE
        # ========================================================

        bus_type = ""

        keywords = (
            "A/C",
            "AC ",
            "NON AC",
            "SEATER",
            "SLEEPER",
            "VOLVO",
            "BENZ",
            "MERCEDES",
            "ELECTRIC",
        )

        for line in lines:

            upper = line.upper()

            if any(
                keyword in upper
                for keyword in keywords
            ):

                if line != operator:

                    bus_type = line

                    break

        # ========================================================
        # TIMES
        # ========================================================

        time_positions = []

        for i, line in enumerate(lines):

            if re.fullmatch(
                r"\d{1,2}:\d{2}",
                line
            ):

                time_positions.append(
                    (i, line)
                )

        if len(time_positions) < 2:

            return None

        departure = time_positions[0][1]

        arrival = time_positions[1][1]

        # ========================================================
        # DURATION
        # ========================================================

        duration = ""

        for line in lines:

            if re.fullmatch(
                r"\d+h(?:\s*\d+m)?",
                line,
                re.IGNORECASE
            ):

                duration = line

                break

        # ========================================================
        # PRICE
        # ========================================================

        prices = []

        for line in lines:

            value = parse_price(
                line
            )

            if value is not None:

                prices.append(
                    value
                )

        if not prices:

            return None

        # First price is the current fare
        # according to the inspected Goibibo cards.

        price = prices[0]

        # ========================================================
        # RATING
        # ========================================================

        rating = None

        for line in lines:

            match = re.search(
                r"\b([0-5](?:\.\d+)?)\s*/?\s*5\b",
                line
            )

            if match:

                try:

                    value = float(
                        match.group(1)
                    )

                    if 0 <= value <= 5:

                        rating = value

                        break

                except ValueError:

                    pass

        # ========================================================
        # REVIEW COUNT
        # ========================================================

        review_count = None

        for line in lines:

            match = re.search(
                r"([\d,]+)\s+Ratings?",
                line,
                re.IGNORECASE
            )

            if match:

                try:

                    review_count = int(
                        match.group(1)
                        .replace(",", "")
                    )

                except ValueError:

                    pass

                break

        # ========================================================
        # SEATS
        # ========================================================

        seats_available = parse_seats(
            text
        )

        # ========================================================
        # CREATE RESULT
        # ========================================================

        return BusResult(

            provider=self.provider_name,

            operator=operator,

            bus_type=bus_type,

            departure=departure,

            arrival=arrival,

            duration=duration,

            price=price,

            seats_available=seats_available,

            rating=rating,
        )


# ================================================================
# HELPER FUNCTIONS
# ================================================================

def clean_text(
    value: Optional[str]
) -> str:

    if not value:
        return ""

    return re.sub(
        r"\s+",
        " ",
        value
    ).strip()


def parse_price(
    text: str
) -> Optional[int]:

    if not text:
        return None

    match = re.search(
        r"₹\s*([\d,]+)",
        text
    )

    if not match:
        return None

    try:

        return int(
            match.group(1)
            .replace(",", "")
        )

    except ValueError:

        return None


def parse_seats(
    text: str
) -> Optional[int]:

    if not text:
        return None

    # Primary pattern observed in Goibibo:

    match = re.search(
        r"Total\s+(\d+)\s+seats?\s+left",
        text,
        re.IGNORECASE
    )

    if match:

        try:

            return int(
                match.group(1)
            )

        except ValueError:

            return None

    # Fallback

    match = re.search(
        r"(\d+)\s+seats?\s+left",
        text,
        re.IGNORECASE
    )

    if match:

        try:

            return int(
                match.group(1)
            )

        except ValueError:

            return None

    return None