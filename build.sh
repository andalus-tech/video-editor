#!/bin/bash
set -e

# Activate venv
if [ ! -d "venv" ]; then
  echo "No venv found. Run setup.sh first."
  exit 1
fi
source venv/bin/activate

echo "Building YT Downloader & Video Editor..."

# Locate yt-dlp's own PyInstaller hook directory
YTDLP_HOOK_DIR=$(python -c "import yt_dlp.__pyinstaller as h; import os; print(os.path.dirname(h.__file__))")

pyinstaller \
  --onefile \
  --name "YT-Downloader" \
  -y \
  --additional-hooks-dir "$YTDLP_HOOK_DIR" \
  --collect-all yt_dlp \
  --collect-all customtkinter \
  --hidden-import yt_dlp.compat._legacy \
  --hidden-import yt_dlp.compat._deprecated \
  --hidden-import yt_dlp.utils._legacy \
  --hidden-import yt_dlp.utils._deprecated \
  main.py

echo ""
echo "Done! Binary at: dist/YT-Downloader"
echo ""
echo "If macOS blocks it, run:"
echo "  xattr -d com.apple.quarantine dist/YT-Downloader"
