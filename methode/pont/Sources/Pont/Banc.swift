import AppKit
import WebKit

/// The bench: the app lets itself be queried line by line, without showing anything. It has no Dock icon, no menu, no
/// focus (`.prohibited`), and its window is never shown.
///
///     message <json>   as if the interface had sent it; the reply comes out as "reponse <json>"
///     neuf             go back to the starting made-up data
///     fenetre          where the traffic lights are, the minimum size, and what is visible on screen, or was (nothing, expected)
///     interface        what the real interface has asked since it opened, the text it shows, how many pages it nests or
///                      places beside it, and the text of each nested or placed page that talked to the core
///     apart            the app's other windows, hidden too: for each, its page's URL, where its traffic lights are, its size,
///                      its minimum size, what its page shows and what it asked
///     places w h p [f] each web view of the window, at this content size, full screen (p = 1) or not: its URL, its frame,
///                      whether it is visible, in stacking order; with f, a capture of the window, written there
///     temoin           the text of a control page, with nothing of the app: empty means this computer shows no page at all
///
/// Each finished command is acknowledged with "ok <n>": the test waits for this acknowledgement, never for a delay.
@MainActor public enum Banc {
    static var temoin: Temoin?
    private static var autres: () -> [Fenetre] = { [] }
    /// The windows seen on screen after each command, even if gone since: a brief appearance counts too.
    static var vues: [String: String] = [:]

    /// Call before creating the first window: each one then keeps what its page asks.
    public static func preparer() { Fenetre.essai = true }

    /// `autres`: the windows open besides the main one, at this moment. On the bench, the app creates them without showing them.
    public static func lancer(coeur: Coeur, pont: Pont, fenetre f: Fenetre, autres: @escaping () -> [Fenetre] = { [] }) -> Never {
        self.autres = autres
        Fenetre.essai = true
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        NSWindow.sansPastille()
        if f.recus == nil { f.recus = [] }
        dire("pret")
        Thread.detachNewThread {
            var n = 0
            while let l = readLine() {
                n += 1
                let numero = n
                // One command after another: the next is read only once this one is finished.
                let fini = DispatchSemaphore(value: 0)
                DispatchQueue.main.async {
                    MainActor.assumeIsolated {
                        obeir(l, coeur, pont, f) { regarder(l); dire("ok \(numero)"); fini.signal() }
                    }
                }
                fini.wait()
            }
            // The test has gone: the hidden app doesn't outlive it.
            exit(0)
        }
        app.run()
        exit(0)
    }

    /// Each visible window, named: its class, its title, its frame, and the command after which it appeared.
    private static func regarder(_ ordre: String) {
        for w in NSApp.windows where w.isVisible {
            let nom = "\(type(of: w)) “\(w.title)” \(Int(w.frame.width))×\(Int(w.frame.height)) at \(Int(w.frame.minX)),\(Int(w.frame.minY)), level \(w.level.rawValue), opacity \(w.alphaValue)"
            if vues[nom] == nil { vues[nom] = String(ordre.prefix(80)) }
        }
    }

