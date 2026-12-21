import json
import os
import platform
import re
import shutil
import sys
import urllib.request
from pathlib import Path

from ._version import REPOSITORY, VERSION

API = "https://api.github.com/repos/{repo}/releases/latest"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "konnect-edit"}


def frozen():
    return bool(getattr(sys, "frozen", False))


def asset_name():
    system = platform.system()
    machine = platform.machine().lower()
    x64 = machine in ("x86_64", "amd64")
    if system == "Windows" and x64:
        return "konnect-edit-windows-x64.exe"
    if system == "Linux" and x64:
        return "konnect-edit-linux-x64"
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        return "konnect-edit-macos-arm64"
    return None


def parse(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def latest(timeout=5):
    request = urllib.request.Request(API.format(repo=REPOSITORY), headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
    return data["tag_name"], assets


def available(timeout=5):
    if not REPOSITORY:
        return None
    tag, assets = latest(timeout)
    name = asset_name()
    if name and name in assets and parse(tag) > parse(VERSION):
        return tag, assets[name]
    return None


def cleanup():
    if not frozen():
        return
    target = Path(sys.executable)
    for suffix in (".old", ".new"):
        try:
            target.with_name(target.name + suffix).unlink(missing_ok=True)
        except OSError:
            pass


def install(url):
    target = Path(sys.executable)
    staged = target.with_name(target.name + ".new")
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response, open(staged, "wb") as out:
        shutil.copyfileobj(response, out)
    if os.name != "nt":
        staged.chmod(0o755)
    else:
        old = target.with_name(target.name + ".old")
        old.unlink(missing_ok=True)
        os.replace(target, old)
    os.replace(staged, target)


def run_update(log=print):
    if not frozen():
        log("Running from source. Pull the latest changes with git instead.")
        return 0
    if not REPOSITORY:
        log("This build has no repository information, cannot update.")
        return 1
    try:
        found = available()
    except OSError as error:
        log(f"Could not reach GitHub: {error}")
        return 1
    if not found:
        log(f"Already up to date ({VERSION}).")
        return 0
    tag, url = found
    log(f"Updating {VERSION} -> {tag}")
    try:
        install(url)
    except OSError as error:
        log(f"Update failed: {error}")
        return 1
    log("Updated. Run the command again to use the new version.")
    return 0


def notify(log=print):
    if not frozen() or os.environ.get("KONNECT_EDIT_NO_UPDATE_CHECK"):
        return
    try:
        found = available(timeout=2)
    except Exception:
        return
    if found:
        log(f"New release {found[0]} is available. Run: konnect-edit update")
