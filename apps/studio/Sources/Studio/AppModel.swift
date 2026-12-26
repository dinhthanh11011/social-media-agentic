import Foundation
import Observation
import StudioCore

@Observable @MainActor
final class AppModel {
    var client: EngineClient?
    var online = false
    let store = RunStore()
    var workflows: [WorkflowSummary] = []
    var channels: [Channel] = []
    var accounts: [Account] = []
    var platforms: [Platform] = []
    var terminals: [TerminalInfo] = []
    var lastError: String?
    var page: Page = .dashboard
    var selectedRun: Int?
    var selectedWorkflow: String?
    var selectedChannel: Int?
    var settingsScope = SettingsScope()
    /// Non-nil while the "New run" sheet is open; holds the preselected workflow and channel.
    var newRun: NewRunRequest?
    /// Unsaved workflow edits, kept while the user looks at other pages.
    var workflowDrafts: [String: WorkflowDraft] = [:]
    var selectedTerminal: String?
    var contents: [ContentItem] = []
    var selectedContent: Int?
    /// Bumped when the engine says a video changed, so its open detail reloads.
    var contentVersion: [Int: Int] = [:]
    var posts: [PostItem] = []
    var comments: [CommentItem] = []
    var repliesNeedingYou: Int { comments.filter(\.needsUser).count }
    var proposals: [Proposal] = []
    var proposalsWaiting: Int { proposals.filter(\.isWaiting).count }
    private var postsAround = Date.now
    private var started = false

    var waitingApprovals: Int { store.runs.values.filter { $0.status == .waitingApproval }.count }
    var waitingReview: Int { contents.filter { $0.status == .needsReview }.count }
    var postsNeedingYou: Int { posts.filter { $0.status == .needsHuman || $0.status == .failed }.count }
    var activeRuns: Int { store.runs.values.filter { $0.status.isActive }.count }

    func channelName(_ id: Int?) -> String {
        guard let id else { return "—" }
        return channels.first { $0.id == id }?.name ?? "#\(id)"
    }

    func start() {
        guard !started else { return }
        started = true
        Task { await connectLoop() }
    }

    private func connectLoop() async {
        while client == nil {
            if let tok = TokenStore.engineToken() {
                client = EngineClient(baseURL: TokenStore.engineURL, token: tok)
            } else {
                try? await Task.sleep(nanoseconds: 3_000_000_000)
            }
        }
        guard let client else { return }
        // The snapshot below already holds everything up to this event; replaying it would move runs back in time.
        var last = await client.lastEventId()
        while last == nil {
            try? await Task.sleep(nanoseconds: 2_000_000_000)
            last = await client.lastEventId()
        }
        store.skipEvents(through: last ?? 0)
        online = true
        await reloadAll()
        let stream = EventStream(baseURL: client.baseURL, token: client.token, sinceId: store.lastEventId)
        stream.onConnectionChange = { [weak self] up in
            Task { @MainActor in
                guard let self else { return }
                let was = self.online
                self.online = up
                if up && !was { await self.reloadAll() }
            }
        }
        for await e in stream.events() {
            online = true
            store.apply(e)
            await react(to: e)
        }
    }

    private func react(to e: EngineEvent) async {
        switch e.type {
        case "workflow.updated": await reloadWorkflows()
        case "channel.updated": await reloadEntities()
        case "terminal.opened", "terminal.closed": terminals = (try? await client?.terminals()) ?? terminals
        case "content.updated":
            if let id = e.payload["id"]?.intValue { contentVersion[id, default: 0] += 1 }
            await reloadContent()
        case "post.updated":
            await reloadPosts(around: postsAround)
            if let id = e.payload["content_id"]?.intValue { contentVersion[id, default: 0] += 1 }
        case "comment.drafted", "comment.updated", "comment.sent", "comments.updated": await reloadComments()
        case "proposal.created", "proposal.updated": await reloadProposals()
        case "run.updated":
            if let id = e.payload["run_id"]?.intValue, store.runs[id] == nil || store.steps[id] == nil {
                await loadRun(id)
            }
        default: break
        }
    }

    func open(_ link: DeepLink) {
        switch link {
        case .run(let id): page = .runs; selectedRun = id; Task { await loadRun(id) }
        case .workflow(let name): page = .workflows; selectedWorkflow = name
        case .page(let name): if let p = Page(rawValue: name) { page = p }
        case .channelSettings(let id): page = .settings; settingsScope = SettingsScope(level: "channel", id: id)
        case .terminal(let id): page = .terminals; selectedTerminal = id
        }
    }

