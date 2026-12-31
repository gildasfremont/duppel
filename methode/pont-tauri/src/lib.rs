//! Le banc : l'application se laisse interroger ligne par ligne, sans rien montrer, comme `Banc.swift` pour un cœur en Swift. Lancée
//! avec `--banc`, elle n'a ni icône dans le Dock, ni menu, ni focus ; à elle de créer ses fenêtres cachées quand `essai()` est vrai.
//! Sans `--banc`, rien d'ici n'agit.
//!
//!     message <json>   {commande, args, num} : comme si l'interface l'avait demandée ; la réponse sort par « reponse <json> »
//!     neuf             revenir aux données fictives de départ
//!     fenetre          la place des feux, la plus petite taille, et ce qui se voit à l'écran, ou s'y est vu (rien, attendu)
//!     interface        la fenêtre principale (« main », sinon la première) : l'adresse de sa page, ses demandes, son texte
//!     apart            les autres fenêtres, cachées elles aussi : l'adresse de leur page, leurs mesures, leur texte, leurs demandes
//!     temoin           le texte d'une page témoin, sans rien de l'application : vide, c'est le poste qui n'affiche aucune page
//!
//! Chaque ordre fini se dit par « ok <n> » : l'essai attend cet accusé, jamais un délai.
//! La part propre à macOS (les feux, la pastille, les fenêtres vues) est dans `macos.rs` ; hors de macOS, `autre.rs` fait la même chose
//! avec GTK, pour vérifier le cœur sans Mac.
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

/// Une demande du banc porte cet en-tête : elle ne compte pas parmi celles des pages.
const DU_BANC: &str = "duppel-banc";
pub(crate) const TEMOIN: &str = "témoin";
/// Une page qui ne répond pas ne bloque pas l'essai : elle passe pour vide, et l'essai redemande.
const PAGE_MUETTE: Duration = Duration::from_secs(2);

/// Ce que chaque page a demandé, par fenêtre.
static DEMANDES: Mutex<BTreeMap<String, Vec<Value>>> = Mutex::new(BTreeMap::new());
/// Les fenêtres vues à l'écran après chaque ordre, même reparties depuis : un passage bref compte aussi.
static VUES: Mutex<BTreeMap<String, String>> = Mutex::new(BTreeMap::new());

/// L'app est-elle lancée par un essai ? Ses fenêtres se créent alors cachées, sans focus.
pub fn essai() -> bool { std::env::args().any(|a| a == "--banc") }

/// À poser autour de `generate_handler![…]` : pendant un essai, ce que les pages demandent se retient.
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

/// Le banc, en extension de l'app. `neuf` : revenir à l'état de départ, et le redire aux pages.
pub fn banc(neuf: impl Fn(&AppHandle) + Send + Sync + 'static) -> TauriPlugin<Wry> {
    let neuf = Arc::new(neuf);
    tauri::plugin::Builder::new("duppel")
        .setup(|app, _| {
            if essai() {
                // Une page qui montre sa fenêtre ou prend le focus d'elle-même (`getCurrentWindow().show()`) le demande en vain
                // pendant l'essai : sa promesse est rejetée, et la fenêtre reste cachée. Le cœur, lui, n'est pas retenu.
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
                        // Un ordre après l'autre : le suivant n'est lu qu'une fois celui-ci fini.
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
                    // L'essai est parti : l'app cachée ne lui survit pas.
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
            d["vues"] = VUES.lock().unwrap().iter().map(|(f, o)| format!("{f}, après « {o} »")).collect();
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
            dire("temoin", Some(json!({"attendu": TEMOIN, "texte": t, "etat": if t.is_empty() { "en chargement" } else { "chargée" }})));
        }
        _ => eprintln!("ordre inconnu : {ordre}"),
    }
    fini()
}

/// La demande entre par la fonction de Tauri qui reçoit celles des pages : mêmes commandes, mêmes arguments, mêmes droits.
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
            // Une erreur de Tauri est une valeur : un texte est le code du refus, le reste se garde entier.
            InvokeResponse::Err(e) => json!({"num": num, "erreur": {"code": e.0.as_str().map(String::from).unwrap_or_else(|| e.0.to_string())}}),
        }));
        fini()
    }));
}

/// La fenêtre principale : « main », le nom que Tauri donne d'office, sinon la première.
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

/// L'adresse d'une page, rapportée à l'interface comme l'écrit la fiche : « tache.html?id=n1 ».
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

/// Chaque fenêtre visible, nommée, et l'ordre après lequel elle est apparue.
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
