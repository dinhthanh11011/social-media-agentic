// swift-tools-version:6.0
import PackageDescription

let package = Package(
    name: "Studio",
    platforms: [.macOS(.v15)],
    products: [
        .library(name: "StudioCore", targets: ["StudioCore"]),
        .executable(name: "Studio", targets: ["Studio"]),
    ],
    dependencies: [
        .package(url: "https://github.com/migueldeicaza/SwiftTerm.git", exact: "1.99.6"),
    ],
    targets: [
        .target(name: "StudioCore", swiftSettings: [.swiftLanguageMode(.v5)]),
        .executableTarget(
            name: "Studio",
            dependencies: ["StudioCore", .product(name: "SwiftTerm", package: "SwiftTerm")],
            swiftSettings: [.swiftLanguageMode(.v5)],
            // SwiftUI's VideoPlayer subclasses AVPlayerView; without this the app stops the first time a player appears.
            linkerSettings: [.linkedFramework("AVKit")]
        ),
        .testTarget(
            name: "StudioCoreTests",
            dependencies: ["StudioCore"],
            resources: [.copy("Fixtures")],
            swiftSettings: [.swiftLanguageMode(.v5)]
        ),
    ]
)
