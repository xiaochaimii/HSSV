#!/usr/bin/env python3
"""
HSSV Cat Spay Surgery appointment monitor.

Usage:
    python monitor.py --once              # Single check (for launchd)
    python monitor.py --once --no-headless  # Single check with visible browser
    python monitor.py --notify-test       # Test notifications without checking
    python monitor.py --loop              # Continuous loop (every 30 min)
"""

import argparse
import logging
import os
import smtplib
import subprocess
from datetime import datetime
from email.mime.text import MIMEText
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

# Setup
SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

LOG_DIR = SCRIPT_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
SCREENSHOTS_DIR = SCRIPT_DIR / "screenshots"
SCREENSHOTS_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "monitor.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("hssv")

URL = "https://www.hssv.org/vaccination-appointment-request/"

# Vetter Software booking widget selectors (discovered via discover.py)
REASON_VALUE = "a1b69d3b-853d-4e"  # "Cat Spay/Neuter Appointment"
PROVIDER_LABEL = "Cat Spay Surgery"


def send_desktop_notification(message: str):
    """Send a macOS desktop notification with sound."""
    subprocess.run(
        [
            "osascript",
            "-e",
            f'display notification "{message}" with title "HSSV Alert" sound name "Glass"',
        ],
        check=False,
    )
    log.info("Desktop notification sent.")


def send_email(body: str):
    """Send an email via Gmail SMTP."""
    gmail_address = os.getenv("GMAIL_ADDRESS")
    gmail_password = os.getenv("GMAIL_APP_PASSWORD")
    notify_email = os.getenv("NOTIFY_EMAIL")

    if not all([gmail_address, gmail_password, notify_email]):
        log.warning("Gmail credentials not configured — skipping email.")
        return

    try:
        msg = MIMEText(body)
        msg["Subject"] = "HSSV Alert: Cat Spay Surgery"
        msg["From"] = gmail_address
        msg["To"] = notify_email

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_address, gmail_password)
            server.sendmail(gmail_address, notify_email, msg.as_string())
        log.info(f"Email sent to {notify_email}.")
    except Exception as e:
        log.error(f"Failed to send email: {e}")


def send_sms(message: str):
    """Send an SMS via T-Mobile email-to-SMS gateway."""
    gmail_address = os.getenv("GMAIL_ADDRESS")
    gmail_password = os.getenv("GMAIL_APP_PASSWORD")
    sms_email = os.getenv("SMS_EMAIL")

    if not all([gmail_address, gmail_password, sms_email]):
        log.warning("SMS email gateway not configured — skipping SMS.")
        return

    try:
        msg = MIMEText(message)
        msg["From"] = gmail_address
        msg["To"] = sms_email

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_address, gmail_password)
            server.sendmail(gmail_address, sms_email, msg.as_string())
        log.info(f"SMS sent via email gateway to {sms_email}.")
    except Exception as e:
        log.error(f"Failed to send SMS: {e}")


def notify(message: str, url: str = URL):
    """Send all notifications."""
    send_desktop_notification(message)
    send_sms(f"{message}\n\nBook now: {url}")
    send_email(f"{message}\n\nBook now: {url}")


def dismiss_popup(page):
    """Dismiss the donation popup if it appears."""
    try:
        close_btn = page.query_selector("button.mfp-close")
        if close_btn and close_btn.is_visible():
            close_btn.click()
            log.info("Dismissed donation popup.")
            page.wait_for_timeout(500)
    except Exception:
        pass


def find_vetter_frame(page):
    """Find the Vetter Software booking iframe."""
    for frame in page.frames:
        if "vetter" in frame.url.lower():
            return frame
    return None


def navigate_to_calendar(page, vetter):
    """Navigate through the booking widget to reach the calendar. Returns vetter frame."""
    # Click "Request Appointment" button
    btn = vetter.wait_for_selector("button.btn-vetter", timeout=10000)
    btn.evaluate("el => el.click()")
    log.info("Clicked 'Request Appointment'.")
    page.wait_for_timeout(2000)

    # Select "Cat Spay/Neuter Appointment" from reason dropdown
    selects = vetter.query_selector_all("select")
    if len(selects) < 2:
        raise RuntimeError("Could not find dropdown selects in Vetter widget!")

    selects[0].select_option(value=REASON_VALUE)
    log.info("Selected 'Cat Spay/Neuter Appointment'.")
    page.wait_for_timeout(3000)

    # Select "Cat Spay Surgery" from provider dropdown
    selects = vetter.query_selector_all("select")
    selects[1].select_option(label=PROVIDER_LABEL)
    log.info("Selected 'Cat Spay Surgery'.")
    page.wait_for_timeout(2000)

    # Click "Next" to show the calendar
    next_btn = vetter.query_selector("button.btn-primary")
    next_btn.evaluate("el => el.click()")
    log.info("Clicked 'Next'.")

    # Wait for calendar to render
    vetter.wait_for_selector("button.btn-light", timeout=30000)
    page.wait_for_timeout(2000)


