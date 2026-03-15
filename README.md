# YT Downloader & Video Editor

A macOS desktop app for downloading YouTube videos and trimming local video files — all from a single GUI window.

---

## Features

### Download tab
- Paste a YouTube URL and fetch available resolutions
- Choose quality (1080p, 720p, 480p, etc.) before downloading
- Real-time progress bar with speed and ETA
- Saves as MP4 to any folder

### Edit Video tab
- **Embedded video player** — watch your video inside the app
- **Seek bar** — drag to scrub through the video; pauses during scrub, resumes after
- **Skip buttons** — ±1s and ±5s for precise navigation
- **Interactive timeline** — visual green/red bar showing kept and cut segments
  - Drag white handles to fine-tune cut boundaries frame-accurately
  - Click anywhere to seek to that point
- **Mark In / Mark Out** workflow — pause at a cut point, press the button, done
- **Multiple cuts** — mark as many segments as needed; each appears in the cut list
- **Non-destructive** — the original file is never modified; output is a new file
- Fast processing using ffmpeg stream copy (no re-encoding)

### Keyboard shortcuts (Edit tab)
| Key | Action |
|-----|--------|
| `Space` | Play / Pause |
| `[` | Mark In |
| `]` | Mark Out |

---

## Requirements

- macOS (Apple Silicon or Intel)
- [Homebrew](https://brew.sh)
- Python 3.10+

The setup script installs all other dependencies automatically.

---

## Installation

```bash
git clone <repo-url>
cd download-youtube
bash setup.sh
```

`setup.sh` will:
1. Install **ffmpeg** via Homebrew (video processing)
2. Install **VLC** via Homebrew Cask (in-app video playback)
3. Install **python-tk** for your Python version
4. Create a Python virtual environment and install all Python packages

---

## Running the app

```bash
source venv/bin/activate
python main.py
```

---

## Building a standalone executable

```bash
bash build.sh
```

This produces a single binary at `dist/YT-Downloader`. No Python installation required to run it.

> **Note:** The binary is large (~50 MB) because it bundles the Python runtime, yt-dlp, and all dependencies.
>
> VLC and ffmpeg are **not** bundled — they must be installed on the machine running the binary.

If macOS shows a security warning on first run:
```bash
xattr -d com.apple.quarantine dist/YT-Downloader
```

---

## How to use the editor

1. Open the **Edit Video** tab and browse to a video file
2. The video loads and plays in the app
3. **To mark a cut:**
   - Play or scrub to where the unwanted section starts
   - Press **[ Mark In** (or `[`)
   - Play or scrub to where it ends
   - Press **Mark Out ]** (or `]`)
4. The cut appears on the timeline (red) and in the cut list below
5. Repeat for additional cuts
6. Fine-tune by dragging the white handles on the timeline
7. Set an output path and press **Process**

---

## Project structure

```
main.py              — entry point
app.py               — main window, download tab
edit_tab.py          — edit tab UI and logic
video_player.py      — VLC-based embedded video player widget
timeline_widget.py   — interactive timeline canvas
downloader.py        — yt-dlp download logic
editor.py            — ffmpeg trim / cut / concat logic
requirements.txt     — Python dependencies
setup.sh             — one-command setup (brew + venv)
build.sh             — PyInstaller build script
```

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `yt-dlp` | YouTube downloading |
| `customtkinter` | Modern GUI framework |
| `python-vlc` | Embedded video playback |
| `pyinstaller` | Building the standalone binary |
| `ffmpeg` (system) | Video processing and merging |
| `VLC` (system) | Video playback engine |
