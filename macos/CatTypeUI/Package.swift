// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "CatTypeUI",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "CatTypeUI", type: .dynamic, targets: ["CatTypeUI"]),
    ],
    targets: [
        .target(name: "CatTypeUI"),
        .testTarget(name: "CatTypeUITests", dependencies: ["CatTypeUI"]),
    ]
)
