//! The app's core, the same as the Swift one (example/Sources/Coeur/Taches.swift): lists, tasks, and where you are. Everything
//! stays in memory, nothing is written to disk. It knows nothing about the interface, or about Tauri.
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use time::{format_description::well_known::Rfc3339, OffsetDateTime};

/// An error the contract expects: its code, and nothing more.
pub type Done<T = ()> = Result<T, String>;
fn error<T>(code: &str) -> Done<T> { Err(code.into()) }

#[derive(Clone, Serialize, Deserialize)]
pub struct TaskList { id: String, name: String }

#[derive(Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Task {
    id: String,
    title: String,
    list: String,
    note: Option<String>,
    due: Option<String>,
    priority: Option<String>,
    done_at: Option<String>,
}

#[derive(Clone, Deserialize)]
pub struct Data { lists: Vec<TaskList>, tasks: Vec<Task> }

impl Default for Data {
    fn default() -> Self { Data { lists: vec![TaskList { id: "l1".into(), name: "To Do".into() }], tasks: vec![] } }
}

/// A place in the app, as the history remembers it.
#[derive(Clone, PartialEq)]
struct Place { view: &'static str, list: Option<String> }

pub struct Tasks {
    start: Data,
    /// The frozen time of a check; without it, the system's.
    time: Option<OffsetDateTime>,
    d: Data,
    here: Place,
    back: Vec<Place>,
    forward: Vec<Place>,
    month: String,
    search: String,
    open: Option<String>,
    next: u32,
    modal: Option<Value>,
    to_delete: Option<String>,
    deleted: Option<(Task, usize)>,
    detached: Vec<String>,
    pub full_screen: bool,
}

/// The objects that can be watched: each one is sent again when it changes.
pub const WATCHED: [&str; 12] = ["screen", "history", "lists", "tasks", "open", "detached", "search", "modal", "confirmation", "deleted", "window", "week"];

impl Tasks {
    pub fn new(start: Data, time: Option<OffsetDateTime>) -> Self {
        let mut t = Tasks {
            d: start.clone(), start, time, here: Place { view: "list", list: None }, back: vec![], forward: vec![], month: String::new(), search: String::new(),
            open: None, next: 1, modal: None, to_delete: None, deleted: None, detached: vec![], full_screen: false,
        };
        t.reset();
        t
    }

    pub fn reset(&mut self) {
        self.d = self.start.clone();
        self.here = Place { view: "list", list: self.d.lists.first().map(|l| l.id.clone()) };
        self.back.clear();
        self.forward.clear();
        self.month = self.now()[..7].into();
        self.search.clear();
        self.next = 1;
        (self.open, self.modal, self.to_delete, self.deleted) = (None, None, None, None);
        self.detached.clear();
    }

    fn now(&self) -> String {
        self.time.unwrap_or_else(OffsetDateTime::now_utc).replace_nanosecond(0).unwrap().format(&Rfc3339).unwrap()
    }

    // Objects

    pub fn read(&self, object: &str) -> Value {
        match object {
            "screen" => json!({"view": self.here.view, "list": self.here.list, "month": self.month}),
            "history" => json!({"back": !self.back.is_empty(), "forward": !self.forward.is_empty()}),
            "lists" => json!(self.d.lists),
            "tasks" => self.d.tasks.iter().map(|t| json!({
                "id": t.id, "title": t.title, "list": t.list, "note": t.note.as_deref().unwrap_or(""),
                "priority": t.priority.as_deref().unwrap_or("normal"), "due": t.due, "doneAt": t.done_at,
            })).collect(),
            "open" => self.open.as_ref().map_or(Value::Null, |id| json!({"id": id})),
            "detached" => self.detached.iter().map(|id| json!({"id": id})).collect(),
            "search" => json!({"text": self.search}),
            "modal" => self.modal.clone().unwrap_or(Value::Null),
            "confirmation" => self.to_delete.as_ref().map_or(Value::Null, |id| json!({"id": id})),
            "deleted" => self.deleted.as_ref().map_or(Value::Null, |(t, _)| json!({"title": t.title})),
            "window" => json!({"fullScreen": self.full_screen}),
            // The first day of the week, set in macOS: 1 for Sunday, 2 for Monday.
            "week" => json!({"firstDay": first_day()}),
            _ => Value::Null,
        }
    }

    pub fn holidays(year: i32) -> Value {
        json!({"year": year, "days": [
            {"date": format!("{year}-01-01"), "name": "New Year's Day"},
            {"date": format!("{year}-05-01"), "name": "May Day"},
            {"date": format!("{year}-12-25"), "name": "Christmas Day"},
        ]})
    }

    // Actions

    fn index(&self, id: &str) -> Done<usize> { self.d.tasks.iter().position(|t| t.id == id).ok_or("not-found".into()) }

    fn list(&self, id: Option<String>) -> Done<String> {
        id.filter(|l| self.d.lists.iter().any(|x| x.id == *l)).ok_or("not-found".into())
    }

    fn text(t: &str) -> Done<String> { if t.trim().is_empty() { error("invalid") } else { Ok(t.trim().into()) } }

    /// Move to another place; returns the one being left.
    fn go(&mut self, e: Place) -> Place {
        self.search.clear();
        self.open = None;
        std::mem::replace(&mut self.here, e)
    }

    fn visit(&mut self, e: Place) {
        let left = self.go(e);
        self.back.push(left);
        self.forward.clear();
    }

