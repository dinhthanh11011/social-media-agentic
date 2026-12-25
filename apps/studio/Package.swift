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
        .package(url: "https://github.com/migueldeicaza/SwiftTerm.git", from: "1.2.0"),
    ],
    targets: [
        .target(name: "StudioCore", swiftSettings: [.swiftLanguageMode(.v5)]),
        .executableTarget(
            name: "Studio",
            dependencies: ["StudioCore", .product(name: "SwiftTerm", package: "SwiftTerm")],
            swiftSettings: [.swiftLanguageMode(.v5)]
        ),
        .testTarget(
            name: "StudioCoreTests",
            dependencies: ["StudioCore"],
            resources: [.copy("Fixtures")],
            swiftSettings: [.swiftLanguageMode(.v5)]
        ),
    ]
)
