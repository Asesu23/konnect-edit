import os
import shlex
import sys
from pathlib import Path

CONSOLE_VAR = "KONNECT_EDIT_CONSOLE"


def own_console():
    inherited = os.environ.get(CONSOLE_VAR)
    if inherited:
        return inherited == "own"
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return False
    import ctypes

    processes = (ctypes.c_uint * 4)()
    count = ctypes.windll.kernel32.GetConsoleProcessList(processes, len(processes))
    return 0 < count <= 2


def interactive():
    return bool(sys.stdin and sys.stdin.isatty())


def pause():
    try:
        input("\nPress Enter to close...")
    except (EOFError, KeyboardInterrupt):
        pass


def clean_path(raw):
    text = raw.strip()
    if text.startswith("& "):
        text = text[2:].strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    elif os.name != "nt" and "\\" in text:
        parts = shlex.split(text)
        if len(parts) == 1:
            text = parts[0]
    return Path(text).expanduser() if text else None


def app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


def default_photos(track):
    beside = track.parent / "media"
    return beside if beside.is_dir() else app_dir() / "media"


def default_output(track):
    return track.parent / "output" / f"{track.stem}.mp4"


def ask_render_args(version):
    print(f"konnect-edit {version}")
    print("Drag a file or folder into this window, then press Enter.")
    print("Leave the track empty to quit. Run with --help to see all options.\n")
    try:
        while True:
            track = clean_path(input("Track (mp3, wav, m4a): "))
            if track is None:
                return None
            if track.is_file():
                break
            print(f"File not found: {track}")
        while True:
            photos = clean_path(input("Photos folder (Enter to skip): "))
            if photos is None or photos.is_dir():
                break
            print(f"Folder not found: {photos}")
        date = input("Date, e.g. 21.12 (Enter to skip): ").strip()
        venue = input("Venue (Enter to skip): ").strip()
    except EOFError:
        return None
    args = ["render", f"--date={date}", f"--venue={venue}"]
    if photos:
        args.append(f"--photos={photos}")
    return [*args, "--", str(track)]
