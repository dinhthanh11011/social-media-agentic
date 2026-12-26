import Foundation

public enum ContentStatus: String, Codable, Sendable, CaseIterable {
    case draft, needsReview = "needs_review", ready, scheduled, published, rejected, unknown
    public init(from decoder: Decoder) throws {
        self = ContentStatus(rawValue: try decoder.singleValueContainer().decode(String.self)) ?? .unknown
    }
}

public enum PostStatus: String, Codable, Sendable, CaseIterable {
    case scheduled, publishing, published, failed, needsHuman = "needs_human", cancelled, unknown
    public init(from decoder: Decoder) throws {
        self = PostStatus(rawValue: try decoder.singleValueContainer().decode(String.self)) ?? .unknown
    }
}

enum EngineDate {
    static func parse(_ s: String?) -> Date? {
        guard let s else { return nil }
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: s) { return d }
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: s)
    }

    static func string(_ d: Date) -> String {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f.string(from: d)
    }
}

public struct QCIssue: Codable, Sendable, Equatable, Hashable {
    public let scene: Int
    public let problem: String
    public let fix: String
}

public struct VideoFile: Sendable, Equatable, Identifiable {
    public let format: String
    public let path: String
    public var id: String { format }
    public init(format: String, path: String) { self.format = format; self.path = path }
}

public struct PostItem: Codable, Identifiable, Sendable, Equatable {
    public var id: Int
    public var contentId: Int
    public var accountId: Int
    public var status: PostStatus
    public var scheduledAt: String?
    public var postedAt: String?
    public var url: String?
    public var adapter: String
    public var format: String
    public var caption: String
    public var error: String?
    public var attempts: Int
    public var title: String?
    public var channelId: Int?
    public var videos: [String: String]?

    enum CodingKeys: String, CodingKey {
        case id, status, url, adapter, format, caption, error, attempts, title, videos
        case contentId = "content_id", accountId = "account_id", scheduledAt = "scheduled_at", postedAt = "posted_at"
        case channelId = "channel_id"
    }

    public var scheduledDate: Date? { EngineDate.parse(scheduledAt) }
    public var postedDate: Date? { EngineDate.parse(postedAt) }
    /// The folder the folder adapter wrote, when it is one.
    public var folderURL: URL? {
        guard let url, url.hasPrefix("file://") else { return nil }
        return URL(fileURLWithPath: String(url.dropFirst("file://".count)))
    }
}

public struct ContentItem: Decodable, Identifiable, Sendable, Equatable {
    public var id: Int
    public var channelId: Int
    public var runId: Int?
    public var title: String
    public var caption: String
    public var status: ContentStatus
    public var qcScore: Double?
    public var qcIssues: [QCIssue]
    public var hashtags: [String]
    public var credits: [String]
    public var videos: [String: String]
    public var postText: String
    public var reviewNote: String?
    public var createdAt: String?
    public var script: Script?
    public var posts: [PostItem]

    enum CodingKeys: String, CodingKey {
        case id, title, caption, status, hashtags, credits, videos, script, posts
        case channelId = "channel_id", runId = "run_id", qcScore = "qc_score", qcIssues = "qc_issues"
        case postText = "post_text", reviewNote = "review_note", createdAt = "created_at"
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        channelId = try c.decode(Int.self, forKey: .channelId)
        runId = try c.decodeIfPresent(Int.self, forKey: .runId)
        title = try c.decodeIfPresent(String.self, forKey: .title) ?? ""
        caption = try c.decodeIfPresent(String.self, forKey: .caption) ?? ""
        status = try c.decode(ContentStatus.self, forKey: .status)
        qcScore = try c.decodeIfPresent(Double.self, forKey: .qcScore)
        qcIssues = (try? c.decodeIfPresent([QCIssue].self, forKey: .qcIssues)) ?? []
        hashtags = try c.decodeIfPresent([String].self, forKey: .hashtags) ?? []
        credits = try c.decodeIfPresent([String].self, forKey: .credits) ?? []
        videos = try c.decodeIfPresent([String: String].self, forKey: .videos) ?? [:]
        postText = try c.decodeIfPresent(String.self, forKey: .postText) ?? ""
        reviewNote = try c.decodeIfPresent(String.self, forKey: .reviewNote)
        createdAt = try c.decodeIfPresent(String.self, forKey: .createdAt)
        script = try? c.decodeIfPresent(Script.self, forKey: .script)
        posts = try c.decodeIfPresent([PostItem].self, forKey: .posts) ?? []
    }

    /// The videos in the usual order of shapes.
    public var videoList: [VideoFile] {
        let order = ["9x16", "16x9", "1x1", "4x5"]
        return videos.sorted { (order.firstIndex(of: $0.key) ?? 9, $0.key) < (order.firstIndex(of: $1.key) ?? 9, $1.key) }
            .map { VideoFile(format: $0.key, path: $0.value) }
    }
}

public enum CaptionLimits {
    public static let tiktok = 2200
    public static func tags(_ hashtags: [String]) -> String {
        hashtags.map { $0.hasPrefix("#") ? $0 : "#\($0)" }.joined(separator: " ")
    }
    /// Characters the platform counts: the text, then a line break and the hashtags.
    public static func count(_ text: String, hashtags: [String]) -> Int {
        let t = tags(hashtags)
        return text.count + (t.isEmpty ? 0 : 1 + t.count)
    }
}

public struct CalendarDay: Identifiable, Sendable {
    public let date: Date
    public let posts: [PostItem]
    public var id: Date { date }
}

public enum Week {
    /// Seven days from `start`, each with the posts scheduled on that local day, in time order.
    public static func days(from start: Date, posts: [PostItem], calendar: Calendar = .current) -> [CalendarDay] {
        let first = calendar.startOfDay(for: start)
        return (0..<7).map { k in
            let day = calendar.date(byAdding: .day, value: k, to: first)!
            let ps = posts.filter { p in p.scheduledDate.map { calendar.isDate($0, inSameDayAs: day) } ?? false }
                .sorted { ($0.scheduledDate ?? .distantPast) < ($1.scheduledDate ?? .distantPast) }
            return CalendarDay(date: day, posts: ps)
        }
    }
}

public struct Connection: Decodable, Sendable, Equatable {
    public let platform: String
    public let supported: Bool
    public let connected: Bool
    public let ok: Bool?
    public let message: String?
}
