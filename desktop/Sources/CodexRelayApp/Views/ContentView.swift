import SwiftUI
import CodexRelayCore

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var preferences: AppPreferences

    var body: some View {
        NavigationSplitView {
            List(SidebarSection.allCases, selection: Binding<SidebarSection?>(
                get: { model.section },
                set: { if let page = $0 { model.section = page } }
            )) { page in
                Label(L10n.text(page.title), systemImage: page.icon).tag(page)
            }
            .navigationTitle("Codex Auto Resume")
        } detail: {
            switch model.section {
            case .overview: OverviewView()
            case .guardMonitor: GuardView()
            case .sessions: SessionsView()
            case .settings: SettingsView()
            }
        }
        .id(preferences.language)
        .task { await model.refreshAll() }
        .alert(model.errorTitle, isPresented: $model.showingError) {
            Button(L10n.text("关闭")) {}
        } message: { Text(model.errorMessage) }
        .overlay(alignment: .bottom) {
            if let message = model.toast {
                Text(message).padding().background(.regularMaterial, in: Capsule()).padding()
            }
        }
    }
}
