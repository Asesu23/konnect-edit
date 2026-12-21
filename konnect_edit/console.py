import json
import os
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


def show():
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 5)


def pause():
    try:
        input("\nPress Enter to close...")
    except (EOFError, KeyboardInterrupt):
        pass


def app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


def settings_path():
    base = os.environ.get("APPDATA") or Path.home() / ".config"
    return Path(base) / "konnect-edit" / "settings.json"


def load_settings():
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(data):
    try:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def default_photos(track):
    beside = track.parent / "media"
    return beside if beside.is_dir() else app_dir() / "media"


def default_output_dir():
    return app_dir() / "output"


def default_output(track, folder=None):
    return (folder or default_output_dir()) / f"{track.stem}.mp4"
