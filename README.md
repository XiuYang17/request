# VideoDW · 视频下载器

我做了个 Windows x64 下载器，用来下 B 站、YouTube 等平台的视频。只有一个视频，贴上链接就行。攒了一堆想一起下，也可以把整列网址直接粘进来。

[下载 Windows 安装包](https://github.com/XiuYang17/request/releases/download/v2.0.0/VideoDW_2.0.0_x64-setup.exe) · [免安装 ZIP](https://github.com/XiuYang17/request/releases/download/v2.0.0/VideoDW_2.0.0_x64-portable.zip) · [全部发布版本](https://github.com/XiuYang17/request/releases)

## 第一次用

推荐用 Windows 10 22H2 或 Windows 11。VideoDW 会用到系统里的 WebView2 和 curl，你不用另外装 Python 或 Node.js。

下载了安装包就直接运行。选了免安装 ZIP 的话，先把整个压缩包解压出来，再双击 `videodw.exe`。旁边的 `WebView2Loader.dll` 得留着。

打开后粘贴视频网址，选好保存位置，点「开始下载」。画质默认选最佳。想限制分辨率的话，可以在 360p 到 8K 之间选一档。比如选了 1080p，程序会在不超过 1080p 的画质里挑最高的。有些直链本身没有分辨率信息。

第一次下载要多等一会儿。程序会从 GitHub 下载 yt-dlp、FFmpeg 和 Deno，加起来约 173 MB，校验 SHA-256 后缓存在本机。想提前装好，可以点「设置 → 安装组件」。中途断线会自动重试，如果一直失败，检查一下网络，再回设置里重试。

## 一次下好几个视频

把网址按行排好，每行一个，粘贴多行就会自动切到「批量下载」。也可以自己切过去，一次最多放 200 条。要是只贴了一个播放列表链接，默认只下第一项。

右上角可以调同时下载的任务数。默认 3 个，可以选 1 到 5 个。同一个链接已经在下载队列里，保存目录也一样的话，程序会跳过这条重复任务。

想停掉其中一个任务，可以单独取消。上次退出时没下完的，去「历史记录」里搜出来，点重试就行。这里也能直接打开保存文件夹。

历史记录、链接、保存路径和组件都放在 `%LOCALAPPDATA%\com.xiuyang17.videodw`。清空历史记录不会删掉已经下好的视频。请只下载你有权保存的内容。

## 平台怎么选，软件怎么更新

一般让程序自动识别网址就好。想优先用某个解析器，也可以搜出来手动指定。装好 yt-dlp 之前，界面显示的是内置平台列表，之后列表就跟着本机的 yt-dlp 更新。一个网站可能有好几个解析器，所以列表里的数量不能当作网站数。碰上网站改版、需要登录或有地区限制，即使平台在列表里，有些链接也可能下不了。

每次启动时，VideoDW 会自动检查并更新已经装好的 yt-dlp。至于下载器本身，启动时只会检查这个仓库的 GitHub Releases。有新版时，点提示打开发布页，自己下载安装就行。

## 想自己编译的话

新版用 Rust、Tauri 2、Vue 3 和 yt-dlp，图标还是原来的自由之翼。源码放在 [desktop](desktop) 里。要改界面，从 `src/App.vue` 看起，它通过 Tauri 命令跟 Rust 通信。下载进程和 SQLite 历史记录归 `src-tauri/src/queue.rs` 管，组件校验、安装和版本检查在 `components.rs` 里。

在 Windows x64 上先装好 Node.js 22.12+、稳定版 Rust、WebView2 和配套的 C++ 编译工具链。我推荐 Visual Studio C++ Build Tools 和 Windows SDK。如果用 GNU 工具链，构建路径请用纯英文。

从仓库根目录打开 PowerShell，装好依赖后启动开发版。

```powershell
cd desktop
npm ci
npm run tauri -- dev
```

要构建前端、跑 Rust 测试和打包 Windows 安装程序，留在 `desktop` 目录里运行这三条命令。

```powershell
npm run build
cargo test --release --manifest-path src-tauri/Cargo.toml
npm run tauri -- build --bundles nsis
```

打完包默认去 `desktop/src-tauri/target/release/bundle/nsis/` 找安装程序。要看某一版的源码，可以直接点 Git 标签 [v2.0.0](https://github.com/XiuYang17/request/tree/v2.0.0) 或 [v1.0.0](https://github.com/XiuYang17/request/tree/v1.0.0)。Python 旧版的源码我也留在了仓库根目录。

<details>
<summary>还在用 Python 旧版？点开看看怎么运行、打包和发布</summary>

旧版是个中文桌面工具，跑在 64 位 Windows 10（22H2）和 Windows 11 上，用 yt-dlp 一次下一个视频。

### 便携版怎么用

把 `videodw-windows-x64.zip` 完整解压，进 `videodw` 文件夹，双击 `videodw.exe`。运行环境已经打包好了。要拷到另一台电脑上用，记得把和主程序同级的 `backend` 文件夹一起带上。

在「视频链接」里粘贴网址，平台默认选「自动识别」。点「选择文件夹…」挑好保存位置，再点「开始下载」。等界面显示「下载完成」，点「打开保存文件夹」就能看到视频，界面上也会列出完整路径。

下载到一半取消了，可以用原来的链接和保存文件夹再下一次。只要来源支持，yt-dlp 就会接着下。文件名里有视频标题和视频 ID，格式沿用 yt-dlp 的选择。音频和视频分开下载时，程序会用 FFmpeg 把它们合起来。

### 链接里有好几个视频，会下哪一个？

- 单个视频的网址就算带着播放列表参数，也只下这个视频。只给播放列表网址，默认下第一项。
- B 站多分 P 视频默认下第 1 P。想下别的分 P，先切到对应页面，再复制带 `?p=分P编号` 的链接。

「自动识别」也能试着解析网页里的嵌入播放器和直链。要自己选平台，点「选择平台…」，搜 B 站、YouTube、抖音、Vimeo 等站点。选好后程序会优先用对应的解析器，短链接和跨站跳转照样能处理。

平台列表来自当前安装的 yt-dlp，更新后重新打开下载器就能看到新列表。上游标为失效的解析器不会列出来。同一个网站可能分视频、直播、合集好几个解析器，具体可以查 [yt-dlp 官方支持站点](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)。有些链接还会受登录要求、地区限制或网站改版影响。

### 找不到后端，或者提示分卷有问题

打开界面时，程序会自动启动本地下载后端。第一次下载时，后端会校验并解压随包附带的分卷。只要没退出，后面再下视频就能复用这套组件。正常退出时程序会清理临时文件，视频留在你选的文件夹里。

如果提示找不到 `engine.exe`，先看 `backend` 文件夹是不是还和主程序放在一起。要是缺分卷或校验没通过，从同一版本的发布包里把对应文件恢复回来。

### 改旧版代码从哪儿看

| 文件 | 要改的地方 |
| --- | --- |
| `app.py` | 桌面界面里的平台搜索、链接输入、目录选择和进度显示 |
| `downloader.py` | 前端怎么管理进程、启动后端、读取进度和取消任务 |
| `backend.py` | 独立后端里的链接解析、下载、音视频合并和工具校验 |
| `setup_dependencies.py` | 从源码运行时要装的依赖 |
| `build_exe.py` | 前后端各自怎么打包，以及怎么生成发布文件 |

前后端在本机通过进程的标准输出通信。单独跑后端时，文件会下载到当前工作目录。用 `--extractor` 可以指定优先使用的解析器，想查平台列表就用 `--list-extractors`。比如在便携版目录打开 PowerShell，运行这条命令就能看到列表。

```powershell
.\backend\engine.exe --list-extractors
```

### 从源码运行

装好 64 位 Python 3.11 或更新版本，双击 `启动视频下载器.cmd`。头一次启动会联网安装依赖。

网站改版后突然解析不了视频，可以先看看界面里的「下载详情」。要更新 yt-dlp 或补装依赖，在项目文件夹里打开 PowerShell，运行下面这条命令。

```powershell
python setup_dependencies.py
```

脚本会在项目目录里创建 `.venv`，按需把 FFmpeg、FFprobe 或 Deno 下载到 `tools`。如果电脑上已有 Deno 或 Node.js，版本兼容就能用来下载 YouTube 视频。具体版本要求见 [yt-dlp 官方文档](https://github.com/yt-dlp/yt-dlp#dependencies) 和 [YouTube JavaScript 运行环境要求](https://github.com/yt-dlp/yt-dlp/wiki/EJS)。

### 重新打包和发布

EXE 里带的是构建时的那套依赖。更新了源码环境里的依赖，记得重新打包，旧的 EXE 不会跟着更新。

打包前后端分离版需要 64 位 Node.js 22 或更新版本。构建脚本会下载并校验指定版本的 FFmpeg 压缩包，把它和 FFprobe、随附的许可文件、单独压缩的 Node.js 一起打包。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build_exe.py
```

给别人下载的话，把 `dist\videodw-windows-x64.zip` 作为附件传到 GitHub Release 就行。对方只要下这一个压缩包。

如果打算在 GitHub 网页上逐个上传程序文件，就上传 `dist\videodw` 文件夹，保留里面的 `backend` 目录和所有原文件名。每个组件分卷最多 22 MiB，构建脚本还会检查便携目录里的每个文件都小于 25 MiB。程序运行时会自动读取分卷。这里可以查 [GitHub 文件大小限制](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)。

发布源码可以直接在项目根目录用 Git 提交，`.gitignore` 已经排除了依赖、构建缓存和成品。用网页上传的话，解压 `dist\videodw-source.zip`，把里面的文件和 `assets` 文件夹传到仓库根目录。

</details>
