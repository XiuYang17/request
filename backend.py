"""Local download engine. Its stdout is consumed by the desktop client."""

import argparse
import hashlib
import json
import lzma
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path


PROJECT = Path(__file__).resolve().parent
TOOLS = PROJECT / "tools"
HIDE_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BASE_OPTIONS = ["--ignore-config", "--no-plugin-dirs", "--encoding", "utf-8"]


def restore_archive(name, parts, runtime):
    # Verify every part before handing its contents to the decompressor.
    archive = runtime / name
    with archive.open("wb") as target:
        for index, expected in enumerate(parts, 1):
            part = Path(sys.executable).parent / f"{name}.{index:03d}"
            if not part.is_file():
                raise FileNotFoundError(f"缺少 {part.name}，请从同一版本的压缩包恢复到 backend 文件夹。")
            digest = hashlib.sha256()
            with part.open("rb") as source:
                while block := source.read(1024 * 1024):
                    digest.update(block)
                    target.write(block)
            if digest.hexdigest() != expected:
                raise ValueError(f"{part.name} 校验失败，请重新下载该文件。")
    return archive


def unpack_tool(source, runtime, name):
    # Cancellation may interrupt a write. Only publish complete executables.
    partial = runtime / (name + ".part")
    with partial.open("wb") as target:
        shutil.copyfileobj(source, target, length=1024 * 1024)
    partial.replace(runtime / name)


def prepare_bundled_tools(runtime):
    missing = {name for name in ("ffmpeg.exe", "ffprobe.exe", "node.exe") if not (runtime / name).is_file()}
    if not missing:
        return
    print("PREPARING", flush=True)
    runtime.mkdir(exist_ok=True)
    manifest = json.loads((PROJECT / "components.json").read_text(encoding="utf-8"))
    if "node.exe" in missing:
        node = restore_archive("node.exe.xz", manifest["node.exe.xz"], runtime)
        with lzma.open(node) as source:
            unpack_tool(source, runtime, "node.exe")
        node.unlink()
        missing.remove("node.exe")
    if missing:
        media = restore_archive("ffmpeg.tar.xz", manifest["ffmpeg.tar.xz"], runtime)
        with tarfile.open(media, "r|xz", bufsize=256 * 1024) as archive:
            for entry in archive:
                if entry.name in missing and entry.isfile():
                    with archive.extractfile(entry) as source:
                        unpack_tool(source, runtime, entry.name)
                    missing.remove(entry.name)
                    if not missing:
                        break
        media.unlink()
    if missing:
        raise FileNotFoundError(", ".join(sorted(missing)))
    print("READY", flush=True)


def find_ffmpeg():
    ffmpeg = shutil.which("ffmpeg.exe")
    candidates = [TOOLS]
    if ffmpeg:
        candidates.append(Path(ffmpeg).parent)
    for directory in candidates:
        if all((directory / filename).is_file() for filename in ("ffmpeg.exe", "ffprobe.exe")):
            return directory.resolve()
    return None


def find_js_runtime():
    for runtime, minimum in (("deno", (2, 3)), ("node", (22, 0))):
        local = TOOLS / f"{runtime}.exe"
        installed = shutil.which(f"{runtime}.exe")
        for executable in filter(None, (str(local) if local.is_file() else None, installed)):
            try:
                output = subprocess.check_output(
                    [executable, "--version"], text=True, encoding="utf-8", errors="replace",
                    stderr=subprocess.DEVNULL, timeout=5, creationflags=HIDE_WINDOW,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            version = re.match(r"(?:deno |v)(\d+)\.(\d+)", output)
            if version and tuple(map(int, version.groups())) >= minimum:
                return f"{runtime}:{Path(executable).resolve()}"
    return None


def download_options(url, extractor, runtime_dir=None):
    if getattr(sys, "frozen", False):
        ffmpeg = runtime_dir or TOOLS
        prepare_bundled_tools(ffmpeg)
        runtime = f"node:{ffmpeg / 'node.exe'}"
    else:
        ffmpeg = find_ffmpeg()
        runtime = find_js_runtime()
    if not ffmpeg:
        raise RuntimeError("找不到 FFmpeg 或 FFprobe。请运行 setup_dependencies.py 修复依赖。")
    options = [
        *BASE_OPTIONS,
        "--ffmpeg-location", str(ffmpeg), "--no-playlist", "--playlist-items", "1",
        "--abort-on-unavailable-fragments", "--abort-on-error",
        "--no-overwrites", "--no-post-overwrites", "--windows-filenames", "--continue",
        "--output", "%(title).110B [%(id)s].%(ext)s",
        "--color", "never", "--newline", "--no-simulate",
        "--progress", "--progress-delta", "0.3", "--socket-timeout", "20",
        "--progress-template", "download:PROGRESS %(progress.{_percent,_downloaded_bytes_str,_speed_str,_eta_str})j",
        "--progress-template", "postprocess:PROCESSING %(progress.status)s",
        "--print", "after_move:FILE %(filepath)j",
    ]
    if extractor:
        options.extend(["--use-extractors", f"{re.escape(extractor)},default"])
    if runtime:
        options.extend(["--no-js-runtimes", "--js-runtimes", runtime])
    return options + ["--", url]


def main():
    parser = argparse.ArgumentParser(description="视频下载后端")
    parser.add_argument("--list-extractors", action="store_true")
    parser.add_argument("--extractor")
    parser.add_argument("--runtime-dir", type=Path)
    parser.add_argument("url", nargs="?")
    args = parser.parse_args()
    if args.list_extractors:
        options = [*BASE_OPTIONS, "--list-extractors"]
    elif args.url:
        try:
            options = download_options(args.url, args.extractor, args.runtime_dir)
        except (OSError, EOFError, ValueError, RuntimeError, lzma.LZMAError, tarfile.TarError) as error:
            print(f"下载组件准备失败。{error}", file=sys.stderr)
            sys.exit(1)
    else:
        parser.error("请输入视频网址或使用 --list-extractors")

    import yt_dlp

    yt_dlp.main(options)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
