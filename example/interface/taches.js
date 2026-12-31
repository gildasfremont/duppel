// The interface of the tasks app. It shows objects and asks for actions; what they do, only the core knows.
const $ = (id) => document.getElementById(id);
const el = (tag, attributes = {}, ...children) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attributes)) {
    if (k.startsWith("on")) e[k] = v;
    else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...children.filter((x) => x !== null && x !== false));
  return e;
};
const button = (label, onclick, attributes = {}) => el("button", { type: "button", onclick, ...attributes }, label);
const seen = {};
const OBJECTS = ["screen", "history", "lists", "tasks", "open", "search", "modal", "confirmation", "deleted", "window", "week"];
const MESSAGES = { invalid: "A name is required.", "not-found": "This task no longer exists." };
const run = (action, args) => pont.faire(action, args).catch((e) => { error = MESSAGES[e.code] || "The app couldn't do it."; layers(); });

const day = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const toDate = (j) => new Date(j + "T12:00:00");
const when = (j) => {
  const n = Math.round((toDate(j) - toDate(day(new Date()))) / 864e5);
  return { "-1": "yesterday", 0: "today", 1: "tomorrow" }[n] || toDate(j).toLocaleDateString("en", { day: "numeric", month: "long" });
};
const task = (id) => seen.tasks.find((t) => t.id === id);
// Two objects changed by the same action arrive one after the other: in between, one may name what the other doesn't have yet.
const nameOf = (id) => (seen.lists.find((l) => l.id === id) || { name: "" }).name;
const order = (a, b) => !!a.doneAt - !!b.doneAt || (a.due || "9").localeCompare(b.due || "9");

function side() {
  const entry = (name, initial, n, here, onclick, attributes) => el("button", { type: "button", onclick, title: name, "aria-pressed": here === null ? null : String(here), "data-initial": initial, ...attributes }, el("span", {}, name), n ? el("small", {}, String(n)) : null);
  $("side").replaceChildren(
    entry("Calendar", "▦", 0, seen.screen.view === "calendar", () => run("screen.go", { view: "calendar" })), el("hr"),
    ...seen.lists.map((l) => entry(l.name, l.name[0], seen.tasks.filter((t) => t.list === l.id && !t.doneAt).length, seen.screen.list === l.id, () => run("screen.go", { view: "list", list: l.id }), { "data-list": l.id })), el("hr"),
    entry("New List…", "+", 0, null, () => run("modal.open", { kind: "list" })));
}
function header() {
  $("back").disabled = !seen.history.back;
  $("forward").disabled = !seen.history.forward;
  $("title").textContent = seen.search.text ? "Search" : seen.screen.view === "list" ? nameOf(seen.screen.list) : "Calendar";
  if (document.activeElement !== $("search")) $("search").value = seen.search.text;
}
const row = (t, where) => el("div", { class: "task" + (t.doneAt ? " done" : "") + (seen.open && seen.open.id === t.id ? " selected" : ""), "data-task": t.id },
  button(t.doneAt ? "✓" : "", () => run("task.toggleDone", { id: t.id }), { class: "check", role: "checkbox", "aria-checked": String(!!t.doneAt), "aria-label": "Done: " + t.title }),
  button(t.title, () => run(seen.open && seen.open.id === t.id ? "task.close" : "task.open", seen.open && seen.open.id === t.id ? {} : { id: t.id }), { class: "open-task" }),
  t.priority === "high" ? el("small", { class: "late" }, "!") : null,
  t.due ? el("small", { class: !t.doneAt && t.due < day(new Date()) ? "late" : "" }, when(t.due)) : null,
  where ? el("small", {}, nameOf(t.list)) : null,
  button("⋯", (e) => openMenu(t.id, e.currentTarget), { "aria-label": "Other actions: " + t.title, "aria-haspopup": "menu" }));

