import Foundation

public struct RelaySessionList: Decodable {
    public let threads: [RelaySession]
}

public struct RelaySession: Decodable, Identifiable, Hashable {
    public let id: String
    public let rolloutPath: String?
    public let createdAt: Int64?
    public let updatedAt: Int64?
    public let updatedLocal: String?
    public let cwd: String?
    public let title: String?
    public let source: String?
    public let model: String?
    public let reasoningEffort: String?
    public let tokensUsed: Int64?
    public let archived: Bool?
    public let gitBranch: String?

    public var displayTitle: String {
        if let title, !title.isEmpty { return title }
        return "(未命名会话)"
    }

    public var shortID: String { String(id.prefix(8)) }
}

public struct RelayInspectReport: Decodable {
    public let available: Bool?
    public let reason: String?
    public let thread: RelaySession?
    public let metrics: RelayMetrics?
}

public struct RelayMetrics: Decodable {
    public let sizeHuman: String?
    public let reasoningItems: Int?
    public let reasoningEncryptedItems: Int?
    public let reasoningEncryptedBytes: Int?
    public let compactions: [RelayCompaction]?
    public let turns: [RelayTurnUsage]?
    public let totals: RelayTokenTotals?
}

public struct RelayTokenTotals: Decodable, Hashable {
    public let turns: Int?
    public let requests: Int?
    public let inputTokens: Int?
    public let cachedInputTokens: Int?
    public let outputTokens: Int?
    public let reasoningOutputTokens: Int?
    public let totalTokens: Int?
    public let cacheRatio: Double?
}

public struct RelayCompaction: Decodable, Identifiable, Hashable {
    public let timestamp: String?
    public let windowNumber: Int?
    public let itemCount: Int?
    public let hasEncryptedReasoning: Bool?
    public let summaryChars: Int?

    public var id: String { "\(windowNumber ?? 0)-\(timestamp ?? "")" }
}

public struct RelayTurnUsage: Decodable, Identifiable, Hashable {
    public let turnId: String
    public let requests: Int?
    public let firstInputTokens: Int?
    public let firstCachedTokens: Int?
    public let firstCacheRatio: Double?
    public let lastInputTokens: Int?
    public let lastCachedTokens: Int?
    public let lastCacheRatio: Double?
    public let totalCacheRatio: Double?
    public let firstTimestamp: String?
    public let outputTokens: Int?
    public let reasoningOutputTokens: Int?

    public var id: String { turnId }
}
