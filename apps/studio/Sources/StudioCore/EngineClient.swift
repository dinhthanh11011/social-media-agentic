import Foundation

public enum EngineError: Error, LocalizedError, Equatable {
    case offline
    case http(Int, String)
    public var errorDescription: String? {
        switch self {
        case .offline: return "The engine is not running."
        case .http(let c, let b):
            let v = try? JSONDecoder().decode(JSONValue.self, from: Data(b.utf8))
            return v?["message"]?.stringValue ?? v?["detail"]?.stringValue ?? "HTTP \(c): \(b)"
        }
    }
    /// `{key, message}` body of a 422 from PUT /config.
    public var fieldError: (key: String?, message: String)? {
        guard case .http(422, let body) = self,
              let v = try? JSONDecoder().decode(JSONValue.self, from: Data(body.utf8)) else { return nil }
        return (v["key"]?.stringValue, v["message"]?.stringValue ?? v["detail"]?.display ?? body)
    }
}

public struct EmptyBody: Codable, Sendable {}

public final class EngineClient: @unchecked Sendable {
    public let baseURL: URL
    public let token: String
    let session: URLSession

    public init(baseURL: URL = URL(string: "http://127.0.0.1:8765")!, token: String, session: URLSession = .shared) {
        self.baseURL = baseURL; self.token = token; self.session = session
    }

    func request<T: Decodable>(_ method: String, _ path: String, query: [String: String?] = [:],
                               body: (any Encodable)? = nil, timeout: TimeInterval = 60) async throws -> T {
        var comps = URLComponents(url: baseURL.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        let items = query.compactMap { k, v in v.map { URLQueryItem(name: k, value: $0) } }
        if !items.isEmpty { comps.queryItems = items }
        var req = URLRequest(url: comps.url!)
        req.timeoutInterval = timeout
        req.httpMethod = method
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONEncoder().encode(body)
        }
        let data: Data, resp: URLResponse
        do { (data, resp) = try await session.data(for: req) } catch { throw EngineError.offline }
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(code) else { throw EngineError.http(code, String(decoding: data, as: UTF8.self)) }
        if T.self == EmptyBody.self { return EmptyBody() as! T }
        return try JSONDecoder().decode(T.self, from: data)
    }

    struct OK: Decodable { let ok: Bool? }
    struct IdResp: Decodable { let id: Int }
    struct VersionResp: Decodable { let id: Int; let version: Int }

    public func health() async -> Bool {
        (try? await request("GET", "/health") as JSONValue)?["ok"]?.boolValue == true
    }

    /// The newest event of a reachable engine (0 when it does not say), or nil when it is offline.
    public func lastEventId() async -> Int? {
        guard let h = try? await request("GET", "/health") as JSONValue, h["ok"]?.boolValue == true else { return nil }
        return h["last_event_id"]?.intValue ?? 0
    }

    // entities
    public func platforms() async throws -> [Platform] { try await request("GET", "/platforms") }
    public func createPlatform(key: String, name: String) async throws -> Platform {
        try await request("POST", "/platforms", body: ["key": key, "name": name])
    }
    public func accounts() async throws -> [Account] { try await request("GET", "/accounts") }
    public func createAccount(platformId: Int, handle: String, displayName: String) async throws -> Account {
        try await request("POST", "/accounts",
                          body: ["platform_id": JSONValue.number(Double(platformId)), "handle": .string(handle),
                                 "display_name": .string(displayName)])
    }
    public func channels() async throws -> [Channel] { try await request("GET", "/channels") }
    public func createChannel(accountId: Int, name: String, topic: String, persona: JSONValue,
                              brand: JSONValue) async throws -> Channel {
        try await request("POST", "/channels",
                          body: ["account_id": JSONValue.number(Double(accountId)), "name": .string(name),
                                 "topic": .string(topic), "persona": persona, "brand": brand])
    }
    public func patchChannel(_ id: Int, _ fields: [String: JSONValue]) async throws -> Channel {
        try await request("PATCH", "/channels/\(id)", body: fields)
    }

    // config
    public func configSchema() async throws -> JSONValue { try await request("GET", "/config/schema") }
    public func config(scope: String, scopeId: Int?) async throws -> ConfigResponse {
        try await request("GET", "/config", query: ["scope": scope, "scope_id": scopeId.map(String.init)])
    }
    public func setConfig(scope: String, scopeId: Int?, key: String, value: JSONValue) async throws {
        let _: EmptyBody = try await request("PUT", "/config", body: [
            "scope": JSONValue.string(scope), "scope_id": scopeId.map { .number(Double($0)) } ?? .null,
            "key": .string(key), "value": value])
    }
    public func unsetConfig(scope: String, scopeId: Int?, key: String) async throws {
        let _: EmptyBody = try await request("DELETE", "/config", body: [
            "scope": JSONValue.string(scope), "scope_id": scopeId.map { .number(Double($0)) } ?? .null,
            "key": .string(key)])
    }

