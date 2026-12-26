import StudioCore
import SwiftUI

/// Answers three questions in order: what needs me, what is happening, what just finished.
struct DashboardView: View {
    @Environment(AppModel.self) private var model
    @AppStorage("setupHidden") private var setupHidden = false
    @State private var figures: [ChannelSummary] = []

    private var runs: [Run] { model.store.sortedRuns }
    private var needsUser: [Run] { runs.filter(\.status.needsUser) }
    private var live: [Run] { runs.filter(\.status.isLive) }
    private var recent: [Run] { Array(runs.filter { !$0.status.needsUser && !$0.status.isLive }.prefix(6)) }
    private var setupDone: Bool { !model.channels.isEmpty && !runs.isEmpty }

    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 4) {
                    Text(headline).font(.title.weight(.semibold))
                    Text(subline).foregroundStyle(.secondary)
                }
                .padding(.vertical, 6)
            }
            if !figures.isEmpty {
                Section("Channels") { ForEach(figures) { ChannelFigures(s: $0) } }
            }
            if !setupDone && !setupHidden { setup }
            if !needsUser.isEmpty {
                Section("Needs you") { ForEach(needsUser) { NeedsYouRow(run: $0) } }
            }
            if !live.isEmpty {
                Section("In progress") { ForEach(live) { link($0) } }
            }
            if !recent.isEmpty {
                Section("Recent") { ForEach(recent) { link($0) } }
            }
        }
        .formStyle(.grouped)
        .task {
            while !Task.isCancelled {  // numbers change slowly: a minute is fresh enough
                if let c = model.client, let f = try? await c.metricsSummary() { figures = f }
                try? await Task.sleep(for: .seconds(60))
            }
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button { model.newRun = NewRunRequest() } label: { Label("New run", systemImage: "plus") }
                    .help("Start a workflow (⌘N)")
            }
        }
    }

    private var headline: String {
        if !needsUser.isEmpty { return needsUser.count == 1 ? "1 run needs you" : "\(needsUser.count) runs need you" }
        if !live.isEmpty { return live.count == 1 ? "1 run in progress" : "\(live.count) runs in progress" }
        return "All quiet"
    }

    private var subline: String {
        if !needsUser.isEmpty { return needsUser.count == 1 ? "It is paused until you decide." : "They are paused until you decide." }
        if !live.isEmpty { return "Nothing needs you right now." }
        return "No runs are active. Start one when you are ready."
    }

    private func link(_ r: Run) -> some View {
        Button { model.open(.run(r.id)) } label: { RunRow(run: r).contentShape(Rectangle()) }.buttonStyle(.plain)
    }

    private var setup: some View {
        Section {
            SetupRow(done: !model.channels.isEmpty, title: "Add your first channel",
                     detail: "Topic, language and voice for one TikTok account.", action: "Add channel") { model.page = .channels }
            SetupRow(done: !runs.isEmpty, title: "Try a workflow",
                     detail: "Run the demo to see progress, approvals and logs.", action: "New run") { model.newRun = NewRunRequest() }
        } header: {
            HStack {
                Text("Get started")
                Spacer()
                Button("Hide") { setupHidden = true }.buttonStyle(.link)
            }
        }
    }
}

private struct SetupRow: View {
    let done: Bool
    let title: String
    let detail: String
    let action: String
    let run: () -> Void
    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: done ? "checkmark.circle.fill" : "circle")
                .foregroundStyle(done ? Color.green : .secondary).accessibilityLabel(done ? "Done" : "To do")
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                Text(detail).font(.callout).foregroundStyle(.secondary)
            }
            Spacer()
            if !done { Button(action, action: run) }
        }
        .padding(.vertical, 2)
    }
}

private struct NeedsYouRow: View {
    let run: Run
    @Environment(AppModel.self) private var model

    private var gate: StepRun? { model.store.steps[run.id]?.first { $0.status == .waitingApproval } }

    var body: some View {
        HStack(spacing: 16) {
            RunRow(run: run)
            Button("Open") { model.open(.run(run.id)) }
            if let gate {
                Button("Approve") { model.approve(run: run.id, step: gate.stepId) }
                    .buttonStyle(.borderedProminent)
                    .help("Approve \(Naming.humanize(gate.stepId)) and continue")
            }
        }
    }
}

/// Followers (with the week's change), views this month, videos in the making, and what the month cost.
private struct ChannelFigures: View {
    let s: ChannelSummary
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if model.channels.count > 1 { Text(s.name).font(.subheadline.weight(.semibold)) }
            HStack(alignment: .top, spacing: 28) {
                figure("Followers", s.followers.map { $0.formatted() } ?? "–", change)
                figure("Views this month", s.viewsMonth.formatted(), nil)
                figure("In the making", s.videosRunning.formatted(), nil)
                figure("Cost this month", s.costMonthUsd.formatted(.currency(code: "USD")), nil)
                Spacer()
                Button("Analytics") { model.page = .analytics }.help("Followers over time and every video's numbers")
            }
        }
        .padding(.vertical, 4)
    }

    private var change: String? {
        guard let c = s.followersChange7d, s.followers != nil else { return nil }
        return c == 0 ? "no change this week" : "\(c > 0 ? "+" : "")\(c) this week"
    }

    private func figure(_ title: String, _ value: String, _ note: String?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.title2.weight(.semibold)).monospacedDigit()
            if let note { Text(note).font(.caption).foregroundStyle(.secondary) }
        }
        .accessibilityElement(children: .combine)
    }
}
