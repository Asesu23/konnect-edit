import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .ffmpeg import ffmpeg_exe

IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEOS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


@dataclass(frozen=True)
class Clip:
    path: Path
    duration: float


def duration(path):
    proc = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True)
    found = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr.decode(errors="replace"))
    if not found:
        return None
    hours, minutes, seconds = found.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def read_frames(clip, start, count, width, height, fps, speed=1.0):
    filters = (
        f"setpts=(PTS-STARTPTS)/{speed},fps={fps},"
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},format=gray"
    )
    cmd = [
        ffmpeg_exe(), "-v", "error", "-ss", f"{start:.3f}", "-i", str(clip.path), "-an",
        "-vf", filters, "-frames:v", str(count), "-f", "rawvideo", "-",
    ]
    data = subprocess.run(cmd, capture_output=True).stdout
    size = width * height
    return [Image.frombytes("L", (width, height), data[i:i + size]) for i in range(0, len(data) - size + 1, size)]


def collect(folder):
    if folder is None or not Path(folder).is_dir():
        return []
    found = []
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        suffix = path.suffix.lower()
        if suffix in IMAGES:
            found.append(path)
        elif suffix in VIDEOS:
            length = duration(path)
            if length:
                found.append(Clip(path, length))
    return found