    // workflows
    public func workflows() async throws -> [WorkflowSummary] { try await request("GET", "/workflows") }
    public func workflow(_ name: String) async throws -> WorkflowDetail { try await request("GET", "/workflows/\(name)") }
    @discardableResult
    public func saveWorkflow(_ name: String, yaml: String) async throws -> Int {
        let r: VersionResp = try await request("PUT", "/workflows/\(name)", body: ["yaml": yaml]); return r.version
    }

    // runs
    public func runs(channelId: Int? = nil, status: String? = nil, limit: Int = 100) async throws -> [Run] {
        try await request("GET", "/runs", query: ["channel_id": channelId.map(String.init), "status": status,
                                                  "limit": String(limit)])
    }
    public func run(_ id: Int) async throws -> RunDetail { try await request("GET", "/runs/\(id)") }
    public func startRun(workflow: String, channelId: Int?, params: JSONValue = .object([:])) async throws -> Int {
        let r: IdResp = try await request("POST", "/runs", body: [
            "workflow": JSONValue.string(workflow), "channel_id": channelId.map { .number(Double($0)) } ?? .null,
            "params": params])
        return r.id
    }
    public func cancel(run: Int) async throws { let _: EmptyBody = try await request("POST", "/runs/\(run)/cancel") }
    public func approve(run: Int, step: String) async throws {
        let _: EmptyBody = try await request("POST", "/runs/\(run)/steps/\(step)/approve")
    }
    public func reject(run: Int, step: String, reason: String) async throws {
        let _: EmptyBody = try await request("POST", "/runs/\(run)/steps/\(step)/reject", body: ["reason": reason])
    }
    public func rerun(run: Int, from step: String) async throws {
        let _: EmptyBody = try await request("POST", "/runs/\(run)/steps/\(step)/rerun")
    }
    public func logs(run: Int, step: String, after: Int = 0) async throws -> [LogLine] {
        try await request("GET", "/runs/\(run)/steps/\(step)/logs", query: ["after": String(after)])
    }

    // secrets + terminals
    // ---- platform connections ----
    public func connection(account: Int) async throws -> Connection { try await request("GET", "/accounts/\(account)/connection") }
    /// Opens the platform's sign-in in the browser and waits until the user has finished (up to five minutes).
    public func connect(account: Int) async throws {
        let _: EmptyBody = try await request("POST", "/accounts/\(account)/connection", timeout: 330)
    }
    public func disconnect(account: Int) async throws {
        let _: EmptyBody = try await request("DELETE", "/accounts/\(account)/connection")
    }

