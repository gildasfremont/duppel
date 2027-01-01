// What the app does outside itself: signing in to a mail service, sending a list, dictating a task. The core can't do it yet;
// the interface is written and tested against the simulations. It doesn't know that they are simulations.
{
  const FAILURES = { rejected: "Wrong password.", expired: "This account has expired.", network: "No connection. Try again in a moment.", address: "This address doesn't exist.", microphone: "The app can't use the microphone." };
  const here = {};
  let fault = "", alert = "", box = null, boxOf = "";
  const ask = (action, args, say) => { fault = alert = ""; pont.faire(action, args).catch((e) => { say(FAILURES[e.code] || "The app couldn't do it."); show(); }); };
  const inTheBox = (t) => { fault = t; }, close = () => ask("sending.close", {}, inTheBox);
  const field = (label, attributes) => el("label", { class: "field" }, label, el("input", attributes));
  const form = (title, fields, go, submit) => el("form", { class: "dialog", role: "dialog", "aria-modal": "true", novalidate: true, onsubmit: (e) => { e.preventDefault(); submit(new FormData(e.target)); } },
    el("h2", {}, title), ...fields, el("p", { class: "error", role: "alert" }), el("div", { class: "row end" }, button("Cancel", close), el("button", { type: "submit", class: "primary" }, go)));

  function inside() {
    const { sending, account } = here;
    if (sending.state === "draft" && !account) return form("Sign In to Send",
      [field("Email", { type: "email", name: "email", autocomplete: "username" }), field("Password", { type: "password", name: "password", autocomplete: "current-password" })],
      "Sign In", (d) => ask("account.signIn", { email: d.get("email"), password: d.get("password") }, inTheBox));
    if (sending.state === "draft") return form("Send List", [el("p", { class: "field" }, `From ${account.email}`), field("To", { type: "email", name: "recipient" })],
      "Send", (d) => ask("sending.start", { to: d.get("recipient") }, inTheBox));
    const dialog = (title, ...rest) => el("div", { class: "dialog", role: "dialog", "aria-modal": "true" }, el("h2", {}, title), ...rest);
    if (sending.state === "sending") return dialog("Sending", el("p", {}, `To ${sending.to}`), el("progress", { max: 100, value: sending.progress, "aria-label": "Progress" }), el("div", { class: "row end" }, button("Cancel Sending", close)));
    if (sending.state === "sent") return dialog("List Sent", el("p", {}, `${sending.to} has received it.`), el("div", { class: "row end" }, button("Close", close, { class: "primary" })));
    return dialog("The List Wasn't Sent", el("p", { class: "error", role: "alert" }, FAILURES[sending.error]),
      el("div", { class: "row end" }, button("Close", close), button("Try Again", () => ask("sending.start", { to: sending.to }, inTheBox), { class: "primary" })));
  }
  function show() {
    if (!("sending" in here && "account" in here && "dictation" in here)) return;
    // The box is only redrawn when its object changes: whatever was typed in it stays.
    const of = JSON.stringify([here.sending, here.account]);
    if (of !== boxOf) { boxOf = of; box = here.sending ? el("div", { class: "overlay" }, inside()) : null; }
    if (box && fault) box.querySelector(".error").textContent = fault;
    $("outside").replaceChildren(...[box, alert && !box ? el("div", { id: "alert", role: "alert" }, alert, button("✕", () => { alert = ""; show(); }, { "aria-label": "Close this alert" })) : null].filter(Boolean));
    $("dictate").textContent = here.dictation ? `Stop ${here.dictation.seconds} s` : "Dictate";
    $("dictate").setAttribute("aria-pressed", !!here.dictation);
    cover();
  }
  // The base interface gives the app back to the mouse each time it redraws: the box from here still covers it.
  const cover = () => { if (box && !$("app").inert) $("app").inert = true; else if (!box && $("app").inert && !$("layers").children.length) $("app").inert = false; };
  new MutationObserver(cover).observe($("app"), { attributes: true, attributeFilter: ["inert"] });
  $("send").onclick = () => ask("sending.open", {}, (t) => { alert = t; });
  $("dictate").onclick = () => ask(here.dictation ? "dictation.stop" : "dictation.start", {}, (t) => { alert = t; });
  for (const o of ["sending", "account", "dictation"]) pont.suivre(o, (v) => { here[o] = v; show(); });
}
