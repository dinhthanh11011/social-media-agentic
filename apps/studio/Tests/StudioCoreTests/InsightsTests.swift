@testable import StudioCore
import XCTest

final class InsightsTests: XCTestCase {
    func testSummaryDecodes() throws {
        let s = try JSONDecoder().decode([ChannelSummary].self, from: fixture("metrics-summary"))
        XCTAssertEqual(s[0].followers, 30)
        XCTAssertEqual(s[0].followersChange7d, 17)
        XCTAssertEqual(s[0].costMonthUsd, 1.5)
        XCTAssertNil(s[1].followers)  // no reading yet
    }

    func testPostsDecodeWithLateReadings() throws {
        let p = try JSONDecoder().decode([PostMetrics].self, from: fixture("metrics-posts"))
        XCTAssertEqual(p[0].views(at: "72h"), 300)
        XCTAssertNotNil(p[0].postedAt)  // microseconds from Python
        XCTAssertFalse(p[0].isLate("72h"))  // 75.5 h is within the slack of a 72 h reading
        XCTAssertFalse(p[0].isLate("24h"))
        XCTAssertTrue(p[1].snapshots.isEmpty)
        XCTAssertEqual(PostMetrics.top(p).map(\.postId), [2])  // a video without a 72 h reading is not ranked
    }

    func testLateMeansWellPastTheMilestone() throws {
        let json = #"[{"post_id":1,"content_id":1,"channel_id":1,"platform":"tiktok","handle":"h","snapshots":{"72h":{"age_hours":90},"24h":{"age_hours":24.4}}}]"#
        let p = try JSONDecoder().decode([PostMetrics].self, from: Data(json.utf8))[0]
        XCTAssertTrue(p.isLate("72h"))
        XCTAssertFalse(p.isLate("24h"))
        XCTAssertTrue(PostMetrics.top([p]).isEmpty)  // a late 72 h reading is not ranked against on-time ones
    }

    func testSeriesDecodes() throws {
        let json = #"[{"ts":"2026-12-20T05:00:00.5+00:00","followers":10,"views":null},{"ts":"2026-12-26T05:00:00+00:00","followers":25,"views":900}]"#
        let s = try JSONDecoder().decode([SeriesPoint].self, from: Data(json.utf8))
        XCTAssertEqual(s.map(\.followers), [10, 25])
    }
}

final class CommentDecodingTests: XCTestCase {
    func testCommentDecodes() throws {
        let json = #"[{"id":3,"account_id":2,"post_id":1,"platform_comment_id":"c1","platform_post_id":"v1","author_id":"UC","author_name":"Fan","text":"Why?","published_at":"2027-03-01T10:00:00Z","parent_id":null,"reply_text":"Because.","reply_id":null,"status":"drafted","error":null,"send_after":null,"created_at":"2027-03-01 10:01:00","sent_at":null,"video_title":"Why is ice slippery?"}]"#
        let c = try JSONDecoder().decode([CommentItem].self, from: Data(json.utf8))[0]
        XCTAssertEqual(c.replyText, "Because.")
        XCTAssertTrue(c.needsUser)
        XCTAssertNotNil(c.publishedAt)
    }
}
