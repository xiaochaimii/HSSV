#!/usr/bin/env python3
"""
Interactive discovery script for HSSV appointment booking widget.
Opens a visible browser so you can inspect the DOM and identify selectors.
Screenshots are saved to screenshots/ at each step.
"""

import os
import asyncio
from playwright.async_api import async_playwright

SCREENSHOTS_DIR = "screenshots"
URL = "https://www.hssv.org/vaccination-appointment-request/"


async def main():
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=500)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})

        # Step 1: Navigate to the appointment page
        print(f"Navigating to {URL} ...")
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        await page.screenshot(path=f"{SCREENSHOTS_DIR}/01_page_loaded.png", full_page=True)
        print("Screenshot: 01_page_loaded.png")

        # Step 2: Click "REQUEST APPOINTMENT" button
        print("Looking for 'Request Appointment' button...")
        try:
            # Try multiple selectors
            btn = await page.query_selector('a:has-text("REQUEST APPOINTMENT")') \
                or await page.query_selector('a:has-text("Request Appointment")') \
                or await page.query_selector('button:has-text("Request Appointment")')
            if btn:
                text = await btn.text_content()
                href = await btn.get_attribute("href")
                print(f"  Found button: '{text.strip()}' href='{href}'")
                await btn.click()
                print("  Clicked! Waiting for next page/widget...")
                await page.wait_for_timeout(8000)
                await page.screenshot(path=f"{SCREENSHOTS_DIR}/03_after_click_request.png", full_page=True)
                print("Screenshot: 03_after_click_request.png")
            else:
                print("  Button not found with text selectors, trying broader search...")
                all_links = await page.query_selector_all("a")
                for link in all_links:
                    text = await link.text_content()
                    if text and "request" in text.lower() and "appointment" in text.lower():
                        href = await link.get_attribute("href")
                        print(f"  Found link: '{text.strip()}' href='{href}'")
                        await link.click()
                        await page.wait_for_timeout(8000)
                        await page.screenshot(path=f"{SCREENSHOTS_DIR}/03_after_click_request.png", full_page=True)
                        print("Screenshot: 03_after_click_request.png")
                        break
        except Exception as e:
            print(f"  Error clicking request button: {e}")
            await page.screenshot(path=f"{SCREENSHOTS_DIR}/03_error.png", full_page=True)

        # Step 3: Inspect current state - frames, buttons, content
        print(f"\nCurrent URL: {page.url}")
        frames = page.frames
        print(f"Found {len(frames)} frames:")
        for i, frame in enumerate(frames):
            print(f"  Frame {i}: {frame.url}")

        # Step 4: Search all frames for relevant content
        for i, frame in enumerate(frames):
            print(f"\nInspecting Frame {i} ({frame.url[:100]})...")
            try:
                # Look for all clickable elements
                elements = await frame.query_selector_all("a, button, [role='button'], input[type='submit'], .btn, [class*='button']")
                for el in elements:
                    text = (await el.text_content() or "").strip()
                    if text and len(text) < 100:
                        tag = await el.evaluate("el => el.tagName")
                        cls = await el.get_attribute("class") or ""
                        print(f"    <{tag} class='{cls[:60]}'> '{text[:80]}'")
            except Exception as e:
                print(f"  Error: {e}")

        # Step 5: Look for spay/neuter related content
        print("\n--- Searching for spay/neuter keywords ---")
        for i, frame in enumerate(frames):
            try:
                content = await frame.content()
                for keyword in ["spay", "neuter", "cat", "surgery", "appointment type", "select"]:
                    if keyword in content.lower():
                        print(f"  Frame {i} contains '{keyword}'")
            except Exception:
                pass

        # Step 6: Try to find and click appointment type options
        print("\n--- Looking for appointment type selection ---")
        for i, frame in enumerate(frames):
            try:
                options = await frame.query_selector_all("select option, [class*='option'], [class*='type'], [class*='service'], li, .list-item")
                for opt in options:
                    text = (await opt.text_content() or "").strip()
                    if text and any(kw in text.lower() for kw in ["spay", "neuter", "cat", "surgery", "feline"]):
                        print(f"  Frame {i}: Found option '{text}'")
            except Exception:
                pass

        # Step 7: Take a screenshot of full page state
        await page.screenshot(path=f"{SCREENSHOTS_DIR}/04_final_state.png", full_page=True)
        print("\nScreenshot: 04_final_state.png")

        # Step 8: Pause for manual inspection
        print("\n" + "=" * 60)
        print("Browser is open. Inspect the page manually.")
        print("Press Ctrl+C in terminal when done.")
        print("=" * 60)

        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            print("\nClosing browser.")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
