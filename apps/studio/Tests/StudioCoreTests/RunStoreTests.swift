import XCTest
@testable import StudioCore

final class RunStoreTests: XCTestCase {
    func event(_ id: Int, _ type: String, _ payload: [String: JSONValue]) -> EngineEvent {
        EngineEvent(id: id, ts: "", type: type, payload: .object(payload))
    }

    func testRunStoreAppliesStepUpdated() throws {
        let store = RunStore()
        store.ingest(try JSONDecoder().decode(RunDetail.self, from: fixture("run")))
        store.apply(event(1000, "step.updated", ["run_id": 1, "step_id": "render", "status": "running", "progress": 37.5, "message": "tick 3/8"]))
        let render = store.steps[1]!.first { $0.stepId == "render" }!
        XCTAssertEqual(render.status, .running)
        XCTAssertEqual(render.progress, 37.5)
        XCTAssertEqual(render.message, "tick 3/8")
        store.apply(event(1001, "run.updated", ["run_id": 1, "status": "running", "progress": 55, "current_step": "render"]))
        XCTAssertEqual(store.runs[1]?.status, .running)
        XCTAssertEqual(store.runs[1]?.currentStep, "render")
    }

    func testRunStoreIgnoresStaleEvent() throws {
        let store = RunStore()
        store.ingest(try JSONDecoder().decode(RunDetail.self, from: fixture("run")))
        store.apply(event(10, "run.updated", ["run_id": 1, "status": "succeeded", "progress": 100]))
        store.apply(event(9, "run.updated", ["run_id": 1, "status": "failed", "progress": 1]))
        XCTAssertEqual(store.runs[1]?.status, .succeeded)
    }

    func testSnapshotIsNotReplayedAndArtifactsStayUnique() throws {
        let store = RunStore()
        var d = try JSONDecoder().decode(RunDetail.self, from: fixture("run"))
        d.terminals = ["think": "t-1"]
        store.skipEvents(through: 50)
        store.ingest(d)
        XCTAssertEqual(store.stepTerminals["1/think"], "t-1")
        let before = store.runs[1]?.status
        store.apply(event(50, "run.updated", ["run_id": 1, "status": "queued"]))
        XCTAssertEqual(store.runs[1]?.status, before)
        let artifact: [String: JSONValue] = ["run_id": 1, "step_id": "think", "id": 99, "kind": "json", "label": "x", "path": "/x"]
        store.apply(event(51, "artifact.added", artifact))
        store.apply(event(52, "artifact.added", artifact))
        XCTAssertEqual(store.artifacts[1]?.filter { $0.id == 99 }.count, 1)
    }

    func testLogsAndArtifactsAppended() throws {
        let store = RunStore()
        store.ingest(try JSONDecoder().decode(RunDetail.self, from: fixture("run")))
        store.apply(event(20, "step.log", ["run_id": 1, "step_id": "prepare", "step_run_id": 1, "line": "hello"]))
        store.apply(event(21, "artifact.added", ["run_id": 1, "step_id": "think", "id": 99, "kind": "json", "label": "x", "path": "/tmp/x"]))
        XCTAssertEqual(store.logs[1]?.last, "hello")
        XCTAssertEqual(store.artifacts[1]?.last?.id, 99)
    }
}
