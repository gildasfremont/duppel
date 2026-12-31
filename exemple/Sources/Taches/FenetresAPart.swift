import AppKit
import Coeur
import Pont

/// Les tâches ouvertes à part, chacune dans sa fenêtre. Le cœur dit lesquelles (`aPart`) ; les fenêtres le suivent, et ne décident
/// de rien : une tâche supprimée quitte la liste, donc sa fenêtre se ferme.
@MainActor final class FenetresAPart {
    private(set) var ouvertes: [String: Fenetre] = [:]
    private let coeur: Taches, pont: Pont, page: URL, montrer: Bool

    /// `montrer` : non au banc, où les fenêtres existent sans jamais venir à l'écran.
    init(coeur: Taches, pont: Pont, interface: URL, montrer: Bool) {
        (self.coeur, self.pont, self.page, self.montrer) = (coeur, pont, interface.appendingPathComponent("tache.html"), montrer)
        let avant = pont.change
        pont.change = { avant(); self.accorder() }
        coeur.revenir = { [weak self] id in if montrer { self?.ouvertes[id]?.fenetre.makeKeyAndOrderFront(nil) } }
    }

    private func accorder() {
        let voulues = ((try? coeur.lire("aPart", [:])) as? [[String: Any]] ?? []).compactMap { $0["id"] as? String }
        for (id, f) in ouvertes where !voulues.contains(id) {
            ouvertes[id] = nil
            f.partir()
        }
        for id in voulues where ouvertes[id] == nil { ouvertes[id] = ouvrir(id) }
    }

    private func ouvrir(_ id: String) -> Fenetre {
        var a = URLComponents(url: page.absoluteURL, resolvingAgainstBaseURL: true)!
        a.queryItems = [URLQueryItem(name: "id", value: id)]
        let f = Fenetre(pont: pont, page: a.url!, taille: NSSize(width: 400, height: 440), tailleMin: NSSize(width: 300, height: 300), titre: "Tâche")
        // Fermée par la personne : le cœur l'apprend, et la liste suit.
        f.fermee = { [weak self] in
            guard let self else { return }
            ouvertes[id]?.fermee = {}
            try? coeur.faire("tache.fermerAPart", ["id": id])
            pont.rafraichir()
        }
        if montrer {
            if let d = ouvertes.values.first(where: { $0.fenetre.isVisible }) { f.fenetre.setFrameTopLeftPoint(d.fenetre.cascadeTopLeft(from: NSPoint(x: d.fenetre.frame.minX, y: d.fenetre.frame.maxY))) } else { f.fenetre.center() }
            f.fenetre.makeKeyAndOrderFront(nil)
        }
        return f
    }
}
