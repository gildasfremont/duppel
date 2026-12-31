//! L'app d'exemple faite avec Tauri : la même interface et le même contrat que celle en Swift, un cœur en Rust.
//!
//!     taches-tauri [--donnees <taches.json>]                             l'application
//!     taches-tauri --banc --donnees <taches.json> --heure <ISO 8601>     cachée, sur des données fictives, à une heure figée
//!
//! Une commande par objet et par action, comme dans une app Tauri ordinaire. Un objet qui change part à toutes les fenêtres, dans un
//! événement à son nom.
mod coeur;

use coeur::{Donnees, Fait, Taches, SUIVIS};
use serde_json::Value;
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State, WebviewUrl, WebviewWindowBuilder, WindowEvent};

type Coeur<'a> = State<'a, Mutex<Taches>>;

/// Jouer une action, puis redire ce qu'elle a changé. Une action refusée ne change rien.
fn agir<T>(app: &AppHandle, action: impl FnOnce(&mut Taches) -> T) -> T {
    let etat = app.state::<Mutex<Taches>>();
    let (rendu, changes) = {
        let mut t = etat.lock().unwrap();
        let avant = SUIVIS.map(|o| t.lire(o));
        let rendu = action(&mut t);
        (rendu, SUIVIS.into_iter().zip(avant).filter_map(|(o, a)| Some((o, t.lire(o))).filter(|x| x.1 != a)).collect::<Vec<_>>())
    };
    for (objet, valeur) in changes {
        if objet == "a_part" { accorder(app, &valeur) }
        let _ = app.emit(objet, valeur);
    }
    rendu
}

/// Les fenêtres à part suivent le cœur, et ne décident de rien : une tâche supprimée quitte la liste, donc sa fenêtre se ferme.
fn accorder(app: &AppHandle, a_part: &Value) {
    let voulues: Vec<String> = a_part.as_array().into_iter().flatten().filter_map(|x| Some(format!("tache-{}", x["id"].as_str()?))).collect();
    for (nom, w) in app.webview_windows() {
        if nom.starts_with("tache-") && !voulues.contains(&nom) { let _ = w.destroy(); }
    }
    for nom in voulues.iter().filter(|n| app.get_webview_window(n).is_none()) {
        let id = nom["tache-".len()..].to_owned();
        let w = WebviewWindowBuilder::new(app, nom, WebviewUrl::App(format!("tauri/interface/tache.html?id={id}").into()))
            .title("Tâche").inner_size(400.0, 440.0).min_inner_size(300.0, 300.0)
            .visible(!duppel::essai()).focused(!duppel::essai());
        let w = sans_titre(w).build();
        let Ok(w) = w else { continue };
        // Fermée par la personne : le cœur l'apprend, et la liste suit.
        let app = app.clone();
        w.on_window_event(move |e| if let WindowEvent::CloseRequested { .. } = e { let _ = agir(&app, |t| t.tache_fermer_a_part(id.clone())); });
    }
}

/// Sur macOS, l'interface passe sous la barre de titre, les feux par-dessus. Ailleurs, la fenêtre garde son cadre.
fn sans_titre<'a, M: Manager<tauri::Wry>>(w: WebviewWindowBuilder<'a, tauri::Wry, M>) -> WebviewWindowBuilder<'a, tauri::Wry, M> {
    #[cfg(target_os = "macos")]
    let w = w.title_bar_style(tauri::TitleBarStyle::Overlay).hidden_title(true);
    w
}

