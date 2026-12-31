// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "CodexAutoResumeDesktop",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "CodexAutoResume", targets: ["CodexRelayApp"])
    ],
    targets: [
        .target(
            name: "CodexRelayCore",
            path: "Sources/CodexRelayCore"
        ),
        .executableTarget(
            name: "CodexRelayApp",
            dependencies: ["CodexRelayCore"],
            path: "Sources/CodexRelayApp"
        ),
        .testTarget(
            name: "CodexRelayCoreTests",
            dependencies: ["CodexRelayCore"],
            path: "Tests/CodexRelayCoreTests"
        )
    ],
    swiftLanguageModes: [.v5]
)
