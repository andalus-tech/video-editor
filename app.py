import os
import threading
import tkinter.filedialog as fd
import tkinter.messagebox as mb
from pathlib import Path

import customtkinter as ctk

import downloader
from compress_tab import CompressTab
from edit_tab import EditTab

ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("YT Downloader & Video Editor")
        self.geometry("900x920")
        self.minsize(860, 860)

        self._formats = []

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=18, pady=18)
        self.tabs.add("  Download  ")
        self.tabs.add("  Edit Video  ")
        self.tabs.add("  Compress  ")

        self._build_download_tab()
        self._build_edit_tab()
        self._build_compress_tab()

    # ──────────────────────────── Download tab ────────────────────────────

    def _build_download_tab(self):
        tab = self.tabs.tab("  Download  ")

        url_row = ctk.CTkFrame(tab, fg_color="transparent")
        url_row.pack(fill="x", pady=(10, 0))
        ctk.CTkLabel(url_row, text="URL", width=70, anchor="w").pack(side="left")
        self.url_entry = ctk.CTkEntry(
            url_row, placeholder_text="https://…  (YouTube, HLS, direct video links, etc.)")
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(6, 8))
        self.fetch_btn = ctk.CTkButton(
            url_row, text="Fetch Info", width=100, command=self._fetch_info)
        self.fetch_btn.pack(side="right")

        self.dl_title = ctk.CTkLabel(
            tab, text="", text_color="gray", anchor="w", wraplength=600)
        self.dl_title.pack(fill="x", pady=(6, 0))

        ctk.CTkLabel(tab, text="Resolution", anchor="w").pack(fill="x", pady=(14, 4))
        self.res_box = ctk.CTkFrame(tab, corner_radius=10)
        self.res_box.pack(fill="x")
        self.resolution_var = ctk.StringVar(value="0")
        ctk.CTkLabel(self.res_box,
                     text="Fetch video info to see available resolutions",
                     text_color="gray").pack(pady=14)

        save_row = ctk.CTkFrame(tab, fg_color="transparent")
        save_row.pack(fill="x", pady=(14, 0))
        ctk.CTkLabel(save_row, text="Save to", width=70, anchor="w").pack(side="left")
        self.save_dir = ctk.CTkEntry(save_row)
        self.save_dir.insert(0, str(Path.home() / "Downloads"))
        self.save_dir.pack(side="left", fill="x", expand=True, padx=(6, 8))
        ctk.CTkButton(save_row, text="Browse", width=100,
                      command=self._browse_save_dir).pack(side="right")

        self.dl_bar = ctk.CTkProgressBar(tab)
        self.dl_bar.set(0)
        self.dl_bar.pack(fill="x", pady=(20, 4))
        self.dl_status = ctk.CTkLabel(tab, text="Ready", text_color="gray", anchor="w")
        self.dl_status.pack(fill="x")

        self.download_btn = ctk.CTkButton(
            tab, text="Download", height=42,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_download,
        )
        self.download_btn.pack(fill="x", pady=(16, 4))

    def _fetch_info(self):
        url = self.url_entry.get().strip()
        if not url:
            mb.showerror("Error", "Please enter a URL.")
            return
        self.fetch_btn.configure(state="disabled", text="Fetching…")
        self.dl_title.configure(text="Loading…")

        def _run():
            try:
                title, fmts = downloader.get_formats(url)
                self.after(0, lambda: self._on_formats(title, fmts))
            except Exception as e:
                self.after(0, lambda: self._on_fetch_err(str(e)))

        threading.Thread(target=_run, daemon=True).start()

    def _on_formats(self, title, fmts):
        self._formats = fmts
        self.fetch_btn.configure(state="normal", text="Fetch Info")
        self.dl_title.configure(text=f"Title: {title}")
        for w in self.res_box.winfo_children():
            w.destroy()
        if not fmts:
            ctk.CTkLabel(self.res_box, text="No formats found",
                         text_color="gray").pack(pady=14)
            return
        self.resolution_var.set("0")
        for i, opt in enumerate(fmts):
            ctk.CTkRadioButton(
                self.res_box, text=opt.get("label") or f"{opt['height']}p",
                variable=self.resolution_var, value=str(i),
            ).pack(side="left", padx=18, pady=14)

    def _on_fetch_err(self, msg):
        self.fetch_btn.configure(state="normal", text="Fetch Info")
        self.dl_title.configure(text="")
        mb.showerror("Fetch Error", msg)

    def _browse_save_dir(self):
        d = fd.askdirectory(initialdir=self.save_dir.get())
        if d:
            self.save_dir.delete(0, "end")
            self.save_dir.insert(0, d)

    def _start_download(self):
        url = self.url_entry.get().strip()
        if not url:
            mb.showerror("Error", "Please enter a URL.")
            return
        if not self._formats:
            mb.showerror("Error", "Please fetch video info first.")
            return
        chosen = self._formats[int(self.resolution_var.get())]
        save = self.save_dir.get().strip()
        if not save:
            mb.showerror("Error", "Please select a save directory.")
            return
        os.makedirs(save, exist_ok=True)

        self.download_btn.configure(state="disabled", text="Downloading…")
        self.dl_bar.set(0)

        def hook(d):
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                done = d.get("downloaded_bytes", 0)
                frac = done / total if total else 0
                txt = (f"Downloading…  {d.get('_percent_str','').strip()}"
                       f"  {d.get('_speed_str','').strip()}"
                       f"  ETA {d.get('_eta_str','').strip()}")

                def _upd(f=frac, t=txt):
                    self.dl_bar.set(f)
                    self.dl_status.configure(text=t)

                self.after(0, _upd)
            elif d["status"] == "finished":
                self.after(0, lambda: self.dl_status.configure(text="Merging streams…"))

        def _run():
            try:
                downloader.download(url, chosen, save, hook)
                self.after(0, self._on_dl_done)
            except Exception as e:
                self.after(0, lambda: self._on_dl_err(str(e)))

        threading.Thread(target=_run, daemon=True).start()

    def _on_dl_done(self):
        self.dl_bar.set(1)
        self.dl_status.configure(text="Done!")
        self.download_btn.configure(state="normal", text="Download")
        mb.showinfo("Done", "Video downloaded successfully.")

    def _on_dl_err(self, msg):
        self.download_btn.configure(state="normal", text="Download")
        self.dl_status.configure(text="Error")
        mb.showerror("Download Error", msg)

    # ──────────────────────────── Edit tab ────────────────────────────

    def _build_edit_tab(self):
        tab = self.tabs.tab("  Edit Video  ")
        self._edit_tab = EditTab(tab, root=self)

    def _build_compress_tab(self):
        tab = self.tabs.tab("  Compress  ")
        self._compress_tab = CompressTab(tab)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
