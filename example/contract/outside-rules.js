// What the actions that leave the app do, simulated: the rule receives the chosen outcome as its fourth argument (outside.json).
// Nothing is sent.
Object.assign(window.RULES, {
  "sending.open": (f, a, m) => { m.sending = { state: "draft", to: null, progress: 0, error: null }; },
  "sending.close": (f, a, m) => { f.stop("sending"); m.sending = null; },
  "account.signIn": (f, a, m, outcome) => {
    if (outcome === "wrong password") return "rejected";
    if (outcome === "account expired") return "expired";
    if (outcome === "no network") return "network";
    m.account = { email: a.email };
  },
  "sending.start": (f, a, m, outcome) => {
    if (outcome === "address rejected") return "address";
    m.sending = { state: "sending", to: a.to, progress: 0, error: null };
    // A step assumes nothing: the sending may have been closed in the meantime.
    const step = (ms, e) => f.later("sending", ms, (n) => { if (n.sending) Object.assign(n.sending, e); });
    step(700, { progress: 40 });
    if (outcome === "connection lost") step(1600, { state: "failed", error: "network" });
    else { step(1400, { progress: 80 }); step(2100, { state: "sent", progress: 100 }); }
  },
  "dictation.start": (f, a, m, outcome) => {
    if (outcome === "microphone denied") return "microphone";
    m.dictation = { seconds: 0 };
    for (const s of [1, 2, 3, 4, 5]) f.later("dictation", s * 1000, (n) => { if (n.dictation) n.dictation.seconds = s; });
  },
  "dictation.stop": (f, a, m) => {
    if (!m.dictation) return "nothing";
    f.stop("dictation");
    m.dictation = null;
    const dictations = (f.dictations = (f.dictations || 0) + 1);
    m.tasks.push({ id: "d" + dictations, title: "Call the plumber back (dictated)", list: m.screen.list || m.lists[0].id, note: "", priority: "normal", due: null, doneAt: null });
  },
});
