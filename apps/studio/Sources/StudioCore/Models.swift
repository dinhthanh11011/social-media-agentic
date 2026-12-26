import Foundation

public enum RunStatus: String, Codable, Sendable, CaseIterable {
    case queued, running, waitingApproval = "waiting_approval", waitingLimit = "waiting_limit",
         blockedBudget = "blocked_budget", succeeded, failed, cancelled, unknown
    public init(from decoder: Decoder) throws {
        self = RunStatus(rawValue: try decoder.singleValueContainer().decode(String.self)) ?? .unknown
    }
    public var isActive: Bool { [.queued, .running].contains(self) }
}

public enum StepStatus: String, Codable, Sendable, CaseIterable {
    case pending, running, succeeded, failed, skipped, waitingApproval = "waiting_approval",
         waitingLimit = "waiting_limit", cancelled, unknown
    public init(from decoder: Decoder) throws {
        self = StepStatus(rawValue: try decoder.singleValueContainer().decode(String.self)) ?? .unknown
    }
}

public struct Run: Codable, Identifiable, Sendable, Equatable {
    public var id: Int
    public var workflowId: Int
    public var channelId: Int?
    public var status: RunStatus
    public var progress: Double
    public var currentStep: String?
    public var error: String?
    public var retryAt: String?
    public var startedAt: String?
    public var finishedAt: String?
    public var createdAt: String?
    public var workflowName: String?
    public var workflowVersion: Int?
    public var costUsd: Double?

    enum CodingKeys: String, CodingKey {
        case id, status, progress, error
        case workflowId = "workflow_id", channelId = "channel_id", currentStep = "current_step", retryAt = "retry_at"
        case startedAt = "started_at", finishedAt = "finished_at", createdAt = "created_at"
        case workflowName = "workflow_name", workflowVersion = "workflow_version", costUsd = "cost_usd"
    }
}

public struct StepRun: Codable, Identifiable, Sendable, Equatable {
    public var id: Int
    public var runId: Int
    public var stepId: String
    public var type: String
    public var status: StepStatus
    public var progress: Double
    public var message: String
    public var outputJson: String?
    public var error: String?
    public var attempts: Int
    public var retryAt: String?
    public var startedAt: String?
    public var finishedAt: String?
    public var needs: [String]?
    public var gate: Bool?
    public var enabled: Bool?

    enum CodingKeys: String, CodingKey {
        case id, type, status, progress, message, error, attempts, needs, gate, enabled
        case runId = "run_id", stepId = "step_id", outputJson = "output_json", retryAt = "retry_at"
        case startedAt = "started_at", finishedAt = "finished_at"
    }
}

public struct Artifact: Codable, Identifiable, Sendable, Equatable {
    public var id: Int
    public var runId: Int
    public var stepRunId: Int?
    public var kind: String
    public var label: String
    public var path: String
    enum CodingKeys: String, CodingKey {
        case id, kind, label, path
        case runId = "run_id", stepRunId = "step_run_id"
    }
}

public struct RunDetail: Codable, Sendable {
    public var run: Run
    public var steps: [StepRun]
    public var artifacts: [Artifact]
    /// Agent terminals that are still open in the engine, by step id.
    public var terminals: [String: String]?
}

public struct Platform: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var key: String
    public var name: String
}

public struct Account: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var platformId: Int
    public var handle: String
    public var displayName: String
    public var profileDir: String
    public var health: String
    enum CodingKeys: String, CodingKey {
        case id, handle, health
        case platformId = "platform_id", displayName = "display_name", profileDir = "profile_dir"
    }
}

public struct Channel: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var accountId: Int
    public var name: String
    public var topic: String
    public var persona: JSONValue
    public var brand: JSONValue
    public var playbookMd: String
    public var active: Bool
    /// Accounts on other platforms that every video of this channel also goes to.
    public var alsoPostTo: [Int]
    enum CodingKeys: String, CodingKey {
        case id, name, topic, persona, brand, active
        case accountId = "account_id", playbookMd = "playbook_md", alsoPostTo = "also_post_to"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decode(Int.self, forKey: .id)
        accountId = try c.decode(Int.self, forKey: .accountId)
        name = try c.decode(String.self, forKey: .name)
        topic = try c.decode(String.self, forKey: .topic)
        persona = try c.decode(JSONValue.self, forKey: .persona)
        brand = try c.decode(JSONValue.self, forKey: .brand)
        playbookMd = try c.decode(String.self, forKey: .playbookMd)
        active = try c.decode(Bool.self, forKey: .active)
        alsoPostTo = try c.decodeIfPresent([Int].self, forKey: .alsoPostTo) ?? []  // engines before 2026-12-26
    }
}

public struct WorkflowSummary: Codable, Identifiable, Sendable, Hashable {
    public var id: Int
    public var name: String
    public var version: Int
    public var steps: Int
    public var description: String
}

public struct WorkflowDetail: Codable, Sendable {
    public var id: Int
    public var version: Int
    public var yaml: String
    public var def: JSONValue
    public var stepTypes: [String]
    enum CodingKeys: String, CodingKey { case id, version, yaml, def, stepTypes = "step_types" }
}

public struct EngineEvent: Codable, Sendable, Equatable {
    public var id: Int
    public var ts: String
    public var type: String
    public var payload: JSONValue
    public init(id: Int, ts: String, type: String, payload: JSONValue) {
        self.id = id; self.ts = ts; self.type = type; self.payload = payload
    }
}

public struct ConfigResponse: Codable, Sendable {
    public var layer: JSONValue
    public var effective: JSONValue
    public var source: [String: String]
}

public struct TerminalInfo: Codable, Identifiable, Sendable, Hashable {
    public var id: String
    public var title: String
    public var interactive: Bool
    public var running: Bool
    public var exitCode: Int?
    enum CodingKeys: String, CodingKey { case id, title, interactive, running, exitCode = "exit_code" }
}

public struct LogLine: Codable, Identifiable, Sendable {
    public var id: Int
    public var ts: String
    public var line: String
}

/// Output of the `script` step.
public struct Script: Decodable, Equatable, Sendable {
    public struct Line: Decodable, Equatable, Sendable { public let say: String }
    public struct Scene: Decodable, Equatable, Sendable { public let beat: String; public let lines: [Line] }
    public let title: String
    public let scenes: [Scene]
}
