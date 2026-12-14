import os
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, ttk

from downloader import Download, backend_command, list_extractors, validate_url


BG = "#101820"
PANEL = "#19252f"
FIELD = "#111b24"
BORDER = "#344653"
TEXT = "#edf4f7"
MUTED = "#a9bdca"
ACCENT = "#72e4c3"
ERROR = "#ffa69c"
FONT = ("Microsoft YaHei UI", 10)
APP_ICON = str(Path(__file__).resolve().parent / "assets" / "自由之翼.ico")
AUTO_PLATFORM = (None, "自动识别")
PLATFORM_LABELS = {
    "bilibili": "B 站 / 哔哩哔哩（BiliBili）",
    "youtube": "YouTube",
    "douyin": "抖音（Douyin）",
    "ixigua": "西瓜视频（Ixigua）",
    "weibo": "微博（Weibo）",
    "xiaohongshu": "小红书（XiaoHongShu）",
    "youku": "优酷（Youku）",
    "iqiyi": "爱奇艺（iQiyi）",
    "mangotv": "芒果 TV（MangoTV / MGTV）",
    "cctv": "央视网（CCTV）",
    "zhihu": "知乎（Zhihu）",
    "vqq:video": "腾讯视频（vqq:video）",
    "vqq:series": "腾讯视频剧集（vqq:series）",
    "twitter": "X / Twitter",
    "generic": "通用网页 / 直链（Generic）",
}


