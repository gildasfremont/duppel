//! The example app built with Tauri: the same interface and the same contract as the Swift one, with a core in Rust.
//!
//!     tasks-tauri [--data <taches.json>]                             the app
//!     tasks-tauri --banc --data <taches.json> --time <ISO 8601>      hidden, on made-up data, at a frozen time
//!
//! One command per object and per action, as in any Tauri app. An object that changes goes out to every window, in an event
//! named after it.
mod coeur;

use coeur::{Data, Done, Tasks, WATCHED};
use serde_json::Value;
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent};

type Core<'a> = State<'a, Mutex<Tasks>>;

/// Run an action, then send again whatever it changed. A rejected action changes nothing.
fn act<T>(app: &AppHandle, action: impl FnOnce(&mut Tasks) -> T) -> T {
    let state = app.state::<Mutex<Tasks>>();
    let (result, changes) = {
        let mut t = state.lock().unwrap();
        let before = WATCHED.map(|o| t.read(o));
        let result = action(&mut t);
        (result, WATCHED.into_iter().zip(before).filter_map(|(o, b)| Some((o, t.read(o))).filter(|x| x.1 != b)).collect::<Vec<_>>())
    };
    for (object, value) in changes {
        if object == "detached" { sync_windows(app, &value) }
        let _ = app.emit(object, value);
    }
    result
}

/// The separate windows follow the core, and decide nothing: a deleted task leaves the list, so its window closes.
fn sync_windows(app: &AppHandle, detached: &Value) {
    let wanted: Vec<String> = detached.as_array().into_iter().flatten().filter_map(|x| Some(format!("task-{}", x["id"].as_str()?))).collect();
    for (label, w) in app.webview_windows() {
        if label.starts_with("task-") && !wanted.contains(&label) { let _ = w.destroy(); }
    }
    for label in wanted.iter().filter(|n| app.get_webview_window(n).is_none()) {
        let id = label["task-".len()..].to_owned();
        let w = WebviewWindowBuilder::new(app, label, WebviewUrl::App(format!("tauri/interface/tache.html?id={id}").into()))
            .title("Task").inner_size(400.0, 440.0).min_inner_size(300.0, 300.0)
            .visible(!duppel::essai()).focused(!duppel::essai());
        let w = no_title(w).build();
        let Ok(w) = w else { continue };
        // Closed by the person: the core learns of it, and the list follows.
        let app = app.clone();
        w.on_window_event(move |e| if let WindowEvent::CloseRequested { .. } = e { let _ = act(&app, |t| t.task_close_detached(id.clone())); });
    }
}

/// On macOS, the interface runs under the title bar, with the traffic lights on top. Elsewhere, the window keeps its frame.
fn no_title<'a, M: Manager<tauri::Wry>>(w: WebviewWindowBuilder<'a, tauri::Wry, M>) -> WebviewWindowBuilder<'a, tauri::Wry, M> {
    #[cfg(target_os = "macos")]
    let w = w.title_bar_style(tauri::TitleBarStyle::Overlay).hidden_title(true);
    w
}

macro_rules! objects { ($($name:ident)*) => { $(#[tauri::command] fn $name(c: Core) -> Value { c.lock().unwrap().read(stringify!($name)) })* } }
objects!(screen history lists tasks open detached search modal confirmation deleted window week);

#[tauri::command]
fn holidays(year: i32) -> Value { Tasks::holidays(year) }

macro_rules! actions {
    ($($name:ident($($a:ident: $t:ty),*))*) => { $(#[tauri::command] fn $name(app: AppHandle $(, $a: $t)*) -> Done { act(&app, |t| t.$name($($a),*)) })* }
}
actions! {
    screen_set_month(month: String)
    history_back()
    history_forward()
    search_set(text: String)
    task_open(id: String)
    task_close()
    task_close_detached(id: String)
    task_toggle_done(id: String)
    task_move(id: String, list: String)
    task_set_priority(id: String, priority: String)
    modal_close()
    task_create(title: String, list: String, due: Option<String>)
    task_edit(id: String, title: String, list: String, note: Option<String>, due: Option<String>)
    list_create(name: String)
    confirmation_open(id: String)
    confirmation_close()
    task_delete(id: String)
    deletion_undo()
    deletion_dismiss()
}

#[tauri::command]
fn screen_go(app: AppHandle, view: String, list: Option<String>) -> Done { act(&app, |t| t.screen_go(&view, list)) }

#[tauri::command]
fn modal_open(app: AppHandle, kind: String, id: Option<String>) -> Done { act(&app, |t| t.modal_open(&kind, id)) }

#[tauri::command]
fn task_open_detached(app: AppHandle, id: String) -> Done {
    if act(&app, |t| t.task_open_detached(id.clone()))? && !duppel::essai() {
        if let Some(w) = app.get_webview_window(&format!("task-{id}")) { let _ = w.set_focus(); }
    }
    Ok(())
}

/// The browser comes to the front: this action takes over the screen, so no check runs it.
#[tauri::command]
fn help_open() -> Done { std::process::Command::new("open").arg("https://example.com/help").spawn().map(|_| ()).map_err(|_| "failure".into()) }

fn option(name: &str) -> Option<String> {
    let mut a = std::env::args().skip_while(|x| x != name);
    a.next().and(a.next())
}

fn main() {
    let data = option("--data").map(|f| serde_json::from_str::<Data>(&std::fs::read_to_string(f).expect("--data")).expect("--data"));
    let time = option("--time").map(|h| time::OffsetDateTime::parse(&h, &time::format_description::well_known::Rfc3339).expect("--time"));
    if duppel::essai() && (data.is_none() || time.is_none()) {
        eprintln!("--banc needs --data and --time");
        std::process::exit(64);
    }
    tauri::Builder::default()
        .manage(Mutex::new(Tasks::new(data.unwrap_or_default(), time)))
        .plugin(duppel::banc(|app| act(app, Tasks::reset)))
        .invoke_handler(duppel::noter(tauri::generate_handler![
            screen, history, lists, tasks, open, detached, search, modal, confirmation, deleted, window, week, holidays,
            screen_go, screen_set_month, history_back, history_forward, search_set, task_open, task_close, task_open_detached,
            task_close_detached, task_toggle_done, task_move, task_set_priority, modal_open, modal_close, task_create, task_edit, list_create,
            confirmation_open, confirmation_close, task_delete, deletion_undo, deletion_dismiss, help_open
        ]))
        .setup(|app| {
            let w = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("tauri/interface/index.html".into()))
                .title("Tasks").inner_size(1080.0, 700.0).min_inner_size(620.0, 440.0)
                .visible(!duppel::essai()).focused(!duppel::essai());
            let w = no_title(w).build()?;
            let (app, window) = (app.handle().clone(), w.clone());
            w.on_window_event(move |e| if let WindowEvent::Resized(_) = e {
                let full = window.is_fullscreen().unwrap_or(false);
                act(&app, |t| t.full_screen = full);
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("the app could not open");
}
