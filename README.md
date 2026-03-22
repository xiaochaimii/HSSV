# HSSV Cat Spay Surgery Slot Monitor

Monitors the [HSSV vaccination appointment page](https://www.hssv.org/vaccination-appointment-request/) for available **Cat Spay Surgery** slots. When a slot opens, it sends notifications, opens a browser, selects the first available slot, and auto-fills the booking form with your details.

## How it works

The HSSV booking system uses a [Vetter Software](https://vettersoftware.com/) widget embedded in an iframe. The monitor uses [Playwright](https://playwright.dev/python/) to:

1. Load the appointment page and dismiss any popups
2. Click "Request Appointment" in the Vetter widget
3. Select "Cat Spay/Neuter Appointment" → "Cat Spay Surgery"
4. Click "Next" to view the calendar
5. Check up to **9 pages (~2 months)** of dates by clicking the forward arrow
6. If slots are found, send notifications with the **date and available times**
7. Open a visible browser, navigate to the page with slots, select the **first available time**
8. Auto-fill the booking form (name, address, phone, etc.) from `.env`
9. Leave the browser open for you to review and submit

Slots are opened on the **21st of each month** for the following month.

## Setup

```bash
# 1. Install dependencies
./setup.sh

# 2. Activate the virtual environment
source venv/bin/activate

# 3. Copy .env.example and fill in your details
cp .env.example .env
#    Edit .env with your Gmail credentials and booking info
#    See .env.example for all available fields
```

## Usage

```bash
# Single check (headless)
python monitor.py --once

# Single check with visible browser
python monitor.py --once --no-headless

# Test notifications (desktop + SMS + email + open browser)
python monitor.py --notify-test

# Continuous monitoring (every 30 minutes)
python monitor.py --loop

# Custom interval (e.g., every 10 minutes)
python monitor.py --loop --interval 600
```

## Running in the background

### Option 1: nohup (quick, runs until you reboot)

```bash
cd /path/to/HSSV
source venv/bin/activate
nohup python monitor.py --loop &
```

This keeps the monitor running even after you close the terminal. To stop it:

```bash
# Find the process
ps aux | grep monitor.py

# Kill it (replace 12345 with the actual PID)
kill 12345
```

### Option 2: launchd (persistent, survives reboots)

This runs the monitor every 30 minutes automatically, even after restarting your Mac.

**Start:**

```bash
cp com.hssv.monitor.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.hssv.monitor.plist
```

**Stop:**

```bash
launchctl unload ~/Library/LaunchAgents/com.hssv.monitor.plist
```

**Check if it's running:**

```bash
launchctl list | grep hssv
```

### Logs

All checks are logged to `logs/monitor.log`. To watch live:

```bash
tail -f logs/monitor.log
```

## Notifications

When a slot is found, the monitor:

1. **Desktop notification** — macOS alert with "Glass" sound
2. **SMS** — sent via carrier email-to-SMS gateway (e.g., T-Mobile: `@tmomail.net`)
3. **Email** — sent via Gmail SMTP with subject "HSSV Alert: Cat Spay Surgery"
4. **Opens browser** — navigates to the slot, selects the first available time, and auto-fills the booking form for you to review and submit

## Files

| File | Description |
|------|-------------|
| `monitor.py` | Main monitoring script |
| `discover.py` | Interactive browser for inspecting the booking widget |
| `setup.sh` | Installs venv, Playwright, and Chromium |
| `.env` | Gmail and SMS gateway credentials (gitignored) |
| `com.hssv.monitor.plist` | launchd config for background scheduling |
| `screenshots/` | Screenshots from each check (gitignored) |
| `logs/` | Log files (gitignored) |
