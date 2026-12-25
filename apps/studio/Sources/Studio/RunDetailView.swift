import QuickLook
import StudioCore
import SwiftUI

struct RunDetailView: View {
    let runId: Int
    @Environment(AppModel.self) private var model
    @State private var expanded: Set<String> = []
    @State private var preview: URL?
    @State private var rejecting: String?
    @State private var rejectReason = ""
    @State private var perVideoCap: Double?

    var run: Run? { model.store.runs[runId] }
    var steps: [StepRun] { model.store.steps[runId] ?? [] }

    var body: some View {
        VStack(spacing: 0) {
            if let run { header(run) }
            Divider()
            List {
                ForEach(steps) { s in
                    StepRow(step: s, runId: runId, expanded: Binding(
                        get: { expanded.contains(s.stepId) },
                        set: { if $0 { expanded.insert(s.stepId) } else { expanded.remove(s.stepId) } }),
                        preview: $preview,
                        onApprove: { model.act { try await $0.approve(run: runId, step: s.stepId) } },
                        onReject: { rejecting = s.stepId },
                        onTerminal: { tid in model.open(.terminal(tid)) })
                }
            }
            .listStyle(.inset)
            Divider()
            if let run { footer(run) }
        }
        .task(id: runId) {
            await model.loadRun(runId)
            perVideoCap = (try? await model.client?.config(scope: run?.channelId == nil ? "global" : "channel",
                                                          scopeId: run?.channelId))?
                .effective["budget"]?["per_video_cap_usd"]?.doubleValue
        }
        .quickLookPreview($preview)
        .alert("Reject step \(rejecting ?? "")?", isPresented: Binding(get: { rejecting != nil }, set: { if !$0 { rejecting = nil } })) {
            TextField("Reason", text: $rejectReason)
            Button("Reject", role: .destructive) {
                let sid = rejecting ?? ""
                let reason = rejectReason
                model.act { try await $0.reject(run: runId, step: sid, reason: reason) }
                rejectReason = ""
            }
            Button("Cancel", role: .cancel) {}
        } message: { Text("The run will be cancelled.") }
    }

    func header(_ run: Run) -> some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Run #\(run.id) · \(run.workflowName ?? "") v\(run.workflowVersion ?? 0)").font(.title3.bold())
                Text(model.channelName(run.channelId)).foregroundStyle(.secondary)
            }
            StatusPill(status: run.status)
            Spacer()
            Menu {
                ForEach(steps) { s in
                    Button(s.stepId) { model.act { try await $0.rerun(run: runId, from: s.stepId) } }
                }
            } label: { Label("Rerun from…", systemImage: "arrow.counterclockwise") }
                .fixedSize()
            Button(role: .destructive) { model.act { try await $0.cancel(run: runId) } } label: {
                Label("Cancel", systemImage: "stop.fill")
            }
            .disabled(![.queued, .running, .waitingApproval, .waitingLimit].contains(run.status))
        }
        .padding(12)
    }

    func footer(_ run: Run) -> some View {
        HStack {
            ProgressView(value: run.progress, total: 100).frame(width: 200)
            Text("\(Int(run.progress))%").monospacedDigit()
            if let e = run.error { Text(e).foregroundStyle(.red).lineLimit(1).help(e) }
            Spacer()
            Text("Total \(Fmt.duration(run.startedAt, run.finishedAt))")
            Text("·")
            Text(Fmt.usd(run.costUsd) + (perVideoCap.map { " / \(Fmt.usd($0)) cap" } ?? ""))
        }
        .font(.callout).foregroundStyle(.secondary).padding(10)
    }
}

struct StepRow: View {
    let step: StepRun
    let runId: Int
    @Binding var expanded: Bool
    @Binding var preview: URL?
    let onApprove: () -> Void
    let onReject: () -> Void
    let onTerminal: (String) -> Void
    @Environment(AppModel.self) private var model
    @State private var history: [String] = []

    var artifacts: [Artifact] { (model.store.artifacts[runId] ?? []).filter { $0.stepRunId == step.id } }
    var terminalId: String? { model.store.stepTerminals["\(runId)/\(step.stepId)"] }
    var liveLogs: [String] { model.store.logs[step.id] ?? [] }

    var body: some View {
        DisclosureGroup(isExpanded: $expanded) {
            VStack(alignment: .leading, spacing: 8) {
                if let e = step.error { Text(e).foregroundStyle(.red).textSelection(.enabled) }
                if step.status == .waitingLimit, let r = step.retryAt {
                    Label("Retrying at \(Fmt.time(r))", systemImage: "hourglass").foregroundStyle(.yellow)
                }
                if !artifacts.isEmpty {
                    ScrollView(.horizontal) {
                        HStack {
                            ForEach(artifacts) { a in
                                Button { preview = URL(fileURLWithPath: a.path) } label: {
                                    Label(a.label.isEmpty ? URL(fileURLWithPath: a.path).lastPathComponent : a.label,
                                          systemImage: icon(a.kind))
                                }
                                .buttonStyle(.bordered).controlSize(.small)
                            }
                        }
                    }
                }
                let lines = history + liveLogs.filter { !history.contains($0) }
                ScrollView {
                    Text(lines.suffix(300).joined(separator: "\n"))
                        .font(.system(.caption, design: .monospaced))
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .textSelection(.enabled)
                }
                .frame(minHeight: 40, maxHeight: 220)
                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 6))
            }
            .padding(.vertical, 4)
            .task(id: expanded) {
                guard expanded else { return }
                history = (try? await model.client?.logs(run: runId, step: step.stepId))?.map(\.line) ?? []
            }
        } label: {
            HStack(spacing: 10) {
                Image(systemName: step.status.icon).foregroundStyle(step.status.color)
                    .symbolEffect(.pulse, isActive: step.status == .running)
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text(step.stepId).font(.body.monospaced())
                        Text(step.type).font(.caption).foregroundStyle(.secondary)
                        if step.attempts > 1 { Text("attempt \(step.attempts)").font(.caption).foregroundStyle(.orange) }
                    }
                    if !step.message.isEmpty { Text(step.message).font(.caption).foregroundStyle(.secondary).lineLimit(1) }
                }
                Spacer()
                if step.status == .running || (step.progress > 0 && step.progress < 100) {
                    ProgressView(value: step.progress, total: 100).frame(width: 120)
                    Text("\(Int(step.progress))%").font(.caption.monospacedDigit()).frame(width: 36, alignment: .trailing)
                }
                if let terminalId {
                    Button { onTerminal(terminalId) } label: { Image(systemName: "terminal") }
                        .buttonStyle(.borderless).help("Open agent terminal")
                }
                if step.status == .waitingApproval {
                    Button("Approve", action: onApprove).buttonStyle(.borderedProminent).controlSize(.small)
                    Button("Reject", role: .destructive, action: onReject).controlSize(.small)
                }
                Text(Fmt.duration(step.startedAt, step.finishedAt)).font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary).frame(width: 56, alignment: .trailing)
            }
        }
    }

    func icon(_ kind: String) -> String {
        switch kind {
        case "video": "film"
        case "audio": "waveform"
        case "image": "photo"
        case "json": "curlybraces"
        case "dir": "folder"
        default: "doc.text"
        }
    }
}
