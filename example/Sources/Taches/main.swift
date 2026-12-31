import AppKit
import Coeur
import Pont

// Taches --interface <folder>           the app
// Taches --banc --data <taches.json> --time <ISO 8601 date> --interface <folder>
//                                       the hidden app, on made-up data, at a frozen time
// --page <file>                         the interface's entry page, index.html without it
// --composed-window                     the window made of five pages, laid out by SwiftUI (FenetreFaite.swift)

func option(_ name: String) -> String? {
    let a = CommandLine.arguments
    return a.firstIndex(of: name).flatMap { $0 + 1 < a.count ? a[$0 + 1] : nil }
}

MainActor.assumeIsolated {
    let banc = CommandLine.arguments.contains("--banc")
    let data = option("--data").map { URL(fileURLWithPath: $0) }
    let core: Tasks
    if banc {
        guard data != nil, let h = option("--time").flatMap({ ISO8601DateFormatter().date(from: $0) }) else {
            FileHandle.standardError.write(Data("--banc needs --data and --time\n".utf8))
            exit(64)
        }
        core = Tasks(data: data, now: { h })
    } else {
        core = Tasks(data: data)
    }
    if banc { Banc.preparer() }
    let pont = Pont(core)
    let interface = URL(fileURLWithPath: option("--interface") ?? "interface")
    let composed = CommandLine.arguments.contains("--composed-window")
    let f = Fenetre(pont: pont, page: interface.appendingPathComponent(composed ? "cadre-cote.html" : option("--page") ?? "index.html"),
                    taille: NSSize(width: 1080, height: 700), tailleMin: NSSize(width: 620, height: 440), titre: "Tasks")
    f.pleinEcranChange = { core.fullScreen = $0 }
    if composed { compose(f, core: core, pont: pont, interface: interface) }
    let detached = DetachedWindows(core: core, pont: pont, interface: interface, show: !banc)
    if banc { Banc.lancer(coeur: core, pont: pont, fenetre: f, autres: { detached.open.sorted { $0.key < $1.key }.map(\.value) }) }
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    f.fenetre.center()
    f.fenetre.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps: true)
    app.run()
}