    pub fn screen_go(&mut self, view: &str, list: Option<String>) -> Done {
        let e = match view {
            "list" => Place { view: "list", list: Some(self.list(list)?) },
            "calendar" => Place { view: "calendar", list: None },
            _ => return error("invalid"),
        };
        if e != self.here { self.visit(e) }
        Ok(())
    }

    pub fn screen_set_month(&mut self, month: String) -> Done {
        let valid = month.split_once('-').is_some_and(|(y, m)| {
            y.len() == 4 && m.len() == 2 && (y.to_owned() + m).bytes().all(|c| c.is_ascii_digit()) && (1..=12).contains(&m.parse().unwrap_or(0))
        });
        if !valid { return error("invalid") }
        self.month = month;
        Ok(())
    }

    pub fn history_back(&mut self) -> Done {
        let e = self.back.pop().ok_or("nothing")?;
        let left = self.go(e);
        self.forward.push(left);
        Ok(())
    }

    pub fn history_forward(&mut self) -> Done {
        let e = self.forward.pop().ok_or("nothing")?;
        let left = self.go(e);
        self.back.push(left);
        Ok(())
    }

    pub fn search_set(&mut self, text: String) -> Done { self.search = text; Ok(()) }

    pub fn task_open(&mut self, id: String) -> Done { self.index(&id)?; self.open = Some(id); Ok(()) }

    pub fn task_close(&mut self) -> Done { self.open = None; Ok(()) }

    /// Returns true when it already was: nothing changes in the core, its window comes back to the front.
    pub fn task_open_detached(&mut self, id: String) -> Done<bool> {
        self.index(&id)?;
        let already = self.detached.contains(&id);
        if !already { self.detached.push(id) }
        Ok(already)
    }

    pub fn task_close_detached(&mut self, id: String) -> Done {
        let i = self.detached.iter().position(|x| *x == id).ok_or("not-found")?;
        self.detached.remove(i);
        Ok(())
    }

    pub fn task_toggle_done(&mut self, id: String) -> Done {
        let i = self.index(&id)?;
        self.d.tasks[i].done_at = if self.d.tasks[i].done_at.is_none() { Some(self.now()) } else { None };
        Ok(())
    }

    pub fn task_move(&mut self, id: String, list: String) -> Done {
        let i = self.index(&id)?;
        self.d.tasks[i].list = self.list(Some(list))?;
        Ok(())
    }

    pub fn task_set_priority(&mut self, id: String, priority: String) -> Done {
        let i = self.index(&id)?;
        if !["low", "normal", "high"].contains(&priority.as_str()) { return error("invalid") }
        self.d.tasks[i].priority = Some(priority);
        Ok(())
    }

    pub fn modal_open(&mut self, kind: &str, id: Option<String>) -> Done {
        self.modal = Some(match kind {
            "task" => {
                if let Some(id) = &id { self.index(id)?; }
                json!({"kind": "task", "id": id})
            }
            "list" => json!({"kind": "list", "id": null}),
            _ => return error("invalid"),
        });
        Ok(())
    }

    pub fn modal_close(&mut self) -> Done { self.modal = None; Ok(()) }

    pub fn task_create(&mut self, title: String, list: String, due: Option<String>) -> Done {
        let t = Task { title: Self::text(&title)?, list: self.list(Some(list))?, id: format!("n{}", self.next), note: None, due, priority: None, done_at: None };
        self.d.tasks.push(t);
        self.next += 1;
        self.modal_close()
    }

    pub fn task_edit(&mut self, id: String, title: String, list: String, note: Option<String>, due: Option<String>) -> Done {
        let (i, title, list) = (self.index(&id)?, Self::text(&title)?, self.list(Some(list))?);
        let t = &mut self.d.tasks[i];
        (t.title, t.list, t.note, t.due) = (title, list, note, due);
        self.modal_close()
    }

    pub fn list_create(&mut self, name: String) -> Done {
        let l = TaskList { name: Self::text(&name)?, id: format!("n{}", self.next) };
        self.next += 1;
        self.visit(Place { view: "list", list: Some(l.id.clone()) });
        self.d.lists.push(l);
        self.modal_close()
    }

    pub fn confirmation_open(&mut self, id: String) -> Done { self.index(&id)?; self.to_delete = Some(id); Ok(()) }

    pub fn confirmation_close(&mut self) -> Done { self.to_delete = None; Ok(()) }

    pub fn task_delete(&mut self, id: String) -> Done {
        let i = self.index(&id)?;
        self.deleted = Some((self.d.tasks.remove(i), i));
        self.to_delete = None;
        if self.open.as_ref() == Some(&id) { self.open = None }
        // Its window goes with it.
        self.detached.retain(|x| *x != id);
        self.modal_close()
    }

    pub fn deletion_undo(&mut self) -> Done {
        let (t, i) = self.deleted.take().ok_or("nothing")?;
        self.d.tasks.insert(i.min(self.d.tasks.len()), t);
        Ok(())
    }

    pub fn deletion_dismiss(&mut self) -> Done { self.deleted = None; Ok(()) }
}

/// The first day of the week, a system setting: 1 for Sunday, 2 for Monday. Outside macOS, Monday, as ISO 8601 has it: the object
/// is ambient, and no check judges it.
#[cfg(target_os = "macos")]
fn first_day() -> usize { objc2_foundation::NSCalendar::currentCalendar().firstWeekday() }
#[cfg(not(target_os = "macos"))]
fn first_day() -> usize { 2 }
