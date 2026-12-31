import AppKit
import Foundation
import Pont

struct Liste: Codable {
    var id: String
    var nom: String
}

struct Tache: Codable {
    var id: String
    var titre: String
    var liste: String
    var note: String?
    var echeance: String?
    var priorite: String?
    var faiteLe: String?
}

struct Donnees: Codable {
    var listes: [Liste]
    var taches: [Tache]
}

/// Le cœur de l'app : des listes, des tâches, l'endroit où l'on se trouve. Tout tient en mémoire, rien ne s'écrit sur le disque.
/// Il ne sait rien de l'interface.
@MainActor public final class Taches: Coeur {
    /// Un endroit de l'app, tel que l'historique le retient.
    private struct Endroit: Equatable {
        var vue = "liste", liste: String?
    }
    private let depart: Donnees, maintenant: () -> Date
    private var d: Donnees
    private var ici = Endroit(), avant: [Endroit] = [], apres: [Endroit] = []
    private var mois = "", recherche = "", ouverte: String?, prochain = 1
    private var modale: [String: Any]?, aSupprimer: String?, supprimee: (tache: Tache, rang: Int)?
    /// Les tâches ouvertes à part, chacune dans sa fenêtre, dans l'ordre où elles se sont ouvertes.
    private var aPart: [String] = []
    /// Une tâche déjà ouverte à part se redemande : rien ne change au cœur, sa fenêtre revient devant.
    public var revenir: (String) -> Void = { _ in }
    public var pleinEcran = false

    public init(donnees: URL?, maintenant: @escaping () -> Date = Date.init) {
        depart = donnees.flatMap { try? Data(contentsOf: $0) }.flatMap { try? JSONDecoder().decode(Donnees.self, from: $0) }
            ?? Donnees(listes: [Liste(id: "l1", nom: "À faire")], taches: [])
        self.maintenant = maintenant
        d = depart
        remettreANeuf()
    }

    public func remettreANeuf() {
        d = depart
        (ici, avant, apres) = (Endroit(vue: "liste", liste: d.listes.first?.id), [], [])
        (mois, recherche, ouverte, prochain) = (String(ISO8601DateFormatter().string(from: maintenant()).prefix(7)), "", nil, 1)
        (modale, aSupprimer, supprimee, aPart) = (nil, nil, nil, [])
    }

    // MARK: Les objets

    public func lire(_ objet: String, _ params: [String: Any]) throws -> Any {
        switch objet {
        case "ecran": return ["vue": ici.vue, "liste": (ici.liste as Any?) ?? NSNull(), "mois": mois]
        case "historique": return ["retour": !avant.isEmpty, "avance": !apres.isEmpty]
        case "listes": return d.listes.map { ["id": $0.id, "nom": $0.nom] }
        case "taches": return d.taches.map(json)
        case "ouverte": return ouverte.map { ["id": $0] } ?? NSNull()
        case "aPart": return aPart.map { ["id": $0] }
        case "recherche": return ["texte": recherche]
        case "modale": return modale ?? NSNull()
        case "confirmation": return aSupprimer.map { ["id": $0] } ?? NSNull()
        case "supprimee": return supprimee.map { ["titre": $0.tache.titre] } ?? NSNull()
        case "fenetre": return ["pleinEcran": pleinEcran]
        // Le premier jour de la semaine, réglé dans macOS : 1 pour dimanche, 2 pour lundi.
        case "semaine": return ["premierJour": Calendar.current.firstWeekday]
        case "feries":
            guard let a = params["annee"] as? Int else { throw Refus("invalide") }
            return ["annee": a, "jours": [["date": "\(a)-01-01", "nom": "Jour de l'an"], ["date": "\(a)-05-01", "nom": "Fête du Travail"], ["date": "\(a)-12-25", "nom": "Noël"]]]
        default: throw Refus("inconnu")
        }
    }

    private func json(_ t: Tache) -> [String: Any] {
        ["id": t.id, "titre": t.titre, "liste": t.liste, "note": t.note ?? "", "priorite": t.priorite ?? "normale",
         "echeance": (t.echeance as Any?) ?? NSNull(), "faiteLe": (t.faiteLe as Any?) ?? NSNull()]
    }

    // MARK: Les actions

