import shutil


def ffmpeg_exe():
    path = None
    try:
        import imageio_ffmpeg

        path = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError("ffmpeg was not found. Run: pip install imageio-ffmpeg")
    return path
