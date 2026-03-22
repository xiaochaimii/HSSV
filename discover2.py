#!/usr/bin/env python3
"""Quick discovery: find what the Request Appointment button does."""

import asyncio
from playwright.async_api import async_playwright

URL = "https://www.hssv.org/vaccination-appointment-request/"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=300)
        context = await browser.new_context(viewport={"width": 1280, "height": 900})
        page = await context.new_page()

        # Listen for new pages (popups)
        context.on("page", lambda new_page: print(f"  NEW PAGE OPENED: {new_page.url}"))

        print(f"Loading {URL} ...")
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)

        # Find all links with "request" and "appointment"
        print("\nAll links on page:")
        links = await page.query_selector_all("a")
        for link in links:
            text = (await link.text_content() or "").strip()
            href = await link.get_attribute("href") or ""
            target = await link.get_attribute("target") or ""
            if "request" in text.lower() or "appointment" in text.lower():
                print(f"  text='{text}' href='{href}' target='{target}'")

        # Click the button and handle popup/navigation
        print("\nClicking 'REQUEST APPOINTMENT'...")
        try:
            async with context.expect_page(timeout=15000) as new_page_info:
                await page.click('a:has-text("REQUEST APPOINTMENT")')
            new_page = await new_page_info.value
            await new_page.wait_for_load_state("domcontentloaded")
            await new_page.wait_for_timeout(8000)
            print(f"  New page URL: {new_page.url}")
            await new_page.screenshot(path="screenshots/05_new_page.png", full_page=True)
            print("  Screenshot: 05_new_page.png")

            # Explore the new page
            frames = new_page.frames
            print(f"  Frames: {len(frames)}")
            for i, frame in enumerate(frames):
                print(f"    Frame {i}: {frame.url[:120]}")

            # Find all clickable elements on new page
            print("\n  Buttons/links on new page:")
            for frame in new_page.frames:
                elements = await frame.query_selector_all("a, button, [role='button'], input[type='submit']")
                for el in elements:
                    text = (await el.text_content() or "").strip()
                    if text and len(text) < 120:
                        print(f"    '{text}'")

        except Exception as e:
            print(f"  No popup opened, checking same page. Error: {e}")
            print(f"  Current URL: {page.url}")
            await page.wait_for_timeout(5000)
            await page.screenshot(path="screenshots/05_same_page.png", full_page=True)
            print("  Screenshot: 05_same_page.png")

        print("\nBrowser open for inspection. Ctrl+C to close.")
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            pass
        await browser.close()

asyncio.run(main())
