import os
import shutil
import stat


def ffmpeg_exe():
    path = None
    try:
        import imageio_ffmpeg

        path = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError("ffmpeg was not found. Run: pip install imageio-ffmpeg")
    if os.name != "nt" and not os.access(path, os.X_OK):
        try:
            mode = os.stat(path).st_mode
            os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass
    return path
