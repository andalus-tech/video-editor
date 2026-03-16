import os
import shutil
import yt_dlp


def get_formats(url):
    """Return (title, formats) where formats is a list of {height, format_id, merged, label}."""
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    title = info.get("title", "video")
    picked = _pick_formats(info.get("formats", []))
    if not picked:
        picked = [{"height": None, "format_id": "best", "merged": True, "label": "Best Available"}]
    return title, picked


def download(url, chosen, output_dir, progress_hook=None):
    ydl_opts = {
        "format": _build_selector(chosen),
        "merge_output_format": "mp4",
        "outtmpl": os.path.join(output_dir, "%(title)s.%(ext)s"),
        "ffmpeg_location": shutil.which("ffmpeg") or "ffmpeg",
    }
    if progress_hook:
        ydl_opts["progress_hooks"] = [progress_hook]
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])


def _pick_formats(formats):
    options, seen = [], set()
    # Pass 1: merged MP4 with both video and audio (YouTube-style)
    for f in formats:
        h = f.get("height")
        if h and f.get("ext") == "mp4" and f.get("acodec") != "none" and f.get("vcodec") != "none" and h not in seen:
            options.append({"height": h, "format_id": f["format_id"], "merged": True, "label": f"{h}p"})
            seen.add(h)
    # Pass 2: video-only streams (will be merged with audio by yt-dlp)
    for f in formats:
        h = f.get("height")
        if h and f.get("vcodec") != "none" and f.get("acodec") == "none" and h not in seen:
            options.append({"height": h, "format_id": f["format_id"], "merged": False, "label": f"{h}p"})
            seen.add(h)
    # Pass 3: any remaining format with height info (e.g. HLS/DASH streams)
    for f in formats:
        h = f.get("height")
        if h and h not in seen:
            options.append({"height": h, "format_id": f["format_id"], "merged": True, "label": f"{h}p"})
            seen.add(h)
    options.sort(key=lambda x: x["height"], reverse=True)
    return options


def _build_selector(chosen):
    h = chosen.get("height")
    if h is None:
        return "bestvideo+bestaudio/best"
    if chosen["merged"]:
        return f"bestvideo[height={h}][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height={h}]+bestaudio/best[height={h}]"
    return f"bestvideo[height={h}]+bestaudio[ext=m4a]/bestvideo[height={h}]+bestaudio/best[height<={h}]"
