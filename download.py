#!/usr/bin/env python3
import sys
import yt_dlp


def get_formats(yt_dlp, url):
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return info


def pick_format(formats):
    # Collect unique resolutions from mp4 video+audio combos and separate video streams
    options = []
    seen_heights = set()

    # Prefer merged formats (video+audio in one)
    for f in formats:
        height = f.get("height")
        ext = f.get("ext")
        acodec = f.get("acodec", "none")
        vcodec = f.get("vcodec", "none")
        if (
            height
            and ext == "mp4"
            and acodec != "none"
            and vcodec != "none"
            and height not in seen_heights
        ):
            options.append({"height": height, "format_id": f["format_id"], "merged": True})
            seen_heights.add(height)

    # Also include video-only streams that can be merged with audio
    for f in formats:
        height = f.get("height")
        vcodec = f.get("vcodec", "none")
        acodec = f.get("acodec", "none")
        if (
            height
            and vcodec != "none"
            and acodec == "none"
            and height not in seen_heights
        ):
            options.append({"height": height, "format_id": f["format_id"], "merged": False})
            seen_heights.add(height)

    options.sort(key=lambda x: x["height"], reverse=True)
    return options


def main():
    if len(sys.argv) < 2:
        url = input("Enter YouTube URL: ").strip()
    else:
        url = sys.argv[1]

    print(f"\nFetching video info...")
    info = get_formats(yt_dlp, url)
    title = info.get("title", "video")
    print(f"Title: {title}")

    formats = info.get("formats", [])
    options = pick_format(formats)

    if not options:
        print("No MP4 formats found, downloading best available...")
        format_selector = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
    elif len(options) == 1:
        print(f"\nOnly one resolution available: {options[0]['height']}p")
        chosen = options[0]
        format_selector = _build_selector(chosen)
    else:
        print("\nAvailable resolutions:")
        for i, opt in enumerate(options):
            label = f"{opt['height']}p"
            print(f"  [{i + 1}] {label}")

        while True:
            try:
                choice = input(f"\nSelect resolution [1-{len(options)}] (or press Enter for best): ").strip()
                if choice == "":
                    chosen = options[0]
                    break
                idx = int(choice) - 1
                if 0 <= idx < len(options):
                    chosen = options[idx]
                    break
                print(f"Please enter a number between 1 and {len(options)}.")
            except ValueError:
                print("Invalid input, please enter a number.")

        format_selector = _build_selector(chosen)

    print(f"\nDownloading...")
    ydl_opts = {
        "format": format_selector,
        "merge_output_format": "mp4",
        "outtmpl": "%(title)s.%(ext)s",
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    print("\nDone!")


def _build_selector(chosen):
    h = chosen["height"]
    if chosen["merged"]:
        return f"bestvideo[height={h}][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height={h}]+bestaudio/best[height={h}]"
    else:
        return f"bestvideo[height={h}]+bestaudio[ext=m4a]/bestvideo[height={h}]+bestaudio/best[height<={h}]"


if __name__ == "__main__":
    main()