// A list's filter belongs to the interface alone: tabs, and the selected one does nothing.
let filter = "all";
const tabs = () => el("div", { class: "row tabs", role: "tablist", "aria-label": "Filter" },
  ...[["all", "All"], ["todo", "To Do"]].map(([f, label]) => button(label, () => { if (filter !== f) { filter = f; center(); } }, { role: "tab", "aria-selected": String(filter === f) })));
function center() {
  const c = $("center"), y = c.scrollTop, q = seen.search.text.trim().toLowerCase();
  if (seen.screen.view === "calendar" && !q) c.replaceChildren(...calendar());
  else {
    const l = seen.tasks.filter((t) => (q ? t.title.toLowerCase().includes(q) : t.list === seen.screen.list && (filter === "all" || !t.doneAt))).sort(order);
    c.replaceChildren(...(q ? [] : [tabs()]), ...(l.length ? l.map((t) => row(t, q)) : [el("div", { class: "empty" }, q ? "No task contains these words." : "This list is empty.",
      q ? button("Clear Search", () => run("search.set", { text: "" })) : button("Add a First Task", () => run("modal.open", { kind: "task" })))]));
  }
  c.scrollTop = y;
}
const holidays = {};
function calendar() {
  const [y, m] = seen.screen.month.split("-").map(Number), first = new Date(y, m - 1, 1, 12);
  if (!holidays[y]) { holidays[y] = []; pont.lire("holidays", { year: y }).then((h) => { holidays[y] = h.days; center(); }).catch(() => {}); }
  const toMonth = (n) => () => run("screen.setMonth", { month: day(new Date(y, m - 1 + n, 1, 12)).slice(0, 7) });
  const start = new Date(first);
  start.setDate(1 - ((first.getDay() - (seen.week.firstDay - 1) + 7) % 7));
  const days = Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
  return [
    el("div", { class: "row", style: "margin-bottom:10px" }, button("‹", toMonth(-1), { "aria-label": "Previous month" }), button("›", toMonth(1), { "aria-label": "Next month" }),
      el("b", {}, first.toLocaleDateString("en", { month: "long", year: "numeric" })), button("Today", () => run("screen.setMonth", { month: day(new Date()).slice(0, 7) }), { disabled: day(new Date()).slice(0, 7) === seen.screen.month })),
    el("div", { class: "month" }, ...days.slice(0, 7).map((d) => el("div", { class: "weekday" }, d.toLocaleDateString("en", { weekday: "short" }))),
      ...days.map((d) => {
        const j = day(d), holiday = holidays[y].find((h) => h.date === j);
        return el("div", { class: (d.getMonth() !== m - 1 ? "outside-month " : "") + (j === day(new Date()) ? "today" : ""), "data-day": j }, el("b", {}, String(d.getDate())), holiday ? el("small", {}, holiday.name) : null,
          ...seen.tasks.filter((t) => t.due === j).map((t) => button(t.title, () => run("task.open", { id: t.id }), { class: "day", title: t.title, "data-task": t.id, disabled: !!seen.open && seen.open.id === t.id })));
      })),
  ];
}
// The priority is a choice: radio buttons, and the checked one asks for nothing.
function priorities(t) {
  const priority = (p, label) => button(label, () => t.priority !== p && run("task.setPriority", { id: t.id, priority: p }), { role: "radio", "aria-checked": String(t.priority === p) });
  return el("div", { class: "field" }, "Priority", el("div", { class: "row", role: "radiogroup", "aria-label": "Priority" }, priority("low", "Low"), priority("normal", "Normal"), priority("high", "High")));
}
// A task in its own window: its address says which one, and it watches the same objects as the main window.
const SUBJECT = new URLSearchParams(location.search).get("id");
function single() {
  const t = task(SUBJECT);
  if (!t) return $("single").replaceChildren(el("p", { class: "field" }, MESSAGES["not-found"]));
  document.title = t.title;
  $("single").replaceChildren(el("h1", {}, t.title),
    el("div", { class: "field" }, nameOf(t.list) + (t.due ? `, due ${when(t.due)}` : "")),
    ...(t.note ? [el("p", {}, t.note)] : []),
    button(t.doneAt ? "✓ Done" : "Mark as Done", () => run("task.toggleDone", { id: t.id }), { role: "checkbox", "aria-checked": String(!!t.doneAt) }),
    priorities(t));
}
function detail() {
  const t = seen.open && task(seen.open.id);
  $("detail").hidden = !t;
  $("app").classList.toggle("open", !!t);
  if (!t) { $("detail").replaceChildren(); return; }
  $("detail").replaceChildren(...[el("div", { class: "row" }, button("Close", () => run("task.close"))), el("h2", {}, t.title),
    el("div", { class: "field" }, nameOf(t.list) + (t.due ? `, due ${when(t.due)}` : "") + (t.doneAt ? ", done" : "")),
    t.note ? el("p", {}, t.note) : null,
    priorities(t),
    el("div", { class: "row" }, button("Open in New Window", () => run("task.openDetached", { id: t.id }))),
    el("div", { class: "row" }, button("Edit…", () => run("modal.open", { kind: "task", id: t.id })), button("Delete…", () => run("confirmation.open", { id: t.id })))].filter(Boolean));
}
function bar() {
  $("bar").replaceChildren(...[button("New Task", () => run("modal.open", { kind: "task" }), { class: "primary" }),
    ...(seen.deleted ? [el("span", {}, `“${seen.deleted.title}” deleted`), button("Undo", () => run("deletion.undo")), button("✕", () => run("deletion.dismiss"), { "aria-label": "Close this message" })] : [])]);
}

