// The app's core, the same as the Swift one (example/Sources/Coeur/Taches.swift) and the Rust one (example/tauri/src/coeur.rs):
// lists, tasks, and where you are. Everything stays in memory, nothing is written to disk. It knows nothing about the interface, or
// about Electron.

/// An error the contract expects: its code, and nothing more.
class Rejected extends Error {}
const reject = (code) => { throw new Rejected(code); };

/// The objects that can be watched: each one is sent again when it changes.
const WATCHED = ["screen", "history", "lists", "tasks", "open", "detached", "search", "modal", "confirmation", "deleted", "window", "week"];

const START = { lists: [{ id: "l1", name: "To Do" }], tasks: [] };
const copy = (x) => JSON.parse(JSON.stringify(x));
const samePlace = (a, b) => a.view === b.view && (a.list ?? null) === (b.list ?? null);

class Tasks {
  /// `start`: the made-up data; `time`: the frozen time of a check (ISO 8601), without it the system's.
  constructor(start, time, firstDay = 2) {
    this.start = {
      lists: (start || START).lists.map(({ id, name }) => ({ id, name })),
      tasks: (start || START).tasks.map(({ id, title, list, note, due, priority, doneAt }) => ({ id, title, list, note, due, priority, doneAt })),
    };
    this.time = time ? new Date(time) : null;
    this.firstDay = firstDay;
    this.fullScreen = false;
    this.reset();
  }

  reset() {
    this.d = copy(this.start);
    this.here = { view: "list", list: this.d.lists[0]?.id ?? null };
    this.back = [];
    this.forward = [];
    this.month = this.now().slice(0, 7);
    this.search = "";
    this.next = 1;
    this.open = this.modal = this.toDelete = this.deleted = null;
    this.detached = [];
  }

  now() { return (this.time || new Date()).toISOString().replace(/\.\d+Z$/, "Z"); }

  // Objects

  read(object) {
    switch (object) {
      case "screen": return { view: this.here.view, list: this.here.list ?? null, month: this.month };
      case "history": return { back: this.back.length > 0, forward: this.forward.length > 0 };
      case "lists": return copy(this.d.lists);
      case "tasks": return this.d.tasks.map((t) => ({
        id: t.id, title: t.title, list: t.list, note: t.note ?? "", priority: t.priority ?? "normal", due: t.due ?? null, doneAt: t.doneAt ?? null,
      }));
      case "open": return this.open === null ? null : { id: this.open };
      case "detached": return this.detached.map((id) => ({ id }));
      case "search": return { text: this.search };
      case "modal": return this.modal === null ? null : { ...this.modal };
      case "confirmation": return this.toDelete === null ? null : { id: this.toDelete };
      case "deleted": return this.deleted === null ? null : { title: this.deleted.task.title };
      case "window": return { fullScreen: this.fullScreen };
      // The first day of the week: 1 for Sunday, 2 for Monday.
      case "week": return { firstDay: this.firstDay };
      default: return null;
    }
  }

  static holidays(year) {
    return { year, days: [
      { date: `${year}-01-01`, name: "New Year's Day" },
      { date: `${year}-05-01`, name: "May Day" },
      { date: `${year}-12-25`, name: "Christmas Day" },
    ] };
  }

  // Actions

  index(id) { const i = this.d.tasks.findIndex((t) => t.id === id); return i < 0 ? reject("not-found") : i; }
  list(id) { return id != null && this.d.lists.some((l) => l.id === id) ? id : reject("not-found"); }
  static text(t) { return typeof t === "string" && t.trim() ? t.trim() : reject("invalid"); }

  /// Move to another place; returns the one being left.
  go(e) {
    this.search = "";
    this.open = null;
    const left = this.here;
    this.here = e;
    return left;
  }

  visit(e) {
    this.back.push(this.go(e));
    this.forward = [];
  }

