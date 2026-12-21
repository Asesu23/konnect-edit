import hashlib
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import urllib.request
from pathlib import Path

import certifi

from ._version import REPOSITORY, VERSION
from .console import CONSOLE_VAR

API = "https://api.github.com/repos/{repo}/releases/latest"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "konnect-edit"}
CHECKSUMS = "SHA256SUMS.txt"
SKIP_VAR = "KONNECT_EDIT_NO_UPDATE_CHECK"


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


def fetch(url, timeout):
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    request = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def latest(timeout=5):
    with fetch(API.format(repo=REPOSITORY), timeout) as response:
        data = json.load(response)
    assets = {a["name"]: a["browser_download_url"] for a in data.get("assets", [])}
    return data["tag_name"], assets


def available(timeout=5):
    if not REPOSITORY:
        return None
    tag, assets = latest(timeout)
    name = asset_name()
    if name and name in assets and parse(tag) > parse(VERSION):
        return tag, assets[name], assets.get(CHECKSUMS)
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


def expected_digest(url, name):
    if not url:
        raise OSError("the release has no checksum file")
    with fetch(url, 10) as response:
        for line in response.read().decode().splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("*") == name:
                return parts[0].lower()
    raise OSError(f"no checksum published for {name}")


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def swap(staged, target):
    if os.name != "nt":
        staged.chmod(0o755)
        os.replace(staged, target)
        return
    old = target.with_name(target.name + ".old")
    old.unlink(missing_ok=True)
    os.replace(target, old)
    try:
        os.replace(staged, target)
    except OSError:
        os.replace(old, target)
        raise


def install(url, digest):
    target = Path(sys.executable)
    staged = target.with_name(target.name + ".new")
    try:
        with fetch(url, 120) as response, open(staged, "wb") as out:
            shutil.copyfileobj(response, out)
        if file_digest(staged) != digest:
            raise OSError("checksum mismatch, the download was discarded")
        swap(staged, target)
    finally:
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass


def upgrade(found, log):
    tag, url, checksums = found
    log(f"Updating {VERSION} -> {tag}")
    install(url, expected_digest(checksums, asset_name()))


def run_update(log=print):
    if not frozen():
        log("Running from source. Pull the latest changes with git instead.")
        return 0
    if not REPOSITORY:
        log("This build has no repository information, cannot update.")
        return 1
    try:
        found = available()
        if not found:
            log(f"Already up to date ({VERSION}).")
            return 0
        upgrade(found, log)
    except Exception as error:
        log(f"Update failed: {error}")
        return 1
    log("Updated. Run the command again to use the new version.")
    return 0


def auto(log=print):
    if not frozen() or not REPOSITORY or os.environ.get(SKIP_VAR):
        return False
    log("Checking for updates...")
    try:
        found = available(timeout=3)
        if not found:
            return False
        upgrade(found, log)
    except Exception as error:
        log(f"Update skipped: {error}")
        return False
    return True


def relaunch(argv, owns_console):
    env = dict(os.environ)
    env[SKIP_VAR] = "1"
    env[CONSOLE_VAR] = "own" if owns_console else "shared"
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        return subprocess.call([sys.executable, *argv], env=env)
    except KeyboardInterrupt:
        return 130
