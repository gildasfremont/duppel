import AppKit
import WebKit

/// La fenêtre de l'application : l'interface web, un passage unique vers le cœur, et rien d'autre.
/// Sa barre de titre est transparente, l'interface va jusqu'en haut : les feux du Mac sont posés sur elle.
///
/// Une fenêtre peut être faite de plusieurs pages que le Swift place lui-même (`page(_:)`, puis sa propre vue de contenu) :
/// toutes passent par le même pont, et chacune reçoit ses propres réponses.
///
/// Une application peut avoir plusieurs fenêtres : une `Fenetre` par fenêtre, sur le même pont. Le cœur dit lesquelles sont
/// ouvertes (un objet du contrat), et l'application ouvre et ferme les siennes d'après lui.
@MainActor public final class Fenetre: NSObject, NSWindowDelegate, WKScriptMessageHandler, WKNavigationDelegate {
    public let fenetre: NSWindow
    public let vue: WKWebView
    private let pont: Pont
    /// Les autres pages de la fenêtre, chacune dans sa vue web, que l'application place où elle veut.
    public private(set) var autres: [WKWebView] = []
    /// Le passage en plein écran change ce que l'interface doit montrer : le cœur l'apprend par ici.
    public var pleinEcranChange: (Bool) -> Void = { _ in }
    public private(set) var pleinEcran = false
    /// La personne vient de fermer la fenêtre : au cœur de l'apprendre. Muet quand l'application la ferme d'elle-même (`partir`).
    public var fermee: () -> Void = {}
    /// Ce que la page a envoyé, gardé seulement pendant un essai (`Banc`).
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

    /// Fermer la fenêtre depuis l'application, et ne plus rien suivre : son sujet n'existe plus, ou le cœur l'a fermée.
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

    /// Le nom de la page principale, pour le pont, qui sert toutes les fenêtres.
    private var principale: AnyHashable { ObjectIdentifier(vue) }

    /// L'adresse donnée à chaque vue web : elle la nomme tant que la page n'est pas chargée.
    private var demandees: [ObjectIdentifier: URL] = [:]

    /// L'adresse demandée pour la page principale : son fichier, et ce qui dit son sujet (`?id=t1`).
    var adresse: String { demandees[ObjectIdentifier(vue)].map { $0.lastPathComponent + ($0.query.map { "?" + $0 } ?? "") } ?? "" }

    /// Une page de plus, dans sa vue web, reliée au même pont. `transparente` : son fond laisse voir ce qui est dessous.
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

    /// Les pages que la fenêtre montre en ce moment : dans la fenêtre, et ni cachées ni dans une vue cachée.
    var presentes: [WKWebView] {
        ([vue] + autres).filter { $0.window === fenetre && !$0.isHiddenOrHasHiddenAncestor }
    }

    /// La réponse va à la page qui a écrit : la page principale (`nil`), ou celle que `page` désigne.
    func envoyer(_ r: [String: Any], _ page: AnyHashable?) {
        guard let page else { return vue.callAsyncJavaScript("window.pont.recevoir(r)", arguments: ["r": r], in: nil, in: .page) { _ in } }
        guard let c = cadres[page] else { return }
        c.vue.callAsyncJavaScript("window.pont.recevoir(r)", arguments: ["r": r], in: c.cadre.isMainFrame ? nil : c.cadre, in: .page) { _ in }
    }

    /// Les pages qui ont écrit, sous leur nom, avec leur vue web : on leur répond par là.
    private(set) var cadres: [AnyHashable: (vue: WKWebView, cadre: WKFrameInfo)] = [:]

    /// Le nom d'une page : sa vue web, puis son cadre dans la vue (`nil` pour la page de la vue).
    private struct Nom: Hashable { let vue: ObjectIdentifier; let cadre: AnyHashable? }

    /// Le nom d'un cadre, le même d'un message à l'autre. WebKit n'en donne pas de public : son `_handle` le désigne (sinon, son
    /// adresse). `nil` pour la page principale.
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

    /// Une page qui en remplace une autre ne suit rien encore : la page d'une vue emporte ses cadres, un cadre ne part que seul.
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

    /// Le texte que montre chaque page qui a écrit, parmi celles que la fenêtre montre.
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

    /// Le texte de la page principale, et combien de pages s'y ajoutent : les cadres de chaque page montrée, et chaque autre page.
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

    /// Chaque vue web de la fenêtre, dans l'ordre où elles se recouvrent (la dernière par-dessus) : son adresse, sa place en points
    /// depuis le coin haut gauche du contenu, et si elle se voit (ni cachée, ni transparente toute, elle ou une vue qui la contient).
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

    /// Les places, une fois la mise en page posée : relevées jusqu'à ce que deux relevés de suite soient les mêmes. Une mise en
    /// page qui se refait au tour suivant (SwiftUI) n'est donc pas lue à mi-chemin.
    func placesPosees(_ fini: @escaping ([[String: Any]]) -> Void, tours: Int = 0, avant: Data? = nil) {
        fenetre.contentView?.layoutSubtreeIfNeeded()
        let p = places(), d = Pont.json(p)
        if (tours >= 2 && d == avant) || tours >= 50 { return fini(p) }
        DispatchQueue.main.async { MainActor.assumeIsolated { self.placesPosees(fini, tours: tours + 1, avant: d) } }
    }

    /// La photo de la fenêtre cachée : chaque vue web qui se voit, rendue par WebKit, posée à sa place, dans l'ordre où elles se
    /// recouvrent. Rien ne passe par l'écran : la barre de titre et ses feux n'y sont pas. Rend le chemin écrit, ou `nil`.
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

    /// Une page photographiée avant d'être chargée sort blanche : on attend son document et ses polices. Pas d'image d'animation
    /// à attendre : dans une fenêtre jamais montrée, requestAnimationFrame ne vient pas.
    static func dessinee(_ w: WKWebView, _ puis: @escaping () -> Void) {
        let encore = { DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { dessinee(w, puis) } }
        guard !w.isLoading else { return encore() }
        w.callAsyncJavaScript("await document.fonts.ready; return document.readyState === 'complete'", arguments: [:], in: nil, in: .page) { r in
            if case .success(let v) = r, v as? Bool == true { puis() } else { encore() }
        }
    }

    /// Le plein écran vu par l'application : par la vraie fenêtre, ou par le banc, qui fait comme si elle y passait sans rien montrer.
    func mettrePleinEcran(_ p: Bool) {
        pleinEcran = p
        pleinEcranChange(p)
        pont.rafraichir()
    }

    public func windowDidEnterFullScreen(_ n: Notification) { mettrePleinEcran(true) }
    public func windowDidExitFullScreen(_ n: Notification) { mettrePleinEcran(false) }

    /// La place des trois feux dans l'interface, mesurée sur la vraie fenêtre : gauche, haut, droite, bas, depuis le coin haut gauche.
    var feux: [Int] {
        let r = [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton].compactMap { fenetre.standardWindowButton($0) }
            .map { $0.convert($0.bounds, to: nil) }.reduce(NSRect.null) { $0.union($1) }
        let h = fenetre.contentView?.bounds.height ?? 0
        return [Int(r.minX.rounded(.down)), Int((h - r.maxY).rounded(.down)), Int(r.maxX.rounded(.up)), Int((h - r.minY).rounded(.up))]
    }
}
