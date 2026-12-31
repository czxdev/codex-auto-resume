import SwiftUI
import CodexRelayCore

struct OverviewView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.locale) private var locale

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                HudSectionTitle(title: "自动续跑", subtitle: "额度不足时暂停任务，额度恢复后继续。")
                Button(L10n.text("选择会话")) { model.section = .guardMonitor }
                    .buttonStyle(HudButtonStyle(primary: true))
                RelayCard {
                    VStack(alignment: .leading, spacing: 12) {
                        HudLabel(text: "最近会话", color: RelayTheme.accent)
                        if model.sessions.isEmpty { Text(L10n.text("暂无会话")) }
                        ForEach(model.sessions.prefix(6)) { session in
                            Button(session.displayTitle(locale: locale)) {
                                model.selectedSessionID = session.id
                                model.searchText = ""
                                model.section = .sessions
                            }.lineLimit(1)
                        }
                    }
                }
            }.padding(24)
        }.background(HudBackground())
    }
}
