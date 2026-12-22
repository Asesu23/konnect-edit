import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from . import __version__, console, style, update
from .pipeline import Options, batch, make_edit

BLACK, WHITE, RED, MAGENTA, FIELD = "#000000", "#ffffff", "#ff1228", "#ff00cc", "#1c1c1c"
FONT = ("Segoe UI", 10)
AUDIO = [("Audio", "*.mp3 *.wav *.m4a *.flac *.ogg"), ("All files", "*.*")]


class Window:
    def __init__(self, track=""):
        self.root = tk.Tk()
        self.root.title(f"konnect-edit {__version__}")
        self.root.configure(bg=BLACK, padx=24, pady=16)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.busy = self.restart = False
        self.output = None
        self.saved = console.load_settings()
        self.done_count, self.total_count = 0, 1

        copy = style.Copy()
        tk.Label(self.root, text=copy.headline, bg=BLACK, fg=RED, font=("Segoe UI Black", 40)).grid(
            row=0, column=0, columnspan=3, sticky="w")
        self.track = self.field(1, "Tracks", track, self.pick_track, remember=not track)
        self.photos = self.field(2, "Media folder", "", self.pick_photos)
        self.headline = self.field(3, "Headline", copy.headline)
        self.artist = self.field(4, "Artist", copy.artist)
        self.city = self.field(5, "City", copy.city)
        self.date = self.field(6, "Date", copy.date)
        self.venue = self.field(7, "Venue", copy.venue)
        self.poster = self.field(8, "Poster", "", self.pick_poster)
        self.folder = self.field(9, "Save to", str(console.default_output_dir()), self.pick_folder)

        self.count = tk.StringVar(value=self.saved.get("Videos", "1"))
        tk.Label(self.root, text="Videos", bg=BLACK, fg=WHITE, font=FONT).grid(row=10, column=0, sticky="w")
        tk.Spinbox(self.root, from_=1, to=50, textvariable=self.count, width=5, bg=FIELD, fg=WHITE,
                   insertbackground=WHITE, buttonbackground=FIELD, relief="flat", font=FONT).grid(
            row=10, column=1, sticky="w", padx=8, pady=3)

        checks = tk.Frame(self.root, bg=BLACK)
        checks.grid(row=11, column=1, sticky="w", pady=6)
        self.strobe = self.check(checks, "Strobe", True)
        self.hook = self.check(checks, "Title intro", True)
        self.mute = self.check(checks, "Without sound", False)
        self.preview = self.check(checks, "Quick preview", False)

        self.render_button = self.button(self.root, "Render video", self.render, RED)
        self.render_button.grid(row=12, column=0, columnspan=3, sticky="we", pady=(10, 8))
        self.bar = tk.Canvas(self.root, height=6, width=10, bg=FIELD, highlightthickness=0)
        self.bar.grid(row=13, column=0, columnspan=3, sticky="we")
        self.status = tk.Label(self.root, text="Choose a track to start.", bg=BLACK, fg=WHITE,
                               font=FONT, anchor="w", width=56)
        self.status.grid(row=14, column=0, columnspan=2, sticky="we", pady=6)
        self.folder_button = self.button(self.root, "Open folder", self.open_folder, FIELD)

        self.start(self.check_update)
        self.root.after(100, self.poll)

    def field(self, row, label, value, browse=None, remember=True):
        if remember:
            value = self.saved.get(label, value)
        variable = tk.StringVar(value=value)
        self.saved_fields = {**getattr(self, "saved_fields", {}), label: variable}
        tk.Label(self.root, text=label, bg=BLACK, fg=WHITE, font=FONT).grid(row=row, column=0, sticky="w")
        tk.Entry(self.root, textvariable=variable, width=44, bg=FIELD, fg=WHITE, insertbackground=WHITE,
                 relief="flat", font=FONT, highlightthickness=1, highlightbackground=FIELD,
                 highlightcolor=MAGENTA).grid(row=row, column=1, sticky="we", padx=8, pady=3, ipady=3)
        if browse:
            self.button(self.root, "Browse", browse, FIELD).grid(row=row, column=2, sticky="we")
        return variable

    def check(self, parent, label, value):
        if label != "Quick preview":
            value = bool(self.saved.get(label, value))
        variable = tk.BooleanVar(value=value)
        tk.Checkbutton(parent, text=label, variable=variable, bg=BLACK, fg=WHITE, selectcolor=FIELD,
                       activebackground=BLACK, activeforeground=WHITE, font=FONT).pack(side="left", padx=(0, 12))
        return variable

    def button(self, parent, label, command, color):
        return tk.Button(parent, text=label, command=command, bg=color, fg=WHITE, activebackground=MAGENTA,
                         activeforeground=WHITE, relief="flat", font=FONT, padx=10, cursor="hand2")

    def pick_track(self):
        paths = filedialog.askopenfilenames(filetypes=AUDIO)
        if paths:
            self.track.set(" | ".join(paths))

    def pick_photos(self):
        path = filedialog.askdirectory()
        if path:
            self.photos.set(path)

    def pick_poster(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if path:
            self.poster.set(path)

    def pick_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.folder.set(path)

    def start(self, job, *args):
        self.busy = True
        self.render_button.config(state="disabled")
        threading.Thread(target=job, args=args, daemon=True).start()

    def log(self, message):
        self.events.put(("log", message))

    def check_update(self):
        self.events.put(("restart" if update.auto(log=self.log) else "idle", None))

    def tracks(self):
        parts = (part.strip().strip('"') for part in self.track.get().split("|"))
        return [Path(part) for part in parts if part]

    def videos(self):
        try:
            return min(50, max(1, int(self.count.get())))
        except ValueError:
            return 1

    def options(self, track):
        photos = self.photos.get().strip().strip('"')
        poster = self.poster.get().strip().strip('"')
        folder = self.folder.get().strip().strip('"')
        copy = style.Copy(self.headline.get(), self.artist.get(), self.city.get(),
                          self.date.get(), self.venue.get())
        return Options(
            track=track,
            output=console.default_output(track, Path(folder) if folder else None),
            photos=Path(photos) if photos else console.default_photos(track),
            poster=Path(poster) if poster else None,
            width=540 if self.preview.get() else 1080,
            strobe=self.strobe.get(),
            mute=self.mute.get(),
            hook=self.hook.get(),
            copy=copy,
            log=self.log,
        )

    def remember(self):
        data = {label: variable.get() for label, variable in self.saved_fields.items()}
        data.update({"Videos": str(self.videos()), "Strobe": self.strobe.get(), "Without sound": self.mute.get(), "Title intro": self.hook.get()})
        console.save_settings(data)

    def render(self):
        tracks = self.tracks()
        if not tracks or not all(track.is_file() for track in tracks):
            messagebox.showerror("Track not found", "Choose existing audio files.")
            return
        jobs = [self.options(track) for track in tracks]
        if jobs[0].poster and not jobs[0].poster.is_file():
            messagebox.showerror("Poster not found", "Choose an existing image or clear the field.")
            return
        self.remember()
        count = self.videos()
        self.done_count, self.total_count = 0, len(jobs) * count
        self.folder_button.grid_remove()
        self.progress(0)
        self.start(self.work, jobs, count)

    def work(self, jobs, count):
        try:
            for options in batch(jobs, count):
                self.events.put(("saved", make_edit(options)))
            self.events.put(("done", None))
        except Exception as error:
            self.events.put(("error", str(error)))

    def progress(self, percent):
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, self.bar.winfo_width() * percent / 100, 6, fill=MAGENTA, width=0)

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "log":
                if value.endswith("%"):
                    self.progress((self.done_count * 100 + int(value[:-1])) / self.total_count)
                    value = f"Rendering video {self.done_count + 1} of {self.total_count}: {value}"
                self.status.config(text=value[:70])
                continue
            if kind == "restart":
                self.restart = True
                self.root.destroy()
                return
            if kind == "saved":
                self.output = value
                self.done_count += 1
                continue
            self.busy = False
            self.render_button.config(state="normal")
            if kind == "done":
                self.progress(100)
                saved = self.output.name if self.total_count == 1 else f"{self.total_count} videos"
                self.status.config(text=f"Saved {saved}")
                self.folder_button.grid(row=14, column=2, sticky="we")
            elif kind == "error":
                self.status.config(text="Render failed.")
                messagebox.showerror("Render failed", value[-800:])
        self.root.after(100, self.poll)

    def open_folder(self):
        os.startfile(self.output.parent)

    def close(self):
        if not self.busy or messagebox.askyesno("Quit", "Work is still running. Quit anyway?"):
            self.root.destroy()


def run(argv, owns_console):
    update.cleanup()
    window = Window(argv[0] if argv else "")
    window.root.mainloop()
    if window.restart:
        return update.relaunch(argv, owns_console)
    return 0
