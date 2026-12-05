import re
from datetime import datetime

from playwright.async_api import async_playwright

from app.config import PLAYWRIGHT_HEADLESS
from .base_scraper import BaseBusScraper


class RedBusScraper(BaseBusScraper):
    provider_name = "redbus"

    BASE_URL = "https://www.redbus.in/"

    # Maximum number of buses we want from RedBus.
    MAX_BUSES = 30

    async def search(self, from_city, to_city, travel_date):

        print()
        print("=" * 60)
        print("[redbus] Starting scraper...")
        print("=" * 60)

        print(
            f"[RedBus] {from_city} -> {to_city} "
            f"on {travel_date}"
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
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 "
                    "(KHTML, like Gecko) "
                    "Chrome/140.0.0.0 Safari/537.36"
                ),
            )

            page = await context.new_page()

            # Hide Playwright webdriver flag.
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
                # 1. OPEN REDBUS
                # =================================================

                print("[RedBus] Opening website...")

                await page.goto(
                    self.BASE_URL,
                    wait_until="domcontentloaded",
                    timeout=60000,
                )

                await page.wait_for_timeout(3000)

                print(
                    f"[RedBus] Page loaded: {page.url}"
                )

                # =================================================
                # 2. SELECT SOURCE
                # =================================================

                source = page.locator("#srcinput")

                await source.wait_for(
                    state="visible",
                    timeout=15000,
                )

                print("[RedBus] Source input found")

                # Do not click because RedBus's overlay can
                # intercept pointer events.
                await source.evaluate(
                    "element => element.focus()"
                )

                await source.fill(from_city)

                print(
                    f"[RedBus] Source entered: {from_city}"
                )

                await page.wait_for_timeout(1500)

                await self.select_city(
                    page,
                    from_city,
                )

                # =================================================
                # 3. SELECT DESTINATION
                # =================================================

                destination = page.locator("#destinput")

                await destination.wait_for(
                    state="visible",
                    timeout=15000,
                )

                print(
                    "[RedBus] Destination input found"
                )

                await destination.evaluate(
                    "element => element.focus()"
                )

                await destination.fill(to_city)

                print(
                    f"[RedBus] Destination entered: {to_city}"
                )

                await page.wait_for_timeout(1500)

                await self.select_city(
                    page,
                    to_city,
                )

                # =================================================
                # 4. SELECT DATE
                # =================================================

                await self.select_date(
                    page,
                    travel_date,
                )

                # =================================================
                # 5. SEARCH
                # =================================================

                print("[RedBus] Searching buses...")

                search_button = page.get_by_role(
                    "button",
                    name="Search buses",
                    exact=True,
                )

                await search_button.wait_for(
                    state="visible",
                    timeout=10000,
                )

                await search_button.click(
                    force=True
                )

                print("[RedBus] Search clicked")

                # Give RedBus time to load the result page.
                await page.wait_for_timeout(7000)

                print(
                    f"[RedBus] Results URL: {page.url}"
                )

                # RedBus has used both /search and /bus-tickets/ result paths.
                # Do not reject either valid result URL format.
                if not any(
                    path in page.url.lower()
                    for path in ("/search", "/bus-tickets/")
                ):
                    print(
                        "[RedBus] Warning: URL does not look like a result page; "
                        "continuing only if result cards appear."
                    )

                # =================================================
                # 6. EXTRACT UP TO 30 BUSES
                # =================================================

                results = await self.extract_results(
                    page
                )

                print()
                print(
                    f"[RedBus] Total extracted buses: "
                    f"{len(results)}"
                )

                return results

            except Exception as e:

                print()
                print(
                    f"[RedBus] Scraper error: {e}"
                )

                try:
                    print(
                        f"[RedBus] Current URL: {page.url}"
                    )
                except Exception:
                    pass

                raise

            finally:

                await browser.close()

                print("[RedBus] Browser closed")

    # =============================================================
    # SELECT CITY
    # =============================================================

    async def select_city(self, page, city):
        """
        Select a city from RedBus autocomplete.

        The autocomplete markup changes over time. Prefer accessible options,
        then visible short text matches such as "Coimbatore, Tamil Nadu".
        Never blindly select an arbitrary ArrowDown item.
        """
        print(f"[RedBus] Selecting city: {city}")
        await page.wait_for_timeout(900)

        option_selectors = [
            '[role="listbox"] [role="option"]',
            '[role="option"]',
            '[role="listbox"] li',
            '[class*="suggestion"] [class*="item"]',
            '[class*="Suggestion"] [class*="item"]',
            '[class*="city"] [class*="option"]',
            '[class*="City"] [class*="option"]',
        ]
        city_pattern = re.compile(re.escape(str(city).strip()), re.IGNORECASE)

        # First, inspect explicit autocomplete option-like elements.
        for selector in option_selectors:
            try:
                options = page.locator(selector)
                total = await options.count()
                for i in range(min(total, 40)):
                    option = options.nth(i)
                    try:
                        if not await option.is_visible():
                            continue
                        text = re.sub(r"\s+", " ", (await option.inner_text()).strip())
                        if text and city_pattern.search(text) and len(text) <= 160:
                            await option.click(force=True, timeout=3000)
                            await page.wait_for_timeout(350)
                            print(f"[RedBus] City selected from autocomplete: {text}")
                            return
                    except Exception:
                        continue
            except Exception:
                continue

        # Fallback for custom dropdowns that don't use role=option.
        try:
            matches = page.get_by_text(city_pattern)
            total = await matches.count()
            candidates = []
            for i in range(min(total, 80)):
                item = matches.nth(i)
                try:
                    if not await item.is_visible():
                        continue
                    text = re.sub(r"\s+", " ", (await item.inner_text()).strip())
                    if text and len(text) <= 160 and city_pattern.search(text):
                        candidates.append((len(text), i, text))
                except Exception:
                    continue

            # Prefer the smallest matching visible text element; ancestors
            # usually contain the whole page and are therefore filtered out.
            for _, index, text in sorted(candidates):
                try:
                    await matches.nth(index).click(force=True, timeout=2500)
                    await page.wait_for_timeout(350)
                    print(f"[RedBus] City selected using visible text: {text}")
                    return
                except Exception:
                    continue
        except Exception:
            pass

        # Keyboard fallback is allowed only when an expanded combobox and a
        # visible suggestion are both confirmed.
        try:
            expanded = page.locator('input[role="combobox"][aria-expanded="true"]')
            has_expanded = False
            for i in range(await expanded.count()):
                if await expanded.nth(i).is_visible():
                    has_expanded = True
                    break

            has_suggestion = False
            for selector in option_selectors:
                try:
                    loc = page.locator(selector)
                    for i in range(min(await loc.count(), 20)):
                        if await loc.nth(i).is_visible():
                            has_suggestion = True
                            break
                    if has_suggestion:
                        break
                except Exception:
                    continue

            if has_expanded and has_suggestion:
                await page.keyboard.press("ArrowDown")
                await page.keyboard.press("Enter")
                await page.wait_for_timeout(350)
                print(f"[RedBus] City selected using verified keyboard fallback: {city}")
                return
        except Exception:
            pass

        # Print useful evidence if RedBus changes its autocomplete DOM again.
        try:
            diagnostic = await page.evaluate("""() => ({
              url: location.href,
              expandedInputs: [...document.querySelectorAll('input[role="combobox"]')].map(e => ({
                id: e.id,
                value: e.value,
                expanded: e.getAttribute('aria-expanded'),
                outerHTML: e.outerHTML
              })),
              visibleShortTextElements: [...document.querySelectorAll('body *')]
                .filter(e => {
                  const t = (e.innerText || '').trim();
                  const r = e.getBoundingClientRect();
                  return t && t.length < 100 && r.width > 0 && r.height > 0;
                })
                .slice(-25)
                .map(e => ({
                  tag: e.tagName,
                  className: typeof e.className === 'string' ? e.className : '',
                  text: (e.innerText || '').trim(),
                  role: e.getAttribute('role'),
                  outerHTML: e.outerHTML.slice(0, 500)
                }))
            })""")
            print("[RedBus] Autocomplete diagnostic:", diagnostic)
        except Exception as exc:
            print(f"[RedBus] Could not collect autocomplete diagnostic: {exc}")

        raise RuntimeError(
            f"RedBus did not expose a selectable autocomplete suggestion for '{city}'. "
            "See the autocomplete diagnostic above; no arbitrary city was selected."
        )

    # =============================================================
    # SELECT DATE
    # =============================================================

    async def select_date(self, page, travel_date):

        print(
            f"[RedBus] Selecting date: {travel_date}"
        )

        # ---------------------------------------------------------
        # Convert date
        # ---------------------------------------------------------

        try:

            if isinstance(
                travel_date,
                datetime,
            ):

                target_date = travel_date

            else:

                target_date = datetime.strptime(
                    str(travel_date),
                    "%Y-%m-%d",
                )

        except Exception:

            raise ValueError(
                "travel_date must be in YYYY-MM-DD format"
            )

        day = str(target_date.day)

        month_name = target_date.strftime(
            "%B"
        )

        year = str(target_date.year)

        print(
            f"[RedBus] Target date: "
            f"{day} {month_name} {year}"
        )

        # ---------------------------------------------------------
        # Try native date input
        # ---------------------------------------------------------

        try:

            date_inputs = page.locator(
                "input[type='date']"
            )

            if await date_inputs.count() > 0:

                date_input = date_inputs.first

                if await date_input.is_visible(
                    timeout=2000
                ):

                    await date_input.fill(
                        target_date.strftime(
                            "%Y-%m-%d"
                        )
                    )

                    print(
                        "[RedBus] Date selected "
                        "using date input"
                    )

                    return

        except Exception:
            pass

        # ---------------------------------------------------------
        # Open date picker
        # ---------------------------------------------------------

        clicked_picker = False

        date_picker_selectors = [
            "text=Date of Journey",
            "text=Date",
            "text=Onward Journey Date",
        ]

        for selector in date_picker_selectors:

            try:

                locator = page.locator(
                    selector
                ).first

                if await locator.is_visible(
                    timeout=2000
                ):

                    await locator.click(
                        force=True
                    )

                    clicked_picker = True

                    print(
                        "[RedBus] Date picker opened"
                    )

                    break

            except Exception:
                continue

        # ---------------------------------------------------------
        # Calendar button fallback
        # ---------------------------------------------------------

        if not clicked_picker:

            try:

                buttons = page.locator(
                    "button"
                )

                count = await buttons.count()

                for i in range(
                    min(count, 50)
                ):

                    button = buttons.nth(i)

                    try:

                        text = (
                            await button.inner_text()
                        ).strip().lower()

                        aria = (
                            await button.get_attribute(
                                "aria-label"
                            )
                            or ""
                        ).lower()

                        if (
                            "date" in text
                            or "date" in aria
                            or "calendar" in aria
                        ):

                            await button.click(
                                force=True
                            )

                            clicked_picker = True

                            print(
                                "[RedBus] Calendar opened"
                            )

                            break

                    except Exception:
                        continue

            except Exception:
                pass

        await page.wait_for_timeout(500)

        # ---------------------------------------------------------
        # Find exact day
        # ---------------------------------------------------------

        try:

            day_locator = page.get_by_text(
                day,
                exact=True,
            )

            count = await day_locator.count()

            for i in range(count):

                candidate = day_locator.nth(i)

                try:

                    if await candidate.is_visible(
                        timeout=1000
                    ):

                        await candidate.click(
                            force=True
                        )

                        print(
                            f"[RedBus] Date selected: {day}"
                        )

                        return

                except Exception:
                    continue

        except Exception:
            pass

        # ---------------------------------------------------------
        # Today fallback
        # ---------------------------------------------------------

        today = datetime.now().date()
        target = target_date.date()

        difference = (
            target - today
        ).days

        if difference == 0:

            try:

                today_button = page.get_by_text(
                    "Today",
                    exact=True,
                ).last

                if await today_button.is_visible(
                    timeout=2000
                ):

                    await today_button.click(
                        force=True
                    )

                    print(
                        "[RedBus] Selected Today"
                    )

                    return

            except Exception:
                pass

        # ---------------------------------------------------------
        # Tomorrow fallback
        # ---------------------------------------------------------

        if difference == 1:

            try:

                tomorrow_button = page.get_by_text(
                    "Tomorrow",
                    exact=True,
                ).last

                if await tomorrow_button.is_visible(
                    timeout=2000
                ):

                    await tomorrow_button.click(
                        force=True
                    )

                    print(
                        "[RedBus] Selected Tomorrow"
                    )

                    return

            except Exception:
                pass

        raise Exception(
            f"Could not select date {travel_date}"
        )

    # =============================================================
    # EXTRACT RESULTS
    # =============================================================

    async def extract_results(self, page):

        print()
        print(
            "[RedBus] Extracting bus results..."
        )

        await page.wait_for_timeout(3000)

        # ---------------------------------------------------------
        # Actual RedBus bus-card Selector found during inspection.
        #
        # Each card has:
        #
        # li
        #   role="button"
        #   aria-label="... Departs ..."
        #
        # ---------------------------------------------------------

        primary_selector = (
            'li[role="button"]'
            '[aria-label*="Departs"]'
        )

        fallback_selector = (
            'li[class*="tupleWrapper"]'
        )

        # ---------------------------------------------------------
        # Wait for first bus
        # ---------------------------------------------------------

        try:

            await page.locator(
                primary_selector
            ).first.wait_for(
                state="visible",
                timeout=15000,
            )

        except Exception:

            print(
                "[RedBus] Primary bus selector "
                "not detected yet."
            )

        # ---------------------------------------------------------
        # Dictionary for deduplication.
        #
        # key = operator + departure + arrival
        # ---------------------------------------------------------

        unique_buses = {}

        # Number of scroll attempts.
        #
        # This is a safety limit in addition to
        # MAX_BUSES.
        # ---------------------------------------------------------

        max_scroll_attempts = 20

        previous_count = 0

        no_new_bus_rounds = 0

        # =========================================================
        # SCROLL + EXTRACT LOOP
        # =========================================================

        for scroll_attempt in range(
            max_scroll_attempts
        ):

            print()
            print(
                f"[RedBus] Extraction round "
                f"{scroll_attempt + 1}"
            )

            # -----------------------------------------------------
            # Find currently rendered cards
            # -----------------------------------------------------

            cards = page.locator(
                primary_selector
            )

            count = await cards.count()

            # -----------------------------------------------------
            # Fallback selector
            # -----------------------------------------------------

            if count == 0:

                cards = page.locator(
                    fallback_selector
                )

                count = await cards.count()

            print(
                f"[RedBus] Cards currently in DOM: "
                f"{count}"
            )

            # -----------------------------------------------------
            # Extract current cards
            # -----------------------------------------------------

            for i in range(count):

                # Stop immediately after 30 unique buses.
                if len(unique_buses) >= self.MAX_BUSES:
                    break

                card = cards.nth(i)

                try:

                    if not await card.is_visible():
                        continue

                    # -------------------------------------------------
                    # Extract fields
                    # -------------------------------------------------

                    # Hashed CSS suffixes change frequently on RedBus.
                    # Use stable class fragments and aria-label as fallback.
                    card_aria = (await card.get_attribute("aria-label")) or ""

                    departure = await self.safe_text(card, 'p[class*="boardingTime"]')
                    arrival = await self.safe_text(card, 'p[class*="droppingTime"]')
                    duration = await self.safe_text(card, 'p[class*="duration"]')
                    seats_text = await self.safe_text(card, 'p[class*="totalSeats"]')
                    operator = await self.safe_text(card, 'div[class*="travelsName"]')
                    bus_type = await self.safe_text(card, 'p[class*="busType"]')
                    final_price_text = await self.safe_text(card, 'p[class*="finalFare"]')
                    original_price_text = await self.safe_text(card, 'p[class*="strikeOffFare"]')
                    rating_text = await self.safe_text(card, 'div[class*="rating___"]')
                    rating_count_text = await self.safe_text(card, 'div[class*="ratingCount"]')

                    # Every inspected result card exposes a useful accessible summary:
                    # "Operator, Bus type. Departs 21:25, arrives 06:45. Duration 9h 20m.
                    #  Available seats 19 Seats. Price 2700 INR. Rated 4.9 out of 5.
                    #  Total reviewers 1533."
                    if card_aria:
                        if not operator or not bus_type:
                            head = re.match(
                                r"^\s*(.*?),\s*(.*?)\.\s*Departs\b",
                                card_aria,
                                re.IGNORECASE,
                            )
                            if head:
                                operator = operator or head.group(1).strip()
                                bus_type = bus_type or head.group(2).strip()

                        if not departure:
                            match = re.search(r"Departs\s+(\d{1,2}:\d{2})", card_aria, re.IGNORECASE)
                            if match:
                                departure = match.group(1)

                        if not arrival:
                            match = re.search(r"arrives\s+(\d{1,2}:\d{2})", card_aria, re.IGNORECASE)
                            if match:
                                arrival = match.group(1)

                        if not duration:
                            match = re.search(r"Duration\s+([^.]*)", card_aria, re.IGNORECASE)
                            if match:
                                duration = match.group(1).strip()

                        if not seats_text:
                            match = re.search(r"Available seats\s+(\d+)\s+Seats?", card_aria, re.IGNORECASE)
                            if match:
                                seats_text = match.group(1)

                        if not final_price_text:
                            match = re.search(r"Price\s+([\d,]+(?:\.\d+)?)\s*INR", card_aria, re.IGNORECASE)
                            if match:
                                final_price_text = match.group(1)

                        if not rating_text:
                            match = re.search(r"Rated\s+(\d+(?:\.\d+)?)\s+out of 5", card_aria, re.IGNORECASE)
                            if match:
                                rating_text = match.group(1)

                        if not rating_count_text:
                            match = re.search(r"Total reviewers\s+([\d,]+)", card_aria, re.IGNORECASE)
                            if match:
                                rating_count_text = match.group(1)

                    # -------------------------------------------------
                    # Parse values
                    # -------------------------------------------------

                    price = self.parse_price(
                        final_price_text
                    )

                    original_price = self.parse_price(
                        original_price_text
                    )

                    seats_available = self.parse_integer(
                        seats_text
                    )

                    rating = self.parse_float(
                        rating_text
                    )

                    review_count = self.parse_integer(
                        rating_count_text
                    )

                    # -------------------------------------------------
                    # Use original price if final price
                    # isn't available.
                    # -------------------------------------------------

                    if price is None:
                        price = original_price

                    # -------------------------------------------------
                    # Skip invalid card
                    # -------------------------------------------------

                    if (
                        not operator
                        and not departure
                        and not arrival
                    ):
                        continue

                    # -------------------------------------------------
                    # Create a unique key.
                    #
                    # Same operator + same departure + same
                    # arrival is treated as the same bus.
                    # -------------------------------------------------

                    unique_key = (
                        f"{operator}|"
                        f"{departure}|"
                        f"{arrival}|"
                        f"{price}"
                    ).lower()

                    # -------------------------------------------------
                    # Skip duplicate
                    # -------------------------------------------------

                    if unique_key in unique_buses:
                        continue

                    # -------------------------------------------------
                    # Normalized result
                    # -------------------------------------------------

                    result = {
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

                    # -------------------------------------------------
                    # Store
                    # -------------------------------------------------

                    unique_buses[
                        unique_key
                    ] = result

                    print()
                    print(
                        f"[RedBus] Bus "
                        f"{len(unique_buses)}"
                    )

                    print(
                        f"  Operator   : {operator}"
                    )

                    print(
                        f"  Bus type   : {bus_type}"
                    )

                    print(
                        f"  Departure  : {departure}"
                    )

                    print(
                        f"  Arrival    : {arrival}"
                    )

                    print(
                        f"  Duration   : {duration}"
                    )

                    print(
                        f"  Price      : ₹{price}"
                    )

                    print(
                        f"  Seats      : "
                        f"{seats_available}"
                    )

                    print(
                        f"  Rating     : {rating}"
                    )

                    print(
                        f"  Reviews    : "
                        f"{review_count}"
                    )

                except Exception as e:

                    print(
                        f"[RedBus] Failed to parse "
                        f"card {i + 1}: {e}"
                    )

                    continue

            # -----------------------------------------------------
            # MAXIMUM REACHED
            # -----------------------------------------------------

            current_count = len(unique_buses)

            print()
            print(
                f"[RedBus] Unique buses collected: "
                f"{current_count}/{self.MAX_BUSES}"
            )

            if current_count >= self.MAX_BUSES:

                print(
                    "[RedBus] Maximum of 30 buses "
                    "reached."
                )

                break

            # -----------------------------------------------------
            # Check whether this round discovered
            # anything new.
            # -----------------------------------------------------

            if current_count == previous_count:

                no_new_bus_rounds += 1

            else:

                no_new_bus_rounds = 0

            previous_count = current_count

            # -----------------------------------------------------
            # If no new buses were discovered after
            # scrolling, stop.
            #
            # We allow 2 consecutive no-new rounds because
            # RedBus may need a moment to render new cards.
            # -----------------------------------------------------

            if no_new_bus_rounds >= 3:

                print(
                    "[RedBus] No new buses detected "
                    "after scrolling."
                )

                break

            # -----------------------------------------------------
            # Scroll down.
            # -----------------------------------------------------

            print(
                "[RedBus] Scrolling result container for more buses..."
            )

            scrolled = False

            try:

                # -------------------------------------------------
                # RedBus can virtualize its result list. In that
                # situation only a small number of cards (often 10)
                # exist in the DOM at one time. Scrolling the browser
                # window alone may therefore not load the next buses.
                #
                # We first scroll the last currently rendered card
                # into view and then explicitly scroll its nearest
                # scrollable parent.
                # -------------------------------------------------

                current_cards = page.locator(
                    primary_selector
                )

                current_count = await current_cards.count()

                if current_count == 0:

                    current_cards = page.locator(
                        fallback_selector
                    )

                    current_count = await current_cards.count()

                if current_count > 0:

                    last_card = current_cards.nth(
                        current_count - 1
                    )

                    # -------------------------------------------------
                    # Bring the last visible card into the viewport.
                    # -------------------------------------------------

                    try:

                        await last_card.scroll_into_view_if_needed()

                        scrolled = True

                        print(
                            "[RedBus] Last visible bus "
                            "scrolled into view."
                        )

                    except Exception as e:

                        print(
                            "[RedBus] scroll_into_view failed:",
                            e
                        )

                    # -------------------------------------------------
                    # Find the nearest internal scrollable parent.
                    # This is important for RedBus virtualized lists.
                    # -------------------------------------------------

                    try:

                        scroll_result = await last_card.evaluate(
                            """
                            (element) => {

                                let current = element.parentElement;

                                while (current) {

                                    const style =
                                        window.getComputedStyle(current);

                                    const canScroll =
                                        (
                                            style.overflowY === "auto" ||
                                            style.overflowY === "scroll" ||
                                            style.overflowY === "overlay"
                                        ) &&
                                        current.scrollHeight >
                                        current.clientHeight;

                                    if (canScroll) {

                                        const oldTop =
                                            current.scrollTop;

                                        current.scrollTop =
                                            current.scrollTop +
                                            Math.max(
                                                700,
                                                current.clientHeight * 0.8
                                            );

                                        return {
                                            found: true,
                                            oldTop: oldTop,
                                            newTop: current.scrollTop,
                                            scrollHeight: current.scrollHeight,
                                            clientHeight: current.clientHeight
                                        };
                                    }

                                    current = current.parentElement;
                                }

                                // No internal result container was found.
                                // Fall back to the browser window.
                                window.scrollBy(
                                    0,
                                    Math.max(
                                        700,
                                        window.innerHeight * 0.8
                                    )
                                );

                                return {
                                    found: false,
                                    oldTop: 0,
                                    newTop: window.scrollY,
                                    scrollHeight: document.documentElement.scrollHeight,
                                    clientHeight: window.innerHeight
                                };
                            }
                            """
                        )

                        print(
                            "[RedBus] Scroll result:",
                            scroll_result
                        )

                        scrolled = True

                    except Exception as e:

                        print(
                            "[RedBus] Container scroll failed:",
                            e
                        )

            except Exception as e:

                print(
                    "[RedBus] Advanced scrolling failed:",
                    e
                )

            # -------------------------------------------------
            # Final fallback: mouse wheel.
            # -------------------------------------------------

            if not scrolled:

                try:

                    await page.mouse.wheel(
                        0,
                        1500
                    )

                    print(
                        "[RedBus] Used mouse-wheel fallback."
                    )

                except Exception:

                    try:

                        await page.evaluate(
                            """
                            () => {
                                window.scrollBy(
                                    0,
                                    1500
                                );
                            }
                            """
                        )

                        print(
                            "[RedBus] Used JavaScript "
                            "window-scroll fallback."
                        )

                    except Exception as e:

                        print(
                            "[RedBus] All scrolling methods failed:",
                            e
                        )

            # -------------------------------------------------
            # Give RedBus time to render/recycle the next cards.
            # -------------------------------------------------

            await page.wait_for_timeout(2500)

            # -------------------------------------------------
            # RedBus may keep background requests active, so
            # networkidle is only a short optional wait.
            # -------------------------------------------------

            try:

                await page.wait_for_load_state(
                    "networkidle",
                    timeout=3000
                )

            except Exception:

                pass

            await page.wait_for_timeout(1000)

        # =========================================================
        # FINAL RESULTS
        # =========================================================

        results = list(
            unique_buses.values()
        )

        # Safety slice.
        results = results[
            : self.MAX_BUSES
        ]

        print()
        print("=" * 60)
        print(
            f"[RedBus] Extraction finished."
        )
        print(
            f"[RedBus] Returning "
            f"{len(results)} buses."
        )
        print("=" * 60)

        return results

    # =============================================================
    # SAFE TEXT EXTRACTION
    # =============================================================

    async def safe_text(
        self,
        parent,
        selector,
    ):

        try:

            locator = parent.locator(
                selector
            )

            if await locator.count() == 0:
                return None

            text = await locator.first.inner_text()

            if text is None:
                return None

            return text.strip()

        except Exception:

            return None

    # =============================================================
    # PARSE PRICE
    # =============================================================

    @staticmethod
    def parse_price(value):

        if not value:
            return None

        try:

            # Examples:
            #
            # ₹1,669
            # ₹1669
            # 1669 INR

            cleaned = re.sub(
                r"[^\d.]",
                "",
                str(value),
            )

            if not cleaned:
                return None

            return float(cleaned)

        except Exception:

            return None

    # =============================================================
    # PARSE INTEGER
    # =============================================================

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
                match.group(0).replace(
                    ",",
                    "",
                )
            )

        except Exception:

            return None

    # =============================================================
    # PARSE FLOAT
    # =============================================================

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