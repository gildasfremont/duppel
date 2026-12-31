import AppKit
import Coeur
import Pont
import SwiftUI
import WebKit

// --composed-window: the same app, whose window is made of five pages, each in its own web view, laid out by SwiftUI.
// No page contains the others. Düppel rebuilds this window from the placements the bench records (app-fenetre.json).

/// What the layout depends on: the core says it, and the window lays itself out again.
@MainActor final class WindowLayout: ObservableObject {
    @Published var open = false
    @Published var layers = false
    @Published var full = false
}

struct WebPane: NSViewRepresentable {
    let view: WKWebView
    var visible = true
    func makeNSView(context: Context) -> WKWebView { view }
    func updateNSView(_ v: WKWebView, context: Context) { v.isHidden = !visible }
}

struct Composition: View {
    @ObservedObject var d: WindowLayout
    let pages: [String: WKWebView]

    var body: some View {
        GeometryReader { g in
            let w = g.size.width, h = g.size.height
            let top: CGFloat = d.full ? 44 : 52, left: CGFloat = w >= 760 ? 200 : 72, rest = w - left
            // The detail goes next to the center if there is room, otherwise over it, and the center hides.
            let beside = d.open && rest >= 700
            ZStack(alignment: .topLeading) {
                place("lists", 0, 0, left, h)
                place("bar", left, 0, rest, top)
                place("center", left, top, beside ? rest - 270 : rest, h - top, visible: !d.open || beside)
                if d.open { place("detail", beside ? w - 270 : left, top, beside ? 270 : rest, h - top) }
                if d.layers { place("layers", 0, 0, w, h) }
            }
            .frame(width: w, height: h, alignment: .topLeading)
        }
        .ignoresSafeArea()
    }

    private func place(_ page: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, visible: Bool = true) -> some View {
        WebPane(view: pages[page]!, visible: visible).frame(width: w, height: h).position(x: x + w / 2, y: y + h / 2)
    }
}

@MainActor func compose(_ f: Fenetre, core: Tasks, pont: Pont, interface: URL) {
    let pages = ["lists": f.vue, "bar": f.page(interface.appendingPathComponent("page-barre.html")),
                 "center": f.page(interface.appendingPathComponent("page-centre.html")),
                 "detail": f.page(interface.appendingPathComponent("page-detail.html")),
                 "layers": f.page(interface.appendingPathComponent("page-calques.html"), transparente: true)]
    let d = WindowLayout()
    let present = { (o: String) in !((try? core.lire(o, [:])) is NSNull) }
    pont.change = {
        (d.open, d.layers, d.full) = (present("open"), present("modal") || present("confirmation"), core.fullScreen)
    }
    pont.change()
    // In an AppKit view: as the content view, the SwiftUI view would give the window its own minimum size (0×0), not the app's.
    let h = NSHostingView(rootView: Composition(d: d, pages: pages))
    h.sizingOptions = []
    let content = NSView(frame: f.fenetre.contentView?.frame ?? .zero)
    h.frame = content.bounds
    h.autoresizingMask = [.width, .height]
    content.addSubview(h)
    f.fenetre.contentView = content
}
