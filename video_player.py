"""
Frame-scrubber video player.

Extracts frames via ffmpeg (no VLC, no embedding, no OpenGL crashes).
The ▶ Open button plays the file in the system default player (VLC/QuickTime).
"""

import io
import subprocess
import threading
import tkinter as tk

import customtkinter as ctk

try:
    from PIL import Image, ImageTk
    PIL_OK = True
except ImportError:
    PIL_OK = False

_DEBOUNCE_MS = 60   # delay before firing ffmpeg after slider drag stops


def _fmt_ms(ms: int) -> str:
    secs = max(0, int(ms / 1000))
    m, s = divmod(secs, 60)
    return f"{m}:{s:02d}"


class VideoPlayer(ctk.CTkFrame):
    """
    Seek-based frame preview.  Drag the slider → see the frame at that time.
    No live playback inside the app; ▶ Open launches the file externally.
    """

    def __init__(self, master, on_position=None, **kw):
        """on_position: callable(time_ms, duration_ms) called on every seek."""
        super().__init__(master, **kw)
        self._on_position = on_position
        self._path: str | None = None
        self._dur_ms = 0
        self._cur_ms = 0
        self._photo = None          # keeps ImageTk ref alive
        self._frame_job = None      # pending after() id for debounce
        self._fetching = False      # True while ffmpeg is running

        # ── canvas ───────────────────────────────────────────────
        self._canvas = tk.Canvas(self, bg="black",
                                  width=480, height=270,
                                  highlightthickness=0)
        self._canvas.pack(fill="x")
        self._canvas.pack_propagate(False)
        self._canvas.bind("<Configure>", lambda _: self._redraw_current())
        self._show_placeholder("Load a video file to preview frames")

        # ── transport controls ────────────────────────────────────
        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.pack(fill="x", pady=(6, 0))

        ctk.CTkButton(ctrl, text="◀◀ 5s", width=72, height=32,
                      command=lambda: self._skip(-5000)).pack(side="left", padx=(0, 3))
        ctk.CTkButton(ctrl, text="◀ 1s", width=64, height=32,
                      command=lambda: self._skip(-1000)).pack(side="left", padx=(0, 3))

        self._play_btn = ctk.CTkButton(ctrl, text="▶  Open", width=90, height=32,
                                        command=self._open_external)
        self._play_btn.pack(side="left", padx=3)

        ctk.CTkButton(ctrl, text="1s ▶", width=64, height=32,
                      command=lambda: self._skip(1000)).pack(side="left", padx=(3, 0))
        ctk.CTkButton(ctrl, text="5s ▶▶", width=72, height=32,
                      command=lambda: self._skip(5000)).pack(side="left", padx=(3, 0))

        self._time_lbl = ctk.CTkLabel(ctrl, text="0:00 / 0:00",
                                       font=ctk.CTkFont(family="Menlo", size=13),
                                       width=120)
        self._time_lbl.pack(side="right", padx=(0, 4))

        # ── seek slider ───────────────────────────────────────────
        self._seek_var = tk.DoubleVar(value=0.0)
        self._seek_slider = ctk.CTkSlider(self, from_=0, to=1,
                                           variable=self._seek_var,
                                           command=self._on_slider_move)
        self._seek_slider.pack(fill="x", pady=(6, 0))
        self._seek_slider.bind("<ButtonRelease-1>", self._on_slider_release)

    # ─── public API ──────────────────────────────────────────────

    def load(self, path: str, duration_ms: int = 0):
        self._path = path
        self._dur_ms = duration_ms
        self._cur_ms = 0
        self._seek_var.set(0)
        self._update_time_label()
        self._request_frame(0)

    def seek(self, ms: int):
        if not self._path:
            return
        self._cur_ms = max(0, min(self._dur_ms, int(ms)))
        if self._dur_ms:
            self._seek_var.set(self._cur_ms / self._dur_ms)
        self._update_time_label()
        self._fire_position()
        self._request_frame(self._cur_ms)

    def get_time_ms(self) -> int:
        return self._cur_ms

    def get_duration_ms(self) -> int:
        return self._dur_ms

    # These are called by edit_tab but are no-ops in frame-scrubber mode
    def play(self):    pass
    def pause(self):   pass
    def toggle_play(self): self._open_external()
    def is_playing(self) -> bool: return False

    def _skip(self, delta_ms: int):
        self.seek(self._cur_ms + delta_ms)

    # ─── seek slider events ──────────────────────────────────────

    def _on_slider_move(self, value):
        """Called on every slider tick — update time label only (no ffmpeg yet)."""
        if not self._dur_ms:
            return
        ms = int(float(value) * self._dur_ms)
        self._cur_ms = ms
        self._update_time_label()
        self._fire_position()
        # Debounce: wait for slider to stop moving before extracting frame
        if self._frame_job:
            self.after_cancel(self._frame_job)
        self._frame_job = self.after(_DEBOUNCE_MS,
                                      lambda: self._request_frame(ms))

    def _on_slider_release(self, _):
        """Guarantee a frame extraction on mouse-up."""
        if self._frame_job:
            self.after_cancel(self._frame_job)
            self._frame_job = None
        self._request_frame(self._cur_ms)

    # ─── frame extraction ────────────────────────────────────────

    def _request_frame(self, ms: int):
        if not self._path:
            return
        if self._frame_job:
            self.after_cancel(self._frame_job)
            self._frame_job = None
        threading.Thread(target=self._fetch_frame, args=(ms,), daemon=True).start()

    def _fetch_frame(self, ms: int):
        secs = max(0.0, ms / 1000.0)
        try:
            result = subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-ss", str(secs),
                    "-i", str(self._path),
                    "-frames:v", "1",
                    "-vf", "scale=480:-1",
                    "-f", "image2pipe",
                    "-vcodec", "png",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=8,
            )
        except Exception:
            return

        if result.returncode != 0 or not result.stdout:
            return

        if not PIL_OK:
            return

        try:
            img = Image.open(io.BytesIO(result.stdout))
            photo = ImageTk.PhotoImage(img)
            self.after(0, lambda p=photo, t=ms: self._display_frame(p, t))
        except Exception:
            pass

    def _display_frame(self, photo: "ImageTk.PhotoImage", ms: int):
        try:
            self._photo = photo      # prevent GC
            self._canvas.delete("all")
            cw = self._canvas.winfo_width() or 480
            ch = self._canvas.winfo_height() or 270
            self._canvas.create_image(cw // 2, ch // 2,
                                       image=photo, anchor="center")
            self._fire_position()
        except tk.TclError:
            pass

    def _redraw_current(self):
        """Re-centre the cached frame when the canvas is resized."""
        if self._photo:
            try:
                self._canvas.delete("all")
                cw = self._canvas.winfo_width() or 480
                ch = self._canvas.winfo_height() or 270
                self._canvas.create_image(cw // 2, ch // 2,
                                           image=self._photo, anchor="center")
            except tk.TclError:
                pass

    # ─── helpers ─────────────────────────────────────────────────

    def _show_placeholder(self, text: str):
        self._canvas.delete("all")
        self._canvas.create_text(
            240, 135, text=text,
            fill="#444444",
            font=("Helvetica", 13),
        )

    def _update_time_label(self):
        try:
            self._time_lbl.configure(
                text=f"{_fmt_ms(self._cur_ms)} / {_fmt_ms(self._dur_ms)}")
        except tk.TclError:
            pass

    def _fire_position(self):
        if self._on_position:
            self._on_position(self._cur_ms, self._dur_ms)

    def _open_external(self):
        """Open the current file in the system default player."""
        if self._path:
            subprocess.Popen(["open", str(self._path)])
