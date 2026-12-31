// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "Pont",
    platforms: [.macOS(.v13)],
    products: [.library(name: "Pont", targets: ["Pont"])],
    targets: [.target(name: "Pont")]
)