macro_rules! objets { ($($nom:ident)*) => { $(#[tauri::command] fn $nom(c: Coeur) -> Value { c.lock().unwrap().lire(stringify!($nom)) })* } }
objets!(ecran historique listes taches ouverte a_part recherche modale confirmation supprimee fenetre semaine);

#[tauri::command]
fn feries(annee: i32) -> Value { Taches::feries(annee) }

macro_rules! actions {
    ($($nom:ident($($a:ident: $t:ty),*))*) => { $(#[tauri::command] fn $nom(app: AppHandle $(, $a: $t)*) -> Fait { agir(&app, |t| t.$nom($($a),*)) })* }
}
actions! {
    ecran_mois(mois: String)
    historique_reculer()
    historique_avancer()
    recherche_ecrire(texte: String)
    tache_ouvrir(id: String)
    tache_fermer()
    tache_fermer_a_part(id: String)
    tache_cocher(id: String)
    tache_deplacer(id: String, liste: String)
    tache_prioriser(id: String, priorite: String)
    modale_fermer()
    tache_creer(titre: String, liste: String, echeance: Option<String>)
    tache_modifier(id: String, titre: String, liste: String, note: Option<String>, echeance: Option<String>)
    liste_creer(nom: String)
    confirmation_ouvrir(id: String)
    confirmation_fermer()
    tache_supprimer(id: String)
    suppression_annuler()
    suppression_oublier()
}

#[tauri::command]
fn ecran_aller(app: AppHandle, vue: String, liste: Option<String>) -> Fait { agir(&app, |t| t.ecran_aller(&vue, liste)) }

#[tauri::command]
fn modale_ouvrir(app: AppHandle, genre: String, id: Option<String>) -> Fait { agir(&app, |t| t.modale_ouvrir(&genre, id)) }

#[tauri::command]
fn tache_ouvrir_a_part(app: AppHandle, id: String) -> Fait {
    if agir(&app, |t| t.tache_ouvrir_a_part(id.clone()))? && !duppel::essai() {
        if let Some(w) = app.get_webview_window(&format!("tache-{id}")) { let _ = w.set_focus(); }
    }
    Ok(())
}

/// Le navigateur passe devant : cette action prend l'écran, aucun essai ne la joue.
#[tauri::command]
fn aide_ouvrir() -> Fait { std::process::Command::new("open").arg("https://example.com/aide").spawn().map(|_| ()).map_err(|_| "panne".into()) }

fn option(nom: &str) -> Option<String> {
    let mut a = std::env::args().skip_while(|x| x != nom);
    a.next().and(a.next())
}

fn main() {
    let donnees = option("--donnees").map(|f| serde_json::from_str::<Donnees>(&std::fs::read_to_string(f).expect("--donnees")).expect("--donnees"));
    let heure = option("--heure").map(|h| time::OffsetDateTime::parse(&h, &time::format_description::well_known::Rfc3339).expect("--heure"));
    if duppel::essai() && (donnees.is_none() || heure.is_none()) {
        eprintln!("--banc demande --donnees et --heure");
        std::process::exit(64);
    }
    tauri::Builder::default()
        .manage(Mutex::new(Taches::new(donnees.unwrap_or_default(), heure)))
        .plugin(duppel::banc(|app| agir(app, Taches::remettre_a_neuf)))
        .invoke_handler(duppel::noter(tauri::generate_handler![
            ecran, historique, listes, taches, ouverte, a_part, recherche, modale, confirmation, supprimee, fenetre, semaine, feries,
            ecran_aller, ecran_mois, historique_reculer, historique_avancer, recherche_ecrire, tache_ouvrir, tache_fermer, tache_ouvrir_a_part,
            tache_fermer_a_part, tache_cocher, tache_deplacer, tache_prioriser, modale_ouvrir, modale_fermer, tache_creer, tache_modifier, liste_creer,
            confirmation_ouvrir, confirmation_fermer, tache_supprimer, suppression_annuler, suppression_oublier, aide_ouvrir
        ]))
        .setup(|app| {
            let w = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("tauri/interface/index.html".into()))
                .title("Tâches").inner_size(1080.0, 700.0).min_inner_size(620.0, 440.0)
                .visible(!duppel::essai()).focused(!duppel::essai());
            let w = sans_titre(w).build()?;
            let (app, fenetre) = (app.handle().clone(), w.clone());
            w.on_window_event(move |e| if let WindowEvent::Resized(_) = e {
                let plein = fenetre.is_fullscreen().unwrap_or(false);
                agir(&app, |t| t.plein_ecran = plein);
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("l'app n'a pas pu s'ouvrir");
}