def click_forward_arrow(vetter, page):
    """Click the forward arrow to go to the next week. Returns True if successful."""
    # Get current dates to detect when calendar updates
    old_labels = vetter.query_selector_all("fieldset.fluid-container label.text-center")
    old_text = "".join(l.text_content() for l in old_labels) if old_labels else ""

    nav_buttons = vetter.query_selector_all("button.btn-navigation")
    for nav_btn in nav_buttons:
        text = (nav_btn.text_content() or "").strip()
        disabled = nav_btn.get_attribute("disabled")
        if text == ">" and disabled is None:
            nav_btn.evaluate("el => el.click()")
            # Wait for calendar to actually update (up to 15s)
            for _ in range(30):
                page.wait_for_timeout(500)
                new_labels = vetter.query_selector_all("fieldset.fluid-container label.text-center")
                new_text = "".join(l.text_content() for l in new_labels) if new_labels else ""
                if new_text and new_text != old_text:
                    break
            page.wait_for_timeout(1000)
            return True
    return False


def get_slot_details(vetter):
    """Check current calendar page for available slots. Returns list of (date, time) tuples."""
    # Get date labels (e.g. "Mon\nMar 30")
    date_labels = vetter.query_selector_all("fieldset.fluid-container label.text-center")

    # Get day columns — each column has a label and a button
    columns = vetter.query_selector_all("fieldset.fluid-container .btn-group-toggle")

    slots = []
    for col in columns:
        label = col.query_selector("label.text-center")
        if not label:
            continue
        date_text = " ".join(label.text_content().strip().split())  # e.g. "Wed Apr 1"

        btns = col.query_selector_all("button.btn-light")
        for btn in btns:
            disabled = btn.get_attribute("disabled")
            time_text = (btn.text_content() or "").strip()
            if disabled is None and time_text != "-":
                slots.append((date_text, time_text))

    return slots


def check_for_slots(headless: bool = True) -> list:
    """
    Navigate to HSSV booking page, click through to Cat Spay Surgery,
    and check for available slots across multiple weeks.

    Returns a list of (date, time) tuples if slots were found, empty list otherwise.
    Also returns the number of forward clicks needed to reach the slots page.
    """
    log.info("Starting slot check...")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1280, "height": 1200})

        try:
            # Step 1: Load the page
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(10000)
            dismiss_popup(page)
            log.info("Page loaded.")

            # Step 2: Find Vetter booking iframe
            vetter = find_vetter_frame(page)
            if not vetter:
                log.error("Vetter booking iframe not found!")
                page.screenshot(path=str(SCREENSHOTS_DIR / f"error_no_iframe_{datetime.now():%Y%m%d_%H%M%S}.png"))
                return [], 0

            log.info(f"Found Vetter iframe: {vetter.url[:80]}")

            # Step 3-6: Navigate to calendar
            navigate_to_calendar(page, vetter)

            # Step 7: Check for available slots across multiple weeks (~2 months)
            MAX_PAGES = 9

            for page_num in range(MAX_PAGES):
                page.screenshot(path=str(SCREENSHOTS_DIR / f"check_{datetime.now():%Y%m%d_%H%M%S}_page{page_num}.png"))

                slots = get_slot_details(vetter)
                if slots:
                    log.info(f"SLOTS FOUND on page {page_num + 1}! {slots}")
                    return slots, page_num

                log.info(f"No slots on page {page_num + 1}.")

                if page_num < MAX_PAGES - 1:
                    if not click_forward_arrow(vetter, page):
                        log.info("No forward arrow found or it's disabled — reached end of calendar.")
                        break

            log.info("No slots available across all checked weeks.")
            return [], 0

        except Exception as e:
            log.error(f"Error during check: {e}")
            try:
                page.screenshot(path=str(SCREENSHOTS_DIR / f"error_{datetime.now():%Y%m%d_%H%M%S}.png"))
            except Exception:
                pass
            return [], 0

        finally:
            browser.close()


