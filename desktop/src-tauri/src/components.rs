use crate::{err, hidden, system, Result};
use serde::Serialize;
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File},
    io,
    path::{Path, PathBuf},
    process::Stdio,
    sync::{Arc, Mutex},
    thread,
    time::Duration,
};

const APP: &str = "XiuYang17/request";
const YTDLP: &str = "yt-dlp/yt-dlp";
const FFMPEG: &str =
    "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-full_build-shared.zip";
const DENO: &str =
    "https://github.com/denoland/deno/releases/download/v2.9.9/deno-x86_64-pc-windows-msvc.zip";
const FF_HASH: &str = "d010a19b78d5eae62dca8d4c7f195acd56dae8ed6fb85f72821edd9437da2898";
const JS_HASH: &str = "efdeb5d780faba02b4af2dddaaae6b360c188f97f0e43774df56e0240b7aeade";

#[derive(Default, Clone, Serialize)]
pub struct Info {
    pub engine: String,
    pub activity: String,
    pub error: String,
    pub ready: bool,
    pub app: String,
    pub latest: String,
    pub app_status: String,
    pub checked: bool,
}
pub struct Tools {
    pub dir: PathBuf,
    pub info: Mutex<Info>,
    // One installer per process. Waiting jobs share its result.
    gate: Mutex<()>,
}
fn curl() -> std::process::Command {
    let mut c = hidden(system("curl.exe"));
    c.args([
        "-q",
        "-sSL",
        "--proto",
        "=https",
        "--proto-redir",
        "=https",
        "--connect-timeout",
        "12",
        "--user-agent",
        "VideoDW/2",
    ]);
    c
}
fn release(repo: &str) -> Result<Value> {
    let out = curl()
        .args([
            "--max-time",
            "25",
            &format!("https://api.github.com/repos/{repo}/releases/latest"),
        ])
        .output()
        .map_err(err)?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).to_string());
    }
    let data: Value = serde_json::from_slice(&out.stdout).map_err(err)?;
    if data.get("tag_name").is_none() {
        if repo == APP && data["message"] == "Not Found" {
            return Ok(Value::Null);
        }
        return Err(format!("GitHub 暂不可用 · {}", data["message"]));
    }
    Ok(data)
}
fn probe(exe: &Path) -> Result<String> {
    let arg = if exe.file_name().unwrap().to_string_lossy().starts_with("ff") {
        "-version"
    } else {
        "--version"
    };
    let out = hidden(exe).arg(arg).output().map_err(err)?;
    if !out.status.success() {
        return Err(format!("{} 未通过运行检查", exe.display()));
    }
    Ok(String::from_utf8_lossy(&out.stdout)
        .lines()
        .next()
        .unwrap_or("")
        .trim()
        .to_owned())
}
fn date(v: &str) -> Vec<u32> {
    v.split('.').filter_map(|s| s.parse().ok()).collect()
}
fn newer(tag: &str, local: &str) -> Result<bool> {
    let ver = |s: &str| semver::Version::parse(s.trim_start_matches('v')).map_err(err);
    Ok(ver(tag)? > ver(local)?)
}
impl Tools {
    pub fn new(dir: PathBuf) -> Self {
        let t = Self {
            dir,
            gate: Mutex::new(()),
            info: Mutex::new(Info {
                app: env!("CARGO_PKG_VERSION").into(),
                app_status: "检查中…".into(),
                ..Default::default()
            }),
        };
        t.info.lock().unwrap().ready = t.installed();
        t
    }
    pub fn engine(&self) -> PathBuf {
        self.dir.join("yt-dlp.exe")
    }
    pub fn media(&self) -> PathBuf {
        self.dir.join("ffmpeg-9.1")
    }
    pub fn js(&self) -> PathBuf {
        self.dir.join("deno-2.9.9/deno.exe")
    }
    fn installed(&self) -> bool {
        self.engine().is_file()
            && self.media().join("ffmpeg.exe").is_file()
            && self.media().join("ffprobe.exe").is_file()
            && self.js().is_file()
    }
    fn activity(&self, text: &str) {
        self.info.lock().unwrap().activity = text.to_owned()
    }
    pub fn check_app(self: &Arc<Self>) {
        let tools = self.clone();
        tools.info.lock().unwrap().app_status = "检查中…".into();
        thread::spawn(move || {
            let result = release(APP);
            let mut info = tools.info.lock().unwrap();
            info.latest.clear();
            info.app_status = match result {
                Ok(v) if v.is_null() => "仓库暂未发布版本".into(),
                Ok(v) => {
                    let tag = v["tag_name"].as_str().unwrap_or("");
                    match newer(tag, &info.app) {
                        Ok(true) => {
                            info.latest = tag.to_string();
                            format!("发现新版本 {tag}")
                        }
                        Ok(false) => "已是最新版本".into(),
                        Err(_) => "无法识别版本号".into(),
                    }
                }
                Err(_) => "检查失败，请稍后重试".into(),
            };
        });
    }
    fn fetch(&self, asset: &str, url: &str, hash: &str, label: &str, path: &Path) -> Result<()> {
        let api = format!("https://api.github.com/repos/{asset}");
        let mut error = String::new();
        let direct = format!("{api}?download=1");
        for (index, source) in [direct.as_str(), api.as_str(), url].into_iter().enumerate() {
            let title = if index == 0 {
                label.to_owned()
            } else {
                format!("{label}（重试 {index}/2）")
            };
            self.activity(&title);
            match self.transfer(source, hash, &title, path) {
                Ok(()) => return Ok(()),
                Err(e) => error = e,
            }
        }
        Err(format!("{error} 请在设置中重新安装组件。"))
    }
    fn transfer(&self, url: &str, hash: &str, label: &str, path: &Path) -> Result<()> {
        let mut child = curl()
            .args([
                "--fail",
                "--header",
                "Accept: application/octet-stream",
                "--speed-limit",
                "8192",
                "--speed-time",
                "35",
                "--max-time",
                "1200",
                "--output",
            ])
            .arg(path)
            .arg(url)
            .stderr(Stdio::piped())
            .spawn()
            .map_err(err)?;
        let _group = crate::queue::process_group(&child).ok();
        loop {
            if child.try_wait().map_err(err)?.is_some() {
                break;
            }
            if let Ok(meta) = path.metadata() {
                self.activity(&format!("{label} · {:.1} MB", meta.len() as f64 / 1e6))
            }
            thread::sleep(Duration::from_millis(250));
        }
        let out = child.wait_with_output().map_err(err)?;
        if !out.status.success() {
            return Err(format!(
                "{label}失败，请检查 GitHub 连接。{}",
                String::from_utf8_lossy(&out.stderr)
            ));
        }
        let mut digest = Sha256::new();
        io::copy(&mut File::open(path).map_err(err)?, &mut digest).map_err(err)?;
        if format!("{:x}", digest.finalize()) != hash {
            return Err(format!("{label}校验失败，请重试"));
        }
        Ok(())
    }
    fn update(&self, current: &str) -> Result<()> {
        self.activity("检查 yt-dlp 更新");
        // Fresh installations can still use the verified baseline if the API rate limit is reached.
        let data = match release(YTDLP) {
            Ok(data) => data,
            Err(_) if current.is_empty() => serde_json::json!({
              "tag_name":"2026.12.12","assets":[{"id":872332768,"name":"yt-dlp.exe",
              "digest":"sha256:4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
              "browser_download_url":"https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe"}]
            }),
            Err(e) => return Err(e),
        };
        let tag = data["tag_name"].as_str().ok_or("未找到版本号")?;
        if !current.is_empty() && date(tag) <= date(current) {
            return Ok(());
        }
        let asset = data["assets"]
            .as_array()
            .and_then(|a| a.iter().find(|f| f["name"] == "yt-dlp.exe"))
            .ok_or("未找到 Windows 下载引擎")?;
        let hash = asset["digest"]
            .as_str()
            .and_then(|s| s.strip_prefix("sha256:"))
            .ok_or("引擎缺少校验值")?;
        let url = asset["browser_download_url"]
            .as_str()
            .filter(|s| s.starts_with("https://github.com/yt-dlp/yt-dlp/releases/download/"))
            .ok_or("无效的引擎下载地址")?;
        let tmp = self.dir.join("yt-dlp.new.exe");
        let id = asset["id"].as_u64().ok_or("缺少引擎资源编号")?;
        self.fetch(
            &format!("{YTDLP}/releases/assets/{id}"),
            url,
            hash,
            "下载 yt-dlp",
            &tmp,
        )?;
        let version = probe(&tmp)?;
        if date(&version) != date(tag) {
            return Err("引擎版本检查失败".into());
        }
        fs::rename(&tmp, self.engine()).map_err(err)?;
        self.info.lock().unwrap().engine = version;
        Ok(())
    }
    fn install_zip(&self, media: bool, force: bool) -> Result<()> {
        let (url, hash, label, dir, names) = if media {
            (
                FFMPEG,
                FF_HASH,
                "FFmpeg",
                self.media(),
                vec!["ffmpeg.exe", "ffprobe.exe"],
            )
        } else {
            (
                DENO,
                JS_HASH,
                "Deno",
                self.js().parent().unwrap().to_owned(),
                vec!["deno.exe"],
            )
        };
        if !force && names.iter().all(|n| dir.join(n).is_file()) {
            return Ok(());
        }
        let tmp = self.dir.join(format!("{label}.zip.part"));
        let asset = if media {
            "GyanD/codexffmpeg/releases/assets/770807668"
        } else {
            "denoland/deno/releases/assets/850836204"
        };
        self.fetch(asset, url, hash, &format!("下载 {label}"), &tmp)?;
        self.activity(&format!("解压 {label}"));
        let mut zip = zip::ZipArchive::new(File::open(&tmp).map_err(err)?).map_err(err)?;
        let stage = self.dir.join(format!("{label}.stage"));
        fs::create_dir_all(&stage).map_err(err)?;
        for index in 0..zip.len() {
            let mut file = zip.by_index(index).map_err(err)?;
            let Some(path) = file.enclosed_name() else {
                continue;
            };
            let Some(filename) = path.file_name() else {
                continue;
            };
            let name = filename.to_string_lossy();
            if names.contains(&name.as_ref())
                || (media
                    && name.ends_with(".dll")
                    && path.parent().is_some_and(|p| p.ends_with("bin")))
            {
                io::copy(
                    &mut file,
                    &mut File::create(stage.join(filename)).map_err(err)?,
                )
                .map_err(err)?;
            }
        }
        drop(zip);
        let _ = fs::remove_file(tmp);
        for name in &names {
            probe(&stage.join(name))?;
        }
        fs::create_dir_all(&dir).map_err(err)?;
        // Publish the executable last so interrupted extraction is retried.
        let mut files = fs::read_dir(&stage)
            .map_err(err)?
            .collect::<std::io::Result<Vec<_>>>()
            .map_err(err)?;
        files.sort_by_key(|f| f.path().extension().is_some_and(|s| s == "exe"));
        for file in files {
            fs::rename(file.path(), dir.join(file.file_name())).map_err(err)?;
        }
        Ok(())
    }
    pub fn ensure(&self, manual: bool, install: bool) -> Result<()> {
        let _lock = self.gate.lock().unwrap();
        let checked = self.info.lock().unwrap().checked;
        if checked && !manual {
            if self.installed() {
                return Ok(());
            }
            let msg = self.info.lock().unwrap().error.clone();
            if !msg.is_empty() {
                return Err(msg);
            }
        }
        let result = (|| -> Result<()> {
            fs::create_dir_all(&self.dir).map_err(err)?;
            if !checked || manual {
                let current = probe(&self.engine()).unwrap_or_default();
                self.info.lock().unwrap().engine = current.clone();
                if install || !current.is_empty() {
                    self.update(&current)?;
                }
            }
            if install {
                if !self.engine().is_file() {
                    self.update("")?;
                }
                self.install_zip(
                    true,
                    manual
                        && ["ffmpeg.exe", "ffprobe.exe"]
                            .iter()
                            .any(|name| probe(&self.media().join(name)).is_err()),
                )?;
                self.install_zip(
                    false,
                    manual && self.js().is_file() && probe(&self.js()).is_err(),
                )?;
            }
            Ok(())
        })();
        let mut info = self.info.lock().unwrap();
        info.ready = self.installed();
        info.checked = true;
        info.activity.clear();
        info.error = result.as_ref().err().cloned().unwrap_or_default();
        if !manual && info.ready {
            Ok(())
        } else {
            result
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn versions() {
        assert!(newer("v2.1.0", "2.0.0").unwrap());
        assert!(!newer("2.0.0", "2.0.0").unwrap());
        assert!(date("2026.10.01") > date("2026.9.2"));
    }
}
