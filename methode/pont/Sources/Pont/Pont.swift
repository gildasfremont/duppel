import Foundation

/// Un refus prévu par le contrat : son code, et rien de plus. L'interface en fait une phrase.
public struct Refus: Error {
    public let code: String
    public init(_ code: String) { self.code = code }
}

/// Le cœur d'une application, vu de son interface : des objets à lire, des actions à faire. Aucun écran, aucun bouton.
@MainActor public protocol Coeur: AnyObject, Sendable {
    /// La valeur d'un objet, en JSON (`NSNull` pour « rien »). `Refus("inconnu")` si le contrat ne le connaît pas.
    func lire(_ objet: String, _ params: [String: Any]) throws -> Any
    func faire(_ action: String, _ args: [String: Any]) throws
    /// Revenir à l'état de départ, sur les données fictives : chaque essai commence là.
    func remettreANeuf()
}

/// Le seul passage entre le cœur et l'interface. Les messages de la page et ceux du banc entrent par la même fonction : ce que
/// l'essai prouve sans page vaut pour la page.
@MainActor public final class Pont {
    /// Un suivi est à une page, de quelque fenêtre qu'elle soit, puis à son numéro : chaque page compte ses messages.
    private struct Cle: Hashable { let page: AnyHashable?; let num: Int }
    private let coeur: Coeur
    private var suivis: [Cle: (objet: String, params: [String: Any], dit: Data, rendre: ([String: Any]) -> Void)] = [:]
    /// Après chaque changement redit : une fenêtre dont le Swift place les pages d'après l'état s'y refait.
    public var change: () -> Void = {}

    public init(_ coeur: Coeur) { self.coeur = coeur }

    /// `page` : qui a écrit, sous un nom que seule sa fenêtre connaît. `rendre` : par où lui répondre, maintenant et à chaque
    /// changement de ce qu'elle suit. Chaque fenêtre donne le sien : ouvertes ensemble, toutes apprennent un changement.
    public func recevoir(_ m: [String: Any], de page: AnyHashable? = nil, rendre: @escaping ([String: Any]) -> Void) {
        guard let geste = m["geste"] as? String, let num = m["num"] as? Int else { return }
        switch geste {
        case "lire", "suivre":
            let objet = m["objet"] as? String ?? "", params = m["params"] as? [String: Any] ?? [:]
            let r = lu(objet, params)
            if geste == "suivre" { suivis[Cle(page: page, num: num)] = (objet, params, Self.json(r), rendre) }
            rendre(r.merging(["num": num]) { a, _ in a })
        case "oublier":
            suivis[Cle(page: page, num: num)] = nil
        case "faire":
            do {
                try coeur.faire(m["action"] as? String ?? "", m["args"] as? [String: Any] ?? [:])
                rendre(["num": num, "valeur": NSNull()])
            } catch {
                rendre(["num": num, "erreur": ["code": (error as? Refus)?.code ?? "panne"]])
            }
            rafraichir()
        default:
            rendre(["num": num, "erreur": ["code": "inconnu"]])
        }
    }

    /// Redire ce qui a changé à qui le suit. À appeler aussi quand le Mac change sans action de l'interface.
    public func rafraichir() {
        for (cle, s) in suivis {
            let r = lu(s.objet, s.params), d = Self.json(r)
            guard d != s.dit else { continue }
            suivis[cle]?.dit = d
            s.rendre(r.merging(["num": cle.num]) { a, _ in a })
        }
        change()
    }

    /// Une page partie (un cadre retiré, ou qui a changé de page) ne suit plus rien : la suivante recommence ses numéros.
    public func oublier(page: AnyHashable?) {
        suivis = suivis.filter { $0.key.page != page }
    }

    private func lu(_ objet: String, _ params: [String: Any]) -> [String: Any] {
        do { return ["valeur": try coeur.lire(objet, params)] }
        catch { return ["erreur": ["code": (error as? Refus)?.code ?? "panne"]] }
    }

    static func json(_ v: Any) -> Data {
        (try? JSONSerialization.data(withJSONObject: v, options: [.sortedKeys, .withoutEscapingSlashes])) ?? Data()
    }
}
