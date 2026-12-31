import CodexRelayCore
import AppKit
import Combine
import Foundation
import SwiftUI

enum SidebarSection: String, CaseIterable, Identifiable {
    case overview
    case guardMonitor
    case sessions
    case settings

    var id: String { rawValue }
    var title: String {
        switch self {
        case .overview: return "概览"
        case .sessions: return "会话"
        case .guardMonitor: return "自动续跑"
        case .settings: return "设置"
        }
    }
    var icon: String {
        switch self {
        case .overview: return "rectangle.grid.2x2"
        case .sessions: return "bubble.left.and.bubble.right"
        case .guardMonitor: return "pause.circle"
        case .settings: return "gearshape"
        }
    }
}

@MainActor
final class AppModel: ObservableObject {
    private let backend = RelayBackend()
    @Published var sessions: [RelaySession] = []
    @Published var section: SidebarSection = .overview
    @Published var selectedSessionID: String?
    @Published var searchText = ""
    @Published var isRefreshing = false
    @Published var showingError = false
    @Published var errorTitle = "操作失败"
    @Published var errorMessage = ""
    @Published var toast: String?
    @Published var inspectingSessionID: String?
    @Published var inspections: [String: RelayInspectReport] = [:]
    @Published var inspectionErrors: [String: String] = [:]
    @Published var inspectionFetchedAt: [String: Date] = [:]
    var selectedSession: RelaySession? {
        guard let selectedSessionID else { return nil }
        return sessions.first(where: { $0.id == selectedSessionID })
    }

    var filteredSessions: [RelaySession] {
        var result = sessions
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        if !query.isEmpty {
            result = result.filter {
                $0.displayTitle.localizedCaseInsensitiveContains(query)
                    || ($0.cwd ?? "").localizedCaseInsensitiveContains(query)
                    || $0.id.localizedCaseInsensitiveContains(query)
            }
        }
        return result
    }

    private func detached<T: Sendable>(_ work: @escaping @Sendable () throws -> T) async throws -> T {
        try await Task.detached(priority: .userInitiated) { try work() }.value
    }

    func refreshAll() async {
        guard !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        let backend = self.backend
        do {
            sessions = try await detached { try backend.sessions() }
        } catch {
            presentError(L10n.text("操作失败"), error.relayLocalizedDescription)
        }
    }

    func inspectSession(_ session: RelaySession, reportError: Bool = true) async {
        guard inspectingSessionID == nil else { return }
        inspectingSessionID = session.id
        inspectionErrors[session.id] = nil
        defer { inspectingSessionID = nil }
        let backend = self.backend
        do {
            let report = try await detached { try backend.inspect(threadID: session.id) }
            inspections[session.id] = report
            inspectionFetchedAt[session.id] = Date()
        } catch {
            let message = error.relayLocalizedDescription
            inspectionErrors[session.id] = message
            // A stale row in Codex's local threads DB can point at a rollout
            // that was deleted or compacted. Show that inline in the detail
            // pane; a modal alert is disruptive and blocks the whole app.
            if reportError, !message.localizedCaseInsensitiveContains("rollout") {
                presentError(L10n.text("分析失败"), message)
            }
        }
    }

    /// Automatically load analysis once when a thread is opened. Re-use a
    /// recent result for five minutes; the explicit refresh button can force
    /// a new request at any time.
    func autoInspectSession(_ session: RelaySession) async {
        if let running = inspectingSessionID, running != session.id {
            return
        }
        if inspections[session.id] != nil,
           let fetched = inspectionFetchedAt[session.id],
           Date().timeIntervalSince(fetched) < 300 {
            return
        }
        await inspectSession(session, reportError: false)
    }

    func copy(_ value: String, label: String = L10n.text("已复制")) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(value, forType: .string)
        toast = label
        clearToastLater()
    }

    func presentError(_ title: String, _ message: String) {
        errorTitle = title
        errorMessage = message
        showingError = true
    }

    private var toastTask: Task<Void, Never>?
    private func clearToastLater() {
        toastTask?.cancel()
        toastTask = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(3.5)) } catch { return }
            self?.toast = nil
        }
    }
}
