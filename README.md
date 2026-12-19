# VideoDW · 视频下载器

Windows x64 桌面下载器，基于 Rust、Tauri 2、Vue 3 和 yt-dlp。支持 B 站、YouTube 等平台的单条和批量下载，保留自由之翼图标。

**[下载 Windows 安装包](https://github.com/XiuYang17/request/releases/download/v2.0.0/VideoDW_2.0.0_x64-setup.exe)** · [免安装 ZIP](https://github.com/XiuYang17/request/releases/download/v2.0.0/VideoDW_2.0.0_x64-portable.zip) · [全部发布版本](https://github.com/XiuYang17/request/releases)

## 快速开始

1. 运行安装包，或者完整解压便携包后双击 `videodw.exe`，保留旁边的 `WebView2Loader.dll`。推荐 Windows 10 22H2 或 Windows 11，使用系统 WebView2 和 curl。无需另行安装 Python 或 Node.js。
2. 粘贴视频网址，或者切换到 **批量下载**，每行一个网址，一次最多 200 条。粘贴多行也会自动切换。默认自动识别平台，可搜索并优先指定解析器。
3. 选择画质和保存位置，点击 **开始下载**。默认选最佳画质。选定 360p 至 8K 时，程序会优先使用不超过该分辨率的最高可用画质。部分直链没有分辨率信息。播放列表默认只下载第一项。
4. 在右上角设置 1 至 5 个并发任务，默认 3 个。相同保存目录中的重复活动链接会跳过。可单独取消任务，在 **历史记录** 中搜索、重试和打开文件夹。退出时中断的任务也可从历史记录重试。

## 运行组件和更新

- 首次下载或点击 **设置 → 安装组件** 时，程序从 GitHub 下载 yt-dlp、FFmpeg 和 Deno，共约 173 MB，校验 SHA-256 后在本机缓存。连接中断会自动重试。持续失败时请检查网络，在设置中重试。
- 启动时自动检查并更新已安装的 yt-dlp。平台列表随本机引擎更新，安装前使用内置列表。解析器数量和网站数量不同，网站变动、登录及地区限制会影响可用性。
- 启动时检查本仓库的 GitHub Releases。若有新版，可以从提示打开发布页，自行下载安装。软件本体和下载引擎独立更新。
- 历史记录、链接、保存路径和组件保存在 `%LOCALAPPDATA%\com.xiuyang17.videodw`。清空历史记录会保留已下载的视频。请只下载有权保存的内容。

## 开发与构建

新版源码在 [desktop](desktop) 中。前端在 `src/App.vue`，通过 Tauri 命令与 Rust 通信。`src-tauri/src/queue.rs` 管理下载进程和 SQLite 历史记录，`components.rs` 处理校验、安装和版本检查。

Windows x64 开发环境需要 Node.js 22.12+、稳定版 Rust、WebView2 和对应的 C++ 编译工具链。推荐使用 Visual Studio C++ Build Tools 和 Windows SDK。如果使用 GNU 工具链，请采用纯英文构建路径。

```powershell
cd desktop
npm ci
npm run tauri -- dev
```

测试与构建 Windows 安装包可运行以下命令。

```powershell
npm run build
cargo test --release --manifest-path src-tauri/Cargo.toml
npm run tauri -- build --bundles nsis
```

默认安装包输出到 `desktop/src-tauri/target/release/bundle/nsis/`。可用 Git 标签 [v2.0.0](https://github.com/XiuYang17/request/tree/v2.0.0) 和 [v1.0.0](https://github.com/XiuYang17/request/tree/v1.0.0) 查看对应版本。旧版源码一直保留在仓库根目录。

<details>
<summary>Python 旧版的运行和构建说明</summary>

面向 64 位 Windows 10（22H2）和 Windows 11 的中文桌面工具。选好视频平台、链接和文件夹，就可以用 yt-dlp 下载单个视频。

## 运行 Windows 便携版

完整解压 `videodw-windows-x64.zip`，打开 `videodw` 文件夹，双击 **videodw.exe**。复制到另一台电脑时，请一起复制同级的 **backend** 文件夹。便携版已包含所需运行环境。

界面会自动启动本地下载后端。首次下载时，程序会校验并解压随附的分卷，后续下载复用本次运行的组件。正常退出时自动清理临时文件。视频保存在你选择的文件夹里。

如果提示找不到 `engine.exe`，请检查 `backend` 文件夹和主程序的相对位置。如果提示分卷缺失或校验失败，请从同一版本的发布包恢复相应文件。

## 下载视频

1. 双击 `videodw.exe` 打开主窗口。
2. 在 **视频链接** 中粘贴网址。默认 **自动识别**，也可以点 **选择平台…**，搜索 B 站、YouTube、抖音、Vimeo 等站点。手动选择时，程序优先使用对应的解析器，仍可处理短链接和跨站跳转。
3. 点击 **选择文件夹…**，选中要保存的位置，再点击 **开始下载**。
4. 看到 **下载完成** 后，点击 **打开保存文件夹** 查看视频。界面也会显示文件的完整路径。

平台列表由当前安装的 yt-dlp 生成，更新后重新打开下载器即可看到新版列表。上游标记为已失效的解析器会从列表中省略。同一网站可能有视频、直播、合集等多个解析器。登录、地区限制和网站改版会影响部分链接。自动识别也可以尝试网页中的嵌入播放器和直链。 [yt-dlp 官方支持站点](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)

带播放列表参数的单视频链接只下载该视频。纯播放列表链接默认下载第一项。B 站多分 P 视频默认下载第 1 P。需要其他分 P 时，请粘贴对应页面的 `?p=分P编号` 链接。程序使用视频标题和视频 ID 命名，保留 yt-dlp 选择的文件格式，并使用 FFmpeg 合并分离的音视频。取消下载后，重新提交同一链接和文件夹时，yt-dlp 会在来源支持的情况下续传。

## 前端和后端

| 文件 | 作用 |
| --- | --- |
| `app.py` | 桌面前端，负责平台搜索、链接输入、目录选择和进度显示 |
| `downloader.py` | 前端的进程管理，启动后端、读取进度、取消任务 |
| `backend.py` | 独立下载后端，负责解析、下载、音视频合并和工具校验 |
| `setup_dependencies.py` | 安装源码运行所需的依赖 |
| `build_exe.py` | 分别构建前后端并生成发布文件 |

前后端通过本机进程的标准输出通信。后端接受 `--list-extractors` 查询平台，或用 `--extractor` 指定优先解析器。单独运行后端时，下载文件保存在当前工作目录。可在便携版目录用 PowerShell 查看平台列表。

```powershell
.\backend\engine.exe --list-extractors
```

## 从源码运行和重新打包

使用源码时，安装 64 位 Python 3.11 或更新版本，双击 `启动视频下载器.cmd`。首次启动会联网安装依赖。EXE 使用构建时打包的版本，更新源码依赖后需要重新构建 EXE。

网站调整后，如果视频解析失败，先查看界面里的 **下载详情**。在项目文件夹中打开 PowerShell，运行以下命令更新 yt-dlp 或补装依赖。

```powershell
python setup_dependencies.py
```

程序会在项目目录下创建 `.venv`，并在需要时将 FFmpeg、FFprobe 或 Deno 下载到 `tools`。已有的兼容 Deno 或 Node.js 可用于 YouTube。 [yt-dlp 官方文档](https://github.com/yt-dlp/yt-dlp#dependencies) · [YouTube JavaScript 运行环境要求](https://github.com/yt-dlp/yt-dlp/wiki/EJS)

构建分离版时，使用 64 位 Node.js 22 或更新版本。构建脚本会获取并校验指定版本的 FFmpeg 压缩包，连同 FFprobe、随附许可文件和单独压缩的 Node.js 一起打包。运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build_exe.py
```

## 发布到 GitHub

- **源码仓库**。解压 `dist\videodw-source.zip` 后，将里面的文件和 `assets` 文件夹上传到仓库根目录。使用 Git 时也可以从项目根目录直接提交源码，`.gitignore` 已排除依赖、构建缓存和成品。
- **供用户下载**。将 `dist\videodw-windows-x64.zip` 作为 GitHub Release 附件上传，用户下载一个压缩包即可。
- **通过网页逐个上传程序文件**。上传 `dist\videodw` 文件夹，保留内部 `backend` 目录及全部文件名。每个组件分卷最多 22 MiB，构建脚本会检查便携目录内每个文件均小于 25 MiB。运行时自动读取分卷。[GitHub 文件大小限制](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

</details>