    func reloadAll() async {
        await reloadWorkflows()
        await reloadEntities()
        if let runs = try? await client?.runs(limit: 200) { store.ingest(runs) }
        terminals = (try? await client?.terminals()) ?? []
        await reloadContent()
        await reloadPosts(around: postsAround)
        await reloadComments()
        await reloadProposals()
    }

    func reloadProposals() async { proposals = (try? await client?.proposals()) ?? proposals }

    func reloadComments() async { comments = (try? await client?.comments()) ?? comments }

    func reloadContent() async {
        guard let client, let list = try? await client.content() else { return }
        contents = list
    }

    /// Posts from a week before `date` to two weeks after it, plus every post that waits for a person.
    func reloadPosts(around date: Date) async {
        guard let client else { return }
        postsAround = date
        let cal = Calendar.current
        let from = cal.date(byAdding: .day, value: -7, to: date)!, to = cal.date(byAdding: .day, value: 14, to: date)!
        async let range = try? client.posts(start: from, end: to)
        async let human = try? client.posts(status: "needs_human")
        async let failed = try? client.posts(status: "failed")
        let all = (await range ?? []) + (await human ?? []) + (await failed ?? [])
        var seen = Set<Int>()
        posts = all.filter { seen.insert($0.id).inserted }
    }

    func reloadWorkflows() async { workflows = (try? await client?.workflows()) ?? workflows }

    func reloadEntities() async {
        guard let client else { return }
        platforms = (try? await client.platforms()) ?? platforms
        accounts = (try? await client.accounts()) ?? accounts
        channels = (try? await client.channels()) ?? channels
    }

    func loadRun(_ id: Int) async {
        guard let d = try? await client?.run(id) else { return }
        store.ingest(d)
    }

    /// Loads the steps of a run once, so lists can draw its pipeline strip.
    func loadStepsIfNeeded(_ id: Int) async {
        if store.steps[id] == nil { await loadRun(id) }
    }

    func approve(run: Int, step: String) { act { try await $0.approve(run: run, step: step) } }
    func rerun(run: Int, from step: String) { act { try await $0.rerun(run: run, from: step) } }

    func startRun(workflow: String, channel: Int?) {
        act { c in
            let id = try await c.startRun(workflow: workflow, channelId: channel)
            await self.loadRun(id)
            await MainActor.run { self.page = .runs; self.selectedRun = id }
        }
    }

    /// Starts an interactive Claude terminal and shows it on the Terminals page.
    func newClaudeTerminal() {
        act { c in
            let t = try await c.newClaudeTerminal(cols: TerminalPane.lastSize.cols, rows: TerminalPane.lastSize.rows)
            let list = (try? await c.terminals()) ?? []
            await MainActor.run {
                self.terminals = list
                self.open(.terminal(t.id))
            }
        }
    }

    /// Runs an action and surfaces its error in the UI.
    func act(_ f: @escaping (EngineClient) async throws -> Void) {
        guard let client else { lastError = EngineError.offline.localizedDescription; return }
        Task {
            do { try await f(client) } catch { lastError = error.localizedDescription }
        }
    }
}

struct NewRunRequest: Identifiable {
    let id = UUID()
    var workflow: String?
    var channel: Int?
}

struct WorkflowDraft {
    var steps: [EditableStep]
    var description: String
    var yaml: String
    var advanced: Bool
    var paramsText: [String: String]
    var badParams: Set<String>
}

enum EngineControl {
    static let label = "com.socialagentic.engine"
    static var domain: String { "gui/\(getuid())" }
    static var plist: String { NSHomeDirectory() + "/Library/LaunchAgents/\(label).plist" }
    static var logPath: String { NSHomeDirectory() + "/Library/Logs/SocialAgentic/engine.log" }

    @discardableResult
    static func launchctl(_ args: [String]) -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = args
        try? p.run()
        p.waitUntilExit()
        return p.terminationStatus
    }

    static func start() {
        if launchctl(["kickstart", "\(domain)/\(label)"]) != 0 { launchctl(["bootstrap", domain, plist]) }
    }

    static func stop() { launchctl(["bootout", "\(domain)/\(label)"]) }
}
