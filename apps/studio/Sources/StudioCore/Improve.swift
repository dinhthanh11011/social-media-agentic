import Foundation

/// An improvement the app suggests: from `GET /proposals`. Soft = a channel's playbook or settings; skill and code = a git branch.
public struct Proposal: Codable, Identifiable, Sendable, Hashable {
    public enum Group: String, CaseIterable, Sendable { case waiting, ideas, applied, closed }
    public enum Action: String, Sendable { case build, apply, decline, undo }

    public var id: Int
    public var kind: String
    public var title: String
    public var summary: String
    public var status: String
    public var diff: String?
    public var testOutput: String?
    public var error: String?
    public var channelId: Int?
    public var sources: [String]
    public var worth: String?
    public var reason: String?
    public var effort: String?
    public var createdAt: String?

    enum CodingKeys: String, CodingKey {
        case id, kind, title, summary, status, diff, error, sources, worth, reason, effort
        case testOutput = "test_output", channelId = "channel_id", createdAt = "created_at"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        kind = try c.decode(String.self, forKey: .kind)
        title = try c.decode(String.self, forKey: .title)
        summary = try c.decodeIfPresent(String.self, forKey: .summary) ?? ""
        status = try c.decode(String.self, forKey: .status)
        diff = try c.decodeIfPresent(String.self, forKey: .diff)
        testOutput = try c.decodeIfPresent(String.self, forKey: .testOutput)
        error = try c.decodeIfPresent(String.self, forKey: .error)
        channelId = try c.decodeIfPresent(Int.self, forKey: .channelId)
        sources = try c.decodeIfPresent([String].self, forKey: .sources) ?? []
        worth = try c.decodeIfPresent(String.self, forKey: .worth)
        reason = try c.decodeIfPresent(String.self, forKey: .reason)
        effort = try c.decodeIfPresent(String.self, forKey: .effort)
        createdAt = try c.decodeIfPresent(String.self, forKey: .createdAt)
    }

    /// Waiting for you: a soft change to approve, or a built branch whose tests passed.
    public var isWaiting: Bool { status == "pending" || status == "ready" }
    public var isWorking: Bool { status == "building" || status == "applying" }
    public var canUndo: Bool { kind == "soft" && status == "applied" }
    public var group: Group {
        switch status {
        case "pending", "ready", "building", "applying": return .waiting
        case "idea": return .ideas
        case "applied": return .applied
        default: return .closed
        }
    }
    public var actions: [Action] {
        switch status {
        case "idea": return kind == "soft" ? [.decline] : [.build, .decline]
        case "pending", "ready": return [.apply, .decline]
        case "failed": return kind == "soft" ? [.decline] : [.build, .decline]
        case "applied": return canUndo ? [.undo] : []
        default: return []
        }
    }
}

public struct Variant: Codable, Sendable, Hashable {
    public var name: String
    public var hint: String
}

public struct ExperimentResult: Codable, Sendable, Hashable {
    public var views: [String: Double]
    public var avgViewS: [String: Double?]
    public var winner: String?
    public var lift: Double
    enum CodingKeys: String, CodingKey { case views, winner, lift; case avgViewS = "avg_view_s" }
}

/// An A/B test of one channel: from `GET /experiments`.
public struct Experiment: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var channelId: Int
    public var dimension: String?
    public var status: String
    public var minPerVariant: Int
    public var variants: [Variant]
    public var result: ExperimentResult?
    public var counts: [String: Int]
    public var createdAt: String?
    enum CodingKeys: String, CodingKey {
        case id, dimension, status, variants, result, counts
        case channelId = "channel_id", minPerVariant = "min_per_variant", createdAt = "created_at"
    }
}
