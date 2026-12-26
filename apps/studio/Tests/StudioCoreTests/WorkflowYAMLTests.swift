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

    func testApprovalRuleSurvivesEditing() {
        let def: JSONValue = .object(["steps": .array([.object(["id": "post", "type": "caption_post",
                                                                "gate": "config:autonomy.publish_mode=review"])])])
        var steps = EditableStep.from(def: def)
        XCTAssertTrue(WorkflowYAML.emit(name: "w", description: "", steps: steps).contains(#""gate":"config:autonomy.publish_mode=review""#))
        steps[0].gateRule = nil
        XCTAssertTrue(WorkflowYAML.emit(name: "w", description: "", steps: steps).contains(#""gate":false"#))
    }
}
