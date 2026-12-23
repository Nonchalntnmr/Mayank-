// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "MayankKit",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "MayankKit", targets: ["MayankKit"])],
    targets: [
        .target(name: "MayankKit", resources: [.copy("Resources/mayank-v1-sample.json")]),
        .testTarget(name: "MayankKitTests", dependencies: ["MayankKit"],
                    resources: [.copy("Resources/mayank-v1-sample.json")]),
    ]
)
