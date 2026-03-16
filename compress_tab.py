import threading
import tkinter.filedialog as fd
import tkinter.messagebox as mb
from pathlib import Path

import customtkinter as ctk

import editor

RESOLUTIONS = [
    ("1080p", 1080),
    ("720p",  720),
    ("480p",  480),
    ("360p",  360),
    ("240p",  240),
]

QUALITY_PRESETS = [
    ("High Quality", 18),
    ("Balanced",     23),
    ("Small File",   28),
    ("Very Small",   35),
]


class CompressTab:
    def __init__(self, master: ctk.CTkFrame):
        self._master = master
        self._file_path = ""
        self._video_info = None
        self._build()

    def _build(self):
        m = self._master

        # File picker
        file_row = ctk.CTkFrame(m, fg_color="transparent")
        file_row.pack(fill="x", padx=10, pady=(10, 0))
        ctk.CTkLabel(file_row, text="File", width=60, anchor="w").pack(side="left")
        self._file_entry = ctk.CTkEntry(
            file_row, placeholder_text="Select a video file…")
        self._file_entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ctk.CTkButton(file_row, text="Browse", width=90,
                      command=self._browse).pack(side="right")

        self._info_lbl = ctk.CTkLabel(m, text="", text_color="gray", anchor="w")
        self._info_lbl.pack(fill="x", padx=10, pady=(4, 0))

        # Resolution
        ctk.CTkLabel(m, text="Target Resolution", anchor="w",
                     font=ctk.CTkFont(weight="bold")).pack(fill="x", padx=10, pady=(16, 4))
        res_box = ctk.CTkFrame(m, corner_radius=10)
        res_box.pack(fill="x", padx=10)
        self._res_var = ctk.StringVar(value="720")
        for label, h in RESOLUTIONS:
            ctk.CTkRadioButton(
                res_box, text=label,
                variable=self._res_var, value=str(h),
            ).pack(side="left", padx=18, pady=14)

        # Quality
        ctk.CTkLabel(m, text="Quality", anchor="w",
                     font=ctk.CTkFont(weight="bold")).pack(fill="x", padx=10, pady=(16, 4))
        qual_box = ctk.CTkFrame(m, corner_radius=10)
        qual_box.pack(fill="x", padx=10)
        self._qual_var = ctk.StringVar(value="23")
        for label, crf in QUALITY_PRESETS:
            ctk.CTkRadioButton(
                qual_box, text=label,
                variable=self._qual_var, value=str(crf),
            ).pack(side="left", padx=18, pady=14)

        # Output
        out_row = ctk.CTkFrame(m, fg_color="transparent")
        out_row.pack(fill="x", padx=10, pady=(16, 0))
        ctk.CTkLabel(out_row, text="Save as", width=60, anchor="w").pack(side="left")
        self._output_entry = ctk.CTkEntry(
            out_row, placeholder_text="output_compressed.mp4")
        self._output_entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ctk.CTkButton(out_row, text="Browse", width=90,
                      command=self._browse_output).pack(side="right")

        # Progress
        self._bar = ctk.CTkProgressBar(m)
        self._bar.set(0)
        self._bar.pack(fill="x", padx=10, pady=(20, 4))
        self._status_lbl = ctk.CTkLabel(
            m, text="Load a video to start", text_color="gray", anchor="w")
        self._status_lbl.pack(fill="x", padx=10)
        self._process_btn = ctk.CTkButton(
            m, text="Compress", height=42,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start,
        )
        self._process_btn.pack(fill="x", padx=10, pady=(12, 16))

    def _browse(self):
        path = fd.askopenfilename(
            filetypes=[("Video files", "*.mp4 *.mov *.avi *.mkv *.webm"),
                       ("All files", "*.*")])
        if path:
            self._load_file(path)

    def _load_file(self, path: str):
        self._file_path = path
        self._file_entry.delete(0, "end")
        self._file_entry.insert(0, path)

        info = editor.get_video_info(path)
        self._video_info = info
        if info:
            res = f"  {info['width']}×{info['height']}" if info.get("width") else ""
            dur = int(info.get("duration", 0))
            mins, secs = divmod(dur, 60)
            self._info_lbl.configure(
                text=f"Duration: {mins}:{secs:02d}{res}   {info['size'] / 1024 / 1024:.1f} MB"
            )
        else:
            self._info_lbl.configure(text="")

        p = Path(path)
        self._output_entry.delete(0, "end")
        self._output_entry.insert(0, str(p.parent / (p.stem + "_compressed.mp4")))
        self._status_lbl.configure(text="Ready")
        self._bar.set(0)

    def _browse_output(self):
        path = fd.asksaveasfilename(
            defaultextension=".mp4",
            filetypes=[("MP4 video", "*.mp4")])
        if path:
            self._output_entry.delete(0, "end")
            self._output_entry.insert(0, path)

    def _start(self):
        if not editor.check_ffmpeg():
            mb.showerror("Missing", "ffmpeg not found.\n\nInstall: brew install ffmpeg")
            return
        if not self._file_path or not Path(self._file_path).exists():
            mb.showerror("Error", "Load a video file first.")
            return
        output = self._output_entry.get().strip()
        if not output:
            mb.showerror("Error", "Specify an output file.")
            return

        target_h = int(self._res_var.get())
        crf = int(self._qual_var.get())

        if self._video_info and self._video_info.get("height"):
            orig_h = self._video_info["height"]
            if target_h > orig_h:
                if not mb.askyesno(
                        "Upscale?",
                        f"Target {target_h}p is higher than the source ({orig_h}p).\n"
                        "Upscaling won't improve quality. Continue anyway?"):
                    return

        if Path(output).exists():
            if not mb.askyesno("Overwrite?",
                               f"{Path(output).name} already exists. Overwrite?"):
                return

        self._process_btn.configure(state="disabled", text="Compressing…")
        self._bar.configure(mode="indeterminate")
        self._bar.start()

        def status(msg):
            self._master.after(0, lambda m=msg: self._status_lbl.configure(text=m))

        def _run():
            try:
                editor.compress_video(self._file_path, output, target_h, crf, status)
                self._master.after(0, self._on_done)
            except Exception as ex:
                self._master.after(0, lambda: self._on_err(str(ex)))

        threading.Thread(target=_run, daemon=True).start()

    def _on_done(self):
        self._bar.stop()
        self._bar.configure(mode="determinate")
        self._bar.set(1)
        self._status_lbl.configure(text="Done!")
        self._process_btn.configure(state="normal", text="Compress")
        mb.showinfo("Done", "Video compressed successfully.")

    def _on_err(self, msg: str):
        self._bar.stop()
        self._bar.configure(mode="determinate")
        self._bar.set(0)
        self._process_btn.configure(state="normal", text="Compress")
        self._status_lbl.configure(text="Error")
        mb.showerror("Error", msg)