def fill_booking_form(vetter, page):
    """Fill out the booking form with details from .env."""
    form_fields = {
        "firstName": os.getenv("FIRST_NAME", ""),
        "lastName": os.getenv("LAST_NAME", ""),
        "email": os.getenv("BOOKING_EMAIL", ""),
        "zipcode": os.getenv("ZIPCODE", ""),
        "city": os.getenv("CITY", ""),
        "state": os.getenv("STATE", ""),
        "country": os.getenv("COUNTRY", ""),
        "mnumber": os.getenv("MOBILE", ""),
        "patient": os.getenv("PET_NAME", ""),
        "breed": os.getenv("BREED", ""),
    }

    for field_name, value in form_fields.items():
        if not value:
            continue
        input_el = vetter.query_selector(f'input[name="{field_name}"]')
        if input_el:
            input_el.fill(value)
            log.info(f"Filled {field_name}.")

    # Address field uses a Vue autocomplete component — type slowly and pick first suggestion
    address = os.getenv("ADDRESS", "")
    if address:
        address_input = vetter.query_selector('input#address')
        if address_input:
            address_input.click()
            address_input.type(address, delay=50)
            page.wait_for_timeout(2000)
            # Click the first autocomplete suggestion
            suggestion = vetter.query_selector(".vue-simple-suggest .suggestions .suggest-item")
            if suggestion:
                suggestion.click()
                log.info("Filled address and selected first suggestion.")
            else:
                log.info("Filled address (no autocomplete suggestions found).")

    log.info("Form filled out.")


def open_booking_and_fill(forward_clicks: int):
    """Open a visible browser, navigate to the first available slot, and fill the form."""
    log.info(f"Opening browser to booking page (will click forward {forward_clicks} times)...")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 1280, "height": 1200})

        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(10000)
            dismiss_popup(page)

            vetter = find_vetter_frame(page)
            if not vetter:
                log.error("Could not open booking page — iframe not found.")
                return

            navigate_to_calendar(page, vetter)

            for i in range(forward_clicks):
                success = False
                for attempt in range(3):
                    if click_forward_arrow(vetter, page):
                        success = True
                        break
                    log.warning(f"Forward click {i + 1} attempt {attempt + 1} failed, retrying...")
                    page.wait_for_timeout(2000)
                if not success:
                    log.warning(f"Could not click forward on click {i + 1} after 3 attempts.")
                    break

            # Click the first available slot — if not on this page, keep clicking forward
            slot_clicked = False
            for _ in range(forward_clicks + 3):  # check current page + a few more
                day_buttons = vetter.query_selector_all("button.btn-light")
                for btn in day_buttons:
                    disabled = btn.get_attribute("disabled")
                    text = (btn.text_content() or "").strip()
                    if disabled is None and text != "-":
                        btn.evaluate("el => el.click()")
                        log.info(f"Selected first available slot: {text}")
                        slot_clicked = True
                        break
                if slot_clicked:
                    break
                log.info("No slots on current page, clicking forward...")
                if not click_forward_arrow(vetter, page):
                    break

            page.wait_for_timeout(2000)

            # Click "Next" to go to the form
            next_btn = vetter.query_selector("button.btn-primary")
            if next_btn:
                next_btn.evaluate("el => el.click()")
                log.info("Clicked 'Next' to go to form.")
            page.wait_for_timeout(3000)

            # Fill out the form
            fill_booking_form(vetter, page)

            log.info("Browser is open with form filled. Review and submit manually.")
            # Keep the browser open so the user can review and submit
            page.wait_for_timeout(600000)  # 10 minutes

        except Exception as e:
            log.error(f"Error opening booking page: {e}")
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description="HSSV Cat Spay Surgery slot monitor")
    parser.add_argument("--once", action="store_true", help="Run a single check and exit")
    parser.add_argument("--loop", action="store_true", help="Run continuously every 30 minutes")
    parser.add_argument("--no-headless", action="store_true", help="Show the browser window")
    parser.add_argument("--notify-test", action="store_true", help="Test notifications and exit")
    parser.add_argument("--interval", type=int, default=1800, help="Loop interval in seconds (default: 1800)")
    args = parser.parse_args()

    headless = not args.no_headless

    if args.notify_test:
        log.info("Testing notifications...")
        notify("Test: HSSV Cat Spay Surgery slot monitor is working!")
        log.info("Notification test complete.")
        return

    if args.once:
        slots, forward_clicks = check_for_slots(headless=headless)
        if slots:
            # Build message with dates and times
            slot_details = ", ".join(f"{date} at {time}" for date, time in slots)
            message = f"Cat Spay Surgery slots found at HSSV! Available: {slot_details}"
            notify(message)
            open_booking_and_fill(forward_clicks)
        else:
            log.info("No slots found.")
        return

    if args.loop:
        import time

        log.info(f"Starting monitoring loop (interval: {args.interval}s)...")
        while True:
            slots, forward_clicks = check_for_slots(headless=headless)
            if slots:
                slot_details = ", ".join(f"{date} at {time}" for date, time in slots)
                message = f"Cat Spay Surgery slots found at HSSV! Available: {slot_details}"
                notify(message)
                open_booking_and_fill(forward_clicks)
            else:
                log.info("No slots found. Will check again.")
            time.sleep(args.interval)

    # Default: show help
    parser.print_help()


if __name__ == "__main__":
    main()