    public func faire(_ action: String, _ args: [String: Any]) throws {
        let id = args["id"] as? String
        func rang() throws -> Int {
            guard let i = d.taches.firstIndex(where: { $0.id == id }) else { throw Refus("introuvable") }
            return i
        }
        func texte(_ nom: String) throws -> String {
            let t = (args[nom] as? String ?? "").trimmingCharacters(in: .whitespaces)
            guard !t.isEmpty else { throw Refus("invalide") }
            return t
        }
        func liste() throws -> String {
            guard let l = args["liste"] as? String, d.listes.contains(where: { $0.id == l }) else { throw Refus("introuvable") }
            return l
        }
        switch action {
        case "ecran.aller":
            var e = Endroit()
            switch args["vue"] as? String {
            case "liste": e = Endroit(vue: "liste", liste: try liste())
            case "calendrier": e = Endroit(vue: "calendrier", liste: nil)
            default: throw Refus("invalide")
            }
            guard e != ici else { return }
            avant.append(ici)
            apres = []
            aller(e)
        case "ecran.mois":
            guard let m = args["mois"] as? String, m.range(of: #"^\d{4}-(0[1-9]|1[0-2])$"#, options: .regularExpression) != nil else { throw Refus("invalide") }
            mois = m
        case "historique.reculer":
            guard let e = avant.popLast() else { throw Refus("rien") }
            apres.append(ici)
            aller(e)
        case "historique.avancer":
            guard let e = apres.popLast() else { throw Refus("rien") }
            avant.append(ici)
            aller(e)
        case "recherche.ecrire":
            recherche = args["texte"] as? String ?? ""
        case "tache.ouvrir":
            ouverte = d.taches[try rang()].id
        case "tache.fermer":
            ouverte = nil
        case "tache.ouvrirAPart":
            let t = d.taches[try rang()].id
            if aPart.contains(t) { revenir(t) } else { aPart.append(t) }
        case "tache.fermerAPart":
            guard let i = aPart.firstIndex(where: { $0 == id }) else { throw Refus("introuvable") }
            aPart.remove(at: i)
        case "tache.cocher":
            let i = try rang()
            d.taches[i].faiteLe = d.taches[i].faiteLe == nil ? ISO8601DateFormatter().string(from: maintenant()) : nil
        case "tache.deplacer":
            let i = try rang()
            d.taches[i].liste = try liste()
        case "tache.prioriser":
            let i = try rang()
            guard let p = args["priorite"] as? String, ["basse", "normale", "haute"].contains(p) else { throw Refus("invalide") }
            d.taches[i].priorite = p
        case "modale.ouvrir":
            switch args["genre"] as? String {
            case "tache": modale = ["genre": "tache", "id": id == nil ? NSNull() as Any : d.taches[try rang()].id]
            case "liste": modale = ["genre": "liste", "id": NSNull()]
            default: throw Refus("invalide")
            }
        case "modale.fermer":
            modale = nil
        case "tache.creer":
            let t = Tache(id: "n\(prochain)", titre: try texte("titre"), liste: try liste(), echeance: args["echeance"] as? String)
            d.taches.append(t)
            prochain += 1
            modale = nil
        case "tache.modifier":
            let i = try rang(), titre = try texte("titre"), l = try liste()
            d.taches[i].titre = titre
            d.taches[i].liste = l
            d.taches[i].note = args["note"] as? String
            d.taches[i].echeance = args["echeance"] as? String
            modale = nil
        case "liste.creer":
            let l = Liste(id: "n\(prochain)", nom: try texte("nom"))
            d.listes.append(l)
            prochain += 1
            modale = nil
            avant.append(ici)
            apres = []
            aller(Endroit(vue: "liste", liste: l.id))
        case "confirmation.ouvrir":
            aSupprimer = d.taches[try rang()].id
        case "confirmation.fermer":
            aSupprimer = nil
        case "tache.supprimer":
            let i = try rang()
            supprimee = (d.taches.remove(at: i), i)
            (aSupprimer, modale) = (nil, nil)
            if ouverte == id { ouverte = nil }
            // Sa fenêtre part avec elle.
            aPart.removeAll { $0 == id }
        case "suppression.annuler":
            guard let s = supprimee else { throw Refus("rien") }
            d.taches.insert(s.tache, at: min(s.rang, d.taches.count))
            supprimee = nil
        case "suppression.oublier":
            supprimee = nil
        case "aide.ouvrir":
            // Le navigateur passe devant : cette action prend l'écran, aucun essai ne la joue.
            NSWorkspace.shared.open(URL(string: "https://example.com/aide")!)
        default: throw Refus("inconnu")
        }
    }

    private func aller(_ e: Endroit) { (ici, recherche, ouverte) = (e, "", nil) }
}
