// What each of the app's actions does on the fake Mac. A rule changes the world (`m`), and returns a code when it rejects. What it
// has to remember and no object says (where you came from, the deleted task) is kept on `f`, never elsewhere: each check has its
// own fake Mac. It mimics the real core as briefly as it can; whatever it gets wrong shows up in methode/fake_mac.py.
window.RULES = (() => {
  const task = (m, id) => m.tasks.find((t) => t.id === id);
  const hasList = (m, id) => m.lists.some((l) => l.id === id);
  const memory = (f) => (f.memory ||= { back: [], forward: [], next: 1 });
  const here = (m) => ({ view: m.screen.view, list: m.screen.list });
  const go = (f, m, e) => {
    const { back, forward } = memory(f);
    Object.assign(m.screen, e);
    Object.assign(m, { history: { back: back.length > 0, forward: forward.length > 0 }, search: { text: "" }, open: null });
  };
  const leave = (f, m, e) => { const h = memory(f); h.back.push(here(m)); h.forward = []; go(f, m, e); };
  return {
    "screen.go": (f, a, m) => {
      if (!["list", "calendar"].includes(a.view)) return "invalid";
      if (a.view === "list" && !hasList(m, a.list)) return "not-found";
      const e = { view: a.view, list: a.view === "list" ? a.list : null };
      if (e.view !== m.screen.view || e.list !== m.screen.list) leave(f, m, e);
    },
    "screen.setMonth": (f, a, m) => { if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(a.month)) return "invalid"; m.screen.month = a.month; },
    "history.back": (f, a, m) => { const h = memory(f); if (!h.back.length) return "nothing"; h.forward.push(here(m)); go(f, m, h.back.pop()); },
    "history.forward": (f, a, m) => { const h = memory(f); if (!h.forward.length) return "nothing"; h.back.push(here(m)); go(f, m, h.forward.pop()); },
    "search.set": (f, a, m) => { m.search.text = a.text; },
    "task.open": (f, a, m) => { if (!task(m, a.id)) return "not-found"; m.open = { id: a.id }; },
    "task.close": (f, a, m) => { m.open = null; },
    "task.openDetached": (f, a, m) => { if (!task(m, a.id)) return "not-found"; if (!m.detached.some((x) => x.id === a.id)) m.detached.push({ id: a.id }); },
    "task.closeDetached": (f, a, m) => { if (!m.detached.some((x) => x.id === a.id)) return "not-found"; m.detached = m.detached.filter((x) => x.id !== a.id); },
    "task.toggleDone": (f, a, m) => { const t = task(m, a.id); if (!t) return "not-found"; t.doneAt = t.doneAt ? null : f.recording.time; },
    "task.move": (f, a, m) => { const t = task(m, a.id); if (!t || !hasList(m, a.list)) return "not-found"; t.list = a.list; },
    "task.setPriority": (f, a, m) => { const t = task(m, a.id); if (!t) return "not-found"; if (!["low", "normal", "high"].includes(a.priority)) return "invalid"; t.priority = a.priority; },
    "modal.open": (f, a, m) => { if (!["task", "list"].includes(a.kind)) return "invalid"; if (a.id && !task(m, a.id)) return "not-found"; m.modal = { kind: a.kind, id: a.id || null }; },
    "modal.close": (f, a, m) => { m.modal = null; },
    "task.create": (f, a, m) => {
      if (!a.title.trim()) return "invalid";
      if (!hasList(m, a.list)) return "not-found";
      m.tasks.push({ id: "n" + memory(f).next++, title: a.title.trim(), list: a.list, note: "", priority: "normal", due: a.due || null, doneAt: null });
      m.modal = null;
    },
    "task.edit": (f, a, m) => {
      const t = task(m, a.id);
      if (!t) return "not-found";
      if (!a.title.trim()) return "invalid";
      if (!hasList(m, a.list)) return "not-found";
      Object.assign(t, { title: a.title.trim(), list: a.list, note: a.note || "", due: a.due || null });
      m.modal = null;
    },
    "list.create": (f, a, m) => {
      if (!a.name.trim()) return "invalid";
      const l = { id: "n" + memory(f).next++, name: a.name.trim() };
      m.lists.push(l); m.modal = null;
      leave(f, m, { view: "list", list: l.id });
    },
    "confirmation.open": (f, a, m) => { if (!task(m, a.id)) return "not-found"; m.confirmation = { id: a.id }; },
    "confirmation.close": (f, a, m) => { m.confirmation = null; },
    "task.delete": (f, a, m) => {
      const t = task(m, a.id);
      if (!t) return "not-found";
      memory(f).deleted = [m.tasks.indexOf(t), t];
      m.tasks = m.tasks.filter((x) => x !== t);
      Object.assign(m, { deleted: { title: t.title }, confirmation: null, modal: null });
      if (m.open && m.open.id === a.id) m.open = null;
      m.detached = m.detached.filter((x) => x.id !== a.id);
    },
    "deletion.undo": (f, a, m) => { if (!m.deleted) return "nothing"; const [i, t] = memory(f).deleted; m.tasks.splice(i, 0, t); m.deleted = null; },
    "deletion.dismiss": (f, a, m) => { m.deleted = null; },
  };
})();
