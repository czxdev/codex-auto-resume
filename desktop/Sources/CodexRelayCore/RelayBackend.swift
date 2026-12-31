import Foundation

public final class RelayBackend: @unchecked Sendable {
    public let binaryPath: String?


    public init(binaryPath: String? = nil) {
        self.binaryPath = binaryPath ?? RelayBackend.discoverBinary()
    }

    public static func discoverBinary() -> String? {
        if let override = ProcessInfo.processInfo.environment["CODEX_RELAY_BIN"],
           FileManager.default.isExecutableFile(atPath: override) {
            return override
        }
        // The release app ships its Python backend inside the bundle so a
        // fresh download works without a separate pip/wheel install.
        if let bundled = Bundle.main.path(forResource: "codex-auto-resume", ofType: nil),
           FileManager.default.isExecutableFile(atPath: bundled) {
            return bundled
        }
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let candidates = [
            "\(home)/.local/bin/codex-auto-resume",
            "/opt/homebrew/bin/codex-auto-resume",
            "/usr/local/bin/codex-auto-resume",
        ]
        for path in candidates where FileManager.default.isExecutableFile(atPath: path) {
            return path
        }
        if let path = ProcessInfo.processInfo.environment["PATH"] {
            for component in path.split(separator: ":") {
                let candidate = "\(component)/codex-auto-resume"
                if FileManager.default.isExecutableFile(atPath: candidate) {
                    return candidate
                }
            }
        }
        return nil
    }

    public var isAvailable: Bool { binaryPath != nil }

    private func requireBinary() throws -> String {
        guard let binaryPath else { throw RelayBackendError.binaryNotFound }
        return binaryPath
    }

    private func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }

    private var cliEnvironment: [String: String] {
        // AppPreferences stores the selected language in UserDefaults; the
        // core reads the same key so CLI diagnostics and human-readable output
        // always follow the app language.
        let defaults = ProcessInfo.processInfo.environment["CODEX_RELAY_PREFS_SUITE"]
            .flatMap(UserDefaults.init(suiteName:)) ?? .standard
        if let language = defaults.string(forKey: "relay.language"), !language.isEmpty {
            return ["CODEX_RELAY_LANG": language]
        }
        return [:]
    }

    public func run(_ arguments: [String], timeout: TimeInterval = 120, reportCodes: Set<Int32> = []) throws -> String {
        let binary = try requireBinary()
        let output = try ProcessRunner.run(
            executable: binary,
            arguments: arguments,
            timeout: timeout,
            environment: cliEnvironment
        )
        guard output.exitCode == 0 || (reportCodes.contains(output.exitCode) && !output.stdout.isEmpty) else {
            let message = output.stderr.isEmpty ? output.stdout : output.stderr
            throw RelayBackendError.commandFailed(output.exitCode, message.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return output.stdout
    }

    public func runJSON<T: Decodable>(_ type: T.Type, _ arguments: [String], timeout: TimeInterval = 120) throws -> T {
        let text = try run(arguments, timeout: timeout)
        guard let data = text.data(using: .utf8), !data.isEmpty else {
            throw RelayBackendError.decoding("输出为空")
        }
        do {
            return try decoder().decode(T.self, from: data)
        } catch {
            throw RelayBackendError.decoding("\(error.localizedDescription)\n\(text.prefix(1200))")
        }
    }

    public func sessions(limit: Int = 0, search: String? = nil) throws -> [RelaySession] {
        var args = ["sessions", "--json", "--limit", "\(max(0, limit))"]
        if let search, !search.isEmpty {
            args.append("--search=\(search)")
        }
        let result = try runJSON(RelaySessionList.self, args, timeout: 60)
        return result.threads
    }

    public func inspect(threadID: String) throws -> RelayInspectReport {
        let json = try run(["inspect", "--json", "--", threadID], timeout: 180, reportCodes: [1])
        let report = try decoder().decode(RelayInspectReport.self, from: Data(json.utf8))
        if report.available == false {
            throw RelayBackendError.commandFailed(1, report.reason ?? "Missing rollout")
        }
        return report
    }

    public func guardSnapshot() throws -> GuardSnapshot {
        let text = try run(["guard", "gui-snapshot"], timeout: 45)
        return try JSONDecoder().decode(GuardSnapshot.self, from: Data(text.utf8))
    }

    public func guardAction(_ action: String, threadID: String, hostID: String) throws {
        guard ["background", "stop"].contains(action), UUID(uuidString: threadID) != nil else {
            throw RelayBackendError.decoding("Invalid monitor action or thread ID")
        }
        _ = try run(["guard", "--host=\(hostID)", action, threadID], timeout: action == "background" ? 0 : 15)
    }

    public func saveGuardSettings(_ settings: GuardSettings) throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".json")
        defer { try? FileManager.default.removeItem(at: url) }
        guard FileManager.default.createFile(atPath: url.path, contents: try JSONEncoder().encode(settings),
                                      attributes: [.posixPermissions: 0o600]) else {
            throw RelayBackendError.launchFailed("Cannot prepare guard settings")
        }
        _ = try run(["guard", "settings", "--file", url.path], timeout: 15)
    }

}
