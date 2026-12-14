import json
import os
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path
from queue import Queue
from urllib.parse import urlsplit


PROJECT = Path(__file__).resolve().parent
HIDE_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def validate_url(text):
    url = text.strip()
    try:
        parts = urlsplit(url)
        if (
            not url or any(character.isspace() or ord(character) < 32 for character in url)
            or parts.scheme not in {"http", "https"}
            or not parts.hostname or parts.username is not None
            or parts.port == 0
        ):
            raise ValueError
    except ValueError:
        raise ValueError("请粘贴完整的视频网址，包含 https://。") from None

    return url


def backend_command():
    if getattr(sys, "frozen", False):
        engine = Path(sys.executable).parent / "backend" / "engine.exe"
        if not engine.is_file():
            raise FileNotFoundError("找不到 backend\\engine.exe，请完整解压分离版目录。")
        return [str(engine), "--runtime-dir", str(PROJECT / "runtime")]

    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    return [str(python), "-I", str(PROJECT / "backend.py")]


def backend_environment():
    if not getattr(sys, "frozen", False):
        return None
    # The independent backend has its own PyInstaller archive. Keep any files
    # left by forced cancellation inside the frontend's per-session directory.
    return dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1", TEMP=str(PROJECT), TMP=str(PROJECT))


@lru_cache(maxsize=1)
def list_extractors():
    result = subprocess.run(
        [*backend_command(), "--list-extractors"], check=True, capture_output=True, stdin=subprocess.DEVNULL,
        env=backend_environment(), encoding="utf-8", errors="replace", timeout=15, creationflags=HIDE_WINDOW,
    )
    names = map(str.strip, result.stdout.splitlines())
    return tuple(dict.fromkeys(name for name in names if name and not name.endswith(" (CURRENTLY BROKEN)")))


def build_command(url, extractor):
    options = backend_command()
    if extractor:
        options.extend(["--extractor", extractor])
    return [*options, "--", url]


class Download:
    def __init__(self, url, extractor, folder):
        self.url = url
        self.extractor = extractor
        self.folder = folder
        self.events = Queue()
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.process = None

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def cancel(self):
        self.cancelled.set()
        threading.Thread(target=self.stop_process, daemon=True).start()

    def stop_process(self):
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                return
            try:
                subprocess.run(
                    [str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"),
                     "/PID", str(self.process.pid), "/T", "/F"],
                    capture_output=True, creationflags=HIDE_WINDOW, timeout=5, check=True,
                )
            except (OSError, subprocess.SubprocessError):
                self.process.kill()

    def run(self):
        try:
            command = build_command(self.url, self.extractor)
            with self.lock:
                if self.cancelled.is_set():
                    self.events.put(("cancelled", None))
                    return
                self.process = subprocess.Popen(
                    command, cwd=self.folder, env=backend_environment(), stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    encoding="utf-8", errors="replace", creationflags=HIDE_WINDOW,
                )

            saved_file = None
            with self.process as process:
                for line in process.stdout:
                    line = line.strip()
                    if line in {"PREPARING", "READY"}:
                        self.events.put(("status", "正在解压内置组件…" if line == "PREPARING" else "正在读取视频信息…"))
                    elif line.startswith("PROGRESS "):
                        try:
                            progress = json.loads(line.removeprefix("PROGRESS "))
                        except json.JSONDecodeError:
                            continue
                        if isinstance(progress, dict):
                            self.events.put(("progress", progress))
                    elif line.startswith("PROCESSING "):
                        self.events.put(("processing", None))
                    elif line.startswith("FILE "):
                        saved_file = self.folder / json.loads(line.removeprefix("FILE "))
                    elif line:
                        self.events.put(("log", line))

            if self.cancelled.is_set():
                self.events.put(("cancelled", None))
            elif process.returncode:
                self.events.put(("error", f"下载失败（退出代码 {process.returncode}）。"))
            elif saved_file and saved_file.is_file() and saved_file.stat().st_size > 0:
                self.events.put(("complete", saved_file.resolve()))
            else:
                self.events.put(("error", "yt-dlp 未返回可用的视频文件。"))
        except (OSError, RuntimeError, ValueError) as error:
            self.events.put(("error", str(error)))
