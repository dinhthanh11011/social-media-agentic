import XCTest
@testable import StudioCore

final class PresentationTests: XCTestCase {
    func step(_ id: String, _ s: StepStatus) -> StepRun {
        StepRun(id: abs(id.hashValue), runId: 1, stepId: id, type: "t", status: s, progress: 0, message: "",
                outputJson: nil, error: nil, attempts: 1, retryAt: nil, startedAt: nil, finishedAt: nil,
                needs: nil, gate: nil, enabled: nil)
    }

    func testHumanize() {
        XCTAssertEqual(Naming.humanize("research_facts"), "Research facts")
        XCTAssertEqual(Naming.humanize("demo-claude"), "Demo claude")
        XCTAssertEqual(Naming.humanize(""), "")
    }

    func testFocusStepPrefersWhatNeedsTheUser() {
        XCTAssertEqual(StepFocus.pick([step("a", .succeeded), step("b", .running), step("c", .waitingApproval)])?.stepId, "c")
        XCTAssertEqual(StepFocus.pick([step("a", .failed), step("b", .running)])?.stepId, "a")
        XCTAssertEqual(StepFocus.pick([step("a", .succeeded), step("b", .running), step("c", .pending)])?.stepId, "b")
        XCTAssertEqual(StepFocus.pick([step("a", .succeeded), step("b", .succeeded), step("c", .skipped)])?.stepId, "b")
        XCTAssertEqual(StepFocus.pick([step("a", .pending), step("b", .pending)])?.stepId, "a")
        XCTAssertNil(StepFocus.pick([]))
    }

    func testEveryConfigKeyHasTitleAndHelp() throws {
        let schema = try JSONDecoder().decode(JSONValue.self, from: fixture("schema"))
        let fields = ConfigForm.fields(schema: schema, effective: .object([:]), source: [:], scope: "global")
        XCTAssertFalse(fields.isEmpty)
        for f in fields {
            XCTAssertNotNil(ConfigCatalog.fields[f.key], "no text for \(f.key)")
            XCTAssertNotNil(ConfigCatalog.groups[f.group], "no text for group \(f.group)")
        }
    }

    func testListParsing() {
        XCTAssertEqual(FieldText.strings("a, b ,,c"), ["a", "b", "c"])
        XCTAssertEqual(FieldText.numbers("4, 25.5"), [4, 25.5])
        XCTAssertNil(FieldText.numbers("4, x"))
    }

    func testPageDeepLink() {
        XCTAssertEqual(DeepLink(url: URL(string: "socialagentic://page/settings")!), .page("settings"))
        XCTAssertEqual(DeepLink(url: URL(string: "socialagentic://channel-settings/3")!), .channelSettings(3))
    }

    func testErrorTextUsesEngineMessage() {
        XCTAssertEqual(EngineError.http(409, #"{"message":"step is not waiting"}"#).errorDescription, "step is not waiting")
        XCTAssertEqual(EngineError.http(404, #"{"detail":"no such run"}"#).errorDescription, "no such run")
        XCTAssertEqual(EngineError.http(500, "boom").errorDescription, "HTTP 500: boom")
    }

    func testEmitKeepsTrigger() {
        let y = WorkflowYAML.emit(name: "w", description: "", steps: [], trigger: .object(["every": "1d"]))
        XCTAssertTrue(y.contains(#"trigger: {"every":"1d"}"#), y)
    }
}

extension PresentationTests {
    func testFieldsFollowCatalogOrder() throws {
        let schema = try JSONDecoder().decode(JSONValue.self, from: fixture("schema"))
        let keys = ConfigForm.fields(schema: schema, effective: .object([:]), source: [:], scope: "global")
            .filter { $0.group == "cadence" }.map(\.key)
        XCTAssertEqual(Array(keys.prefix(2)), ["cadence.videos", "cadence.days"])
    }
}
