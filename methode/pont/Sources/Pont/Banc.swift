import AppKit
import WebKit

/// Le banc : l'application se laisse interroger ligne par ligne, sans rien montrer. Elle n'a ni icône dans le Dock, ni menu, ni
/// focus (`.prohibited`), et sa fenêtre n'est jamais affichée.
///
///     message <json>   comme si l'interface l'avait envoyé ; la réponse sort par « reponse <json> »
///     neuf             revenir aux données fictives de départ
///     fenetre          la place des feux, la plus petite taille, et ce qui se voit à l'écran, ou s'y est vu (rien, attendu)
///     interface        ce que la vraie interface a demandé depuis son ouverture, le texte qu'elle montre, combien de pages elle
///                      emboîte ou pose à côté, et le texte de chaque page emboîtée ou posée qui a parlé au cœur
///     apart            les autres fenêtres de l'app, cachées elles aussi : pour chacune, l'adresse de sa page, la place de ses
///                      feux, sa taille, sa plus petite taille, ce que sa page montre et ce qu'elle a demandé
///     places l h p [f] chaque vue web de la fenêtre, à cette taille de contenu, en plein écran (p = 1) ou non : son adresse,
///                      sa place, si elle se voit, dans l'ordre où elles se recouvrent ; avec f, la photo de la fenêtre, écrite là
///     temoin           le texte d'une page témoin, sans rien de l'application : vide, c'est le poste qui n'affiche aucune page
///
/// Chaque ordre fini se dit par « ok <n> » : l'essai attend cet accusé, jamais un délai.
@MainActor public enum Banc {
    static var temoin: Temoin?
    private static var autres: () -> [Fenetre] = { [] }
    /// Les fenêtres vues à l'écran après chaque ordre, même reparties depuis : un passage bref compte aussi.
    static var vues: [String: String] = [:]

    /// À appeler avant de créer la première fenêtre : chacune garde alors ce que sa page demande.
    public static func preparer() { Fenetre.essai = true }

    /// `autres` : les fenêtres ouvertes en plus de la principale, à cet instant. Au banc, l'application les crée sans les montrer.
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
                // Un ordre après l'autre : le suivant n'est lu qu'une fois celui-ci fini.
                let fini = DispatchSemaphore(value: 0)
                DispatchQueue.main.async {
                    MainActor.assumeIsolated {
                        obeir(l, coeur, pont, f) { regarder(l); dire("ok \(numero)"); fini.signal() }
                    }
                }
                fini.wait()
            }
            // L'essai est parti : l'app cachée ne lui survit pas.
            exit(0)
        }
        app.run()
        exit(0)
    }

    /// Chaque fenêtre visible, nommée : sa classe, son titre, sa place, et l'ordre après lequel elle est apparue.
    private static func regarder(_ ordre: String) {
        for w in NSApp.windows where w.isVisible {
            let nom = "\(type(of: w)) « \(w.title) » \(Int(w.frame.width))×\(Int(w.frame.height)) en \(Int(w.frame.minX)),\(Int(w.frame.minY)), niveau \(w.level.rawValue), opacité \(w.alphaValue)"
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
                             "vues": vues.map { "\($0.key), après « \($0.value) »" }.sorted()])
        case "interface":
            f.compter { texte, emboitees in
                f.textesDesCadres { c in
                    dire("interface", ["messages": f.recus ?? [], "texte": texte, "emboitees": emboitees, "cadres": c])
                    fini()
                }
            }
            return
        case "apart":
            // Une fenêtre après l'autre : la page de chacune rend son texte à son rythme.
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
            // places <largeur> <hauteur> <plein écran : 0 ou 1> [<photo.png>] : la fenêtre cachée mise à cette taille de contenu,
            // en plein écran ou non (comme si elle y passait, sans rien montrer), sa mise en page posée, puis chaque vue web.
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
            // Sur un poste qui ne démarre pas WebKit, la page ne finit jamais de charger : on dit où elle en est, sans l'attendre.
            let t = temoin ?? Temoin()
            temoin = t
            guard t.chargee else {
                dire("temoin", ["attendu": Temoin.texte, "texte": "", "etat": t.etat])
                break
            }
            t.vue.evaluateJavaScript("document.body ? document.body.innerText : ''") { x, e in
                dire("temoin", ["attendu": Temoin.texte, "texte": x as? String ?? "", "etat": e.map { "\($0.localizedDescription)" } ?? "chargée"])
                fini()
            }
            return
        default:
            FileHandle.standardError.write(Data("ordre inconnu : \(ordre)\n".utf8))
        }
        fini()
    }

    nonisolated static func dire(_ mot: String, _ d: [String: Any]? = nil) {
        var ligne = Data(mot.utf8)
        if let d { ligne += Data(" ".utf8) + ((try? JSONSerialization.data(withJSONObject: d, options: .sortedKeys)) ?? Data("{}".utf8)) }
        FileHandle.standardOutput.write(ligne + Data("\n".utf8))
    }
}

/// La pastille des Outils d'écriture. Dès qu'un texte est sélectionné dans la page (une modale qui remplit son champ), WebKit demande
/// à macOS de la poser à côté, dans une fenêtre accrochée à celle de l'app ; accrochée, elle fait venir la fenêtre cachée à l'écran.
/// `writingToolsBehavior = .none` ne l'arrête pas (vu sur macOS 27.2). Au banc, cette fenêtre-là, et elle seule, ne s'affiche pas :
/// toute autre se voit, et M5 la compte.
extension NSWindow {
    static func sansPastille() {
        for (a, b) in [(#selector(NSWindow.order(_:relativeTo:)), #selector(NSWindow.bancOrder(_:relativeTo:))),
                       (#selector(NSWindow.addChildWindow(_:ordered:)), #selector(NSWindow.bancAddChildWindow(_:ordered:)))] {
            if let a = class_getInstanceMethod(NSWindow.self, a), let b = class_getInstanceMethod(NSWindow.self, b) { method_exchangeImplementations(a, b) }
        }
    }
    private var estPastille: Bool { NSStringFromClass(type(of: self)) == "WTAffordanceWindow" }
    // Les deux noms sont échangés : s'appeler ici, c'est appeler la fonction d'AppKit.
    @objc private dynamic func bancOrder(_ place: NSWindow.OrderingMode, relativeTo autre: Int) {
        if place == .out || !estPastille { bancOrder(place, relativeTo: autre) }
    }
    @objc private dynamic func bancAddChildWindow(_ w: NSWindow, ordered place: NSWindow.OrderingMode) {
        if !w.estPastille { bancAddChildWindow(w, ordered: place) }
    }
}

/// Une page témoin, sans rien de l'application : si elle ne s'affiche pas, c'est le poste qui n'affiche aucune page.
@MainActor final class Temoin: NSObject, WKNavigationDelegate {
    static let texte = "témoin"
    let vue = WKWebView(frame: NSRect(x: 0, y: 0, width: 200, height: 100), configuration: WKWebViewConfiguration())
    private(set) var chargee = false
    private(set) var etat = "en chargement"

    override init() {
        super.init()
        vue.navigationDelegate = self
        vue.loadHTMLString("<body>\(Temoin.texte)</body>", baseURL: nil)
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { chargee = true }
    func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { etat = "échec : \(e.localizedDescription)" }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { etat = "échec : \(e.localizedDescription)" }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { etat = "le processus de la page s'est arrêté" }
}
