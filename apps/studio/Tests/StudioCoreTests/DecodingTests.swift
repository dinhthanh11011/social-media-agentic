import XCTest
@testable import StudioCore

func fixture(_ name: String) throws -> Data {
    let url = Bundle.module.url(forResource: name, withExtension: "json", subdirectory: "Fixtures")!
    return try Data(contentsOf: url)
}

final class DecodingTests: XCTestCase {
    func testDecodeRunWithSteps() throws {
        let d = try JSONDecoder().decode(RunDetail.self, from: fixture("run"))
        XCTAssertEqual(d.run.status, .waitingApproval)
        XCTAssertEqual(d.run.workflowName, "demo")
        XCTAssertEqual(d.steps.map(\.stepId), ["prepare", "think", "render", "notes", "finish"])
        XCTAssertEqual(d.steps[1].status, .waitingApproval)
        XCTAssertEqual(d.steps[1].gate, true)
        XCTAssertEqual(d.steps[1].needs, ["prepare"])
        XCTAssertEqual(d.artifacts.first?.kind, "text")
    }

    func testUnknownStatusDecodes() throws {
        let s = try JSONDecoder().decode(RunStatus.self, from: Data("\"brand_new\"".utf8))
        XCTAssertEqual(s, .unknown)
    }

    func testJSONValueKeepsSnakeCaseKeys() throws {
        let v = try JSONDecoder().decode(ConfigResponse.self, from: fixture("config"))
        XCTAssertEqual(v.effective["video"]?["min_seconds"]?.doubleValue, 60)
        XCTAssertEqual(v.source["video.min_seconds"], "default")
    }
}

final class DeepLinkTests: XCTestCase {
    func testParsesRunLink() {
        XCTAssertEqual(DeepLink(url: URL(string: "socialagentic://run/42")!), .run(42))
        XCTAssertEqual(DeepLink(url: URL(string: "socialagentic://workflow/demo")!), .workflow("demo"))
        XCTAssertNil(DeepLink(url: URL(string: "https://run/42")!))
        XCTAssertEqual(DeepLink(url: URL(string: "socialagentic://terminal/t3")!), .terminal("t3"))
    }

    func testFmtSqliteTimestampIsUTC() {
        XCTAssertEqual(SqlTime.parse("2026-12-25 09:30:37")?.timeIntervalSince1970, 1798191037)
    }
}
