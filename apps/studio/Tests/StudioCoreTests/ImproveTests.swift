@testable import StudioCore
import XCTest

final class ImproveTests: XCTestCase {
    func testProposalsDecode() throws {
        let p = try JSONDecoder().decode([Proposal].self, from: fixture("proposals"))
        XCTAssertEqual(p.map(\.status), ["ready", "applied", "idea"])
        XCTAssertTrue(p[0].isWaiting)
        XCTAssertFalse(p[1].isWaiting)
        XCTAssertEqual(p[0].sources, ["https://github.com/x/y"])
        XCTAssertEqual(p[0].testOutput, "5 passed")
        XCTAssertNil(p[2].diff)
        XCTAssertEqual(p[2].group, .ideas)
        XCTAssertEqual(p[0].group, .waiting)
        XCTAssertEqual(p[1].group, .applied)
        XCTAssertTrue(p[1].canUndo)
        XCTAssertEqual(p[0].actions, [.apply, .decline])
        XCTAssertEqual(p[2].actions, [.build, .decline])
    }

    func testExperimentsDecode() throws {
        let e = try JSONDecoder().decode([Experiment].self, from: fixture("experiments"))
        XCTAssertEqual(e[0].result?.winner, "A")
        XCTAssertEqual(e[0].result?.views["B"], 65)
        XCTAssertNil(e[1].result?.winner)
        XCTAssertEqual(e[1].counts["calm"], 0)
        XCTAssertEqual(e[0].variants.map(\.name), ["A", "B"])
    }
}