class PlatformPicker(tk.Toplevel):
    def __init__(self, parent, current, on_select):
        super().__init__(parent, bg=PANEL, padx=16, pady=13)
        self.current = current
        self.on_select = on_select
        self.catalog = [AUTO_PLATFORM]
        self.visible = []
        self.query = tk.StringVar(self)
        self.rows = tk.Variable(self)
        self.results = Queue()
        self.pending = None
        self.feedback = "正在读取平台列表…"
        self.title("选择视频平台")
        self.iconbitmap(APP_ICON)
        self.minsize(400, 360)
        self.geometry("488x476")
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.close)

        tk.Label(self, text="搜索平台名称", bg=PANEL, fg=TEXT, font=FONT).pack(anchor="w")
        search = ttk.Entry(self, textvariable=self.query, style="Input.TEntry")
        search.pack(fill="x", pady=(5, 9))
        search.bind("<Down>", lambda _event: self.listbox.focus_set())

        results = tk.Frame(self, bg=FIELD, highlightbackground=BORDER, highlightthickness=1)
        results.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            results, listvariable=self.rows, font=FONT, bg=FIELD, fg=TEXT, bd=0, activestyle="none",
            highlightthickness=0, exportselection=False, selectbackground=ACCENT, selectforeground=BG,
        )
        scrollbar = ttk.Scrollbar(results, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.listbox.pack(side="left", fill="both", expand=True)
        self.listbox.bind("<Double-Button-1>", self.choose)

        footer = tk.Frame(self, bg=PANEL)
        footer.pack(fill="x", pady=(9, 0))
        self.summary = tk.Label(footer, bg=PANEL, fg=MUTED, font=FONT, wraplength=330, justify="left")
        self.summary.pack(side="left")
        self.confirm = ttk.Button(footer, text="选择", style="Primary.TButton", command=self.choose)
        self.confirm.pack(side="right")

        self.bind("<Escape>", self.close)
        self.bind("<Return>", self.choose)
        self.query.trace_add("write", self.refresh)
        self.refresh()
        self.grab_set()
        search.focus_set()
        threading.Thread(target=self.load, daemon=True).start()
        self.pending = self.after(40, self.poll_catalog)

    def load(self):
        try:
            self.results.put(list_extractors())
        except FileNotFoundError as error:
            self.results.put(error)
        except (OSError, subprocess.SubprocessError):
            self.results.put(())

    def poll_catalog(self):
        try:
            names = self.results.get_nowait()
        except Empty:
            self.pending = self.after(40, self.poll_catalog)
            return
        self.pending = None
        if isinstance(names, FileNotFoundError):
            self.feedback = str(names)
            self.catalog.clear()
        elif names:
            ordered = sorted(names, key=lambda name: (name.casefold() not in {"bilibili", "youtube"}, name.casefold()))
            self.catalog.extend((name, PLATFORM_LABELS.get(name.casefold(), name)) for name in ordered)
            self.feedback = ""
        else:
            self.feedback = "无法读取平台列表，可继续使用自动识别。"
        self.refresh()

    def refresh(self, *_args):
        term = "".join(self.query.get().casefold().split())
        self.visible = [item for item in self.catalog if term in "".join(item[1].casefold().split())]
        self.rows.set(tuple(label for _, label in self.visible))
        self.confirm.configure(state="normal" if self.visible else "disabled")
        if self.visible:
            selected = next((index for index, (name, _) in enumerate(self.visible) if name == self.current), 0)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(selected)
            self.listbox.activate(selected)
            self.listbox.see(selected)
        count = sum(name is not None for name, _ in self.visible)
        self.summary.configure(text=self.feedback or (f"{count} 个解析器" if self.visible else "没有匹配的平台"))

    def choose(self, _event=None):
        selected = self.listbox.curselection()
        if selected:
            self.on_select(*self.visible[selected[0]])
            self.close()
        return "break"

    def close(self, _event=None):
        if self.pending is not None:
            self.after_cancel(self.pending)
        self.destroy()


class App:
    def __init__(self, root):
        self.root = root
        self.folder = None
        self.task = None
        self.closing = False
        self.extractor, platform_label = AUTO_PLATFORM
        self.platform = tk.StringVar(value=platform_label)
        self.url = tk.StringVar()
        self.location = tk.StringVar(value="请选择保存文件夹")
        self.notice = tk.StringVar()
        self.metrics = tk.StringVar()

        root.title("视频下载器")
        root.iconbitmap(APP_ICON)
        root.geometry("760x684")
        root.minsize(620, 650)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.configure_styles()

        content = tk.Frame(root, bg=BG, padx=26, pady=20)
        content.pack(fill="both", expand=True)
        tk.Label(content, text="视频下载器", font=(FONT[0], 23, "bold"), bg=BG, fg=TEXT).pack(anchor="w")

        form = self.panel(content, top=14)
        form.columnconfigure(0, weight=1)
        self.label(form, "视频平台").grid(row=0, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.platform, style="Input.TEntry", state="readonly").grid(
            row=1, column=0, sticky="ew", pady=(5, 12),
        )
        self.platform_button = ttk.Button(form, text="选择平台…", style="Secondary.TButton", command=self.choose_platform)
        self.platform_button.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(5, 12))

        self.label(form, "视频链接").grid(row=2, column=0, sticky="w")
        self.url_input = ttk.Entry(form, textvariable=self.url, style="Input.TEntry")
        self.url_input.grid(row=3, column=0, sticky="ew", pady=(5, 12))
        self.url_input.bind("<Return>", lambda _event: self.start())
        self.paste_button = ttk.Button(form, text="粘贴", style="Secondary.TButton", command=self.paste)
        self.paste_button.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(5, 12))

        self.label(form, "保存文件夹").grid(row=4, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.location, style="Input.TEntry", state="readonly").grid(
            row=5, column=0, sticky="ew", pady=(5, 0),
        )
        self.browse_button = ttk.Button(form, text="选择文件夹…", style="Secondary.TButton", command=self.browse)
        self.browse_button.grid(row=5, column=1, sticky="ew", padx=(8, 0), pady=(5, 0))

        self.label(form, textvariable=self.notice, color=ERROR).grid(row=6, column=0, columnspan=2, sticky="w", pady=(3, 0))
        actions = tk.Frame(form, bg=PANEL)
        actions.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        self.start_button = ttk.Button(actions, text="开始下载", style="Primary.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="取消下载", style="Secondary.TButton", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=8)
        self.open_button = ttk.Button(actions, text="打开保存文件夹", style="Secondary.TButton", command=self.open_folder, state="disabled")
        self.open_button.pack(side="right")

        report = self.panel(content, top=14, expand=True)
        self.status = self.label(report, "等待下载", strong=True)
        self.status.grid(row=0, column=0, sticky="w")
        self.label(report, color=MUTED, textvariable=self.metrics).grid(row=0, column=1, sticky="e")
        self.progress = ttk.Progressbar(report, maximum=100, style="Download.Horizontal.TProgressbar")
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 13))
        self.label(report, "下载详情", color=MUTED).grid(row=2, column=0, sticky="w")
        log_box = tk.Frame(report, bg=FIELD, highlightbackground=BORDER, highlightthickness=1)
        log_box.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(5, 0))
        report.columnconfigure(0, weight=1)
        report.rowconfigure(3, weight=1)
        self.log = tk.Text(
            log_box, height=4, wrap="char", font=FONT, padx=8, pady=5, borderwidth=0,
            highlightthickness=0, bg=FIELD, fg=TEXT, selectbackground=BORDER, state="disabled", cursor="arrow",
        )
        scrollbar = ttk.Scrollbar(log_box, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)

        self.url.trace_add("write", self.clear_notice)
        self.url_input.focus_set()
        try:
            backend_command()
        except FileNotFoundError as error:
            self.status.configure(text="缺少下载后端", fg=ERROR)
            self.append_log(str(error))

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Input.TEntry", font=FONT, padding=(9, 7), fieldbackground=FIELD,
            foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER, lightcolor=FIELD, darkcolor=FIELD,
        )
        style.map("Input.TEntry", fieldbackground=[("readonly", FIELD), ("disabled", FIELD)],
                  foreground=[("disabled", MUTED)], bordercolor=[("focus", ACCENT)])
        style.configure("Secondary.TButton", font=FONT, padding=(11, 6), background=BORDER, foreground=TEXT,
                        bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, focuscolor=ACCENT)
        style.map("Secondary.TButton", background=[("active", "#435968"), ("disabled", "#24333f")],
                  foreground=[("disabled", "#8399a6")])
        style.configure("Primary.TButton", font=(FONT[0], 10, "bold"), padding=(18, 6), background=ACCENT,
                        foreground=BG, bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT, focuscolor=BG)
        style.map("Primary.TButton", background=[("active", "#a5eed8"), ("disabled", "#425e62")],
                  foreground=[("disabled", TEXT)], bordercolor=[("disabled", "#425e62")])
        style.configure("Download.Horizontal.TProgressbar", troughcolor=FIELD, background=ACCENT,
                        lightcolor=ACCENT, darkcolor=ACCENT, bordercolor=BORDER, thickness=9)

    def panel(self, parent, *, top, expand=False):
        frame = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=13)
        frame.pack(fill="both" if expand else "x", expand=expand, pady=(top, 0))
        return frame

    def label(self, parent, text="", *, color=TEXT, strong=False, **options):
        font = (FONT[0], 11, "bold") if strong else FONT
        return tk.Label(parent, text=text, bg=PANEL, fg=color, font=font, padx=0, **options)

    def choose_platform(self):
        PlatformPicker(self.root, self.extractor, self.select_platform)

    def select_platform(self, extractor, label):
        self.extractor = extractor
        self.platform.set(label)
        self.clear_notice()

    def clear_notice(self, *_args):
        self.notice.set("")

    def paste(self):
        try:
            self.url.set(self.root.clipboard_get().strip())
        except tk.TclError:
            self.notice.set("剪贴板里没有可粘贴的网址。")
        self.url_input.focus_set()

    def browse(self):
        initial = self.folder or Path.home() / "Videos"
        selection = filedialog.askdirectory(
            parent=self.root, title="选择保存文件夹", initialdir=initial if initial.is_dir() else Path.home(),
            mustexist=True,
        )
        if selection:
            self.folder = Path(selection)
            self.location.set(str(self.folder))
            self.open_button.configure(state="normal")
            self.clear_notice()

    def open_folder(self):
        try:
            os.startfile(self.folder)
        except OSError as error:
            messagebox.showerror("无法打开文件夹", str(error), parent=self.root)

    def start(self):
        if self.task:
            return
        try:
            url = validate_url(self.url.get())
        except ValueError as error:
            self.notice.set(str(error))
            self.url_input.focus_set()
            return
        if not self.folder or not self.folder.is_dir():
            self.notice.set("请先选择一个存在的保存文件夹。")
            self.browse_button.focus_set()
            return

        self.clear_notice()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.metrics.set("")
        self.status.configure(text="正在读取视频信息…", fg=TEXT)
        self.progress.configure(value=0)
        self.set_controls(busy=True)
        self.task = Download(url, self.extractor, self.folder)
        self.task.start()
        self.root.after(80, self.poll)

    def set_controls(self, *, busy):
        for widget in (self.platform_button, self.url_input, self.paste_button, self.browse_button, self.start_button):
            widget.configure(state="disabled" if busy else "normal")
        self.cancel_button.configure(state="normal" if busy else "disabled")

    def append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def poll(self):
        for _ in range(100):
            try:
                event, data = self.task.events.get_nowait()
            except Empty:
                break
            if event in {"complete", "error", "cancelled"}:
                self.finish(event, data)
                return
            if event == "log":
                self.append_log(data)
            elif self.task.cancelled.is_set():
                continue
            elif event == "status":
                self.status.configure(text=data)
            elif event == "progress":
                self.show_progress(data)
            elif event == "processing":
                self.status.configure(text="正在处理视频…")
                self.metrics.set("")
        self.root.after(80, self.poll)

    def show_progress(self, data):
        self.status.configure(text="正在下载…")
        percent = data.get("_percent")
        speed = (data.get("_speed_str") or "").strip()
        eta = (data.get("_eta_str") or "").strip()
        if type(percent) in (int, float) and percent >= 0:
            value = min(percent, 100)
            self.progress.configure(value=value)
            amount = f"{value:.1f}%"
        else:
            self.progress.configure(value=0)
            amount = (data.get("_downloaded_bytes_str") or "").strip()
        parts = [text for text in (amount, speed) if text and text != "N/A" and not text.startswith("Unknown")]
        if eta and eta not in {"N/A", "Unknown"}:
            parts.append(f"剩余 {eta}")
        self.metrics.set("   ".join(parts))

    def finish(self, event, data):
        self.task = None
        if self.closing:
            self.root.destroy()
            return
        self.set_controls(busy=False)
        self.metrics.set("")
        if event == "complete":
            self.status.configure(text="下载完成", fg=ACCENT)
            self.progress.configure(value=100)
            self.append_log(f"已保存到 {data}")
        elif event == "cancelled":
            self.status.configure(text="已取消下载", fg=MUTED)
            self.progress.configure(value=0)
            self.append_log("重新下载同一视频时，yt-dlp 会尝试续传。")
        else:
            self.status.configure(text="下载失败", fg=ERROR)
            self.progress.configure(value=0)
            self.append_log(data)

    def cancel(self):
        if self.task and not self.task.cancelled.is_set():
            self.task.cancel()
            self.cancel_button.configure(state="disabled")
            self.status.configure(text="正在取消…")
            self.metrics.set("")

    def close(self):
        if self.task:
            self.closing = True
            self.cancel()
        else:
            self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    App(window)
    window.mainloop()
