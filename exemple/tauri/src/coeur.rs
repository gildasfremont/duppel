//! Le cœur de l'app, le même que celui en Swift (exemple/Sources/Coeur/Taches.swift) : des listes, des tâches, l'endroit où l'on se
//! trouve. Tout tient en mémoire, rien ne s'écrit sur le disque. Il ne sait rien de l'interface, ni de Tauri.
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use time::{format_description::well_known::Rfc3339, OffsetDateTime};

/// Un refus prévu par le contrat : son code, et rien de plus.
pub type Fait<T = ()> = Result<T, String>;
fn refus<T>(code: &str) -> Fait<T> { Err(code.into()) }

#[derive(Clone, Serialize, Deserialize)]
pub struct Liste { id: String, nom: String }

#[derive(Clone, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Tache {
    id: String,
    titre: String,
    liste: String,
    note: Option<String>,
    echeance: Option<String>,
    priorite: Option<String>,
    faite_le: Option<String>,
}

#[derive(Clone, Deserialize)]
pub struct Donnees { listes: Vec<Liste>, taches: Vec<Tache> }

impl Default for Donnees {
    fn default() -> Self { Donnees { listes: vec![Liste { id: "l1".into(), nom: "À faire".into() }], taches: vec![] } }
}

/// Un endroit de l'app, tel que l'historique le retient.
#[derive(Clone, PartialEq)]
struct Endroit { vue: &'static str, liste: Option<String> }

pub struct Taches {
    depart: Donnees,
    /// L'heure figée d'un essai ; sans elle, celle du système.
    heure: Option<OffsetDateTime>,
    d: Donnees,
    ici: Endroit,
    avant: Vec<Endroit>,
    apres: Vec<Endroit>,
    mois: String,
    recherche: String,
    ouverte: Option<String>,
    prochain: u32,
    modale: Option<Value>,
    a_supprimer: Option<String>,
    supprimee: Option<(Tache, usize)>,
    a_part: Vec<String>,
    pub plein_ecran: bool,
}

/// Les objets qui se suivent : chacun est redit quand il change.
pub const SUIVIS: [&str; 12] = ["ecran", "historique", "listes", "taches", "ouverte", "a_part", "recherche", "modale", "confirmation", "supprimee", "fenetre", "semaine"];

impl Taches {
    pub fn new(depart: Donnees, heure: Option<OffsetDateTime>) -> Self {
        let mut t = Taches {
            d: depart.clone(), depart, heure, ici: Endroit { vue: "liste", liste: None }, avant: vec![], apres: vec![], mois: String::new(), recherche: String::new(),
            ouverte: None, prochain: 1, modale: None, a_supprimer: None, supprimee: None, a_part: vec![], plein_ecran: false,
        };
        t.remettre_a_neuf();
        t
    }

    pub fn remettre_a_neuf(&mut self) {
        self.d = self.depart.clone();
        self.ici = Endroit { vue: "liste", liste: self.d.listes.first().map(|l| l.id.clone()) };
        self.avant.clear();
        self.apres.clear();
        self.mois = self.maintenant()[..7].into();
        self.recherche.clear();
        self.prochain = 1;
        (self.ouverte, self.modale, self.a_supprimer, self.supprimee) = (None, None, None, None);
        self.a_part.clear();
    }

    fn maintenant(&self) -> String {
        self.heure.unwrap_or_else(OffsetDateTime::now_utc).replace_nanosecond(0).unwrap().format(&Rfc3339).unwrap()
    }

    // Les objets

