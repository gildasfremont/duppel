//! The part of the bench outside macOS: on Linux, with WebKitGTK. It is for checking the core without a Mac; a Linux app is not the goal.
//! A GTK window has no traffic lights, and its minimum size can't be read back: `mesures` says so (`nonMesures`), without making anything up.
use super::TEMOIN;
use gtk::prelude::*;
use serde_json::{json, Value};
use tauri::{AppHandle, WebviewWindow};
use webkit2gtk::WebViewExt;

pub fn preparer(_: &AppHandle) -> tauri::Result<()> { Ok(()) }

/// The app's windows, off screen or not: an off-screen window (`OffscreenWindow`, the control page) is never displayed.
fn fenetres() -> impl Iterator<Item = gtk::Window> {
    gtk::Window::list_toplevels().into_iter().filter_map(|w| w.downcast::<gtk::Window>().ok()).filter(|w| !w.is::<gtk::OffscreenWindow>())
}

/// How many of the app's windows are visible on screen, and whether one has taken focus.
pub fn ecran(_: &AppHandle) -> (usize, bool) {
    (fenetres().filter(|w| w.is_visible()).count(), fenetres().any(|w| w.is_active()))
}

pub fn mesures(w: &WebviewWindow) -> Value {
    let (Ok(t), Ok(e)) = (w.inner_size(), w.scale_factor()) else { return json!({}) };
    let t = t.to_logical::<f64>(e);
    json!({"taille": [t.width as i64, t.height as i64], "nonMesures": ["feux", "tailleMin"]})
}

/// Each visible window, named.
pub fn visibles(_: &AppHandle) -> Vec<String> {
    fenetres().filter(|w| w.is_visible()).map(|w| {
        let (l, h) = w.size();
        let (x, y) = w.position();
        format!("{} “{}” {l}×{h} at {x},{y}", gtk::glib::prelude::ObjectExt::type_(&w).name(), w.title().unwrap_or_default())
    }).collect()
}

/// A page with nothing of the app, in a WebKitGTK view created here, in an off-screen window: its title once loaded,
/// otherwise nothing.
pub fn temoin() -> String {
    thread_local!(static VUE: webkit2gtk::WebView = {
        let v = webkit2gtk::WebView::new();
        let hors = gtk::OffscreenWindow::new();
        hors.add(&v);
        hors.show_all();
        v.load_html(&format!("<title>{TEMOIN}</title>"), None);
        v
    });
    VUE.with(|v| v.title().map(|t| t.to_string()).unwrap_or_default())
}

/// A hidden GTK window gives its page no size: wry also hides the web view there, which GTK then no longer lays out. Its page then
/// has neither width nor height, and shows almost nothing. So the view, and what holds it, is shown inside its window, which stays
/// hidden (nothing comes on screen), and the window is given its size. On macOS, a hidden window already has its own.
pub fn disposer(w: &WebviewWindow) {
    let (Ok(g), Ok(t), Ok(e)) = (w.gtk_window(), w.inner_size(), w.scale_factor()) else { return };
    let t = t.to_logical::<i32>(e);
    // Everything the window contains: the web view and the boxes that hold it.
    fn dedans(w: &gtk::Widget, l: &mut Vec<gtk::Widget>) {
        if let Some(c) = w.downcast_ref::<gtk::Container>() { c.children().iter().for_each(|x| { l.push(x.clone()); dedans(x, l) }) }
    }
    let mut l = vec![];
    dedans(g.upcast_ref(), &mut l);
    if l.iter().all(|v| v.is_visible()) && g.allocated_width() == t.width && g.allocated_height() == t.height { return }
    for v in &l { v.show() }
    g.realize();
    g.size_allocate(&gtk::Allocation::new(0, 0, t.width, t.height));
}
