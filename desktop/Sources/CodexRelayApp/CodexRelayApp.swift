import AppKit
import SwiftUI
import CodexRelayCore

final class RelayAppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }
}

@main
struct CodexRelayApp: App {
    @NSApplicationDelegateAdaptor(RelayAppDelegate.self) private var appDelegate
    @StateObject private var model = AppModel()
    @StateObject private var preferences = AppPreferences()

    init() {
        if CommandLine.arguments.contains("--i18n-self-test") {
            let keys = ["设置", "概览", "自动续跑", "会话", "缓存 Token"]
            var missing = 0
            for language in AppLanguage.allCases {
                for key in keys {
                    let value = L10n.localized(key, language: language)
                    print("\(language.rawValue)\t\(key)\t\(value)")
                    if value.isEmpty || (language == .en && value == key) {
                        missing += 1
                    }
                }
            }
            exit(missing == 0 ? 0 : 1)
        }
        if CommandLine.arguments.contains("--self-test") {
            let backend = RelayBackend()
            print("backend=\(backend.binaryPath ?? "-")")
            do {
                let sessions = try backend.sessions(limit: 5)
                print("sessions=\(sessions.count)")
                exit(0)
            } catch {
                fputs("self-test failed: \(error.localizedDescription)\n", stderr)
                exit(1)
            }
        }
    }

    var body: some Scene {
        Window("Codex Auto Resume", id: "main") {
            ContentView()
                .environmentObject(model)
                .environmentObject(preferences)
                .environment(\.locale, preferences.language.locale)
                .frame(minWidth: 1000, minHeight: 680)
                .preferredColorScheme(preferences.preferredColorScheme)
        }
        .defaultSize(width: 1160, height: 760)
        .commands {
            CommandMenu("Codex Auto Resume") {
                Picker(L10n.text("外观"), selection: $preferences.appearance) {
                    ForEach(RelayAppearance.allCases) { appearance in
                        Text(L10n.text(appearance.title)).tag(appearance)
                    }
                }
                Divider()
                Button(L10n.text("刷新")) {
                    Task { await model.refreshAll() }
                }
                .keyboardShortcut("r", modifiers: .command)
            }
        }

        MenuBarExtra {
            MenuBarView()
                .environmentObject(model)
                .environmentObject(preferences)
                .environment(\.locale, preferences.language.locale)
        } label: {
            Label("Codex Auto Resume", systemImage: "arrow.triangle.2.circlepath")
        }
        .menuBarExtraStyle(.menu)
    }
}
