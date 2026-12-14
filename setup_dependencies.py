import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path

from backend import PROJECT, TOOLS, find_ffmpeg, find_js_runtime


def extract_binaries(archive, entries):
    with zipfile.ZipFile(archive) as bundle:
        for member, filename in entries.items():
            with bundle.open(member) as source, (archive.parent / filename).open("wb") as target:
                shutil.copyfileobj(source, target)
    for filename in entries.values():
        (archive.parent / filename).replace(TOOLS / filename)


def download_ffmpeg_wheel(python, temp):
    subprocess.run(
        [str(python), "-m", "pip", "download", "--disable-pip-version-check", "--no-deps", "--only-binary=:all:",
         "--platform", "win_amd64", "--dest", str(temp), "portable-ffmpeg-full==0.5.0"],
        check=True,
    )
    wheel = temp / "portable_ffmpeg_full-0.5.0-py3-none-win_amd64.whl"
    with wheel.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    if checksum != "cfeb70fbde4582cef12b930ba5fa6cba10657c3bf23a1b36f0baeee089fc0c64":
        raise RuntimeError("The FFmpeg download failed its checksum verification")
    return wheel


def install_ffmpeg(python, temp):
    wheel = download_ffmpeg_wheel(python, temp)
    filenames = {"ffmpeg.exe", "ffprobe.exe", "FFmpeg-GPL-3.0.txt", "THIRD_PARTY_NOTICES.txt", "SOURCE.txt"}
    with zipfile.ZipFile(wheel) as bundle, bundle.open("portable_ffmpeg_full/ffmpeg.tar.xz") as payload:
        with tarfile.open(fileobj=payload, mode="r|xz") as archive:
            for member in archive:
                if member.name in filenames and member.isfile():
                    with archive.extractfile(member) as source, (temp / member.name).open("wb") as target:
                        shutil.copyfileobj(source, target)
    for filename in sorted(filenames):
        (temp / filename).replace(TOOLS / filename)


def install_deno(temp):
    architecture = "aarch64" if platform.machine().lower() == "arm64" else "x86_64"
    url = f"https://github.com/denoland/deno/releases/latest/download/deno-{architecture}-pc-windows-msvc.zip"
    archive = temp / "deno.zip"
    curl = Path(os.environ["SystemRoot"]) / "System32" / "curl.exe"
    subprocess.run(
        [str(curl), "--fail", "--location", "--retry", "2", "--connect-timeout", "20",
         "--max-time", "240", "--silent", "--show-error", "--output", str(archive), url],
        check=True,
    )
    extract_binaries(archive, {"deno.exe": "deno.exe"})


def install():
    if sys.version_info < (3, 11):
        raise RuntimeError("Python 3.11 or newer is required")

    environment = PROJECT / ".venv"
    python = environment / "Scripts" / "python.exe"
    if not python.is_file():
        print("Creating the project environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(environment)
    print("Installing yt-dlp...", flush=True)
    subprocess.run(
        [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--upgrade",
         "-r", str(PROJECT / "requirements.txt")],
        check=True,
    )

    TOOLS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TOOLS) as temporary:
        if not find_ffmpeg():
            print("Downloading FFmpeg and FFprobe (~62 MB)...", flush=True)
            install_ffmpeg(python, Path(temporary))
        if not find_js_runtime():
            print("Downloading Deno for YouTube...", flush=True)
            install_deno(Path(temporary))
    if not find_ffmpeg() or not find_js_runtime():
        raise RuntimeError("Required download tools could not be detected after setup")

    (environment / "ready").touch()
    print("Setup complete.", flush=True)


if __name__ == "__main__":
    try:
        install()
    except (KeyError, OSError, RuntimeError, subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile) as error:
        sys.exit(f"Setup failed: {error}")
