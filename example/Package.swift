// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "Taches",
    platforms: [.macOS(.v13)],
    dependencies: [.package(name: "Pont", path: "../methode/pont")],
    targets: [
        .target(name: "Coeur", dependencies: ["Pont"]),
        .executableTarget(name: "Taches", dependencies: ["Coeur", "Pont"]),
    ]
)
