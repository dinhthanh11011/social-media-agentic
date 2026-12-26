import XCTest
@testable import StudioCore

final class ReviewModelTests: XCTestCase {
    func testDecodeContent() throws {
        let c = try JSONDecoder().decode(ContentItem.self, from: fixture("content"))
        XCTAssertEqual(c.status, .needsReview)
        XCTAssertEqual(c.qcScore, 6.5)
        XCTAssertEqual(c.qcIssues.first?.scene, 5)
        XCTAssertEqual(c.videoList.map(\.format), ["9x16", "16x9"])  // the order the shapes are usually made in
        XCTAssertEqual(c.credits, ["Music: M"])
        XCTAssertEqual(c.posts.first?.scheduledDate, ISO8601DateFormatter().date(from: "2026-12-27T16:00:00Z"))
        XCTAssertEqual(c.script?.scenes.count, 1)
    }

    func testDecodePosts() throws {
        let p = try JSONDecoder().decode([PostItem].self, from: fixture("posts"))
        XCTAssertEqual(p.map(\.status), [.published, .needsHuman])
        XCTAssertNotNil(p[0].postedDate)  // fractional seconds
        XCTAssertEqual(p[0].folderURL?.path, "/Users/x/Movies/SocialAgentic/2026-12-27 Why")
        XCTAssertNil(p[1].folderURL)
    }

    func testCaptionCount() {
        XCTAssertEqual(CaptionLimits.count("Hi\nMusic: M", hashtags: ["science", "#x"]), 11 + 1 + 11)
        XCTAssertEqual(CaptionLimits.tiktok, 2200)
    }

    func testWeekGroupsPostsByLocalDay() throws {
        let p = try JSONDecoder().decode([PostItem].self, from: fixture("posts"))
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "America/New_York")!
        let start = cal.date(from: DateComponents(year: 2026, month: 12, day: 27))!
        let days = Week.days(from: start, posts: p, calendar: cal)
        XCTAssertEqual(days.count, 7)
        XCTAssertEqual(days[0].posts.map(\.id), [7, 8])  // 00:00 UTC on the 28th is still the 27th in New York
        XCTAssertTrue(days[1].posts.isEmpty)
    }
}
