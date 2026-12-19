#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod components;
mod queue;
use components::Tools;
use queue::{Queue, Shared};
use serde_json::{json, Value};
use std::{
    os::windows::process::CommandExt,
    path::PathBuf,
    process::Command,
    sync::{Arc, Mutex},
    thread,
};
use tauri::{Manager, State};

type Result<T> = std::result::Result<T, String>;
fn err(e: impl ToString) -> String {
    e.to_string()
}
fn hidden(path: impl AsRef<std::ffi::OsStr>) -> Command {
    let mut cmd = Command::new(path);
    cmd.creation_flags(0x08000000);
    cmd
}
fn system(name: &str) -> PathBuf {
    PathBuf::from(std::env::var_os("SystemRoot").unwrap_or_else(|| "C:\\Windows".into()))
        .join("System32")
        .join(name)
}
struct App {
    queue: Shared,
    tools: Arc<Tools>,
    default_dir: PathBuf,
}

#[tauri::command]
fn snapshot(app: State<App>, revision: u64) -> Value {
    let info = app.tools.info.lock().unwrap().clone();
    let q = app.queue.lock().unwrap();
    json!({"tools":info,"folder":app.default_dir,"cache":app.tools.dir,"revision":q.revision,
 "warning":q.warning,"tasks":if revision!=q.revision{Some(q.list())}else{None}})
}
#[tauri::command]
fn limit(app: State<App>, value: usize) {
    app.queue.lock().unwrap().limit = value.clamp(1, 5);
    queue::dispatch(app.queue.clone(), app.tools.clone());
}
#[tauri::command]
fn enqueue(
    app: State<App>,
    links: Vec<String>,
    folder: PathBuf,
    quality: u32,
    platform: String,
) -> Result<usize> {
    let n = app
        .queue
        .lock()
        .unwrap()
        .add(links, folder, quality, platform)?;
    queue::dispatch(app.queue.clone(), app.tools.clone());
    Ok(n)
}
#[tauri::command]
fn cancel(app: State<App>, id: i64) -> Result<()> {
    app.queue.lock().unwrap().cancel(id)
}
#[tauri::command]
fn clear_history(app: State<App>) -> Result<()> {
    app.queue.lock().unwrap().clear()
}
#[tauri::command]
async fn select_folder(initial: PathBuf) -> Option<PathBuf> {
    rfd::AsyncFileDialog::new()
        .set_title("选择视频保存文件夹")
        .set_directory(initial)
        .pick_folder()
        .await
        .map(|f| f.path().to_owned())
}
#[tauri::command]
fn reveal(path: PathBuf) -> Result<()> {
    if !path.is_absolute() || !path.is_dir() {
        return Err("文件夹不存在".into());
    }
    hidden(system("../explorer.exe"))
        .arg(path)
        .spawn()
        .map_err(err)?;
    Ok(())
}
#[tauri::command]
fn releases() -> Result<()> {
    hidden(system("rundll32.exe"))
        .args([
            "url.dll,FileProtocolHandler",
            "https://github.com/XiuYang17/request/releases",
        ])
        .spawn()
        .map_err(err)?;
    Ok(())
}
#[tauri::command]
fn check_app(app: State<App>) {
    app.tools.check_app()
}
#[tauri::command]
async fn refresh(app: State<'_, App>) -> Result<()> {
    if app.queue.lock().unwrap().busy() {
        return Err("请等待下载队列结束".into());
    }
    let t = app.tools.clone();
    tauri::async_runtime::spawn_blocking(move || t.ensure(true, true))
        .await
        .map_err(err)?
}
#[tauri::command]
async fn platforms(app: State<'_, App>) -> Result<Vec<String>> {
    let engine = app.tools.engine();
    tauri::async_runtime::spawn_blocking(move || {
        let output = hidden(engine)
            .args([
                "--ignore-config",
                "--no-plugin-dirs",
                "--encoding",
                "utf-8",
                "--list-extractors",
            ])
            .output()
            .map_err(err)?;
        if !output.status.success() {
            return Err("平台列表读取失败".into());
        }
        let mut list = String::from_utf8_lossy(&output.stdout)
            .lines()
            .map(str::trim)
            .filter(|s| !s.is_empty() && !s.ends_with(" (CURRENTLY BROKEN)"))
            .map(str::to_owned)
            .collect::<Vec<_>>();
        list.sort();
        list.dedup();
        Ok(list)
    })
    .await
    .map_err(err)?
}
fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(win) = app.get_webview_window("main") {
                let _ = win.unminimize();
                let _ = win.set_focus();
            }
        }))
        .setup(|app| {
            let dir = app.path().app_local_data_dir()?;
            let cache = dir.join("components");
            std::fs::create_dir_all(&cache)?;
            let tools = Arc::new(Tools::new(cache));
            let queue = Arc::new(Mutex::new(
                Queue::open(&dir).map_err(std::io::Error::other)?,
            ));
            let default_dir = app
                .path()
                .download_dir()
                .or_else(|_| app.path().home_dir())?;
            app.manage(App {
                queue,
                tools: tools.clone(),
                default_dir,
            });
            tools.check_app();
            thread::spawn(move || {
                let _ = tools.ensure(false, false);
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                let app = window.state::<App>();
                if app.queue.lock().unwrap().busy() {
                    let answer = rfd::MessageDialog::new()
                        .set_title("退出 VideoDW")
                        .set_description("退出会中断下载。可在历史记录中重试，确定退出吗？")
                        .set_buttons(rfd::MessageButtons::YesNo)
                        .show();
                    if answer != rfd::MessageDialogResult::Yes {
                        api.prevent_close();
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            snapshot,
            limit,
            enqueue,
            cancel,
            clear_history,
            select_folder,
            reveal,
            releases,
            check_app,
            refresh,
            platforms
        ])
        .run(tauri::generate_context!())
        .expect("VideoDW 无法启动");
}
