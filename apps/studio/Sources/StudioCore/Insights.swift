import Foundation

/// One channel's figures for the Dashboard: from `GET /metrics/summary`.
public struct ChannelSummary: Codable, Identifiable, Sendable, Hashable {
    public var channelId: Int
    public var name: String
    public var followers: Int?
    public var followersChange7d: Int?
    public var viewsMonth: Int
    public var videosRunning: Int
    public var costMonthUsd: Double
    public var id: Int { channelId }
    enum CodingKeys: String, CodingKey {
        case name, followers
        case channelId = "channel_id", followersChange7d = "followers_change_7d", viewsMonth = "views_month"
        case videosRunning = "videos_running", costMonthUsd = "cost_month_usd"
    }
}

/// A video's numbers at one age (1h, 24h, 72h, 7d). `ageHours` is the real age: a late reading says so.
public struct Snapshot: Codable, Sendable, Hashable {
    public var views: Int?
    public var likes: Int?
    public var comments: Int?
    public var shares: Int?
    public var watchTimeS: Double?
    public var avgViewS: Double?
    public var ageHours: Double?
    enum CodingKeys: String, CodingKey {
        case views, likes, comments, shares
        case watchTimeS = "watch_time_s", avgViewS = "avg_view_s", ageHours = "age_hours"
    }
}

public struct PostMetrics: Codable, Identifiable, Sendable, Hashable {
    public var postId: Int
    public var contentId: Int
    public var title: String?
    public var channelId: Int
    public var platform: String
    public var handle: String
    public var url: String?
    public var postedAt: Date?
    public var snapshots: [String: Snapshot]
    public var id: Int { postId }
    enum CodingKeys: String, CodingKey {
        case title, platform, handle, url, snapshots
        case postId = "post_id", contentId = "content_id", channelId = "channel_id", postedAt = "posted_at"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        postId = try c.decode(Int.self, forKey: .postId)
        contentId = try c.decode(Int.self, forKey: .contentId)
        title = try c.decodeIfPresent(String.self, forKey: .title)
        channelId = try c.decode(Int.self, forKey: .channelId)
        platform = try c.decode(String.self, forKey: .platform)
        handle = try c.decode(String.self, forKey: .handle)
        url = try c.decodeIfPresent(String.self, forKey: .url)
        postedAt = try c.decodeIfPresent(String.self, forKey: .postedAt).flatMap(EngineDate.parse)
        snapshots = try c.decodeIfPresent([String: Snapshot].self, forKey: .snapshots) ?? [:]
    }

    /// Views at a milestone, for sorting: a video without that reading sorts last.
    public func views(at milestone: String) -> Int? { snapshots[milestone]?.views }

    /// The reading came later than its milestone (the engine was off): shown with its real age.
    public func isLate(_ milestone: String) -> Bool {
        guard let age = snapshots[milestone]?.ageHours, let due = PostMetrics.milestoneHours[milestone] else { return false }
        return age > due * 1.1 + 0.5
    }
    public static let milestoneHours: [String: Double] = ["1h": 1, "24h": 24, "72h": 72, "7d": 168]

    /// The five videos with the most views at 72 hours. A late reading is left out: it had more time than the others.
    public static func top(_ posts: [PostMetrics], by milestone: String = "72h", count: Int = 5) -> [PostMetrics] {
        Array(posts.filter { $0.views(at: milestone) != nil && !$0.isLate(milestone) }
            .sorted { ($0.views(at: milestone) ?? 0) > ($1.views(at: milestone) ?? 0) }.prefix(count))
    }
}

public struct SeriesPoint: Codable, Identifiable, Sendable, Hashable {
    public var ts: Date
    public var followers: Int?
    public var views: Int?
    public var id: Date { ts }
    enum CodingKeys: String, CodingKey { case ts, followers, views }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        let raw = try c.decode(String.self, forKey: .ts)
        guard let t = EngineDate.parse(raw) else {
            throw DecodingError.dataCorruptedError(forKey: .ts, in: c, debugDescription: "not a time: \(raw)")
        }
        ts = t
        followers = try c.decodeIfPresent(Int.self, forKey: .followers)
        views = try c.decodeIfPresent(Int.self, forKey: .views)
    }
}

/// A comment under one of the channel's videos, with the reply drafted for it. From `GET /comments`.
public struct CommentItem: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var accountId: Int
    public var authorName: String
    public var text: String
    public var publishedAt: Date?
    public var status: String  // new, drafted, approved, sending, sent, skipped, failed
    public var replyText: String?
    public var error: String?
    public var videoTitle: String?
    enum CodingKeys: String, CodingKey {
        case id, text, status, error
        case accountId = "account_id", authorName = "author_name", publishedAt = "published_at", replyText = "reply_text"
        case videoTitle = "video_title"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        accountId = try c.decode(Int.self, forKey: .accountId)
        authorName = try c.decodeIfPresent(String.self, forKey: .authorName) ?? ""
        text = try c.decode(String.self, forKey: .text)
        publishedAt = try c.decodeIfPresent(String.self, forKey: .publishedAt).flatMap(EngineDate.parse)
        status = try c.decode(String.self, forKey: .status)
        replyText = try c.decodeIfPresent(String.self, forKey: .replyText)
        error = try c.decodeIfPresent(String.self, forKey: .error)
        videoTitle = try c.decodeIfPresent(String.self, forKey: .videoTitle)
    }
    /// Waits for the user: a draft to send or skip, or a reply that failed.
    public var needsUser: Bool { status == "drafted" || status == "failed" || status == "unknown" }
}
