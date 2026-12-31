import Foundation

/// An error the contract provides for: its code, and nothing more. The interface turns it into a sentence.
public struct Refus: Error {
    public let code: String
    public init(_ code: String) { self.code = code }
}

/// An app's core, as its interface sees it: objects to read, actions to run. No screen, no button.
@MainActor public protocol Coeur: AnyObject, Sendable {
    /// An object's value, as JSON (`NSNull` for “nothing”). `Refus("inconnu")` if the contract doesn't know it.
    func lire(_ objet: String, _ params: [String: Any]) throws -> Any
    func faire(_ action: String, _ args: [String: Any]) throws
    /// Go back to the starting state, on the made-up data: each check starts there.
    func remettreANeuf()
}

/// The single passage between the core and the interface. Messages from the page and from the bench come in through the same
/// function: what the test proves without a page holds for the page.
@MainActor public final class Pont {
    /// A watch belongs to a page, whatever window it is in, then to its number: each page numbers its own messages.
    private struct Cle: Hashable { let page: AnyHashable?; let num: Int }
    private let coeur: Coeur
    private var suivis: [Cle: (objet: String, params: [String: Any], dit: Data, rendre: ([String: Any]) -> Void)] = [:]
    /// After each change reported: a window whose pages Swift places according to the state rebuilds itself there.
    public var change: () -> Void = {}

    public init(_ coeur: Coeur) { self.coeur = coeur }

    /// `page`: who wrote, under a name only its window knows. `rendre`: how to reply to it, now and on each change of what
    /// it watches. Each window gives its own: open together, all of them learn of a change.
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

    /// Report what changed to whoever watches it. Call it too when the Mac changes without an action from the interface.
    public func rafraichir() {
        for (cle, s) in suivis {
            let r = lu(s.objet, s.params), d = Self.json(r)
            guard d != s.dit else { continue }
            suivis[cle]?.dit = d
            s.rendre(r.merging(["num": cle.num]) { a, _ in a })
        }
        change()
    }

    /// A page that has gone (a frame removed, or one that changed page) watches nothing any more: the next one starts its numbers again.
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
