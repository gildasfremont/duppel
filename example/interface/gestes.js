// The gestures people expect from a desktop app: widening a panel, dragging a task, right-click, double-click, the keyboard.
// None of them is in the contract: each one ends with an action that already is, or changes only the interface.
{
  const app = $("app"), style = document.documentElement.style;
  const free = () => !menu && !seen.modal && !seen.confirmation;

  /// Follow the pressed mouse until it is released. Escape gives up: `end(null)`.
  function follow(move, end) {
    const finish = (e) => {
      removeEventListener("pointermove", move); removeEventListener("pointerup", finish); removeEventListener("pointercancel", giveUp); removeEventListener("keydown", key, true);
      end(e);
    };
    const giveUp = () => finish(null);
    const key = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); giveUp(); } };
    addEventListener("pointermove", move); addEventListener("pointerup", finish); addEventListener("pointercancel", giveUp); addEventListener("keydown", key, true);
  }

  // --- The panels: the lists column and the detail widen by their edge. Double-click: the original width.
  // The center always keeps CENTER pixels.
  const CENTER = 320;
  const PANELS = { "--side": { label: "Lists width", id: "side", direction: 1, original: 200, min: 150, max: 340 }, "--detail": { label: "Detail width", id: "detail", direction: -1, original: 270, min: 220, max: 480 } };
  const width = (v) => PANELS[v].wanted ?? PANELS[v].original;
  function set(v, wanted) {
    const p = PANELS[v], other = v === "--side" ? ($("detail").hidden ? 0 : width("--detail")) : width("--side");
    p.wanted = Math.round(Math.max(p.min, Math.min(wanted, p.max, innerWidth - CENTER - other)));
    style.setProperty(v, p.wanted + "px");
    p.edge.setAttribute("aria-valuenow", p.wanted);
  }
  for (const [v, p] of Object.entries(PANELS)) {
    p.edge = el("div", { class: "edge", id: "edge-" + p.id, role: "separator", tabindex: "0", "aria-orientation": "vertical", "aria-label": p.label, "aria-valuemin": p.min, "aria-valuemax": p.max, "aria-valuenow": p.original });
    p.edge.onpointerdown = (e) => {
      if (e.button) return;
      e.preventDefault();
      p.edge.focus({ preventScroll: true });
      const x = e.clientX, w = width(v);
      app.classList.add("resizing");
      follow((f) => set(v, w + p.direction * (f.clientX - x)), (f) => { app.classList.remove("resizing"); p.edge.blur(); if (!f) set(v, w); });
    };
    p.edge.ondblclick = () => set(v, p.original);
    p.edge.onkeydown = (e) => { const s = { ArrowLeft: -16, ArrowRight: 16 }[e.key]; if (s) { e.preventDefault(); e.stopPropagation(); set(v, width(v) + p.direction * s); } };
    app.append(p.edge);
  }
  // A window that shrinks takes from the panels first.
  addEventListener("resize", () => { if (innerWidth > 800) for (const v in PANELS) if (PANELS[v].wanted) set(v, PANELS[v].wanted); });

  // --- Dragging a task: onto a list, it goes there; onto a calendar day, it takes that date.
  const THRESHOLD = 5;
  let justDragged = false;
  const targetUnder = (e, t) => {
    const c = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-list], [data-day]");
    return c && (c.dataset.list ? c.dataset.list !== t.list : c.dataset.day !== t.due) ? c : null;
  };
  app.addEventListener("pointerdown", (e) => {
    justDragged = false;
    const grabbed = e.button === 0 && e.target.closest("[data-task]"), t = grabbed && task(grabbed.dataset.task);
    if (!t) return;
    let image = null, over = null;
    const aim = (c) => { if (c !== over) { over?.classList.remove("drop-target"); c?.classList.add("drop-target"); over = c; } };
    follow((f) => {
      if (!image) {
        if (Math.hypot(f.clientX - e.clientX, f.clientY - e.clientY) < THRESHOLD) return;
        image = el("div", { class: "drag-image", "aria-hidden": "true" }, t.title);
        document.body.append(image); app.classList.add("dragging");
        for (const x of app.querySelectorAll(`[data-task="${t.id}"]`)) x.classList.add("dragged");
      }
      image.style.transform = `translate(${f.clientX + 12}px, ${f.clientY + 8}px)`;
      aim(targetUnder(f, t));
    }, (f) => {
      if (!image) return;
      const there = f && targetUnder(f, t);
      aim(null); image.remove(); app.classList.remove("dragging");
      for (const x of app.querySelectorAll(".dragged")) x.classList.remove("dragged");
      // Dropping is not clicking: the click that follows doesn't count.
      justDragged = true;
      setTimeout(() => { justDragged = false; });
      if (there?.dataset.list) run("task.move", { id: t.id, list: there.dataset.list });
      else if (there) run("task.edit", { id: t.id, title: t.title, list: t.list, note: t.note, due: there.dataset.day });
    });
  });

  // --- Double-clicking a task edits it. The first click shows the detail, and the list moves: the second one counts for the
  // first click's task, wherever it lands. It is read on release: redrawn while pressed, a task gets neither click nor double-click.
  let clicked = null;
  addEventListener("click", (e) => {
    if (e.detail < 2) clicked = e.target.closest(".open-task, .day")?.closest("[data-task]").dataset.task;
    if (justDragged || (e.detail > 1 && clicked)) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  addEventListener("mouseup", (e) => { if (e.detail === 2 && !justDragged && clicked && free() && task(clicked)) run("modal.open", { kind: "task", id: clicked }); });

  // --- Right-clicking a task opens its menu, where the mouse is.
  addEventListener("contextmenu", (e) => {
    const t = e.target.closest("[data-task]");
    if (t) { e.preventDefault(); openMenuAt(t.dataset.task, e.clientX, e.clientY); } else if (menu) { e.preventDefault(); closeMenu(); }
  });

  // --- The keyboard. In a field, it types; Escape always closes whatever is on top.
  function choose(step) {
    const l = [...$("center").querySelectorAll(".task")].map((x) => x.dataset.task), k = l.indexOf(seen.open?.id);
    const n = k < 0 ? (step > 0 ? 0 : l.length - 1) : k + step;
    if (!l[n]) return;
    run("task.open", { id: l[n] });
    $("center").querySelector(`[data-task="${l[n]}"]`).scrollIntoView({ block: "nearest" });
  }
  addEventListener("keydown", (e) => {
    const field = e.target.closest("input, textarea, select"), open = seen.open?.id, k = e.key;
    const cmd = e.metaKey && !e.ctrlKey && !e.altKey, plain = !e.metaKey && !e.ctrlKey && !e.altKey;
    const action =
      k === "Escape" ? (menu ? closeMenu : seen.confirmation ? () => run("confirmation.close") : seen.modal ? () => run("modal.close")
        : field ? () => { field.blur(); if (seen.search.text) run("search.set", { text: "" }); } : open ? () => run("task.close") : null)
      : !free() ? null
      : cmd && k === "f" ? () => { $("search").focus(); $("search").select(); }
      : cmd && k === "n" ? () => run("modal.open", { kind: "task" })
      : field ? null
      : cmd && k === "z" && seen.deleted ? () => run("deletion.undo")
      : cmd && k === "[" && seen.history.back ? () => run("history.back")
      : cmd && k === "]" && seen.history.forward ? () => run("history.forward")
      : !plain ? null
      : k === "ArrowDown" ? () => choose(1)
      : k === "ArrowUp" ? () => choose(-1)
      : !open ? null
      : k === "Backspace" || k === "Delete" ? () => run("confirmation.open", { id: open })
      // On a button, Enter and Space press that button.
      : e.target.closest("button") ? null
      : k === "Enter" ? () => run("modal.open", { kind: "task", id: open })
      : k === " " ? () => run("task.toggleDone", { id: open }) : null;
    if (action) { e.preventDefault(); action(); }
  });
}
