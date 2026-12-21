import subprocess
from pathlib import Path

from .ffmpeg import ffmpeg_exe

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def extract_frames(video, out_dir, rate=2, limit=40):
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_exe(), "-v", "error", "-y", "-i", str(video),
        "-vf", f"fps={rate}", "-frames:v", str(limit), "-q:v", "3",
        str(out_dir / "f_%03d.jpg"),
    ]
    subprocess.run(cmd, capture_output=True)
    return sorted(out_dir.glob("f_*.jpg"))


def collect(folder, workdir):
    if folder is None or not Path(folder).is_dir():
        return []
    files = sorted(p for p in Path(folder).rglob("*") if p.is_file())
    images = [p for p in files if p.suffix.lower() in IMAGES]
    videos = [p for p in files if p.suffix.lower() in VIDEOS]
    for n, video in enumerate(videos):
        images.extend(extract_frames(video, Path(workdir) / f"clip{n}"))
    return images
