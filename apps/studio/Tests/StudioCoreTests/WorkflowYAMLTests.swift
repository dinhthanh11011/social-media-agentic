import XCTest
@testable import StudioCore

final class WorkflowYAMLTests: XCTestCase {
    func testStepsRoundTripFromDefAndEmit() throws {
        let def: JSONValue = .object([
            "name": "demo", "description": "d: with colon", "trigger": .object([:]),
            "steps": .array([
                .object(["id": "a", "type": "demo.sleep", "needs": .array([]), "params": .object(["seconds": 3]),
                         "gate": false, "enabled": true, "retries": 0, "slot": .null]),
                .object(["id": "b", "type": "demo.sleep", "needs": .array(["a"]), "params": .object([:]),
                         "gate": true, "enabled": false, "retries": 2, "slot": "renders"]),
            ])])
        let steps = EditableStep.from(def: def)
        XCTAssertEqual(steps.map(\.id), ["a", "b"])
        XCTAssertEqual(steps[1].slot, "renders")
        let yaml = WorkflowYAML.emit(name: "demo", description: "d: with colon", steps: steps)
        XCTAssertTrue(yaml.hasPrefix("name: \"demo\"\ndescription: \"d: with colon\"\nsteps:\n"))
        XCTAssertTrue(yaml.contains(#"{"enabled":false,"gate":true,"id":"b","needs":["a"],"params":{},"retries":2,"slot":"renders","type":"demo.sleep"}"#))
        XCTAssertFalse(yaml.contains("\"slot\":null"))
    }
}
