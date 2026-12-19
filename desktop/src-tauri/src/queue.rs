use crate::{components::Tools, err, hidden, Result};
use rusqlite::{params, Connection};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{
    io::{BufRead, BufReader},
    os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle},
    path::{Path, PathBuf},
    process::{Child, Stdio},
    sync::{Arc, Mutex},
    thread,
    time::{SystemTime, UNIX_EPOCH},
};
use windows_sys::Win32::System::JobObjects::*;

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct Task {
    pub id: i64,
    pub url: String,
    pub platform: String,
    pub quality: u32,
    pub folder: PathBuf,
    pub title: String,
    pub status: String,
    pub progress: f64,
    pub detail: String,
    pub file: String,
    pub created: u64,
}
impl Task {
    pub fn active(&self) -> bool {
        matches!(self.status.as_str(), "queued" | "running" | "stopping")
    }
}
struct Entry {
    task: Task,
    handle: Option<OwnedHandle>,
}
pub struct Queue {
    db: Connection,
    entries: Vec<Entry>,
    pub limit: usize,
    pub warning: String,
    pub revision: u64,
}
pub type Shared = Arc<Mutex<Queue>>;
fn save(db: &Connection, t: &Task) -> Result<()> {
    db.execute(
        "INSERT OR REPLACE INTO jobs(id,data) VALUES(?1,?2)",
        params![t.id, serde_json::to_string(t).map_err(err)?],
    )
    .map_err(err)?;
    Ok(())
}
impl Queue {
    pub fn open(dir: &Path) -> Result<Self> {
        let db = Connection::open(dir.join("downloads.sqlite3")).map_err(err)?;
        db.execute_batch("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL);").map_err(err)?;
        let mut entries = vec![];
        let rows = db
            .prepare("SELECT data FROM jobs ORDER BY id")
            .map_err(err)?
            .query_map([], |r| r.get::<_, String>(0))
            .map_err(err)?
            .collect::<rusqlite::Result<Vec<_>>>()
            .map_err(err)?;
        for row in rows {
            let mut task: Task = serde_json::from_str(&row).map_err(err)?;
            if task.active() {
                task.status = "cancelled".into();
                task.detail = "上次退出时中断，可重试".into();
                save(&db, &task)?;
            }
            entries.push(Entry { task, handle: None });
        }
        Ok(Self {
            db,
            entries,
            limit: 3,
            warning: String::new(),
            revision: 1,
        })
    }
    pub fn list(&self) -> Vec<Task> {
        self.entries.iter().rev().map(|e| e.task.clone()).collect()
    }
    pub fn busy(&self) -> bool {
        self.entries.iter().any(|e| e.task.active())
    }
    pub fn add(
        &mut self,
        links: Vec<String>,
        folder: PathBuf,
        quality: u32,
        platform: String,
    ) -> Result<usize> {
        if !folder.is_absolute() || !folder.is_dir() {
            return Err("请选择有效的保存文件夹".into());
        }
        if !matches!(quality, 0 | 360 | 480 | 720 | 1080 | 1440 | 2160 | 4320) {
            return Err("清晰度不可用".into());
        }
        if platform.contains([',', '\r', '\n']) || platform.len() > 180 || platform.starts_with('-')
        {
            return Err("平台名称无效".into());
        }
        if links.is_empty() || links.len() > 200 {
            return Err("每次可添加 1 至 200 条链接".into());
        }
        let mut pending: Vec<Entry> = vec![];
        let tx = self.db.transaction().map_err(err)?;
        for (idx, text) in links.into_iter().enumerate() {
            let url = text.trim().to_owned();
            if !valid(&url) {
                return Err(format!(
                    "第 {} 条网址无效，请使用完整的 http 或 https 链接",
                    idx + 1
                ));
            }
            if self
                .entries
                .iter()
                .chain(pending.iter())
                .any(|e| e.task.active() && e.task.url == url && e.task.folder == folder)
            {
                continue;
            }
            tx.execute("INSERT INTO jobs(data) VALUES('')", [])
                .map_err(err)?;
            let task = Task {
                id: tx.last_insert_rowid(),
                url,
                platform: platform.clone(),
                quality,
                folder: folder.clone(),
                title: String::new(),
                status: "queued".into(),
                progress: 0.,
                detail: "等待下载".into(),
                file: String::new(),
                created: SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs(),
            };
            save(&tx, &task)?;
            pending.push(Entry { task, handle: None });
        }
        let n = pending.len();
        if n == 0 {
            return Err("这些链接已经在下载队列中".into());
        }
        tx.commit().map_err(err)?;
        self.entries.extend(pending);
        self.revision += 1;
        Ok(n)
    }
    pub fn clear(&mut self) -> Result<()> {
        let tx = self.db.transaction().map_err(err)?;
        for e in &self.entries {
            if !e.task.active() {
                tx.execute("DELETE FROM jobs WHERE id=?1", [e.task.id])
                    .map_err(err)?;
            }
        }
        tx.commit().map_err(err)?;
        self.entries.retain(|e| e.task.active());
        self.revision += 1;
        Ok(())
    }
    pub fn cancel(&mut self, id: i64) -> Result<()> {
        let e = self
            .entries
            .iter_mut()
            .find(|e| e.task.id == id && e.task.active())
            .ok_or("任务已结束")?;
        if e.task.status == "queued" || e.handle.is_none() {
            e.task.status = "cancelled".into();
            e.task.detail = "已取消".into();
            save(&self.db, &e.task)?;
        } else {
            e.task.status = "stopping".into();
            e.task.detail = "正在取消…".into();
            e.handle.take();
        }
        self.revision += 1;
        Ok(())
    }
    fn next(&mut self) -> Option<Task> {
        if self
            .entries
            .iter()
            .filter(|e| matches!(e.task.status.as_str(), "running" | "stopping"))
            .count()
            >= self.limit
        {
            return None;
        }
        let entry = self
            .entries
            .iter_mut()
            .find(|e| e.task.status == "queued")?;
        entry.task.status = "running".into();
        entry.task.detail = "准备下载组件…".into();
        self.revision += 1;
        Some(entry.task.clone())
    }
    fn finish(&mut self, id: i64, result: Result<String>) {
        let Some(e) = self.entries.iter_mut().find(|e| e.task.id == id) else {
            return;
        };
        e.handle.take();
        let task = &mut e.task;
        if task.status == "stopping" || task.status == "cancelled" {
            task.status = "cancelled".into();
            task.detail = "已取消".into()
        } else {
            match result {
                Ok(path) => {
                    task.status = "done".into();
                    task.progress = 100.;
                    task.detail = "已保存".into();
                    task.file = path;
                }
                Err(msg) => {
                    task.status = "failed".into();
                    task.detail = msg
                }
            }
        }
        if let Err(msg) = save(&self.db, task) {
            self.warning = format!("历史写入失败 · {msg}")
        }
        self.revision += 1;
    }
}
fn valid(s: &str) -> bool {
    !s.chars().any(|c| c.is_control() || c.is_whitespace())
        && url::Url::parse(s).is_ok_and(|u| {
            matches!(u.scheme(), "https" | "http")
                && u.has_host()
                && u.username().is_empty()
                && u.password().is_none()
                && u.port() != Some(0)
        })
}
fn modify(q: &Shared, id: i64, f: impl FnOnce(&mut Entry)) -> Result<()> {
    let mut s = q.lock().unwrap();
    let e = s
        .entries
        .iter_mut()
        .find(|e| e.task.id == id && e.task.status == "running")
        .ok_or("已取消")?;
    f(e);
    s.revision += 1;
    Ok(())
}
pub fn dispatch(q: Shared, tools: Arc<Tools>) {
    loop {
        let next = q.lock().unwrap().next();
        let Some(task) = next else { break };
        let (queue, installer) = (q.clone(), tools.clone());
        thread::spawn(move || {
            let result = download(&queue, &installer, &task);
            queue.lock().unwrap().finish(task.id, result);
            dispatch(queue, installer);
        });
    }
}
// Each job owns its process tree, including post-processing children.
pub fn process_group(child: &Child) -> Result<OwnedHandle> {
    // SAFETY: own the returned handle once, borrow the live child only during assignment.
    unsafe {
        let h = CreateJobObjectW(std::ptr::null(), std::ptr::null());
        if h.is_null() {
            return Err(err(std::io::Error::last_os_error()));
        }
        let handle = OwnedHandle::from_raw_handle(h);
        let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if SetInformationJobObject(
            h,
            JobObjectExtendedLimitInformation,
            (&limits as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
            std::mem::size_of_val(&limits) as u32,
        ) == 0
            || AssignProcessToJobObject(h, child.as_raw_handle()) == 0
        {
            return Err(err(std::io::Error::last_os_error()));
        }
        Ok(handle)
    }
}
fn handle_line(t: &mut Task, line: &str, file: &mut String) {
    if let Some(raw) = line.strip_prefix("TITLE ") {
        if let Ok(title) = serde_json::from_str(raw) {
            t.title = title
        }
    } else if let Some(raw) = line.strip_prefix("FILE ") {
        if let Ok(path) = serde_json::from_str(raw) {
            *file = path
        }
    } else if let Some(raw) = line.strip_prefix("PROGRESS ") {
        if let Ok(v) = serde_json::from_str::<Value>(raw) {
            t.progress = v["_percent"].as_f64().unwrap_or(0.).clamp(0., 99.9);
            let speed = v["_speed_str"].as_str().unwrap_or("").trim();
            let eta = v["_eta_str"].as_str().unwrap_or("").trim();
            t.detail = match eta {
                "" | "Unknown" | "NA" => format!("下载中  {speed}"),
                _ => format!("{speed}    剩余 {eta}"),
            };
        }
    } else if line.starts_with("PROCESSING ") {
        t.detail = "正在处理音视频…".into();
    }
}
fn download(q: &Shared, tools: &Tools, t: &Task) -> Result<String> {
    tools.ensure(false, true)?;
    modify(q, t.id, |e| e.task.detail = "正在解析视频…".into())?;
    let mut c = hidden(tools.engine());
    c.current_dir(&t.folder)
        .stdin(Stdio::null())
        .stderr(Stdio::piped())
        .stdout(Stdio::piped())
        .args([
            "--ignore-config",
            "--no-plugin-dirs",
            "--encoding",
            "utf-8",
            "--no-playlist",
            "--playlist-items",
            "1",
            "--abort-on-unavailable-fragments",
            "--abort-on-error",
            "--no-overwrites",
            "--no-post-overwrites",
            "--windows-filenames",
            "--continue",
            "--output",
            "%(title).110B [%(id)s] [%(resolution|original)s].%(ext)s",
            "--color",
            "never",
            "--newline",
            "--no-simulate",
            "--progress",
            "--progress-delta",
            "0.35",
            "--socket-timeout",
            "20",
            "--print",
            "before_dl:TITLE %(title)j",
            "--progress-template",
            "download:PROGRESS %(progress.{_percent,_speed_str,_eta_str})j",
            "--progress-template",
            "postprocess:PROCESSING %(progress.status)s",
            "--print",
            "after_move:FILE %(filepath)j",
            "--no-js-runtimes",
            "--js-runtimes",
        ])
        .arg(format!("deno:{}", tools.js().display()))
        .arg("--ffmpeg-location")
        .arg(tools.media());
    if !t.platform.is_empty() {
        c.arg("--use-extractors")
            .arg(format!("{},default", regex::escape(&t.platform)));
    }
    if t.quality != 0 {
        c.arg("-f").arg(format!(
            "bv[height<={0}]+ba/b[height<={0}]/bv[height<={0}]/b[height<=?{0}]",
            t.quality
        ));
    }
    let mut child = c.arg("--").arg(&t.url).spawn().map_err(err)?;
    let handle = match process_group(&child) {
        Ok(h) => h,
        Err(e) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(e);
        }
    };
    if let Err(e) = modify(q, t.id, |entry| entry.handle = Some(handle)) {
        let _ = child.wait();
        return Err(e);
    }
    let stderr = child.stderr.take().unwrap();
    let progress_queue = q.clone();
    let id = t.id;
    let errors = thread::spawn(move || {
        BufReader::new(stderr)
            .lines()
            .map_while(std::result::Result::ok)
            .filter(|s| {
                if s.starts_with("PROGRESS ") || s.starts_with("PROCESSING ") {
                    let _ = modify(&progress_queue, id, |e| {
                        handle_line(&mut e.task, s, &mut String::new())
                    });
                    false
                } else {
                    !s.trim().is_empty()
                }
            })
            .last()
            .unwrap_or_default()
    });
    let mut file = String::new();
    for line in BufReader::new(child.stdout.take().unwrap())
        .lines()
        .map_while(std::result::Result::ok)
    {
        if modify(q, t.id, |e| handle_line(&mut e.task, &line, &mut file)).is_err() {
            break;
        }
    }
    let status = child.wait().map_err(err)?;
    let msg = errors.join().unwrap_or_default();
    if !status.success() {
        return Err(if msg.is_empty() {
            format!("下载失败 ({status})")
        } else {
            msg
        });
    }
    let path = t.folder.join(file);
    if !path.metadata().is_ok_and(|m| m.is_file() && m.len() > 0) {
        return Err("未找到下载文件".into());
    }
    Ok(path.to_string_lossy().into_owned())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn url_validation() {
        for s in [
            "file:///c:/",
            "https://user:pw@x/",
            "ftp://test",
            "https://x/ a",
        ] {
            assert!(!valid(s))
        }
        assert!(valid("https://www.bilibili.com/video/BV123?p=2"))
    }
    #[test]
    fn batch() {
        let dir = std::env::temp_dir().join(format!("videodw-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let mut q = Queue::open(&dir).unwrap();
        let link = "https://example.com/1".to_string();
        assert!(q
            .add(
                vec![link.clone(), "bad".into()],
                dir.clone(),
                720,
                String::new()
            )
            .is_err());
        assert_eq!(
            q.add(
                vec![link.clone(), link, "https://example.com/2".into()],
                dir.clone(),
                720,
                String::new()
            )
            .unwrap(),
            2
        );
        q.limit = 1;
        let id = q.next().unwrap().id;
        assert!(q.next().is_none());
        q.cancel(id).unwrap();
        q.finish(id, Err("stop".into()));
        assert!(q.next().is_some());
        drop(q);
        let mut reopened = Queue::open(&dir).unwrap();
        assert_eq!(reopened.list().len(), 2);
        assert!(!reopened.busy());
        reopened.clear().unwrap();
        assert!(reopened.list().is_empty());
        drop(reopened);
        std::fs::remove_file(dir.join("downloads.sqlite3")).unwrap();
        std::fs::remove_dir(dir).unwrap();
    }
}