// --- The layers: the modal and the confirmation are contract objects; the ⋯ menu belongs to the interface alone. Whatever a
// layer covers is inert: neither the mouse, the keyboard nor a screen reader can reach it.
let menu = null, error = "", dialog = null, dialogOf = "";
function openMenuAt(id, x, y) {
  menu = { id, x: Math.max(8, Math.min(x, innerWidth - 208)), y: Math.min(y, innerHeight - 226), sub: false };
  layers();
}
const openMenu = (id, near) => { const r = near.getBoundingClientRect(); openMenuAt(id, r.right - 200, r.bottom + 4); };
const closeMenu = () => { menu = null; layers(); };
function menuView() {
  const t = task(menu.id), then = (action, args) => () => { closeMenu(); run(action, args); };
  const expand = () => { if (!menu.sub) { menu.sub = true; layers(); } };
  // The submenu opens on whichever side it fits.
  const x = menu.x + 404 <= innerWidth ? menu.x + 202 : menu.x - 202;
  const others = seen.lists.filter((l) => l.id !== t.list);
  return [el("div", { class: "backdrop", onclick: closeMenu }),
    el("div", { class: "menu", role: "menu", style: `left:${menu.x}px;top:${menu.y}px` },
      button("Edit…", then("modal.open", { kind: "task", id: t.id }), { role: "menuitem" }),
      button("Move to ›", expand, { role: "menuitem", "aria-haspopup": "menu", "aria-expanded": String(menu.sub), onmouseenter: expand }),
      button("Open in New Window", then("task.openDetached", { id: t.id }), { role: "menuitem" }),
      button("Help", then("help.open"), { role: "menuitem" }),
      button("Delete…", then("confirmation.open", { id: t.id }), { role: "menuitem" })),
    menu.sub ? el("div", { class: "menu", role: "menu", style: `left:${Math.max(4, x)}px;top:${Math.min(menu.y + 34, innerHeight - 40 * others.length - 12)}px` },
      ...others.map((l) => button(l.name, then("task.move", { id: t.id, list: l.id }), { role: "menuitem" }))) : null].filter(Boolean);
}
function modalView() {
  const t = seen.modal.id && task(seen.modal.id), field = (label, e) => el("label", { class: "field" }, label, e);
  const end = (label) => el("div", { class: "row end" }, button("Cancel", () => run("modal.close")), el("button", { type: "submit", class: "primary" }, label));
  const fault = el("p", { class: "error", role: "alert" });
  let body, submit;
  if (seen.modal.kind === "list") {
    const name = el("input", { type: "text" });
    body = [el("h2", {}, "New List"), field("Name", name), fault, end("Create")];
    submit = () => run("list.create", { name: name.value });
  } else {
    const title = el("input", { type: "text", value: t ? t.title : "" }), date = el("input", { type: "date", value: (t && t.due) || "" }), note = el("textarea", { rows: "3" }, t ? t.note : "");
    const list = el("select", {}, ...seen.lists.map((l) => el("option", { value: l.id }, l.name)));
    list.value = t ? t.list : seen.screen.list || seen.lists[0].id;
    body = [el("h2", {}, t ? "Edit Task" : "New Task"), field("Title", title), field("List", list), field("Due", date), t ? field("Note", note) : null, fault,
      t ? el("div", { class: "row" }, button("Delete…", () => run("confirmation.open", { id: t.id }))) : null, end(t ? "Save" : "Create")];
    submit = () => { const a = { title: title.value, list: list.value, due: date.value || null }; return t ? run("task.edit", { id: t.id, note: note.value, ...a }) : run("task.create", a); };
  }
  return el("div", { class: "overlay" }, el("form", { class: "dialog", role: "dialog", "aria-modal": "true", novalidate: true, onsubmit: (e) => { e.preventDefault(); error = ""; submit(); } }, ...body));
}
const confirmationView = () => el("div", { class: "overlay" }, el("div", { class: "dialog", role: "alertdialog", "aria-modal": "true" },
  el("h2", {}, "Delete this task?"), el("p", {}, `“${task(seen.confirmation.id).title}”`),
  el("div", { class: "row end" }, button("Keep", () => run("confirmation.close")), button("Delete", () => run("task.delete", { id: seen.confirmation.id }), { class: "danger" }))));