    private static func obeir(_ l: String, _ coeur: Coeur, _ pont: Pont, _ f: Fenetre, fini: @escaping () -> Void) {
        let ordre = l.prefix { $0 != " " }
        switch ordre {
        case "message":
            if let m = (try? JSONSerialization.jsonObject(with: Data(l.dropFirst(8).utf8))) as? [String: Any] {
                pont.recevoir(m) { dire("reponse", $0) }
            }
        case "neuf":
            coeur.remettreANeuf()
            pont.rafraichir()
        case "fenetre":
            let m = f.fenetre.minSize
            dire("fenetre", ["feux": f.feux, "tailleMin": [Int(m.width), Int(m.height)],
                             "visibles": NSApp.windows.filter(\.isVisible).count, "devant": NSApp.isActive,
                             "vues": vues.map { "\($0.key), after “\($0.value)”" }.sorted()])
        case "interface":
            f.compter { texte, emboitees in
                f.textesDesCadres { c in
                    dire("interface", ["messages": f.recus ?? [], "texte": texte, "emboitees": emboitees, "cadres": c])
                    fini()
                }
            }
            return
        case "apart":
            // One window after another: each one's page returns its text at its own pace.
            var l: [[String: Any]] = []
            func suivante(_ reste: ArraySlice<Fenetre>) {
                guard let g = reste.first else { dire("apart", ["fenetres": l]); return fini() }
                g.compter { texte, _ in
                    let m = g.fenetre.minSize, t = g.fenetre.contentView?.bounds.size ?? .zero
                    l.append(["adresse": g.adresse, "feux": g.feux, "taille": [Int(t.width), Int(t.height)], "tailleMin": [Int(m.width), Int(m.height)],
                              "texte": texte, "messages": g.recus ?? []])
                    suivante(reste.dropFirst())
                }
            }
            suivante(autres()[...])
            return
        case "places":
            // places <width> <height> <full screen: 0 or 1> [<photo.png>]: the hidden window set to this content size, full
            // screen or not (as if it went there, without showing anything), its layout done, then each web view.
            let m = l.split(separator: " ").dropFirst().map(String.init)
            guard m.count >= 3, let lg = Double(m[0]), let ht = Double(m[1]) else { break }
            let avant = (f.fenetre.contentView?.bounds.size ?? f.fenetre.frame.size, f.pleinEcran), plein = m[2] == "1"
            f.fenetre.setContentSize(NSSize(width: lg, height: ht))
            if plein != f.pleinEcran { f.mettrePleinEcran(plein) }
            f.placesPosees { p in
                let rendre = { (photo: String?) in
                    dire("places", ["taille": [Int(lg), Int(ht)], "pleinEcran": plein, "vues": p, "photo": photo ?? NSNull()])
                    f.fenetre.setContentSize(avant.0)
                    if avant.1 != f.pleinEcran { f.mettrePleinEcran(avant.1) }
                    fini()
                }
                if m.count > 3 { f.photographier(vers: URL(fileURLWithPath: m[3]), rendre) } else { rendre(nil) }
            }
            return
        case "temoin":
            // On a computer where WebKit doesn't start, the page never finishes loading: report how far it got, without waiting.
            let t = temoin ?? Temoin()
            temoin = t
            guard t.chargee else {
                dire("temoin", ["attendu": Temoin.texte, "texte": "", "etat": t.etat])
                break
            }
            t.vue.evaluateJavaScript("document.body ? document.body.innerText : ''") { x, e in
                dire("temoin", ["attendu": Temoin.texte, "texte": x as? String ?? "", "etat": e.map { "\($0.localizedDescription)" } ?? "loaded"])
                fini()
            }
            return
        default:
            FileHandle.standardError.write(Data("unknown command: \(ordre)\n".utf8))
        }
        fini()
    }

    nonisolated static func dire(_ mot: String, _ d: [String: Any]? = nil) {
        var ligne = Data(mot.utf8)
        if let d { ligne += Data(" ".utf8) + ((try? JSONSerialization.data(withJSONObject: d, options: .sortedKeys)) ?? Data("{}".utf8)) }
        FileHandle.standardOutput.write(ligne + Data("\n".utf8))
    }
}

/// The Writing Tools badge. As soon as text is selected in the page (a modal that fills its field), WebKit asks macOS to place
/// it alongside, in a window attached to the app's; once attached, it brings the hidden window on screen.
/// `writingToolsBehavior = .none` doesn't stop it (seen on macOS 27.2). On the bench, that window, and that window only, is not
/// shown: any other is visible, and M5 counts it.
extension NSWindow {
    static func sansPastille() {
        for (a, b) in [(#selector(NSWindow.order(_:relativeTo:)), #selector(NSWindow.bancOrder(_:relativeTo:))),
                       (#selector(NSWindow.addChildWindow(_:ordered:)), #selector(NSWindow.bancAddChildWindow(_:ordered:)))] {
            if let a = class_getInstanceMethod(NSWindow.self, a), let b = class_getInstanceMethod(NSWindow.self, b) { method_exchangeImplementations(a, b) }
        }
    }
    private var estPastille: Bool { NSStringFromClass(type(of: self)) == "WTAffordanceWindow" }
    // The two names are swapped: calling itself here calls AppKit's function.
    @objc private dynamic func bancOrder(_ place: NSWindow.OrderingMode, relativeTo autre: Int) {
        if place == .out || !estPastille { bancOrder(place, relativeTo: autre) }
    }
    @objc private dynamic func bancAddChildWindow(_ w: NSWindow, ordered place: NSWindow.OrderingMode) {
        if !w.estPastille { bancAddChildWindow(w, ordered: place) }
    }
}

/// A control page, with nothing of the app: if it doesn't display, this computer displays no page at all.
@MainActor final class Temoin: NSObject, WKNavigationDelegate {
    static let texte = "control"
    let vue = WKWebView(frame: NSRect(x: 0, y: 0, width: 200, height: 100), configuration: WKWebViewConfiguration())
    private(set) var chargee = false
    private(set) var etat = "en chargement"   // compared by cote_mac.py: renamed along with the bench protocol

    override init() {
        super.init()
        vue.navigationDelegate = self
        vue.loadHTMLString("<body>\(Temoin.texte)</body>", baseURL: nil)
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { chargee = true }
    func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { etat = "failed: \(e.localizedDescription)" }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { etat = "failed: \(e.localizedDescription)" }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { etat = "the page's process stopped" }
}
