import AppKit
import Coeur
import Pont

/// The tasks opened in separate windows, each in its own. The core says which ones (`detached`); the windows follow it, and decide
/// nothing: a deleted task leaves the list, so its window closes.
@MainActor final class DetachedWindows {
    private(set) var open: [String: Fenetre] = [:]
    private let core: Tasks, pont: Pont, page: URL, show: Bool

    /// `show`: no on the bench, where the windows exist without ever coming on screen.
    init(core: Tasks, pont: Pont, interface: URL, show: Bool) {
        (self.core, self.pont, self.page, self.show) = (core, pont, interface.appendingPathComponent("tache.html"), show)
        let before = pont.change
        pont.change = { before(); self.sync() }
        core.bringBack = { [weak self] id in if show { self?.open[id]?.fenetre.makeKeyAndOrderFront(nil) } }
    }

    private func sync() {
        let wanted = ((try? core.lire("detached", [:])) as? [[String: Any]] ?? []).compactMap { $0["id"] as? String }
        for (id, f) in open where !wanted.contains(id) {
            open[id] = nil
            f.partir()
        }
        for id in wanted where open[id] == nil { open[id] = makeWindow(id) }
    }

    private func makeWindow(_ id: String) -> Fenetre {
        var a = URLComponents(url: page.absoluteURL, resolvingAgainstBaseURL: true)!
        a.queryItems = [URLQueryItem(name: "id", value: id)]
        let f = Fenetre(pont: pont, page: a.url!, taille: NSSize(width: 400, height: 440), tailleMin: NSSize(width: 300, height: 300), titre: "Task")
        // Closed by the person: the core learns of it, and the list follows.
        f.fermee = { [weak self] in
            guard let self else { return }
            open[id]?.fermee = {}
            try? core.faire("task.closeDetached", ["id": id])
            pont.rafraichir()
        }
        if show {
            if let d = open.values.first(where: { $0.fenetre.isVisible }) { f.fenetre.setFrameTopLeftPoint(d.fenetre.cascadeTopLeft(from: NSPoint(x: d.fenetre.frame.minX, y: d.fenetre.frame.maxY))) } else { f.fenetre.center() }
            f.fenetre.makeKeyAndOrderFront(nil)
        }
        return f
    }
}