function layers() {
  // The modal is only redrawn when it changes: whatever was typed in it stays.
  const of = JSON.stringify(seen.modal), fresh = of !== dialogOf && !!seen.modal;
  if (of !== dialogOf) { dialogOf = of; error = ""; dialog = seen.modal ? modalView() : null; }
  if (menu && !task(menu.id)) menu = null;
  if (dialog) dialog.querySelector(".error").textContent = error;
  const confirming = !!seen.confirmation && !!task(seen.confirmation.id);
  if ($("app")) $("app").inert = !!(dialog || confirming || menu);
  if (dialog) dialog.inert = confirming;
  // When made of several pages, the interface shows the modal and the confirmation where `layers` is, and the menu where it
  // opens (`menus`, if it has a place of its own).
  const menus = $("menus");
  if (menus) menus.replaceChildren(...(menu ? menuView() : []));
  if ($("layers")) $("layers").replaceChildren(...[dialog, confirming ? confirmationView() : null].filter(Boolean), ...(menu && !menus ? menuView() : []));
  // A modal that opens can be filled in at once.
  if (fresh && $("layers") && !confirming) dialog.querySelector("input").focus();
}

if ($("top")) {
  $("back").onclick = () => run("history.back");
  $("forward").onclick = () => run("history.forward");
  $("search").oninput = (e) => run("search.set", { text: e.target.value });
}
function draw() {
  // Nothing is drawn halfway: the interface waits until it has received everything once. Each page draws what it has.
  if (OBJECTS.some((o) => !(o in seen))) return;
  document.body.classList.toggle("full", seen.window.fullScreen);
  for (const [id, f] of [["side", side], ["top", header], ["center", center], ["detail", detail], ["bar", bar], ["single", single]]) if ($(id)) f();
  layers();
}
// One action can change several objects, which arrive one after the other: draw once, when they are all there.
let planned = false;
const soon = () => { if (!planned) { planned = true; setTimeout(() => { planned = false; draw(); }); } };
for (const o of OBJECTS) pont.suivre(o, (v) => { seen[o] = v; soon(); });
