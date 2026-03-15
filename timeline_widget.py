import tkinter as tk
from typing import Callable, List, Optional, Tuple

_TRACK_TOP = 8
_TRACK_BOT = 40
_LABEL_Y = 44
_HANDLE_W = 8
_HANDLE_TOL = 10
_MIN_CUT_MS = 500  # 0.5 s minimum cut length


def _fmt_ms(ms: int) -> str:
    secs = max(0, int(ms / 1000))
    m, s = divmod(secs, 60)
    return f"{m}:{s:02d}"


class TimelineWidget(tk.Canvas):
    """
    Interactive timeline: green = keep, red = cut.
    White handles at cut boundaries are draggable.
    Yellow line is the playhead.
    """

    def __init__(
        self,
        master,
        duration_ms: int = 0,
        on_seek: Optional[Callable[[int], None]] = None,
        on_cuts_changed: Optional[Callable[[list], None]] = None,
        **kw,
    ):
        kw.setdefault("height", _LABEL_Y + 14)
        kw.setdefault("bg", "#1e1e1e")
        kw.setdefault("highlightthickness", 0)
        super().__init__(master, **kw)

        self.duration_ms = duration_ms
        self.on_seek = on_seek
        self.on_cuts_changed = on_cuts_changed
        self.cuts: List[List[int]] = []   # [[start_ms, end_ms], ...]
        self._playhead_ms = 0
        self._drag: Optional[Tuple[int, str]] = None  # (cut_idx, 'start'|'end')

        self.bind("<Configure>", lambda _: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Motion>", self._on_hover)

    # ─── public API ──────────────────────────────────────────────

    def set_duration(self, ms: int):
        self.duration_ms = ms
        self._redraw()

    def set_cuts(self, cuts: list):
        self.cuts = [list(c) for c in cuts]
        self._redraw()

    def set_playhead(self, ms: int):
        self._playhead_ms = ms
        self._draw_playhead_only()

    def add_cut(self, start_ms: int, end_ms: int):
        self.cuts.append([start_ms, end_ms])
        self._redraw()
        self._notify()

    def remove_cut(self, idx: int):
        if 0 <= idx < len(self.cuts):
            self.cuts.pop(idx)
            self._redraw()
            self._notify()

    def get_cuts(self) -> List[Tuple[int, int]]:
        return [tuple(c) for c in self.cuts]

    # ─── coordinate helpers ───────────────────────────────────────

    def _ms_to_x(self, ms: int) -> int:
        w = self.winfo_width()
        return int(ms / self.duration_ms * w) if self.duration_ms and w > 1 else 0

    def _x_to_ms(self, x: int) -> int:
        w = self.winfo_width()
        if not w or not self.duration_ms:
            return 0
        return max(0, min(self.duration_ms, int(x / w * self.duration_ms)))

    # ─── drawing ─────────────────────────────────────────────────

    def _redraw(self, _=None):
        self.delete("all")
        w = self.winfo_width()
        if w <= 1 or not self.duration_ms:
            return
        y0, y1 = _TRACK_TOP, _TRACK_BOT

        # Keep (green background)
        self.create_rectangle(0, y0, w, y1,
                               fill="#1a5c2e", outline="", tags="track")

        # Cut regions (red)
        for s_ms, e_ms in self.cuts:
            x1, x2 = self._ms_to_x(s_ms), self._ms_to_x(e_ms)
            self.create_rectangle(x1, y0, x2, y1,
                                   fill="#7a1a1a", outline="", tags="cut")

        # Handles at every cut boundary
        seen: set = set()
        for s_ms, e_ms in self.cuts:
            for t_ms in (s_ms, e_ms):
                x = self._ms_to_x(t_ms)
                self.create_rectangle(
                    x - _HANDLE_W // 2, y0 - 3,
                    x + _HANDLE_W // 2, y1 + 3,
                    fill="white", outline="#888888", tags="handle",
                )
                key = round(t_ms, -2)   # group within 100 ms to avoid overlapping labels
                if key not in seen:
                    self.create_text(
                        x, _LABEL_Y, text=_fmt_ms(t_ms),
                        anchor="n", fill="#aaaaaa",
                        font=("Helvetica", 9), tags="label",
                    )
                    seen.add(key)

        # Playhead (drawn on top)
        px = self._ms_to_x(self._playhead_ms)
        self.create_line(px, y0 - 4, px, y1 + 4,
                          fill="#f0c040", width=2, tags="playhead")

    def _draw_playhead_only(self):
        """Cheap redraw: only move the playhead line."""
        self.delete("playhead")
        w = self.winfo_width()
        if w <= 1 or not self.duration_ms:
            return
        px = self._ms_to_x(self._playhead_ms)
        self.create_line(px, _TRACK_TOP - 4, px, _TRACK_BOT + 4,
                          fill="#f0c040", width=2, tags="playhead")

    # ─── events ──────────────────────────────────────────────────

    def _hit_test(self, x: int) -> Optional[Tuple[int, str]]:
        for i, (s_ms, e_ms) in enumerate(self.cuts):
            if abs(self._ms_to_x(s_ms) - x) <= _HANDLE_TOL:
                return (i, "start")
            if abs(self._ms_to_x(e_ms) - x) <= _HANDLE_TOL:
                return (i, "end")
        return None

    def _on_press(self, event):
        hit = self._hit_test(event.x)
        if hit:
            self._drag = hit
        elif self.on_seek:
            self.on_seek(self._x_to_ms(event.x))

    def _on_drag(self, event):
        if not self._drag:
            return
        i, which = self._drag
        t = self._x_to_ms(event.x)
        if which == "start":
            self.cuts[i][0] = max(0, min(t, self.cuts[i][1] - _MIN_CUT_MS))
        else:
            self.cuts[i][1] = min(
                self.duration_ms, max(t, self.cuts[i][0] + _MIN_CUT_MS))
        self._redraw()
        self._notify()

    def _on_release(self, _):
        self._drag = None

    def _on_hover(self, event):
        cursor = "sb_h_double_arrow" if self._hit_test(event.x) else "hand2"
        self.configure(cursor=cursor)

    def _notify(self):
        if self.on_cuts_changed:
            self.on_cuts_changed(self.get_cuts())