  "screen.go"({ view, list }) {
    let e;
    if (view === "list") e = { view: "list", list: this.list(list) };
    else if (view === "calendar") e = { view: "calendar", list: null };
    else reject("invalid");
    if (!samePlace(e, this.here)) this.visit(e);
  }

  "screen.setMonth"({ month }) {
    const m = /^(\d{4})-(\d{2})$/.exec(month ?? "");
    if (!m || +m[2] < 1 || +m[2] > 12) reject("invalid");
    this.month = month;
  }

  "history.back"() {
    if (!this.back.length) reject("nothing");
    this.forward.push(this.go(this.back.pop()));
  }

  "history.forward"() {
    if (!this.forward.length) reject("nothing");
    this.back.push(this.go(this.forward.pop()));
  }

  "search.set"({ text }) { this.search = text; }

  "task.open"({ id }) { this.index(id); this.open = id; }

  "task.close"() { this.open = null; }

  /// Returns true when it already was: nothing changes in the core, its window comes back to the front.
  "task.openDetached"({ id }) {
    this.index(id);
    const already = this.detached.includes(id);
    if (!already) this.detached.push(id);
    return already;
  }

  "task.closeDetached"({ id }) {
    const i = this.detached.indexOf(id);
    if (i < 0) reject("not-found");
    this.detached.splice(i, 1);
  }

  "task.toggleDone"({ id }) {
    const t = this.d.tasks[this.index(id)];
    t.doneAt = t.doneAt == null ? this.now() : null;
  }

  "task.move"({ id, list }) {
    const i = this.index(id);
    this.d.tasks[i].list = this.list(list);
  }

  "task.setPriority"({ id, priority }) {
    const i = this.index(id);
    if (!["low", "normal", "high"].includes(priority)) reject("invalid");
    this.d.tasks[i].priority = priority;
  }

  "modal.open"({ kind, id = null }) {
    if (kind === "task") {
      if (id != null) this.index(id);
      this.modal = { kind: "task", id };
    } else if (kind === "list") this.modal = { kind: "list", id: null };
    else reject("invalid");
  }

  "modal.close"() { this.modal = null; }

  "task.create"({ title, list, due = null }) {
    const t = { title: Tasks.text(title), list: this.list(list), id: `n${this.next}`, note: null, due, priority: null, doneAt: null };
    this.d.tasks.push(t);
    this.next += 1;
    this["modal.close"]();
  }

  "task.edit"({ id, title, list, note = null, due = null }) {
    const i = this.index(id), clean = Tasks.text(title), l = this.list(list);
    Object.assign(this.d.tasks[i], { title: clean, list: l, note, due });
    this["modal.close"]();
  }

  "list.create"({ name }) {
    const l = { id: null, name: Tasks.text(name) };
    l.id = `n${this.next}`;
    this.next += 1;
    this.visit({ view: "list", list: l.id });
    this.d.lists.push(l);
    this["modal.close"]();
  }

  "confirmation.open"({ id }) { this.index(id); this.toDelete = id; }

  "confirmation.close"() { this.toDelete = null; }

  "task.delete"({ id }) {
    const i = this.index(id);
    this.deleted = { task: this.d.tasks.splice(i, 1)[0], index: i };
    this.toDelete = null;
    if (this.open === id) this.open = null;
    // Its window goes with it.
    this.detached = this.detached.filter((x) => x !== id);
    this["modal.close"]();
  }

  "deletion.undo"() {
    if (!this.deleted) reject("nothing");
    const { task, index } = this.deleted;
    this.deleted = null;
    this.d.tasks.splice(Math.min(index, this.d.tasks.length), 0, task);
  }

  "deletion.dismiss"() { this.deleted = null; }
}

/// The core's actions, by their name in the contract.
const ACTIONS = Object.getOwnPropertyNames(Tasks.prototype).filter((n) => n.includes("."));

module.exports = { Tasks, Rejected, WATCHED, ACTIONS };
