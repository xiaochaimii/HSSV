#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== HSSV Monitor Setup ==="

# Create virtual environment
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi

# Activate and install dependencies
source venv/bin/activate
echo "Installing dependencies..."
pip install --quiet playwright twilio python-dotenv

# Install Chromium for Playwright
echo "Installing Chromium browser..."
python -m playwright install chromium

# Create directories
mkdir -p screenshots logs

# Create .env template if it doesn't exist
if [ ! -f ".env" ]; then
    cat > .env <<'EOF'
TWILIO_ACCOUNT_SID=ACxxxxx
TWILIO_AUTH_TOKEN=xxxxx
TWILIO_FROM_NUMBER=+1xxxxxxxxxx
NOTIFY_PHONE_NUMBER=+1xxxxxxxxxx
EOF
    echo "Created .env template — fill in your Twilio credentials."
fi

# Create .gitignore
cat > .gitignore <<'EOF'
venv/
.env
screenshots/
logs/
__pycache__/
EOF

echo ""
echo "Setup complete! Next steps:"
echo "  1. Edit .env with your Twilio credentials"
echo "  2. Run: source venv/bin/activate"
echo "  3. Run: python discover.py"
