import SwiftUI

struct SettingsView: View {
    @EnvironmentObject private var preferences: AppPreferences

    var body: some View {
        Form {
            Picker(L10n.text("界面语言"), selection: $preferences.language) {
                ForEach(AppLanguage.allCases) { Text($0.nativeTitle).tag($0) }
            }
            Picker(L10n.text("外观"), selection: $preferences.appearance) {
                ForEach(RelayAppearance.allCases) { Text(L10n.text($0.title)).tag($0) }
            }
            Picker(L10n.text("数字格式"), selection: $preferences.numberFormatMode) {
                ForEach(NumberFormatMode.allCases) { Text(L10n.text($0.title)).tag($0) }
            }
            Text("Codex Auto Resume · " + AppVersion.display)
        }.formStyle(.grouped)
    }
}
