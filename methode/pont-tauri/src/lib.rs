//! The bench: the app lets itself be queried line by line, without showing anything, like `Banc.swift` for a Swift core. Launched
//! with `--banc`, it has no Dock icon, no menu, no focus; it is up to the app to create its windows hidden when `essai()` is true.
//! Without `--banc`, nothing here does anything.
//!
//!     message <json>   {commande, args, num}: as if the interface had asked; the reply comes out as "reponse <json>"
//!     neuf             go back to the starting made-up data
//!     fenetre          where the traffic lights are, the minimum size, and what is visible on screen, or was (nothing, expected)
//!     interface        the main window ("main", otherwise the first): its page's URL, its requests, its text
//!     apart            the other windows, hidden too: their page's URL, their measurements, their text, their requests
//!     temoin           the text of a control page, with nothing of the app: empty means this computer shows no page at all
//!
//! Each finished command is acknowledged with "ok <n>": the test waits for this acknowledgement, never for a delay.
//! The macOS-specific part (traffic lights, the Writing Tools badge, windows seen) is in `macos.rs`; outside macOS, `autre.rs` does
//! the same with GTK, to check the core without a Mac.
#[cfg(target_os = "macos")]
mod macos;
#[cfg(target_os = "macos")]
use macos as poste;
#[cfg(not(target_os = "macos"))]
mod autre;
#[cfg(not(target_os = "macos"))]
use autre as poste;

use serde_json::{json, Value};
use std::{
    collections::BTreeMap,
    io::{BufRead, Write},
    sync::{mpsc, Arc, Mutex},
    time::Duration,
};
use tauri::{
    ipc::{CallbackFn, Invoke, InvokeBody, InvokeResponse},
    plugin::TauriPlugin,
    webview::InvokeRequest,
    AppHandle, Manager, WebviewWindow, Wry,
};

/// A request from the bench carries this header: it doesn't count among the pages' requests.
const DU_BANC: &str = "duppel-banc";
pub(crate) const TEMOIN: &str = "control";
/// A page that doesn't respond doesn't block the test: it counts as empty, and the test asks again.
const PAGE_MUETTE: Duration = Duration::from_secs(2);

/// What each page asked, by window.
static DEMANDES: Mutex<BTreeMap<String, Vec<Value>>> = Mutex::new(BTreeMap::new());
/// The windows seen on screen after each command, even if gone since: a brief appearance counts too.
static VUES: Mutex<BTreeMap<String, String>> = Mutex::new(BTreeMap::new());

/// Was the app launched by a test? Its windows are then created hidden, without focus.
pub fn essai() -> bool { std::env::args().any(|a| a == "--banc") }

