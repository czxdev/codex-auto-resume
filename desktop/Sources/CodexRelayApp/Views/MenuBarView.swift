import SwiftUI

struct MenuBarView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        ForEach(SidebarSection.allCases) { page in
            Button(L10n.text(page.title)) {
                model.section = page
                openWindow(id: "main")
                NSApp.activate(ignoringOtherApps: true)
            }
        }
        Divider()
        Button(L10n.text("退出 Codex Auto Resume")) { NSApp.terminate(nil) }
    }
}