    pub fn lire(&self, objet: &str) -> Value {
        match objet {
            "ecran" => json!({"vue": self.ici.vue, "liste": self.ici.liste, "mois": self.mois}),
            "historique" => json!({"retour": !self.avant.is_empty(), "avance": !self.apres.is_empty()}),
            "listes" => json!(self.d.listes),
            "taches" => self.d.taches.iter().map(|t| json!({
                "id": t.id, "titre": t.titre, "liste": t.liste, "note": t.note.as_deref().unwrap_or(""),
                "priorite": t.priorite.as_deref().unwrap_or("normale"), "echeance": t.echeance, "faiteLe": t.faite_le,
            })).collect(),
            "ouverte" => self.ouverte.as_ref().map_or(Value::Null, |id| json!({"id": id})),
            "a_part" => self.a_part.iter().map(|id| json!({"id": id})).collect(),
            "recherche" => json!({"texte": self.recherche}),
            "modale" => self.modale.clone().unwrap_or(Value::Null),
            "confirmation" => self.a_supprimer.as_ref().map_or(Value::Null, |id| json!({"id": id})),
            "supprimee" => self.supprimee.as_ref().map_or(Value::Null, |(t, _)| json!({"titre": t.titre})),
            "fenetre" => json!({"pleinEcran": self.plein_ecran}),
            // Le premier jour de la semaine, réglé dans macOS : 1 pour dimanche, 2 pour lundi.
            "semaine" => json!({"premierJour": premier_jour()}),
            _ => Value::Null,
        }
    }

    pub fn feries(annee: i32) -> Value {
        json!({"annee": annee, "jours": [
            {"date": format!("{annee}-01-01"), "nom": "Jour de l'an"},
            {"date": format!("{annee}-05-01"), "nom": "Fête du Travail"},
            {"date": format!("{annee}-12-25"), "nom": "Noël"},
        ]})
    }

    // Les actions

    fn rang(&self, id: &str) -> Fait<usize> { self.d.taches.iter().position(|t| t.id == id).ok_or("introuvable".into()) }

    fn liste(&self, id: Option<String>) -> Fait<String> {
        id.filter(|l| self.d.listes.iter().any(|x| x.id == *l)).ok_or("introuvable".into())
    }

    fn texte(t: &str) -> Fait<String> { if t.trim().is_empty() { refus("invalide") } else { Ok(t.trim().into()) } }

    /// Changer d'endroit ; rend celui qu'on quitte.
    fn aller(&mut self, e: Endroit) -> Endroit {
        self.recherche.clear();
        self.ouverte = None;
        std::mem::replace(&mut self.ici, e)
    }

    fn visiter(&mut self, e: Endroit) {
        let quitte = self.aller(e);
        self.avant.push(quitte);
        self.apres.clear();
    }

    pub fn ecran_aller(&mut self, vue: &str, liste: Option<String>) -> Fait {
        let e = match vue {
            "liste" => Endroit { vue: "liste", liste: Some(self.liste(liste)?) },
            "calendrier" => Endroit { vue: "calendrier", liste: None },
            _ => return refus("invalide"),
        };
        if e != self.ici { self.visiter(e) }
        Ok(())
    }

    pub fn ecran_mois(&mut self, mois: String) -> Fait {
        let bon = mois.split_once('-').is_some_and(|(a, m)| {
            a.len() == 4 && m.len() == 2 && (a.to_owned() + m).bytes().all(|c| c.is_ascii_digit()) && (1..=12).contains(&m.parse().unwrap_or(0))
        });
        if !bon { return refus("invalide") }
        self.mois = mois;
        Ok(())
    }

    pub fn historique_reculer(&mut self) -> Fait {
        let e = self.avant.pop().ok_or("rien")?;
        let quitte = self.aller(e);
        self.apres.push(quitte);
        Ok(())
    }

    pub fn historique_avancer(&mut self) -> Fait {
        let e = self.apres.pop().ok_or("rien")?;
        let quitte = self.aller(e);
        self.avant.push(quitte);
        Ok(())
    }

    pub fn recherche_ecrire(&mut self, texte: String) -> Fait { self.recherche = texte; Ok(()) }

    pub fn tache_ouvrir(&mut self, id: String) -> Fait { self.rang(&id)?; self.ouverte = Some(id); Ok(()) }

    pub fn tache_fermer(&mut self) -> Fait { self.ouverte = None; Ok(()) }

    /// Rend vrai quand elle l'était déjà : rien ne change au cœur, sa fenêtre revient devant.
    pub fn tache_ouvrir_a_part(&mut self, id: String) -> Fait<bool> {
        self.rang(&id)?;
        let deja = self.a_part.contains(&id);
        if !deja { self.a_part.push(id) }
        Ok(deja)
    }

