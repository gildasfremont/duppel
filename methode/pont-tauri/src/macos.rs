//! La part du banc propre à macOS : les feux, la pastille des Outils d'écriture, les fenêtres vues à l'écran, la page témoin.
use super::TEMOIN;
use objc2::{msg_send, rc::Retained, runtime::{AnyClass, AnyObject, Imp, Sel}, sel, MainThreadMarker};
use objc2_app_kit::{NSApplication, NSWindow, NSWindowButton};
use objc2_foundation::NSString;
use serde_json::{json, Value};
use std::sync::OnceLock;
use tauri::{ActivationPolicy, AppHandle, WebviewWindow};

/// Au banc : ni icône dans le Dock, ni menu, ni focus, et pas de pastille.
pub fn preparer(app: &AppHandle) -> tauri::Result<()> {
    sans_pastille();
    app.set_activation_policy(ActivationPolicy::Prohibited)
}

/// Combien de fenêtres de l'app se voient à l'écran, et si elle est passée devant.
pub fn ecran(_: &AppHandle) -> (usize, bool) {
    let a = NSApplication::sharedApplication(MainThreadMarker::new().unwrap());
    (a.windows().iter().filter(|w| w.isVisible()).count(), a.isActive())
}

fn ns(w: &WebviewWindow) -> Option<Retained<NSWindow>> { unsafe { Retained::retain(w.ns_window().ok()?.cast()) } }

/// Les feux dans l'interface, mesurés sur la vraie fenêtre : gauche, haut, droite, bas, depuis le coin haut gauche.
pub fn mesures(w: &WebviewWindow) -> Value {
    let Some(w) = ns(w) else { return json!({}) };
    let t = w.contentView().map(|v| v.bounds().size).unwrap_or_default();
    let (mut g, mut b, mut d, mut h) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
    for f in [NSWindowButton::CloseButton, NSWindowButton::MiniaturizeButton, NSWindowButton::ZoomButton].into_iter().filter_map(|f| w.standardWindowButton(f)) {
        let r = f.convertRect_toView(f.bounds(), None);
        (g, b, d, h) = (g.min(r.origin.x), b.min(r.origin.y), d.max(r.origin.x + r.size.width), h.max(r.origin.y + r.size.height));
    }
    let m = w.minSize();
    json!({
        "feux": [g.floor() as i64, (t.height - h).floor() as i64, d.ceil() as i64, (t.height - b).ceil() as i64],
        "taille": [t.width as i64, t.height as i64], "tailleMin": [m.width as i64, m.height as i64],
    })
}

/// Une fenêtre cachée a déjà sa taille : rien à faire.
pub fn disposer(_: &WebviewWindow) {}

/// Chaque fenêtre visible, nommée.
pub fn visibles(_: &AppHandle) -> Vec<String> {
    NSApplication::sharedApplication(MainThreadMarker::new().unwrap()).windows().iter().filter(|w| w.isVisible()).map(|w| {
        let r = w.frame();
        format!("{} « {} » {}×{} en {},{}", w.class().name().to_string_lossy(), w.title(), r.size.width, r.size.height, r.origin.x, r.origin.y)
    }).collect()
}

/// Une page sans rien de l'application, dans une vue de WebKit créée ici : son titre une fois chargée, sinon rien. Tauri n'y est pour
/// rien, et ne répond d'ailleurs jamais sur une page vide (`about:blank`).
pub fn temoin() -> String {
    thread_local!(static VUE: Option<Retained<AnyObject>> = AnyClass::get(c"WKWebView").map(|c| unsafe {
        let v: Retained<AnyObject> = msg_send![c, new];
        let page = NSString::from_str(&format!("<title>{TEMOIN}</title>"));
        let _: *mut AnyObject = msg_send![&*v, loadHTMLString: &*page, baseURL: None::<&AnyObject>];
        v
    }));
    VUE.with(|v| v.as_ref().and_then(|v| unsafe { msg_send![&**v, title] }).map(|t: Retained<NSString>| t.to_string()).unwrap_or_default())
}

/// La pastille des Outils d'écriture, que WebKit accroche à une fenêtre cachée dès qu'un texte y est sélectionné, ce qui la fait venir
/// à l'écran (voir `sansPastille` dans Banc.swift). Au banc, elle seule ne s'affiche pas : toute autre fenêtre se voit et se compte.
fn sans_pastille() {
    static ORDER: OnceLock<Imp> = OnceLock::new();
    static ENFANT: OnceLock<Imp> = OnceLock::new();
    fn est_pastille(w: *mut AnyObject) -> bool { unsafe { w.as_ref() }.is_some_and(|w| w.class().name().to_bytes() == b"WTAffordanceWindow") }
    unsafe extern "C-unwind" fn order(moi: *mut AnyObject, s: Sel, place: isize, autre: isize) {
        if place == 0 || !est_pastille(moi) {
            let f: unsafe extern "C-unwind" fn(*mut AnyObject, Sel, isize, isize) = std::mem::transmute(*ORDER.get().unwrap());
            f(moi, s, place, autre)
        }
    }
    unsafe extern "C-unwind" fn enfant(moi: *mut AnyObject, s: Sel, w: *mut AnyObject, place: isize) {
        if !est_pastille(w) {
            let f: unsafe extern "C-unwind" fn(*mut AnyObject, Sel, *mut AnyObject, isize) = std::mem::transmute(*ENFANT.get().unwrap());
            f(moi, s, w, place)
        }
    }
    let Some(c) = AnyClass::get(c"NSWindow") else { return };
    unsafe {
        for (s, garde, neuve) in [
            (sel!(orderWindow:relativeTo:), &ORDER, std::mem::transmute::<unsafe extern "C-unwind" fn(*mut AnyObject, Sel, isize, isize), Imp>(order)),
            (sel!(addChildWindow:ordered:), &ENFANT, std::mem::transmute::<unsafe extern "C-unwind" fn(*mut AnyObject, Sel, *mut AnyObject, isize), Imp>(enfant)),
        ] {
            if let Some(m) = c.instance_method(s) {
                let _ = garde.set(m.implementation());
                m.set_implementation(neuve);
            }
        }
    }
}
