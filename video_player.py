import platform
import tkinter as tk

import customtkinter as ctk

try:
    import vlc as _vlc
    VLC_OK = True
except (ImportError, OSError):
    VLC_OK = False

_POLL_MS = 80


def _fmt_ms(ms: int) -> str:
    secs = max(0, int(ms / 1000))
    m, s = divmod(secs, 60)
    return f"{m}:{s:02d}"


class VideoPlayer(ctk.CTkFrame):
    """Embedded VLC video player with transport controls and seek slider."""

    def __init__(self, master, on_position=None, **kw):
        """on_position: callable(time_ms, duration_ms) fired ~12 fps while loaded."""
        super().__init__(master, **kw)
        self._on_position = on_position
        self._dur_ms = 0
        self._dragging = False
        self._was_playing = False
        self._polling = False
        self._poll_job = None
        self._player = None
        self._instance = None
        self._embedded = False

        if not VLC_OK:
            ctk.CTkLabel(
                self,
                text="python-vlc not installed.\nRun: pip install python-vlc",
                text_color="gray",
            ).pack(expand=True, pady=20)
            self._build_controls_stub()
            return

        self._instance = _vlc.Instance(
            "--quiet", "--no-video-title-show", "--avcodec-hw=none"
        )
        self._player = self._instance.media_player_new()
        self._player.video_set_mouse_input(False)
        self._player.video_set_key_input(False)

        # Video surface — must be a plain tk.Frame for a stable NSView handle
        self._surface = tk.Frame(self, bg="black", width=480, height=270)
        self._surface.pack(fill="x")
        self._surface.pack_propagate(False)
        self._surface.bind("<Map>", self._on_map)

        self._build_controls()

    # ─── controls ────────────────────────────────────────────────

    def _build_controls(self):
        ctrl = ctk.CTkFrame(self, fg_color="transparent")
        ctrl.pack(fill="x", pady=(6, 0))

        ctk.CTkButton(ctrl, text="◀◀ 5s", width=72, height=32,
                      command=lambda: self._skip(-5000)).pack(side="left", padx=(0, 3))
        ctk.CTkButton(ctrl, text="◀ 1s", width=64, height=32,
                      command=lambda: self._skip(-1000)).pack(side="left", padx=(0, 3))
        self._play_btn = ctk.CTkButton(ctrl, text="▶", width=52, height=32,
                                        command=self.toggle_play)
        self._play_btn.pack(side="left", padx=3)
        ctk.CTkButton(ctrl, text="1s ▶", width=64, height=32,
                      command=lambda: self._skip(1000)).pack(side="left", padx=(3, 0))
        ctk.CTkButton(ctrl, text="5s ▶▶", width=72, height=32,
                      command=lambda: self._skip(5000)).pack(side="left", padx=(3, 0))

        self._time_lbl = ctk.CTkLabel(ctrl, text="0:00 / 0:00",
                                       font=ctk.CTkFont(family="Menlo", size=13),
                                       width=120)
        self._time_lbl.pack(side="right", padx=(0, 4))

        self._seek_var = tk.DoubleVar(value=0.0)
        self._seek_slider = ctk.CTkSlider(self, from_=0, to=1,
                                           variable=self._seek_var,
                                           command=self._on_drag)
        self._seek_slider.pack(fill="x", pady=(6, 0))
        self._seek_slider.bind("<ButtonPress-1>", self._on_press)
        self._seek_slider.bind("<ButtonRelease-1>", self._on_release)

    def _build_controls_stub(self):
        """Minimal controls when VLC is unavailable."""
        self._play_btn = ctk.CTkButton(self, text="▶", width=52, height=32,
                                        state="disabled")
        self._play_btn.pack(pady=4)
        self._time_lbl = ctk.CTkLabel(self, text="0:00 / 0:00")
        self._time_lbl.pack()
        self._seek_var = tk.DoubleVar(value=0.0)
        self._seek_slider = ctk.CTkSlider(self, from_=0, to=1,
                                           variable=self._seek_var, state="disabled")
        self._seek_slider.pack(fill="x", pady=4)

    # ─── VLC embedding ───────────────────────────────────────────

    def _on_map(self, _=None):
        self._surface.unbind("<Map>")
        self.after(60, self._do_embed)

    def _do_embed(self):
        if not self._player:
            return
        self.update_idletasks()
        handle = self._surface.winfo_id()
        sys = platform.system()
        if sys == "Darwin":
            self._player.set_nsobject(handle)
        elif sys == "Windows":
            self._player.set_hwnd(handle)
        else:
            self._player.set_xwindow(handle)
        self._embedded = True

    # ─── public API ──────────────────────────────────────────────

    def load(self, path: str, duration_ms: int = 0):
        if not self._player:
            return
        if not self._embedded:
            self._do_embed()
        media = self._instance.media_new(str(path))
        self._player.set_media(media)
        self._dur_ms = duration_ms
        # Play briefly to render the first frame, then pause
        self._player.play()
        self.after(280, self._pause_after_load)
        self._start_poll()

    def _pause_after_load(self):
        if self._player:
            self._player.set_pause(1)
            self._play_btn.configure(text="▶")
            if not self._dur_ms:
                self._dur_ms = max(0, self._player.get_length())

    def play(self):
        if self._player:
            self._player.play()
            self._play_btn.configure(text="⏸")

    def pause(self):
        if self._player:
            self._player.set_pause(1)
            self._play_btn.configure(text="▶")

    def toggle_play(self):
        if not self._player:
            return
        if self._player.is_playing():
            self.pause()
        else:
            self.play()

    def is_playing(self) -> bool:
        return bool(self._player and self._player.is_playing())

    def seek(self, ms: int):
        if self._player and self._dur_ms:
            self._player.set_time(max(0, min(self._dur_ms, int(ms))))

    def _skip(self, delta_ms: int):
        if self._player:
            self.seek(self._player.get_time() + delta_ms)

    def get_time_ms(self) -> int:
        if self._player:
            t = self._player.get_time()
            return t if t >= 0 else 0
        return 0

    def get_duration_ms(self) -> int:
        return self._dur_ms

    # ─── seek slider events ──────────────────────────────────────

    def _on_press(self, _):
        self._dragging = True
        self._was_playing = self.is_playing()
        self.pause()

    def _on_release(self, _):
        self._dragging = False
        if self._dur_ms:
            self.seek(int(self._seek_var.get() * self._dur_ms))
        if self._was_playing:
            self.play()

    def _on_drag(self, value):
        if self._dragging and self._dur_ms:
            self.seek(int(float(value) * self._dur_ms))

    # ─── poll loop ───────────────────────────────────────────────

    def _start_poll(self):
        if not self._polling:
            self._polling = True
            self._poll()

    def _stop_poll(self):
        self._polling = False
        if self._poll_job:
            self.after_cancel(self._poll_job)
            self._poll_job = None

    def _poll(self):
        if not self._polling:
            return
        try:
            ms = self.get_time_ms()

            # Detect end-of-media
            if self._player and VLC_OK:
                if self._player.get_state() == _vlc.State.Ended:
                    self._player.stop()
                    self._play_btn.configure(text="▶")

            # Update time label
            self._time_lbl.configure(
                text=f"{_fmt_ms(ms)} / {_fmt_ms(self._dur_ms)}")

            # Sync seek slider (only when user is not scrubbing)
            if not self._dragging and self._dur_ms:
                self._seek_var.set(ms / self._dur_ms)

            # Fire external callback
            if self._on_position:
                self._on_position(ms, self._dur_ms)

            self._poll_job = self.after(_POLL_MS, self._poll)
        except tk.TclError:
            pass  # widget was destroyed

    def destroy(self):
        self._stop_poll()
        if self._player:
            try:
                self._player.stop()
            except Exception:
                pass
        super().destroy()
