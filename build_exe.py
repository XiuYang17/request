"""Build the portable Windows frontend, local backend and source archive."""

import hashlib
import importlib.metadata
import json
import lzma
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from backend import PROJECT, TOOLS
from setup_dependencies import download_ffmpeg_wheel


BUILD = PROJECT / "build"
DIST = PROJECT / "dist"
PORTABLE = DIST / "videodw"
BACKEND = PORTABLE / "backend"
PART_SIZE = 22 * 1024 * 1024
SOURCE_FILES = (
    ".gitignore", "README.md", "requirements.txt", "启动视频下载器.cmd",
    "app.py", "downloader.py", "backend.py", "setup_dependencies.py", "build_exe.py",
    "assets/自由之翼.ico", "assets/自由之翼.png",
)


def bundle_notices(node):
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 22:
        raise RuntimeError("Node.js 22 or newer is required")
    license_path = BUILD / f"node-{version}-LICENSE.txt"
    if not license_path.exists():
        url = f"https://raw.githubusercontent.com/nodejs/node/{version}/LICENSE"
        with urllib.request.urlopen(url, timeout=30) as response:
            license_path.write_bytes(response.read())
    notices = BUILD / "licenses.zip"
    with zipfile.ZipFile(notices, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(license_path, license_path.name)
        archive.write(Path(sys.base_prefix) / "LICENSE.txt", "Python-LICENSE.txt")
        for package in importlib.metadata.distributions():
            for file in package.files or ():
                if ".dist-info/" in str(file) and file.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                    archive.write(file.locate(), str(file))
    return notices


def bundle_tools(node):
    # Keep the upstream solid archive, including its license and source notices.
    wheel = download_ffmpeg_wheel(sys.executable, BUILD)
    ffmpeg_archive = BUILD / "ffmpeg.tar.xz"
    with zipfile.ZipFile(wheel) as bundle, bundle.open("portable_ffmpeg_full/ffmpeg.tar.xz") as source:
        with ffmpeg_archive.open("wb") as target:
            shutil.copyfileobj(source, target)

    node_archive = BUILD / "node.exe.xz"
    filters = [{"id": lzma.FILTER_X86}, {"id": lzma.FILTER_LZMA2, "preset": 6}]
    with open(node, "rb") as source, lzma.open(node_archive, "wb", filters=filters) as target:
        shutil.copyfileobj(source, target)
    return ffmpeg_archive, node_archive


def split_archive(archive):
    checksums = []
    with archive.open("rb") as source:
        while block := source.read(PART_SIZE):
            part = BACKEND / f"{archive.name}.{len(checksums) + 1:03d}"
            part.write_bytes(block)
            checksums.append(hashlib.sha256(block).hexdigest())
    return checksums


def freeze(entry, name, destination, *options):
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--onefile", "--noupx", "--noconfirm",
        "--name", name, "--specpath", str(BUILD), "--workpath", str(BUILD),
        "--distpath", str(destination), *options, str(PROJECT / entry),
    ], check=True)


def package_release(manifest):
    files = [PORTABLE / "videodw.exe", BACKEND / "engine.exe", BACKEND / "licenses.zip"]
    for name, checksums in manifest.items():
        files.extend(BACKEND / f"{name}.{index:03d}" for index in range(1, len(checksums) + 1))
    for path in files:
        if path.stat().st_size >= 25 * 1024 * 1024:
            raise RuntimeError(f"{path.name} exceeds the browser upload target")
    with zipfile.ZipFile(DIST / "videodw-windows-x64.zip", "w") as bundle:
        for path in files:
            bundle.write(path, path.relative_to(DIST))
    with zipfile.ZipFile(DIST / "videodw-source.zip", "w", zipfile.ZIP_DEFLATED) as source:
        for name in SOURCE_FILES:
            source.write(PROJECT / name, name)


def build():
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        sys.exit("Build with 64-bit Python on Windows.")
    node = TOOLS / "node.exe"
    if not node.is_file():
        node = shutil.which("node.exe")
    if not node:
        sys.exit("Install Node.js 22 or newer before building.")
    BUILD.mkdir(exist_ok=True)
    BACKEND.mkdir(parents=True, exist_ok=True)
    notices = bundle_notices(node)
    shutil.copyfile(notices, BACKEND / "licenses.zip")
    manifest = {archive.name: split_archive(archive) for archive in bundle_tools(node)}
    components = BUILD / "components.json"
    components.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    icon = PROJECT / "assets" / "自由之翼.ico"
    freeze("backend.py", "engine", BACKEND, "--console", "--collect-all", "yt_dlp_ejs",
           "--add-data", f"{components};.")
    freeze("app.py", "videodw", PORTABLE, "--windowed", "--icon", str(icon),
           "--add-data", f"{icon};assets")
    package_release(manifest)


if __name__ == "__main__":
    build()
