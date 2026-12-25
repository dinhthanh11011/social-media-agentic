import XCTest
@testable import StudioCore

/// Runs the calls behind Studio's buttons against a throwaway engine. Skipped unless both variables are set:
/// `SMA_HOME=$(mktemp -d) SMA_TOKEN=t uv run sma serve --port 8799`, then
/// `SMA_ENGINE_URL=http://127.0.0.1:8799 SMA_TOKEN=t swift test --filter LiveEngineTests`.
final class LiveEngineTests: XCTestCase {
    func client() throws -> EngineClient {
        let env = ProcessInfo.processInfo.environment
        guard env["SMA_ENGINE_URL"] != nil, let token = env["SMA_TOKEN"] else { throw XCTSkip("no test engine") }
        return EngineClient(baseURL: TokenStore.engineURL, token: token)
    }

    func testWorkflowEditSavesNewVersion() async throws {
        let c = try client()
        let before = try await c.workflow("demo")
        var steps = EditableStep.from(def: before.def)
        let i = try XCTUnwrap(steps.firstIndex { $0.id == "notes" })
        steps[i].enabled.toggle()
        let v = try await c.saveWorkflow("demo", yaml: WorkflowYAML.emit(name: "demo", description: "live", steps: steps,
                                                                          trigger: before.def["trigger"]))
        let after = try await c.workflow("demo")
        XCTAssertGreaterThan(v, before.version)
        XCTAssertEqual(EditableStep.from(def: after.def), steps)
        try await c.saveWorkflow("demo", yaml: before.yaml)
    }

    func testChannelInheritsOverridesAndResets() async throws {
        let c = try client()
        let p = try await c.createPlatform(key: "tiktok", name: "TikTok")
        let a = try await c.createAccount(platformId: p.id, handle: "live\(Int.random(in: 0..<1_000_000))", displayName: "")
        let ch = try await c.createChannel(accountId: a.id, name: "Live", topic: "", persona: .object([:]), brand: .object([:]))
        func videos() async throws -> (Int?, String?) {
            let r = try await c.config(scope: "channel", scopeId: ch.id)
            return (r.effective["cadence"]?["videos"]?.intValue, r.source["cadence.videos"])
        }
        try await c.setConfig(scope: "global", scopeId: nil, key: "cadence.videos", value: 2)
        var got = try await videos(); XCTAssertEqual(got.0, 2); XCTAssertEqual(got.1, "global")
        try await c.setConfig(scope: "channel", scopeId: ch.id, key: "cadence.videos", value: 1)
        got = try await videos(); XCTAssertEqual(got.0, 1); XCTAssertEqual(got.1, "channel")
        try await c.unsetConfig(scope: "channel", scopeId: ch.id, key: "cadence.videos")
        got = try await videos(); XCTAssertEqual(got.0, 2); XCTAssertEqual(got.1, "global")

        try await c.setConfig(scope: "channel", scopeId: ch.id, key: "content.language", value: "vi")
        try await c.setConfig(scope: "channel", scopeId: ch.id, key: "video.voice", value: .object(["en": "x", "vi": "y"]))
        do {
            try await c.setConfig(scope: "channel", scopeId: ch.id, key: "cadence.videos", value: -1)
            XCTFail("negative value accepted")
        } catch let e as EngineError { XCTAssertNotNil(e.fieldError?.message) }

        let saved = try await c.patchChannel(ch.id, ["name": "Live 2", "active": false, "persona": .object(["tone": "warm"])])
        XCTAssertEqual(saved.name, "Live 2"); XCTAssertFalse(saved.active)
        XCTAssertEqual(saved.persona["tone"]?.stringValue, "warm")
    }

    func testRerunFromStepKeepsEarlierSteps() async throws {
        let c = try client()
        let id = try await c.startRun(workflow: "demo", channelId: nil)
        func wait(_ status: RunStatus) async throws -> RunDetail {
            for _ in 0..<60 {
                let d = try await c.run(id)
                if d.run.status == status { return d }
                try await Task.sleep(for: .milliseconds(500))
            }
            throw EngineError.http(0, "timed out waiting for \(status)")
        }
        _ = try await wait(.waitingApproval)
        try await c.approve(run: id, step: "think")
        let first = try await wait(.succeeded)
        try await c.rerun(run: id, from: "render")
        try await Task.sleep(for: .seconds(1))
        let second = try await wait(.succeeded)
        func started(_ d: RunDetail, _ s: String) -> String? { d.steps.first { $0.stepId == s }?.startedAt }
        for s in ["prepare", "think", "notes"] { XCTAssertEqual(started(first, s), started(second, s), s) }
        for s in ["render", "finish"] { XCTAssertNotEqual(started(first, s), started(second, s), s) }
    }
}