/// To wrap around `generate_handler![…]`: during a test, what the pages ask is recorded.
pub fn noter(suite: impl Fn(Invoke<Wry>) -> bool + Send + Sync + 'static) -> impl Fn(Invoke<Wry>) -> bool + Send + Sync + 'static {
    let essai = essai();
    move |i| {
        if essai && !i.message.headers().contains_key(DU_BANC) {
            let args = if let InvokeBody::Json(v) = i.message.payload() { v.clone() } else { Value::Null };
            DEMANDES.lock().unwrap().entry(i.message.webview_ref().label().into()).or_default().push(json!({"commande": i.message.command(), "args": args}));
        }
        suite(i)
    }
}

/// The bench, as a plugin of the app. `neuf`: go back to the starting state, and tell the pages again.
pub fn banc(neuf: impl Fn(&AppHandle) + Send + Sync + 'static) -> TauriPlugin<Wry> {
    let neuf = Arc::new(neuf);
    tauri::plugin::Builder::new("duppel")
        .setup(|app, _| {
            if essai() {
                // A page that shows its window or takes focus by itself (`getCurrentWindow().show()`) asks in vain during the
                // test: its promise is rejected, and the window stays hidden. The core is not held back.
                app.add_capability(tauri::ipc::CapabilityBuilder::new(DU_BANC).windows(["*"]).webviews(["*"])
                    .permission("core:window:deny-show").permission("core:window:deny-set-focus").permission("core:window:deny-unminimize")
                    .permission("core:webview:deny-set-webview-focus"))?;
                poste::preparer(app)?;
            }
            Ok(())
        })
        .on_event(move |app, e| {
            if let (tauri::RunEvent::Ready, true) = (e, essai()) {
                let (app, neuf) = (app.clone(), neuf.clone());
                dire("pret", None);
                std::thread::spawn(move || {
                    for (n, l) in std::io::stdin().lock().lines().map_while(Result::ok).enumerate() {
                        // One command after another: the next is read only once this one is finished.
                        let (fini, attendre) = mpsc::channel();
                        let (a, neuf) = (app.clone(), neuf.clone());
                        let _ = app.run_on_main_thread(move || obeir(&a, &l, &*neuf, Box::new({
                            let l = l.clone();
                            move || { let _ = fini.send(l); }
                        })));
                        let Ok(l) = attendre.recv() else { break };
                        let (vu, regarde) = mpsc::channel();
                        let a = app.clone();
                        let _ = app.run_on_main_thread(move || { regarder(&a, &l); let _ = vu.send(()); });
                        let _ = regarde.recv();
                        dire(&format!("ok {}", n + 1), None);
                    }
                    // The test has gone: the hidden app doesn't outlive it.
                    std::process::exit(0);
                });
            }
        })
        .build()
}

type Fini = Box<dyn FnOnce() + Send>;

fn obeir(app: &AppHandle, l: &str, neuf: &dyn Fn(&AppHandle), fini: Fini) {
    let (ordre, reste) = l.split_once(' ').unwrap_or((l, ""));
    match ordre {
        "message" => return message(app, serde_json::from_str(reste).unwrap_or_default(), fini),
        "neuf" => neuf(app),
        "fenetre" => {
            let (visibles, devant) = poste::ecran(app);
            let mut d = principale(app).map(|w| poste::mesures(&w)).unwrap_or(json!({}));
            d["visibles"] = visibles.into();
            d["devant"] = devant.into();
            d["vues"] = VUES.lock().unwrap().iter().map(|(f, o)| format!("{f}, after “{o}”")).collect();
            dire("fenetre", Some(d));
        }
        "interface" => if let Some(w) = principale(app) {
            let demandes = demandes(w.label());
            let adresse = adresse(&w);
            return texte(&w, move |t| { dire("interface", Some(json!({"adresse": adresse, "messages": demandes, "texte": t, "emboitees": 0, "cadres": []}))); fini() });
        },
        "apart" => {
            let p = principale(app).map(|w| w.label().to_owned());
            let l = app.webview_windows().into_iter().filter(|(n, _)| Some(n) != p.as_ref()).map(|(_, w)| w).collect();
            return a_part(l, vec![], fini);
        }
        "temoin" => {
            let t = poste::temoin();
            dire("temoin", Some(json!({"attendu": TEMOIN, "texte": t, "etat": if t.is_empty() { "en chargement" } else { "loaded" }})));
        }
        _ => eprintln!("unknown command: {ordre}"),
    }
    fini()
}

/// The request comes in through the Tauri function that receives the pages' requests: same commands, same arguments, same permissions.
fn message(app: &AppHandle, m: Value, fini: Fini) {
    let (num, Some(w)) = (m["num"].clone(), principale(app)) else { return fini() };
    let demande = InvokeRequest {
        cmd: m["commande"].as_str().unwrap_or_default().into(),
        callback: CallbackFn(0),
        error: CallbackFn(1),
        url: w.url().unwrap_or("tauri://localhost".parse().unwrap()),
        body: InvokeBody::Json(m.get("args").cloned().unwrap_or(json!({}))),
        headers: [(DU_BANC.parse().unwrap(), "1".parse().unwrap())].into_iter().collect(),
        invoke_key: app.invoke_key().into(),
    };
    w.on_message(demande, Box::new(move |_, _, r, _, _| {
        dire("reponse", Some(match r {
            InvokeResponse::Ok(b) => json!({"num": num, "valeur": b.deserialize::<Value>().unwrap_or_default()}),
            // A Tauri error is a value: a string is the error code, anything else is kept whole.
            InvokeResponse::Err(e) => json!({"num": num, "erreur": {"code": e.0.as_str().map(String::from).unwrap_or_else(|| e.0.to_string())}}),
        }));
        fini()
    }));
}

/// The main window: "main", the name Tauri gives by default, otherwise the first.
fn principale(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window("main").or_else(|| app.webview_windows().into_iter().min_by(|a, b| a.0.cmp(&b.0)).map(|x| x.1))
}

fn demandes(fenetre: &str) -> Vec<Value> { DEMANDES.lock().unwrap().get(fenetre).cloned().unwrap_or_default() }

fn a_part(mut reste: Vec<WebviewWindow>, mut dites: Vec<Value>, fini: Fini) {
    let Some(w) = reste.pop() else {
        dites.sort_by_key(|d| d["adresse"].to_string());
        dire("apart", Some(json!({"fenetres": dites})));
        return fini();
    };
    let mut d = poste::mesures(&w);
    d["adresse"] = adresse(&w).into();
    d["messages"] = demandes(w.label()).into();
    texte(&w, move |t| { d["texte"] = t; dites.push(d); a_part(reste, dites, fini) });
}

/// A page's URL, relative to the interface as the manifest writes it: "tache.html?id=n1".
fn adresse(w: &WebviewWindow) -> String {
    w.url().map(|u| u.path().trim_start_matches('/').to_owned() + &u.query().map(|q| format!("?{q}")).unwrap_or_default()).unwrap_or_default()
}

fn texte(w: &WebviewWindow, puis: impl FnOnce(Value) + Send + 'static) { evaluer(w, "document.body ? document.body.innerText : ''", puis) }

fn evaluer(w: &WebviewWindow, js: &str, puis: impl FnOnce(Value) + Send + 'static) {
    poste::disposer(w);
    let puis: Arc<Mutex<Option<Box<dyn FnOnce(Value) + Send>>>> = Arc::new(Mutex::new(Some(Box::new(puis))));
    let rendre = |p: &Mutex<Option<Box<dyn FnOnce(Value) + Send>>>, v| { let f = p.lock().unwrap().take(); if let Some(f) = f { f(v) } };
    let (a, app) = (puis.clone(), w.app_handle().clone());
    let _ = w.eval_with_callback(js, move |r| rendre(&a, serde_json::from_str::<Value>(&r).ok().filter(Value::is_string).unwrap_or("".into())));
    std::thread::spawn(move || {
        std::thread::sleep(PAGE_MUETTE);
        let _ = app.run_on_main_thread(move || rendre(&puis, "".into()));
    });
}

/// Each visible window, named, and the command after which it appeared.
fn regarder(app: &AppHandle, ordre: &str) {
    for nom in poste::visibles(app) {
        VUES.lock().unwrap().entry(nom).or_insert_with(|| ordre.chars().take(80).collect());
    }
}

fn dire(mot: &str, d: Option<Value>) {
    let mut s = std::io::stdout().lock();
    let _ = match d { Some(d) => writeln!(s, "{mot} {d}"), None => writeln!(s, "{mot}") };
    let _ = s.flush();
}
