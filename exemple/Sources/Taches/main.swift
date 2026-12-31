import AppKit
import Coeur
import Pont

// Taches --interface <dossier>          l'application
// Taches --banc --donnees <taches.json> --heure <date ISO 8601> --interface <dossier>
//                                       l'application cachée, sur des données fictives, à une heure figée
// --page <fichier>                      la page d'entrée de l'interface, index.html sans elle
// --fenetre-faite                       la fenêtre faite de cinq pages, que SwiftUI place (FenetreFaite.swift)

func option(_ nom: String) -> String? {
    let a = CommandLine.arguments
    return a.firstIndex(of: nom).flatMap { $0 + 1 < a.count ? a[$0 + 1] : nil }
}

MainActor.assumeIsolated {
    let banc = CommandLine.arguments.contains("--banc")
    let donnees = option("--donnees").map { URL(fileURLWithPath: $0) }
    let coeur: Taches
    if banc {
        guard donnees != nil, let h = option("--heure").flatMap({ ISO8601DateFormatter().date(from: $0) }) else {
            FileHandle.standardError.write(Data("--banc demande --donnees et --heure\n".utf8))
            exit(64)
        }
        coeur = Taches(donnees: donnees, maintenant: { h })
    } else {
        coeur = Taches(donnees: donnees)
    }
    if banc { Banc.preparer() }
    let pont = Pont(coeur)
    let interface = URL(fileURLWithPath: option("--interface") ?? "interface")
    let faite = CommandLine.arguments.contains("--fenetre-faite")
    let f = Fenetre(pont: pont, page: interface.appendingPathComponent(faite ? "cadre-cote.html" : option("--page") ?? "index.html"),
                    taille: NSSize(width: 1080, height: 700), tailleMin: NSSize(width: 620, height: 440), titre: "Tâches")
    f.pleinEcranChange = { coeur.pleinEcran = $0 }
    if faite { assembler(f, coeur: coeur, pont: pont, interface: interface) }
    let aPart = FenetresAPart(coeur: coeur, pont: pont, interface: interface, montrer: !banc)
    if banc { Banc.lancer(coeur: coeur, pont: pont, fenetre: f, autres: { aPart.ouvertes.sorted { $0.key < $1.key }.map(\.value) }) }
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    f.fenetre.center()
    f.fenetre.makeKeyAndOrderFront(nil)
    app.activate(ignoringOtherApps: true)
    app.run()
}