    // ---- review and calendar ----
    public func content(status: String? = nil, channelId: Int? = nil) async throws -> [ContentItem] {
        try await request("GET", "/content", query: ["status": status, "channel_id": channelId.map(String.init)])
    }
    public func content(_ id: Int) async throws -> ContentItem { try await request("GET", "/content/\(id)") }
    struct ContentEdit: Encodable { let caption: String?; let hashtags: [String]?; let title: String? }
    @discardableResult
    public func editContent(_ id: Int, caption: String? = nil, hashtags: [String]? = nil, title: String? = nil) async throws -> ContentItem {
        try await request("PATCH", "/content/\(id)", body: ContentEdit(caption: caption, hashtags: hashtags, title: title))
    }
    struct Reason: Encodable { let reason: String }
    struct Redo: Encodable { let from: String; let note: String }
    public func approveContent(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/content/\(id)/approve") }
    public func rejectContent(_ id: Int, reason: String) async throws {
        let _: EmptyBody = try await request("POST", "/content/\(id)/reject", body: Reason(reason: reason))
    }
    /// Makes the video again from `from` ("script" or "storyboard"), with a note for that step.
    public func redoContent(_ id: Int, from: String, note: String) async throws {
        let _: EmptyBody = try await request("POST", "/content/\(id)/redo", body: Redo(from: from, note: note))
    }
    public func posts(status: String? = nil, start: Date? = nil, end: Date? = nil) async throws -> [PostItem] {
        try await request("GET", "/posts", query: ["status": status, "start": start.map(EngineDate.string),
                                                   "end": end.map(EngineDate.string)])
    }
    struct Move: Encodable { let scheduled_at: String }
    struct Resolve: Encodable { let published: Bool; let url: String }
    public func movePost(_ id: Int, to date: Date) async throws {
        let _: EmptyBody = try await request("PATCH", "/posts/\(id)", body: Move(scheduled_at: EngineDate.string(date)))
    }
    public func metricsSummary() async throws -> [ChannelSummary] { try await request("GET", "/metrics/summary") }
    public func postMetrics(channel: Int? = nil) async throws -> [PostMetrics] {
        try await request("GET", "/metrics/posts", query: ["channel_id": channel.map(String.init)])
    }
    public func followerSeries(account: Int, days: Int = 30) async throws -> [SeriesPoint] {
        try await request("GET", "/metrics/accounts/\(account)/series", query: ["days": String(days)])
    }
    public func comments(status: String? = nil) async throws -> [CommentItem] {
        try await request("GET", "/comments", query: ["status": status])
    }
    struct ReplyEdit: Encodable { let reply_text: String }
    public func editReply(_ id: Int, text: String) async throws {
        let _: EmptyBody = try await request("PATCH", "/comments/\(id)", body: ReplyEdit(reply_text: text))
    }
    public func sendReply(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/comments/\(id)/send") }
    public func skipReply(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/comments/\(id)/skip") }
    struct SentTo: Decodable { let sent_to: [String] }
    /// Sends a test notification; returns where it went ("macos", "telegram").
    public func testNotification() async throws -> [String] {
        let r: SentTo = try await request("POST", "/notifications/test")
        return r.sent_to
    }
    // ---- proposals, experiments, learn, scout ----
    public func proposals(status: String? = nil) async throws -> [Proposal] {
        try await request("GET", "/proposals", query: ["status": status, "limit": "500"])
    }
    public func proposal(_ id: Int) async throws -> Proposal { try await request("GET", "/proposals/\(id)") }
    public func applyProposal(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/proposals/\(id)/apply") }
    public func rejectProposal(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/proposals/\(id)/reject") }
    public func revertProposal(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/proposals/\(id)/revert") }
    public func buildProposal(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/proposals/\(id)/build") }
    public func experiments(channel: Int? = nil) async throws -> [Experiment] {
        try await request("GET", "/experiments", query: ["channel_id": channel.map(String.init)])
    }
    public func stopExperiment(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/experiments/\(id)/stop") }
    public func learnNow(channel: Int) async throws -> JSONValue {
        try await request("POST", "/learn/run", query: ["channel_id": String(channel)])
    }
    public func scoutNow() async throws -> JSONValue { try await request("POST", "/scout/run") }
    public func postNow(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/posts/\(id)/now") }
    /// Takes a post that has not gone out off the calendar.
    public func cancelPost(_ id: Int) async throws { let _: EmptyBody = try await request("POST", "/posts/\(id)/cancel") }
    /// For a post that waits for a person: it is online (`published`), or it should be tried again.
    public func resolvePost(_ id: Int, published: Bool, url: String = "") async throws {
        let _: EmptyBody = try await request("POST", "/posts/\(id)/resolve", body: Resolve(published: published, url: url))
    }

    public func secrets() async throws -> [String: Bool] { try await request("GET", "/secrets") }
    public func setSecret(_ name: String, _ value: String) async throws {
        let _: EmptyBody = try await request("PUT", "/secrets/\(name)", body: ["value": value])
    }
    public func terminals() async throws -> [TerminalInfo] { try await request("GET", "/terminals") }
    public func newClaudeTerminal(cwd: String? = nil, cols: Int, rows: Int) async throws -> TerminalInfo {
        try await request("POST", "/terminals", body: ["kind": JSONValue.string("claude"),
                                                       "cwd": cwd.map { .string($0) } ?? .null,
                                                       "cols": .number(Double(cols)), "rows": .number(Double(rows))])
    }

    public func wsURL(_ path: String, query: [String: String] = [:]) -> URL {
        var comps = URLComponents(url: baseURL.appendingPathComponent(path), resolvingAgainstBaseURL: false)!
        comps.scheme = baseURL.scheme == "https" ? "wss" : "ws"
        comps.queryItems = (query.merging(["token": token]) { a, _ in a }).sorted { $0.key < $1.key }
            .map { URLQueryItem(name: $0.key, value: $0.value) }
        return comps.url!
    }
}
