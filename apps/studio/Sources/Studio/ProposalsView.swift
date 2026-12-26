import StudioCore
import SwiftUI

/// What the app suggests: lessons for a channel's playbook and settings (soft), and skill or code changes built on a branch.
struct ProposalsView: View {
    @Environment(AppModel.self) private var model
    @State private var selected: Int?
    @State private var detail: Proposal?

    var body: some View {
        HSplitView {
            List(selection: $selected) {
                ForEach(Proposal.Group.allCases, id: \.self) { g in
                    let items = model.proposals.filter { $0.group == g }
                    if !items.isEmpty {
                        Section(title(g)) { ForEach(items) { ProposalRow(p: $0).tag($0.id) } }
                    }
                }
            }
            .frame(minWidth: 260, idealWidth: 320)
            .overlay {
                if model.proposals.isEmpty {
                    ContentUnavailableView {
                        Label("No proposals yet", systemImage: "lightbulb")
                    } description: {
                        Text("Each day the app learns from your channels' numbers, and each week it looks for free tools and techniques. What it finds appears here.")
                    } actions: {
                        Button("Look for ideas now") { scout() }
                    }
                }
            }
            Group {
                if let p = detail, p.id == selected {
                    ProposalDetail(p: p, reload: { await load(p.id) })
                } else {
                    ContentUnavailableView("No proposal selected", systemImage: "lightbulb",
                                           description: Text("Pick a proposal to see what it changes."))
                }
            }
            .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
        }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                Button { scout() } label: { Label("Look for ideas", systemImage: "sparkle.magnifyingglass") }
                    .help("Search the web for free tools and techniques now (uses your Claude plan)")
                Button { Task { await model.reloadProposals() } } label: { Label("Reload", systemImage: "arrow.clockwise") }
                    .help("Read the proposals again (⌘R)").keyboardShortcut("r")
            }
        }
        .task {
            await model.reloadProposals()
            if selected == nil { selected = model.proposals.first(where: \.isWaiting)?.id ?? model.proposals.first?.id }
        }
        .onChange(of: selected) { _, id in Task { if let id { await load(id) } } }
        .onChange(of: model.proposals) { Task { if let id = selected { await load(id) } } }
    }

    private func title(_ g: Proposal.Group) -> String {
        switch g {
        case .waiting: "Waiting for you"
        case .ideas: "Ideas"
        case .applied: "Applied"
        case .closed: "Closed"
        }
    }

    private func load(_ id: Int) async { detail = try? await model.client?.proposal(id) }

    private func scout() {
        model.act { _ = try await $0.scoutNow(); await model.reloadProposals() }
    }
}

private struct ProposalRow: View {
    let p: Proposal
    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: icon).foregroundStyle(.secondary).frame(width: 16).accessibilityLabel(p.kind)
            VStack(alignment: .leading, spacing: 2) {
                Text(p.title).lineLimit(2)
                Text(subtitle).font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
    }
    private var icon: String {
        switch p.kind {
        case "soft": "slider.horizontal.3"
        case "skill": "square.stack.3d.up"
        default: "chevron.left.forwardslash.chevron.right"
        }
    }
    private var subtitle: String {
        var s = [statusText(p.status)]
        if let w = p.worth { s.append("worth trying: \(w)") }
        return s.joined(separator: " · ")
    }
}

func statusText(_ s: String) -> String {
    switch s {
    case "idea": "Idea"
    case "pending": "Waiting for you"
    case "building": "Building and testing…"
    case "ready": "Tests passed"
    case "applying": "Applying, the engine restarts…"
    case "applied": "Applied"
    case "rejected": "Declined"
    case "failed": "Did not work"
    case "rolled_back": "Rolled back"
    case "reverted": "Undone"
    default: s.capitalized
    }
}

private struct ProposalDetail: View {
    let p: Proposal
    let reload: () async -> Void
    @Environment(AppModel.self) private var model

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(p.title).font(.title2.weight(.semibold))
                    Text("\(kindText) · \(statusText(p.status))").foregroundStyle(.secondary)
                }
                if !p.summary.isEmpty { Text(p.summary).textSelection(.enabled) }
                if let r = p.reason, !r.isEmpty {
                    LabeledContent("Why try it") { Text(r).textSelection(.enabled) }
                }
                if let e = p.error {
                    Label(e, systemImage: "exclamationmark.triangle").foregroundStyle(.orange).textSelection(.enabled)
                }
                if !p.sources.isEmpty {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Sources").font(.headline)
                        ForEach(p.sources, id: \.self) { s in
                            if let u = URL(string: s) { Link(s, destination: u).lineLimit(1) } else { Text(s) }
                        }
                    }
                }
                if p.isWorking { ProgressView(statusText(p.status)).controlSize(.small) }
                HStack {
                    ForEach(p.actions, id: \.self) { a in button(a) }
                }
                if let d = p.diff, !d.isEmpty {
                    Text(p.kind == "soft" ? "What changes" : "Changes").font(.headline)
                    DiffText(diff: d)
                }
                if let t = p.testOutput, !t.isEmpty {
                    Text("Tests").font(.headline)
                    Text(t).font(.system(.caption, design: .monospaced)).textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading).padding(8)
                        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 6))
                }
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var kindText: String {
        switch p.kind {
        case "soft": "Playbook and settings"
        case "skill": "Skill change"
        default: "Code change"
        }
    }

    @ViewBuilder private func button(_ a: Proposal.Action) -> some View {
        switch a {
        case .build:
            Button("Build and test") { run { try await $0.buildProposal(p.id) } }
                .help("An agent makes the change on a separate branch and runs the tests. Nothing is applied yet.")
        case .apply:
            Button(p.kind == "soft" ? "Apply" : "Apply and restart") { run { try await $0.applyProposal(p.id) } }
                .buttonStyle(.borderedProminent)
                .help(p.kind == "soft" ? "Write the new playbook and settings for this channel"
                      : "Merge the branch, restart the engine; it goes back by itself if the engine does not start")
        case .decline:
            Button("Decline") { run { try await $0.rejectProposal(p.id) } }
        case .undo:
            Button("Undo") { run { try await $0.revertProposal(p.id) } }.help("Put back the playbook and settings from before")
        }
    }

    private func run(_ f: @escaping (EngineClient) async throws -> Void) {
        model.act { try await f($0); await model.reloadProposals(); await reload() }
    }
}

/// A unified diff: added lines green, removed lines red.
private struct DiffText: View {
    let diff: String
    var body: some View {
        let lines = diff.split(separator: "\n", omittingEmptySubsequences: false).prefix(2000)
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(lines.enumerated()), id: \.offset) { _, l in
                Text(String(l).isEmpty ? " " : String(l))
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(color(l))
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(background(l))
            }
        }
        .textSelection(.enabled)
        .padding(8)
        .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 6))
    }
    private func color(_ l: Substring) -> Color {
        if l.hasPrefix("+++") || l.hasPrefix("---") { return .secondary }
        if l.hasPrefix("+") { return .green }
        if l.hasPrefix("-") { return .red }
        return .primary
    }
    private func background(_ l: Substring) -> Color {
        if l.hasPrefix("+") && !l.hasPrefix("+++") { return .green.opacity(0.08) }
        if l.hasPrefix("-") && !l.hasPrefix("---") { return .red.opacity(0.08) }
        return .clear
    }
}
