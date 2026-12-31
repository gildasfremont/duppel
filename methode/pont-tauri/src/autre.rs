//! La part du banc hors de macOS : sous Linux, avec WebKitGTK. Elle sert à vérifier le cœur sans Mac ; une app Linux n'est pas le but.
//! Une fenêtre GTK n'a pas de feux, et sa plus petite taille ne se relit pas : `mesures` le dit (`nonMesures`), sans rien inventer.
use super::TEMOIN;
use gtk::prelude::*;
use serde_json::{json, Value};
use tauri::{AppHandle, WebviewWindow};
use webkit2gtk::WebViewExt;

pub fn preparer(_: &AppHandle) -> tauri::Result<()> { Ok(()) }

/// Les fenêtres de l'app, hors de l'écran ou pas : une fenêtre hors écran (`OffscreenWindow`, la page témoin) ne s'affiche jamais.
fn fenetres() -> impl Iterator<Item = gtk::Window> {
    gtk::Window::list_toplevels().into_iter().filter_map(|w| w.downcast::<gtk::Window>().ok()).filter(|w| !w.is::<gtk::OffscreenWindow>())
}

/// Combien de fenêtres de l'app se voient à l'écran, et si l'une a pris le focus.
pub fn ecran(_: &AppHandle) -> (usize, bool) {
    (fenetres().filter(|w| w.is_visible()).count(), fenetres().any(|w| w.is_active()))
}

pub fn mesures(w: &WebviewWindow) -> Value {
    let (Ok(t), Ok(e)) = (w.inner_size(), w.scale_factor()) else { return json!({}) };
    let t = t.to_logical::<f64>(e);
    json!({"taille": [t.width as i64, t.height as i64], "nonMesures": ["feux", "tailleMin"]})
}

/// Chaque fenêtre visible, nommée.
pub fn visibles(_: &AppHandle) -> Vec<String> {
    fenetres().filter(|w| w.is_visible()).map(|w| {
        let (l, h) = w.size();
        let (x, y) = w.position();
        format!("{} « {} » {l}×{h} en {x},{y}", gtk::glib::prelude::ObjectExt::type_(&w).name(), w.title().unwrap_or_default())
    }).collect()
}

/// Une page sans rien de l'application, dans une vue de WebKitGTK créée ici, dans une fenêtre hors de l'écran : son titre une fois
/// chargée, sinon rien.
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

/// Une fenêtre GTK cachée ne donne pas de taille à sa page : wry y cache aussi la vue web, que GTK ne dispose plus. Sa page n'a alors
/// ni largeur ni hauteur, et ne montre presque rien. On montre la vue, et ce qui la porte, dans sa fenêtre, qui reste cachée (rien ne vient à l'écran), et on
/// donne à la fenêtre sa taille. Sur macOS, une fenêtre cachée a déjà la sienne.
pub fn disposer(w: &WebviewWindow) {
    let (Ok(g), Ok(t), Ok(e)) = (w.gtk_window(), w.inner_size(), w.scale_factor()) else { return };
    let t = t.to_logical::<i32>(e);
    // Tout ce que la fenêtre contient : la vue web et les boîtes qui la portent.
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
