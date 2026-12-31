import AppKit
import WebKit

/// The app's window: the web interface, a single passage to the core, and nothing else.
/// Its title bar is transparent and the interface reaches the top: the Mac's traffic lights sit on it.
///
/// A window can be made of several pages that Swift places itself (`page(_:)`, then its own content view): they all go
/// through the same bridge, and each gets its own replies.
///
/// An app can have several windows: one `Fenetre` per window, on the same bridge. The core says which are open (an object of
/// the contract), and the app opens and closes its windows according to it.
@MainActor public final class Fenetre: NSObject, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate {
    public let fenetre: NSWindow
    public let vue: WKWebView
    private let pont: Pont
    /// The window's other pages, each in its own web view, which the app places where it likes.
    public private(set) var autres: [WKWebView] = []
    /// Going full screen changes what the interface must show: the core learns of it here.
    public var pleinEcranChange: (Bool) -> Void = { _ in }
    public private(set) var pleinEcran = false
    /// The person has just closed the window: up to the core to learn of it. Silent when the app closes it itself (`partir`).
    public var fermee: () -> Void = {}
    /// What the page sent, kept only during a test (`Banc`).
    var recus: [[String: Any]]? = Fenetre.essai ? [] : nil
    static var essai = false

    public init(pont: Pont, page: URL, taille: NSSize, tailleMin: NSSize, titre: String) {
        self.pont = pont
        vue = WKWebView(frame: NSRect(origin: .zero, size: taille), configuration: WKWebViewConfiguration())
        fenetre = NSWindow(contentRect: NSRect(origin: .zero, size: taille),
                           styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                           backing: .buffered, defer: false)
        super.init()
        vue.configuration.userContentController.add(self, name: "mac")
        fenetre.title = titre
        fenetre.titlebarAppearsTransparent = true
        fenetre.titleVisibility = .hidden
        fenetre.minSize = tailleMin
        fenetre.isReleasedWhenClosed = false
        fenetre.contentView = vue
        fenetre.delegate = self
        vue.navigationDelegate = self
        demandees[ObjectIdentifier(vue)] = page
        vue.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent())
    }

    /// Close the window from the app, and stop watching anything: its subject no longer exists, or the core closed it.
    public func partir() {
        fermee = {}
        fenetre.close()
        oublier()
    }

    public func windowWillClose(_ n: Notification) { fermee() }

    private func oublier() {
        for p in cadres.keys { pont.oublier(page: p) }
        pont.oublier(page: principale)
        cadres = [:]
        vue.configuration.userContentController.removeAllScriptMessageHandlers()
    }

    /// The main page's name, for the bridge, which serves all windows.
    private var principale: AnyHashable { ObjectIdentifier(vue) }

    /// The URL given to each web view: it names the view until the page has loaded.
    private var demandees: [ObjectIdentifier: URL] = [:]

    /// The URL requested for the main page: its file, and what says its subject (`?id=t1`).
    var adresse: String { demandees[ObjectIdentifier(vue)].map { $0.lastPathComponent + ($0.query.map { "?" + $0 } ?? "") } ?? "" }

    /// One more page, in its own web view, connected to the same bridge. `transparente`: its background shows what is underneath.
    public func page(_ url: URL, transparente: Bool = false) -> WKWebView {
        let c = WKWebViewConfiguration()
        c.userContentController = vue.configuration.userContentController
        let w = WKWebView(frame: .zero, configuration: c)
        if transparente { w.setValue(false, forKey: "drawsBackground") }
        w.navigationDelegate = self
        autres.append(w)
        demandees[ObjectIdentifier(w)] = url
        w.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        return w
    }

    /// The pages the window shows right now: in the window, and neither hidden nor inside a hidden view.
    var presentes: [WKWebView] {
        ([vue] + autres).filter { $0.window === fenetre && !$0.isHiddenOrHasHiddenAncestor }
    }

    /// The reply goes to the page that wrote: the main page (`nil`), or the one `page` designates.
    func envoyer(_ r: [String: Any], _ page: AnyHashable?) {
        guard let page else { return vue.callAsyncJavaScript("window.pont.recevoir(r)", arguments: ["r": r], in: nil, in: .page) { _ in } }
        guard let c = cadres[page] else { return }
        c.vue.callAsyncJavaScript("window.pont.recevoir(r)", arguments: ["r": r], in: c.cadre.isMainFrame ? nil : c.cadre, in: .page) { _ in }
    }

    /// The pages that wrote, under their name, with their web view: replies go to them that way.
    private(set) var cadres: [AnyHashable: (vue: WKWebView, cadre: WKFrameInfo)] = [:]

    /// A page's name: its web view, then its frame in the view (`nil` for the view's own page).
    private struct Nom: Hashable { let vue: ObjectIdentifier; let cadre: AnyHashable? }

    /// A frame's name, the same from one message to the next. WebKit gives no public one: its `_handle` designates it (otherwise,
    /// its address). `nil` for the main page.
    private func nom(_ f: WKFrameInfo, _ w: WKWebView) -> AnyHashable? {
        if f.isMainFrame { return w === vue ? nil : Nom(vue: ObjectIdentifier(w), cadre: nil) }
        let cadre: AnyHashable
        if f.responds(to: NSSelectorFromString("_handle")), let h = f.value(forKey: "_handle") as? NSObject { cadre = h }
        else { cadre = f.request.url?.absoluteString ?? "" }
        return w === vue ? cadre : Nom(vue: ObjectIdentifier(w), cadre: cadre)
    }

    public func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let m = message.body as? [String: Any], let w = message.webView else { return }
        recus?.append(m)
        let page = nom(message.frameInfo, w)
        if let page { cadres[page] = (w, message.frameInfo) }
        pont.recevoir(m, de: page ?? principale) { [weak self] r in self?.envoyer(r, page) }
    }

    /// A page that replaces another watches nothing yet: a view's page takes its frames with it, a frame goes only on its own.
    public func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        if let f = a.targetFrame {
            let page = nom(f, w)
            for p in f.isMainFrame ? cadres.filter({ $0.value.vue === w }).map(\.key) + [page] : [page] {
                pont.oublier(page: p ?? principale)
                if let p { cadres[p] = nil }
            }
        }
        decisionHandler(.allow)
    }

    /// The text shown by each page that wrote, among those the window shows.
    func textesDesCadres(_ fini: @escaping ([String]) -> Void) {
        let ici = presentes
        let liste = cadres.values.filter { c in ici.contains { $0 === c.vue } }
        var textes = [String](repeating: "", count: liste.count), restants = liste.count
        guard restants > 0 else { return fini([]) }
        for (i, c) in liste.enumerated() {
            c.vue.evaluateJavaScript("document.body ? document.body.innerText : ''", in: c.cadre.isMainFrame ? nil : c.cadre, in: .page) { r in
                if case .success(let t) = r { textes[i] = t as? String ?? "" }
                restants -= 1
                if restants == 0 { fini(textes) }
            }
        }
    }

    /// The main page's text, and how many pages are added to it: the frames of each page shown, and each other page.
    func compter(_ fini: @escaping (String, Int) -> Void) {
        let ici = presentes
        var texte = "", emboitees = ici.filter { $0 !== vue }.count, restants = ici.count
        guard restants > 0 else { return fini("", 0) }
        for w in ici {
            w.evaluateJavaScript("[document.body ? document.body.innerText : '', document.querySelectorAll('iframe, frame').length]") { [vue] t, _ in
                let t = t as? [Any] ?? []
                if w === vue { texte = t.first as? String ?? "" }
                emboitees += t.last as? Int ?? 0
                restants -= 1
                if restants == 0 { fini(texte, emboitees) }
            }
        }
    }

    /// Each web view of the window, in stacking order (the last on top): its URL, its frame in points from the content's
    /// top-left corner, and whether it is visible (neither hidden nor fully transparent, itself or a view that contains it).
    func places() -> [[String: Any]] {
        guard let contenu = fenetre.contentView else { return [] }
        let h = contenu.bounds.height
        var l: [[String: Any]] = []
        func parcourir(_ v: NSView) {
            if let w = v as? WKWebView {
                let r = w.convert(w.bounds, to: contenu)
                let y = contenu.isFlipped ? r.minY : h - r.maxY
                var opacite = 1.0, a: NSView? = w
                while let x = a { opacite *= Double(x.alphaValue) * Double(x.layer?.opacity ?? 1); a = x.superview }
                l.append(["url": (w.url ?? demandees[ObjectIdentifier(w)])?.absoluteString ?? "", "cadre": [r.minX, y, r.width, r.height].map { Int($0.rounded()) },
                          "visible": !w.isHiddenOrHasHiddenAncestor && opacite > 0.01])
                return
            }
            v.subviews.forEach(parcourir)
        }
        parcourir(contenu)
        return l
    }

    /// The placements, once layout is done: read until two readings in a row are the same. A layout that redoes itself on the
    /// next pass (SwiftUI) is therefore not read halfway.
    func placesPosees(_ fini: @escaping ([[String: Any]]) -> Void, tours: Int = 0, avant: Data? = nil) {
        fenetre.contentView?.layoutSubtreeIfNeeded()
        let p = places(), d = Pont.json(p)
        if (tours >= 2 && d == avant) || tours >= 50 { return fini(p) }
        DispatchQueue.main.async { MainActor.assumeIsolated { self.placesPosees(fini, tours: tours + 1, avant: d) } }
    }

    /// The capture of the hidden window: each visible web view, rendered by WebKit, placed in its frame, in stacking order.
    /// Nothing goes through the screen: the title bar and its traffic lights are not in it. Returns the path written, or `nil`.
    func photographier(vers fichier: URL, _ fini: @escaping (String?) -> Void) {
        guard let contenu = fenetre.contentView else { return fini(nil) }
        let taille = contenu.bounds.size, h = taille.height
        var vues: [(WKWebView, NSRect)] = []
        func parcourir(_ v: NSView) {
            if let w = v as? WKWebView {
                if w.window === fenetre && !w.isHiddenOrHasHiddenAncestor && w.alphaValue > 0.01 { vues.append((w, w.convert(w.bounds, to: contenu))) }
                return
            }
            v.subviews.forEach(parcourir)
        }
        parcourir(contenu)
        var images = [NSImage?](repeating: nil, count: vues.count), restants = vues.count
        let poser = {
            guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(taille.width), pixelsHigh: Int(h), bitsPerSample: 8,
                                             samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
                  let g = NSGraphicsContext(bitmapImageRep: rep) else { return fini(nil) }
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = g
            NSColor.white.setFill()
            NSRect(origin: .zero, size: taille).fill()
            for ((_, r), i) in zip(vues, images) {
                let bas = contenu.isFlipped ? NSRect(x: r.minX, y: h - r.maxY, width: r.width, height: r.height) : r
                i?.draw(in: bas, from: .zero, operation: .sourceOver, fraction: 1)
            }
            NSGraphicsContext.restoreGraphicsState()
            guard let png = rep.representation(using: .png, properties: [:]), (try? png.write(to: fichier)) != nil else { return fini(nil) }
            fini(fichier.path)
        }
        guard restants > 0 else { return poser() }
        for (k, (w, r)) in vues.enumerated() {
            Self.dessinee(w) {
                let c = WKSnapshotConfiguration()
                c.snapshotWidth = NSNumber(value: Double(r.width))
                w.takeSnapshot(with: c) { i, _ in
                    images[k] = i
                    restants -= 1
                    if restants == 0 { poser() }
                }
            }
        }
    }

    /// A page captured before it has loaded comes out white: wait for its document and its fonts. No animation frame to wait
    /// for: in a window never shown, requestAnimationFrame never comes.
    static func dessinee(_ w: WKWebView, _ puis: @escaping () -> Void) {
        let encore = { DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { dessinee(w, puis) } }
        guard !w.isLoading else { return encore() }
        w.callAsyncJavaScript("await document.fonts.ready; return document.readyState === 'complete'", arguments: [:], in: nil, in: .page) { r in
            if case .success(let v) = r, v as? Bool == true { puis() } else { encore() }
        }
    }

    /// Full screen as the app sees it: through the real window, or through the bench, which acts as if it went there without showing anything.
    func mettrePleinEcran(_ p: Bool) {
        pleinEcran = p
        pleinEcranChange(p)
        pont.rafraichir()
    }

    public func windowDidEnterFullScreen(_ n: Notification) { mettrePleinEcran(true) }
    public func windowDidExitFullScreen(_ n: Notification) { mettrePleinEcran(false) }

    /// Where the three traffic lights are in the interface, measured on the real window: left, top, right, bottom, from the top-left corner.
    var feux: [Int] {
        let r = [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton].compactMap { fenetre.standardWindowButton($0) }
            .map { $0.convert($0.bounds, to: nil) }.reduce(NSRect.null) { $0.union($1) }
        let h = fenetre.contentView?.bounds.height ?? 0
        return [Int(r.minX.rounded(.down)), Int((h - r.maxY).rounded(.down)), Int(r.maxX.rounded(.up)), Int((h - r.minY).rounded(.up))]
    }
}
