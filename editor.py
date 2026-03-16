import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def check_ffmpeg():
    return shutil.which("ffmpeg") is not None


def get_video_info(path):
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return None
    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    width = height = None
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            width, height = s.get("width"), s.get("height")
            break
    return {
        "duration": float(fmt.get("duration", 0)),
        "size": int(fmt.get("size", 0)),
        "width": width,
        "height": height,
    }


def parse_time(s):
    s = s.strip()
    if re.match(r"^\d+(\.\d+)?$", s):
        return float(s)
    parts = s.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        pass
    raise ValueError(f"Invalid time '{s}'. Use HH:MM:SS, MM:SS, or seconds.")


def format_time(secs):
    secs = float(secs)
    h = int(secs // 3600)
    m = int((secs % 3600) // 60)
    s = secs % 60
    return f"{h}:{m:02d}:{s:06.3f}" if h else f"{m}:{s:06.3f}"


def build_keep_intervals(trim_start, trim_end, removals):
    intervals = [(trim_start, trim_end)]
    for rs, re_ in sorted(removals):
        new = []
        for s, e in intervals:
            if re_ <= s or rs >= e:
                new.append((s, e))
            else:
                if rs > s:
                    new.append((s, rs))
                if re_ < e:
                    new.append((re_, e))
        intervals = new
    return [(s, e) for s, e in intervals if e - s > 0.1]


def apply_edits(input_path, output_path, keep_intervals, status_cb=None):
    if len(keep_intervals) == 1:
        s, e = keep_intervals[0]
        if status_cb:
            status_cb("Trimming…")
        _extract(input_path, output_path, s, e)
    else:
        tmp = tempfile.mkdtemp()
        try:
            segs = []
            for i, (s, e) in enumerate(keep_intervals):
                if status_cb:
                    status_cb(f"Extracting segment {i + 1}/{len(keep_intervals)}…")
                seg = os.path.join(tmp, f"seg_{i:03d}.mp4")
                _extract(input_path, seg, s, e)
                segs.append(seg)
            if status_cb:
                status_cb(f"Joining {len(segs)} segments…")
            _concat(segs, output_path)
        finally:
            for f in os.listdir(tmp):
                os.unlink(os.path.join(tmp, f))
            os.rmdir(tmp)


def compress_video(input_path, output_path, target_height, crf=23, status_cb=None):
    """Re-encode video at a lower resolution and/or quality using libx264."""
    if status_cb:
        status_cb(f"Encoding at {target_height}p  (CRF {crf})…")
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-i", str(input_path),
         "-vf", f"scale=-2:{target_height}",
         "-c:v", "libx264", "-crf", str(crf), "-preset", "fast",
         "-c:a", "aac", "-b:a", "128k",
         str(output_path)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())


def _extract(src, dst, start, end):
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-ss", str(start), "-to", str(end),
         "-i", str(src), "-c", "copy", str(dst)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())


def _concat(seg_paths, output):
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        for p in seg_paths:
            f.write(f"file '{p}'\n")
        lst = f.name
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error",
             "-f", "concat", "-safe", "0", "-i", lst,
             "-c", "copy", str(output)],
            capture_output=True, text=True,
        )
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())
    finally:
        os.unlink(lst)