    pub fn tache_fermer_a_part(&mut self, id: String) -> Fait {
        let i = self.a_part.iter().position(|x| *x == id).ok_or("introuvable")?;
        self.a_part.remove(i);
        Ok(())
    }

    pub fn tache_cocher(&mut self, id: String) -> Fait {
        let i = self.rang(&id)?;
        self.d.taches[i].faite_le = if self.d.taches[i].faite_le.is_none() { Some(self.maintenant()) } else { None };
        Ok(())
    }

    pub fn tache_deplacer(&mut self, id: String, liste: String) -> Fait {
        let i = self.rang(&id)?;
        self.d.taches[i].liste = self.liste(Some(liste))?;
        Ok(())
    }

    pub fn tache_prioriser(&mut self, id: String, priorite: String) -> Fait {
        let i = self.rang(&id)?;
        if !["basse", "normale", "haute"].contains(&priorite.as_str()) { return refus("invalide") }
        self.d.taches[i].priorite = Some(priorite);
        Ok(())
    }

    pub fn modale_ouvrir(&mut self, genre: &str, id: Option<String>) -> Fait {
        self.modale = Some(match genre {
            "tache" => {
                if let Some(id) = &id { self.rang(id)?; }
                json!({"genre": "tache", "id": id})
            }
            "liste" => json!({"genre": "liste", "id": null}),
            _ => return refus("invalide"),
        });
        Ok(())
    }

    pub fn modale_fermer(&mut self) -> Fait { self.modale = None; Ok(()) }

    pub fn tache_creer(&mut self, titre: String, liste: String, echeance: Option<String>) -> Fait {
        let t = Tache { titre: Self::texte(&titre)?, liste: self.liste(Some(liste))?, id: format!("n{}", self.prochain), note: None, echeance, priorite: None, faite_le: None };
        self.d.taches.push(t);
        self.prochain += 1;
        self.modale_fermer()
    }

    pub fn tache_modifier(&mut self, id: String, titre: String, liste: String, note: Option<String>, echeance: Option<String>) -> Fait {
        let (i, titre, liste) = (self.rang(&id)?, Self::texte(&titre)?, self.liste(Some(liste))?);
        let t = &mut self.d.taches[i];
        (t.titre, t.liste, t.note, t.echeance) = (titre, liste, note, echeance);
        self.modale_fermer()
    }

    pub fn liste_creer(&mut self, nom: String) -> Fait {
        let l = Liste { nom: Self::texte(&nom)?, id: format!("n{}", self.prochain) };
        self.prochain += 1;
        self.visiter(Endroit { vue: "liste", liste: Some(l.id.clone()) });
        self.d.listes.push(l);
        self.modale_fermer()
    }

    pub fn confirmation_ouvrir(&mut self, id: String) -> Fait { self.rang(&id)?; self.a_supprimer = Some(id); Ok(()) }

    pub fn confirmation_fermer(&mut self) -> Fait { self.a_supprimer = None; Ok(()) }

    pub fn tache_supprimer(&mut self, id: String) -> Fait {
        let i = self.rang(&id)?;
        self.supprimee = Some((self.d.taches.remove(i), i));
        self.a_supprimer = None;
        if self.ouverte.as_ref() == Some(&id) { self.ouverte = None }
        // Sa fenêtre part avec elle.
        self.a_part.retain(|x| *x != id);
        self.modale_fermer()
    }

    pub fn suppression_annuler(&mut self) -> Fait {
        let (t, i) = self.supprimee.take().ok_or("rien")?;
        self.d.taches.insert(i.min(self.d.taches.len()), t);
        Ok(())
    }

    pub fn suppression_oublier(&mut self) -> Fait { self.supprimee = None; Ok(()) }
}

/// Le premier jour de la semaine, réglage du système : 1 pour dimanche, 2 pour lundi. Hors de macOS, lundi, comme le veut l'ISO 8601 :
/// l'objet est ambiant, un essai ne le juge pas.
#[cfg(target_os = "macos")]
fn premier_jour() -> usize { objc2_foundation::NSCalendar::currentCalendar().firstWeekday() }
#[cfg(not(target_os = "macos"))]
fn premier_jour() -> usize { 2 }
