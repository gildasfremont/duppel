//! The macOS-specific part of the bench: the traffic lights, the Writing Tools badge, the windows seen on screen, the control page.
use super::TEMOIN;
use objc2::{msg_send, rc::Retained, runtime::{AnyClass, AnyObject, Imp, Sel}, sel, MainThreadMarker};
use objc2_app_kit::{NSApplication, NSWindow, NSWindowButton};
use objc2_foundation::NSString;
use serde_json::{json, Value};
use std::sync::OnceLock;
use tauri::{ActivationPolicy, AppHandle, WebviewWindow};

/// On the bench: no Dock icon, no menu, no focus, and no badge.
pub fn preparer(app: &AppHandle) -> tauri::Result<()> {
    sans_pastille();
    app.set_activation_policy(ActivationPolicy::Prohibited)
}

/// How many of the app's windows are visible on screen, and whether it came to the front.
pub fn ecran(_: &AppHandle) -> (usize, bool) {
    let a = NSApplication::sharedApplication(MainThreadMarker::new().unwrap());
    (a.windows().iter().filter(|w| w.isVisible()).count(), a.isActive())
}

fn ns(w: &WebviewWindow) -> Option<Retained<NSWindow>> { unsafe { Retained::retain(w.ns_window().ok()?.cast()) } }

/// The traffic lights in the interface, measured on the real window: left, top, right, bottom, from the top-left corner.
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

/// A hidden window already has its size: nothing to do.
pub fn disposer(_: &WebviewWindow) {}

/// Each visible window, named.
pub fn visibles(_: &AppHandle) -> Vec<String> {
    NSApplication::sharedApplication(MainThreadMarker::new().unwrap()).windows().iter().filter(|w| w.isVisible()).map(|w| {
        let r = w.frame();
        format!("{} “{}” {}×{} at {},{}", w.class().name().to_string_lossy(), w.title(), r.size.width, r.size.height, r.origin.x, r.origin.y)
    }).collect()
}

/// A page with nothing of the app, in a WebKit view created here: its title once loaded, otherwise nothing. Tauri plays no part,
/// and in any case never responds on an empty page (`about:blank`).
pub fn temoin() -> String {
    thread_local!(static VUE: Option<Retained<AnyObject>> = AnyClass::get(c"WKWebView").map(|c| unsafe {
        let v: Retained<AnyObject> = msg_send![c, new];
        let page = NSString::from_str(&format!("<title>{TEMOIN}</title>"));
        let _: *mut AnyObject = msg_send![&*v, loadHTMLString: &*page, baseURL: None::<&AnyObject>];
        v
    }));
    VUE.with(|v| v.as_ref().and_then(|v| unsafe { msg_send![&**v, title] }).map(|t: Retained<NSString>| t.to_string()).unwrap_or_default())
}

/// The Writing Tools badge, which WebKit attaches to a hidden window as soon as text is selected in it, which brings the window on
/// screen (see `sansPastille` in Banc.swift). On the bench, it alone is not displayed: any other window is visible and counted.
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
