import XCTest
@testable import CodexRelayCore

final class ModelTests: XCTestCase {
    private func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }

    func testInspectDecoding() throws {
        let json = """
        {
          "thread": {"id": "t1", "title": "Thread", "cwd": "/tmp"},
          "metrics": {
            "size_human": "19.6 MiB",
            "reasoning_items": 887,
            "reasoning_encrypted_items": 887,
            "reasoning_encrypted_bytes": 5073616,
            "totals": {"turns": 8, "requests": 806, "input_tokens": 192911329, "cached_input_tokens": 188978176, "output_tokens": 779488, "reasoning_output_tokens": 413162, "total_tokens": 193690817, "cache_ratio": 97.96},
            "compactions": [
              {"timestamp": "2026-10-22T23:43:00Z", "window_number": 3, "item_count": 13, "has_encrypted_reasoning": false, "summary_chars": 100}
            ],
            "turns": [
              {"turn_id": "turn-1", "requests": 191, "first_input_tokens": 319502, "first_cached_tokens": 0, "first_cache_ratio": 0.0, "last_input_tokens": 419507, "last_cached_tokens": 417920, "last_cache_ratio": 99.62, "total_cache_ratio": 97.87}
            ]
          }
        }
        """
        let report = try decoder().decode(RelayInspectReport.self, from: Data(json.utf8))
        XCTAssertEqual(report.metrics?.reasoningEncryptedItems, 887)
        XCTAssertEqual(report.metrics?.totals?.inputTokens, 192911329)
        XCTAssertEqual(report.metrics?.totals?.cacheRatio, 97.96)
        XCTAssertEqual(report.metrics?.compactions?.first?.windowNumber, 3)
        XCTAssertEqual(report.metrics?.turns?.first?.lastCacheRatio, 99.62)
    }

}
