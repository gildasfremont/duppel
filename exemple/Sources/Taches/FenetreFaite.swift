import AppKit
import Coeur
import Pont
import SwiftUI
import WebKit

// --fenetre-faite : la même application, dont la fenêtre est faite de cinq pages, chacune dans sa vue web, placées par SwiftUI.
// Aucune page ne contient les autres. Düppel refait cette fenêtre d'après les places que le banc relève (app-fenetre.json).

/// Ce dont dépend la mise en page : le cœur le dit, la fenêtre se refait.
@MainActor final class Disposition: ObservableObject {
    @Published var ouverte = false
    @Published var calques = false
    @Published var plein = false
}

struct VueWeb: NSViewRepresentable {
    let vue: WKWebView
    var visible = true
    func makeNSView(context: Context) -> WKWebView { vue }
    func updateNSView(_ v: WKWebView, context: Context) { v.isHidden = !visible }
}

struct Assemblage: View {
    @ObservedObject var d: Disposition
    let pages: [String: WKWebView]

    var body: some View {
        GeometryReader { g in
            let l = g.size.width, h = g.size.height
            let haut: CGFloat = d.plein ? 44 : 52, gauche: CGFloat = l >= 760 ? 200 : 72, reste = l - gauche
            // Le détail se pose à côté du centre si la place suffit, sinon par-dessus lui, qui se cache.
            let aCote = d.ouverte && reste >= 700
            ZStack(alignment: .topLeading) {
                placer("listes", 0, 0, gauche, h)
                placer("barre", gauche, 0, reste, haut)
                placer("centre", gauche, haut, aCote ? reste - 270 : reste, h - haut, visible: !d.ouverte || aCote)
                if d.ouverte { placer("detail", aCote ? l - 270 : gauche, haut, aCote ? 270 : reste, h - haut) }
                if d.calques { placer("calques", 0, 0, l, h) }
            }
            .frame(width: l, height: h, alignment: .topLeading)
        }
        .ignoresSafeArea()
    }

    private func placer(_ page: String, _ x: CGFloat, _ y: CGFloat, _ l: CGFloat, _ h: CGFloat, visible: Bool = true) -> some View {
        VueWeb(vue: pages[page]!, visible: visible).frame(width: l, height: h).position(x: x + l / 2, y: y + h / 2)
    }
}

@MainActor func assembler(_ f: Fenetre, coeur: Taches, pont: Pont, interface: URL) {
    let pages = ["listes": f.vue, "barre": f.page(interface.appendingPathComponent("page-barre.html")),
                 "centre": f.page(interface.appendingPathComponent("page-centre.html")),
                 "detail": f.page(interface.appendingPathComponent("page-detail.html")),
                 "calques": f.page(interface.appendingPathComponent("page-calques.html"), transparente: true)]
    let d = Disposition()
    let la = { (o: String) in !((try? coeur.lire(o, [:])) is NSNull) }
    pont.change = {
        (d.ouverte, d.calques, d.plein) = (la("ouverte"), la("modale") || la("confirmation"), coeur.pleinEcran)
    }
    pont.change()
    // Dans une vue AppKit : vue de contenu, la vue SwiftUI donnerait à la fenêtre sa propre taille la plus petite (0×0), et non
    // celle de l'app.
    let h = NSHostingView(rootView: Assemblage(d: d, pages: pages))
    h.sizingOptions = []
    let contenu = NSView(frame: f.fenetre.contentView?.frame ?? .zero)
    h.frame = contenu.bounds
    h.autoresizingMask = [.width, .height]
    contenu.addSubview(h)
    f.fenetre.contentView = contenu
}
