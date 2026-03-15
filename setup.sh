#!/bin/bash
set -e

echo "=== YT Downloader & Video Editor — Setup ==="
echo ""

# ── Homebrew dependencies ─────────────────────────────────────────

if ! command -v brew &>/dev/null; then
  echo "Homebrew not found. Install it first: https://brew.sh"
  exit 1
fi

echo "[1/4] Checking ffmpeg..."
if ! command -v ffmpeg &>/dev/null; then
  echo "  Installing ffmpeg..."
  brew install ffmpeg
else
  echo "  ffmpeg already installed."
fi

echo "[2/4] Checking VLC (for in-app video preview)..."
if [ ! -d "/Applications/VLC.app" ]; then
  echo "  Installing VLC..."
  brew install --cask vlc
else
  echo "  VLC already installed."
fi

echo "[3/4] Checking python-tk (for GUI)..."
PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
if ! python3 -c "import tkinter" &>/dev/null; then
  echo "  Installing python-tk@${PY_VER}..."
  brew install "python-tk@${PY_VER}" || echo "  Warning: could not install python-tk@${PY_VER} — try manually."
else
  echo "  python-tk already available."
fi

# ── Python virtual environment ────────────────────────────────────

echo "[4/4] Setting up Python virtual environment..."
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo ""
echo "✓ Setup complete!"
echo ""
echo "  Run the app:       source venv/bin/activate && python main.py"
echo "  Build executable:  bash build.sh"
