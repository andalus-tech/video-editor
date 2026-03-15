import threading
import tkinter.filedialog as fd
import tkinter.messagebox as mb
from pathlib import Path

import customtkinter as ctk

import editor
from video_player import VideoPlayer
from timeline_widget import TimelineWidget


def _fmt_ms(ms) -> str:
    if ms is None:
        return "--:--"
    secs = max(0, int(ms / 1000))
    m, s = divmod(secs, 60)
    return f"{m}:{s:02d}"


class EditTab:
    def __init__(self, master: ctk.CTkFrame, root: ctk.CTk):
        self._master = master
        self._root = root
        self._duration_ms = 0
        self._mark_in_ms = None   # pending in-point before Mark Out
        self._file_path = ""
        self._build()
        self._bind_keys()

    # ─── layout ──────────────────────────────────────────────────

    def _build(self):
        m = self._master

        # File picker — always visible at top
        top = ctk.CTkFrame(m, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(10, 0))

        file_row = ctk.CTkFrame(top, fg_color="transparent")
        file_row.pack(fill="x")
        ctk.CTkLabel(file_row, text="File", width=50, anchor="w").pack(side="left")
        self._file_entry = ctk.CTkEntry(
            file_row, placeholder_text="Select a video file…")
        self._file_entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ctk.CTkButton(file_row, text="Browse", width=90,
                      command=self._browse).pack(side="right")

        self._info_lbl = ctk.CTkLabel(
            top, text="", text_color="gray", anchor="w")
        self._info_lbl.pack(fill="x", pady=(4, 0))

        # Video player — kept outside scroll so VLC NSView stays fixed on screen
        self._player = VideoPlayer(m, on_position=self._on_position, height=270)
        self._player.pack(fill="x", padx=10, pady=(10, 0))

        # Scrollable area for everything below the player
        scroll = ctk.CTkScrollableFrame(m, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        # ── Timeline ──
        tl_hdr = ctk.CTkFrame(scroll, fg_color="transparent")
        tl_hdr.pack(fill="x")
        ctk.CTkLabel(tl_hdr, text="Timeline",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     anchor="w").pack(side="left")
        ctk.CTkLabel(tl_hdr,
                     text="  click to seek  ·  drag white handles to fine-tune cuts",
                     text_color="gray",
                     font=ctk.CTkFont(size=11), anchor="w").pack(side="left")

        self._timeline = TimelineWidget(
            scroll, duration_ms=0,
            on_seek=lambda ms: self._player.seek(ms),
            on_cuts_changed=self._on_cuts_changed,
        )
        self._timeline.pack(fill="x", pady=(4, 0))

        # ── Mark In / Out controls ──
        mark_row = ctk.CTkFrame(scroll, fg_color="transparent")
        mark_row.pack(fill="x", pady=(12, 0))

        self._mark_in_btn = ctk.CTkButton(
            mark_row, text="[ Mark In", width=110, height=34,
            command=self._mark_in)
        self._mark_in_btn.pack(side="left", padx=(0, 8))

        self._mark_out_btn = ctk.CTkButton(
            mark_row, text="Mark Out ]", width=110, height=34,
            command=self._mark_out)
        self._mark_out_btn.pack(side="left", padx=(0, 14))

        self._pending_lbl = ctk.CTkLabel(
            mark_row, text="",
            text_color="gray", font=ctk.CTkFont(size=11), anchor="w")
        self._pending_lbl.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            scroll,
            text="Space = play/pause   ·   [ = Mark In   ·   ] = Mark Out",
            text_color="gray", font=ctk.CTkFont(size=10), anchor="w",
        ).pack(fill="x", pady=(3, 0))

        # ── Cut segments list ──
        cuts_hdr = ctk.CTkFrame(scroll, fg_color="transparent")
        cuts_hdr.pack(fill="x", pady=(14, 4))
        ctk.CTkLabel(cuts_hdr, text="Cut segments",
                     font=ctk.CTkFont(size=12, weight="bold")).pack(side="left")

        self._cuts_box = ctk.CTkFrame(scroll, corner_radius=8)
        self._cuts_box.pack(fill="x")
        self._rebuild_cuts_ui()

        # ── Output ──
        out_row = ctk.CTkFrame(scroll, fg_color="transparent")
        out_row.pack(fill="x", pady=(16, 0))
        ctk.CTkLabel(out_row, text="Save as", width=60, anchor="w").pack(side="left")
        self._output_entry = ctk.CTkEntry(
            out_row, placeholder_text="output_edited.mp4")
        self._output_entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ctk.CTkButton(out_row, text="Browse", width=90,
                      command=self._browse_output).pack(side="right")

        # ── Progress + Process button ──
        self._edit_bar = ctk.CTkProgressBar(scroll)
        self._edit_bar.set(0)
        self._edit_bar.pack(fill="x", pady=(14, 4))
        self._edit_status = ctk.CTkLabel(
            scroll, text="Load a video to start", text_color="gray", anchor="w")
        self._edit_status.pack(fill="x")
        self._process_btn = ctk.CTkButton(
            scroll, text="Process", height=42,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_process)
        self._process_btn.pack(fill="x", pady=(10, 16))

    # ─── keyboard shortcuts ──────────────────────────────────────

    def _bind_keys(self):
        self._root.bind("<space>",
                        lambda e: self._player.toggle_play() if self._duration_ms else None)
        self._root.bind("<bracketleft>",  lambda e: self._mark_in())
        self._root.bind("<bracketright>", lambda e: self._mark_out())

    # ─── file loading ─────────────────────────────────────────────

    def _browse(self):
        path = fd.askopenfilename(
            filetypes=[("Video files", "*.mp4 *.mov *.avi *.mkv *.webm"),
                       ("All files", "*.*")])
        if path:
            self.load_file(path)

    def load_file(self, path: str):
        self._file_path = path
        self._file_entry.delete(0, "end")
        self._file_entry.insert(0, path)

        info = editor.get_video_info(path)
        if not info:
            mb.showerror("Error", "Could not read video file.")
            return

        self._duration_ms = int(info["duration"] * 1000)
        res = (f"  {info['width']}x{info['height']}"
               if info.get("width") else "")
        self._info_lbl.configure(
            text=f"Duration: {_fmt_ms(self._duration_ms)}"
                 f"{res}   {info['size'] / 1024 / 1024:.1f} MB"
        )

        self._player.load(path, duration_ms=self._duration_ms)
        self._timeline.set_duration(self._duration_ms)
        self._timeline.set_cuts([])
        self._mark_in_ms = None
        self._rebuild_cuts_ui()
        self._pending_lbl.configure(text="", text_color="gray")
        self._edit_status.configure(text="Ready")
        self._edit_bar.set(0)

        p = Path(path)
        self._output_entry.delete(0, "end")
        self._output_entry.insert(0, str(p.parent / (p.stem + "_edited.mp4")))

    # ─── position callback from VideoPlayer ─────────────────────

    def _on_position(self, ms: int, dur_ms: int):
        self._timeline.set_playhead(ms)

    # ─── mark in / out ────────────────────────────────────────────

    def _mark_in(self):
        if not self._duration_ms:
            return
        self._mark_in_ms = self._player.get_time_ms()
        self._pending_lbl.configure(
            text=f"In: {_fmt_ms(self._mark_in_ms)}  →  seek to end of cut, then Mark Out",
            text_color=("#c09000", "#f0c040"),
        )

    def _mark_out(self):
        if not self._duration_ms:
            return
        if self._mark_in_ms is None:
            mb.showwarning("No In Point", "Press Mark In (or [) first.")
            return
        out_ms = self._player.get_time_ms()
        if out_ms <= self._mark_in_ms:
            mb.showerror("Invalid Range",
                         "Mark Out must be after Mark In.")
            return
        self._timeline.add_cut(self._mark_in_ms, out_ms)
        self._mark_in_ms = None
        self._pending_lbl.configure(text="", text_color="gray")
        self._rebuild_cuts_ui()

    # ─── cut list UI ──────────────────────────────────────────────

    def _on_cuts_changed(self, cuts):
        self._rebuild_cuts_ui()

    def _rebuild_cuts_ui(self):
        for w in self._cuts_box.winfo_children():
            w.destroy()
        cuts = self._timeline.get_cuts()
        if not cuts:
            ctk.CTkLabel(self._cuts_box,
                         text="No cuts — entire video will be kept",
                         text_color="gray").pack(pady=10)
            return
        for i, (s_ms, e_ms) in enumerate(cuts):
            row = ctk.CTkFrame(self._cuts_box, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=4)
            ctk.CTkLabel(row, text="✂", width=22,
                         text_color="#e05050").pack(side="left")
            dur_ms = e_ms - s_ms
            ctk.CTkLabel(
                row,
                text=f"  {_fmt_ms(s_ms)} → {_fmt_ms(e_ms)}"
                     f"   ({_fmt_ms(dur_ms)} removed)",
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row, text="Remove", width=72, height=26,
                fg_color=("gray70", "gray30"),
                command=lambda idx=i: self._remove_cut(idx),
            ).pack(side="right")

    def _remove_cut(self, idx: int):
        self._timeline.remove_cut(idx)
        self._rebuild_cuts_ui()

    # ─── output ───────────────────────────────────────────────────

    def _browse_output(self):
        path = fd.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("MP4 video", "*.mp4")])
        if path:
            self._output_entry.delete(0, "end")
            self._output_entry.insert(0, path)

    # ─── process ──────────────────────────────────────────────────

    def _start_process(self):
        if not editor.check_ffmpeg():
            mb.showerror("Missing",
                         "ffmpeg not found.\n\nInstall: brew install ffmpeg")
            return
        if not self._file_path or not Path(self._file_path).exists():
            mb.showerror("Error", "Load a video file first.")
            return
        output = self._output_entry.get().strip()
        if not output:
            mb.showerror("Error", "Specify an output file.")
            return

        cuts_secs = [(s / 1000.0, e / 1000.0)
                     for s, e in self._timeline.get_cuts()]
        duration = self._duration_ms / 1000.0
        keep = editor.build_keep_intervals(0.0, duration, cuts_secs)
        if not keep:
            mb.showerror("Error", "Nothing left to keep after cuts.")
            return

        if Path(output).exists():
            if not mb.askyesno(
                    "Overwrite?",
                    f"{Path(output).name} already exists. Overwrite?"):
                return

        self._player.pause()
        self._process_btn.configure(state="disabled", text="Processing…")
        self._edit_bar.set(0)

        def status(msg):
            self._master.after(0, lambda m=msg: self._edit_status.configure(text=m))

        def _run():
            try:
                editor.apply_edits(self._file_path, output, keep, status)
                self._master.after(0, self._on_done)
            except Exception as ex:
                self._master.after(0, lambda: self._on_err(str(ex)))

        threading.Thread(target=_run, daemon=True).start()

    def _on_done(self):
        self._edit_bar.set(1)
        self._edit_status.configure(text="Done!")
        self._process_btn.configure(state="normal", text="Process")
        mb.showinfo("Done", "Video saved successfully.")

    def _on_err(self, msg: str):
        self._process_btn.configure(state="normal", text="Process")
        self._edit_status.configure(text="Error")
        mb.showerror("Error", msg)
