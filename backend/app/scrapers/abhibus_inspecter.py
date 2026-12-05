import asyncio

from playwright.async_api import async_playwright

from app.config import PLAYWRIGHT_HEADLESS


ABHIBUS_URL = "https://www.abhibus.com/"


async def inspect_abhibus():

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

        # ====================================================
        # REQUEST LOGGER
        # ====================================================

        def on_request(request):

            url = request.url

            interesting = any(
                word in url.lower()
                for word in [
                    "city",
                    "location",
                    "search",
                    "route",
                    "source",
                    "destination",
                    "autocomplete",
                    "api",
                ]
            )

            if interesting:

                print()
                print("[REQUEST]")
                print(request.method)
                print(url)

                try:

                    post_data = request.post_data

                    if post_data:
                        print("POST DATA:")
                        print(post_data)

                except Exception:
                    pass

        page.on(
            "request",
            on_request,
        )

        # ====================================================
        # RESPONSE LOGGER
        # ====================================================

        async def on_response(response):

            url = response.url

            interesting = any(
                word in url.lower()
                for word in [
                    "city",
                    "location",
                    "search",
                    "route",
                    "source",
                    "destination",
                    "autocomplete",
                    "api",
                ]
            )

            if not interesting:
                return

            print()
            print("[RESPONSE]")
            print(response.status)
            print(url)

            try:

                content_type = (
                    response.headers
                    .get("content-type", "")
                    .lower()
                )

                if "json" in content_type:

                    data = await response.json()

                    print("JSON RESPONSE:")
                    print(data)

            except Exception:
                pass

        page.on(
            "response",
            on_response,
        )

        # ====================================================
        # OPEN ABHIBUS
        # ====================================================

        print(
            "[Inspector] Opening AbhiBus..."
        )

        await page.goto(
            ABHIBUS_URL,
            wait_until="domcontentloaded",
            timeout=60000,
        )

        print(
            "[Inspector] Page loaded:"
        )

        print(
            page.url
        )

        await page.wait_for_timeout(
            3000
        )

        # ====================================================
        # SOURCE INPUT
        # ====================================================

        source = page.locator(
            'input[placeholder="Leaving From"]'
        ).first

        await source.wait_for(
            state="visible",
            timeout=15000,
        )

        print(
            "[Inspector] Source input found."
        )

        # ====================================================
        # TYPE CITY
        # ====================================================

        await source.click(
            force=True
        )

        await source.press(
            "Control+A"
        )

        await source.press(
            "Backspace"
        )

        print(
            "[Inspector] Typing Madurai..."
        )

        await source.press_sequentially(
            "Madurai",
            delay=150,
        )

        # ====================================================
        # WAIT
        # ====================================================

        print(
            "[Inspector] Waiting for "
            "autocomplete requests..."
        )

        await page.wait_for_timeout(
            5000
        )

        # ====================================================
        # PRINT PAGE TEXT
        # ====================================================

        print()
        print(
            "=" * 70
        )

        print(
            "VISIBLE PAGE TEXT"
        )

        print(
            "=" * 70
        )

        try:

            text = await page.locator(
                "body"
            ).inner_text()

            print(text)

        except Exception as e:

            print(
                "Could not read page text:",
                e,
            )

        print()
        print(
            "[Inspector] "
            "Keeping browser open."
        )

        # Keep browser open so you can manually inspect it.
        await page.wait_for_timeout(
            30000
        )

        await browser.close()


if __name__ == "__main__":

    asyncio.run(
        inspect_abhibus()
    )