import QuickLook
import StudioCore
import AVKit
import SwiftUI

/// One run: summary and pipeline on top, steps in the middle, the selected step's log and files below.
struct RunDetailView: View {
    let runId: Int
    @Environment(AppModel.self) private var model
    @State private var picked: String?
    @State private var preview: URL?
    @State private var rejecting: StepRun?
    @State private var confirmCancel = false
    @State private var rejectReason = ""
    @State private var perVideoCap: Double?

    private var run: Run? { model.store.runs[runId] }
    private var steps: [StepRun] { model.store.steps[runId] ?? [] }
    /// Follows the most relevant step until the user picks one.
    private var current: StepRun? { steps.first { $0.stepId == picked } ?? StepFocus.pick(steps) }

    var body: some View {
        VStack(spacing: 0) {
            if let run {
                header(run)
                if let gate = steps.first(where: { $0.status == .waitingApproval }) { approval(gate) }
                if let e = run.error, run.status != .cancelled { problem(e) }
                Divider()
            }
            VSplitView {
                List(selection: Binding(get: { current?.stepId }, set: { picked = $0 })) {
                    ForEach(steps) { s in
                        StepRow(step: s).tag(s.stepId).contextMenu { stepMenu(s) }
                    }
                }
                .frame(minHeight: 140, idealHeight: 280)
                Group {
                    if let current { StepDetail(step: current, runId: runId, preview: $preview).id(current.id) }
                    else { ProgressView().controlSize(.small) }
                }
                .frame(maxWidth: .infinity, minHeight: 180, idealHeight: 280, maxHeight: .infinity)
            }
        }
        .task(id: runId) {
            await model.loadRun(runId)
            perVideoCap = (try? await model.client?.config(scope: run?.channelId == nil ? "global" : "channel",
                                                          scopeId: run?.channelId))?
                .effective["budget"]?["per_video_cap_usd"]?.doubleValue
        }
        .onChange(of: run?.status) { Task { await model.loadRun(runId) } }  // refreshes the cost
        .toolbar {
            ToolbarItem { Spacer() }
            ToolbarItemGroup {
                Menu {
                    ForEach(steps) { s in Button(Naming.humanize(s.stepId)) { rerun(s) } }
                } label: { Label("Run again from", systemImage: "arrow.counterclockwise") }
                    .help("Run again from a step").disabled(steps.isEmpty)
                Button { confirmCancel = true } label: { Label("Stop run", systemImage: "stop.fill") }
                    .help("Stop this run").disabled(!canStop)
            }
        }
        .confirmationDialog("Stop this run?", isPresented: $confirmCancel) {
            Button("Stop run", role: .destructive) { model.act { try await $0.cancel(run: runId) } }
            Button("Keep running", role: .cancel) {}
        } message: { Text("Finished steps are kept. You can run it again from any step.") }
        .quickLookPreview($preview)
        .alert("Reject \(Naming.humanize(rejecting?.stepId ?? ""))?",
               isPresented: Binding(get: { rejecting != nil }, set: { if !$0 { rejecting = nil } }), presenting: rejecting) { s in
            TextField("Reason (optional)", text: $rejectReason)
            Button("Reject", role: .destructive) {
                let reason = rejectReason
                model.act { try await $0.reject(run: runId, step: s.stepId, reason: reason) }
                rejectReason = ""
            }
            Button("Cancel", role: .cancel) {}
        } message: { _ in Text("The run stops here.") }
    }

    private var canStop: Bool {
        guard let run else { return false }
        return run.status.isLive || run.status == .waitingApproval
    }

    private func rerun(_ s: StepRun) { picked = nil; model.rerun(run: runId, from: s.stepId) }

    @ViewBuilder private func stepMenu(_ s: StepRun) -> some View {
        Button("Run again from here", systemImage: "arrow.counterclockwise") { rerun(s) }
        if let t = model.store.stepTerminals["\(runId)/\(s.stepId)"] {
            Button("Open terminal", systemImage: "terminal") { model.open(.terminal(t)) }
        }
    }

    private func header(_ run: Run) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("\(Naming.humanize(run.workflowName ?? "Run")) #\(run.id)").font(.title2.weight(.semibold))
                    Text(subtitle(run)).foregroundStyle(.secondary)
                }
                Spacer()
                VStack(alignment: .trailing, spacing: 2) {
                    StatusBadge(status: run.status).font(.headline)
                    HStack(spacing: 12) {
                        Elapsed(start: run.startedAt, end: run.finishedAt).help("Total time")
                        Text(Fmt.usd(run.costUsd) + (perVideoCap.map { " of \(Fmt.usd($0))" } ?? ""))
                            .monospacedDigit().help("Cost, and the limit per video")
                    }
                    .foregroundStyle(.secondary)
                }
            }
            PipelineStrip(steps: steps, height: 14, selected: current?.stepId) { picked = $0 }
        }
        .padding(16)
    }

    private func subtitle(_ run: Run) -> String {
        let who = run.channelId == nil ? "No channel" : model.channelName(run.channelId)
        return "\(who), started \(Fmt.time(run.startedAt ?? run.createdAt)), workflow version \(run.workflowVersion ?? 0)"
    }

    private func approval(_ s: StepRun) -> some View {
        HStack(spacing: 10) {
            Image(systemName: "hand.raised.fill").foregroundStyle(.orange)
            VStack(alignment: .leading, spacing: 1) {
                Text("\(Naming.humanize(s.stepId)) is ready for your approval").fontWeight(.medium)
                Text("Check its files and output below. The next steps wait for you.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            Spacer()
            Button("Reject…") { rejecting = s }
            Button("Approve") { picked = nil; model.approve(run: runId, step: s.stepId) }
                .buttonStyle(.borderedProminent).keyboardShortcut(.return, modifiers: .command)
                .help("Approve and continue (⌘↩)")
        }
        .padding(.horizontal, 16).padding(.vertical, 10)
        .background(.orange.opacity(0.12))
    }

    private func problem(_ text: String) -> some View {
        Label { Text(text).textSelection(.enabled).lineLimit(3) } icon: {
            Image(systemName: "xmark.octagon.fill").foregroundStyle(.red)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16).padding(.vertical, 10)
        .background(.red.opacity(0.1))
    }
}

struct StepRow: View {
    let step: StepRun
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: step.status.icon).foregroundStyle(step.status.color).imageScale(.large)
                .symbolEffect(.pulse, isActive: step.status == .running && !reduceMotion)
                .frame(width: 20).accessibilityLabel(step.status.label)
            Text(Naming.humanize(step.stepId)).foregroundStyle(step.status == .pending ? .secondary : .primary)
                .lineLimit(1).layoutPriority(1)
            if step.gate == true, step.status != .waitingApproval {
                Image(systemName: "hand.raised").foregroundStyle(.secondary).help("Asks for your approval when done")
                    .accessibilityLabel("Asks for approval")
            }
            Text(note).foregroundStyle(.secondary).lineLimit(1)
            Spacer(minLength: 8)
            if step.status == .running {
                ProgressView(value: step.progress, total: 100).frame(width: 90)
                Text("\(Int(step.progress))%").monospacedDigit().foregroundStyle(.secondary)
            }
            Elapsed(start: step.startedAt, end: step.finishedAt).foregroundStyle(.secondary)
                .frame(minWidth: 52, alignment: .trailing)
        }
        .padding(.vertical, 3)
    }

    private var note: String {
        switch step.status {
        case .failed: step.error ?? "Failed"
        case .waitingApproval, .skipped, .cancelled: step.status.label
        case .waitingLimit: step.retryAt.map { "Continues at \(Fmt.time($0))" } ?? step.status.label
        case .running: step.attempts > 1 ? "Attempt \(step.attempts). \(step.message)" : step.message
        case .succeeded: step.message
        default: ""
        }
    }
}

struct StepDetail: View {
    enum Tab: String, CaseIterable { case log = "Log", files = "Files", output = "Output" }
    let step: StepRun
    let runId: Int
    @Binding var preview: URL?
    @Environment(AppModel.self) private var model
    @State private var tab: Tab = .log
    @State private var history: [String] = []
    /// Live lines already included in `history`.
    @State private var seen = 0

    /// A step that ran again wrote the same files again: only the newest entry of a path is shown.
    private var files: [Artifact] {
        let all = (model.store.artifacts[runId] ?? []).filter { $0.stepRunId == step.id }
        let newest = Dictionary(all.map { ($0.path, $0.id) }, uniquingKeysWith: max)
        return all.filter { newest[$0.path] == $0.id }
    }
    private var videos: [Artifact] { files.filter { $0.kind == "video" } }
    private var script: Script? { step.outputJson.flatMap { try? JSONDecoder().decode(Script.self, from: Data($0.utf8)) } }
    private var terminal: String? { model.store.stepTerminals["\(runId)/\(step.stepId)"] }
    private var lines: [String] { history + (model.store.logs[step.id] ?? []).dropFirst(seen) }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                Text(Naming.humanize(step.stepId)).font(.headline).lineLimit(1)
                Text(step.type).foregroundStyle(.secondary).lineLimit(1)
                Spacer()
                if let terminal {
                    Button { model.open(.terminal(terminal)) } label: { Label("Terminal", systemImage: "terminal") }
                        .help("Open this agent's terminal")
                }
                Picker("Show", selection: $tab) {
                    ForEach(Tab.allCases, id: \.self) { t in
                        Text(t == .files && !files.isEmpty ? "Files (\(files.count))" : t.rawValue).tag(t)
                    }
                }
                .pickerStyle(.segmented).labelsHidden().fixedSize()
            }
            .padding(.horizontal, 16).padding(.vertical, 8)
            Divider()
            if let e = step.error {
                Text(e).foregroundStyle(.red).textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 16).padding(.vertical, 8)
            }
            switch tab {
            case .log: log
            case .files: fileList
            case .output: output
            }
        }
        .task(id: step.startedAt) {
            guard let got = try? await model.client?.logs(run: runId, step: step.stepId) else { return }
            history = got.map(\.line)
            seen = model.store.logs[step.id]?.count ?? 0
        }
        .onAppear { if step.status == .waitingApproval && !files.isEmpty { tab = .files } }
    }

    private var log: some View {
        let shown = lines.suffix(1000)
        return ScrollView {
            Text(shown.joined(separator: "\n"))
                .font(.callout.monospaced()).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 16).padding(.vertical, 10)
        }
        .defaultScrollAnchor(.bottom, for: .sizeChanges)
        .overlay {
            if shown.isEmpty {
                empty(step.status == .pending ? "This step has not started." : "This step wrote no log.")
            }
        }
        .contextMenu {
            Button("Copy log") {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(lines.joined(separator: "\n"), forType: .string)
            }
        }
    }

    private var fileList: some View {
        HStack(spacing: 0) {
            if !videos.isEmpty {
                VideoPreview(videos: videos).frame(minWidth: 240, maxWidth: 420)
                Divider()
            }
            rows
        }
    }

    private var rows: some View {
        List(files) { a in
            let url = URL(fileURLWithPath: a.path)
            HStack {
                Button { preview = url } label: {
                    Label {
                        Text(a.label.isEmpty ? url.lastPathComponent : a.label)
                    } icon: {
                        if a.kind == "image" { Thumbnail(url: url) } else { Image(systemName: icon(a.kind)) }
                    }
                        .frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
                }
                .buttonStyle(.plain).help("Preview")
                Button { NSWorkspace.shared.activateFileViewerSelecting([url]) } label: {
                    Label("Show in Finder", systemImage: "folder").labelStyle(.iconOnly)
                }
                .buttonStyle(.borderless).help("Show in Finder")
            }
        }
        .overlay { if files.isEmpty { empty("This step has no files.") } }
    }

    private var output: some View {
        let text = Self.pretty(step.outputJson)
        return ScrollView {
            Group {
                if let script { ScriptText(script: script) } else { Text(text).font(.callout.monospaced()) }
            }
            .textSelection(.enabled)
            .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 16).padding(.vertical, 10)
        }
        .overlay { if text.isEmpty { empty("This step has no output.") } }
    }

    private func empty(_ text: String) -> some View { Text(text).foregroundStyle(.secondary) }

    static func pretty(_ json: String?) -> String {
        guard let json, let obj = try? JSONSerialization.jsonObject(with: Data(json.utf8)),
              let d = try? JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        else { return json ?? "" }
        return String(decoding: d, as: UTF8.self)
    }

    private func icon(_ kind: String) -> String {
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

/// Plays the finished video in the shape the user picks.
private struct VideoPreview: View {
    let videos: [Artifact]
    @State private var chosen: String?
    @State private var player = AVPlayer()

    private var path: String { chosen.flatMap { c in videos.first { $0.path == c }?.path } ?? videos[0].path }

    var body: some View {
        VStack(spacing: 8) {
            VideoPlayer(player: player)
            if videos.count > 1 {
                Picker("Shape", selection: Binding(get: { path }, set: { chosen = $0 })) {
                    ForEach(videos) { Text(ConfigCatalog.choice($0.label)).tag($0.path) }
                }
                .pickerStyle(.segmented).labelsHidden()
            }
        }
        .padding(12)
        // The id changes with every new render, even when the path stays the same.
        .task(id: videos.first { $0.path == path }?.id) {
            player.replaceCurrentItem(with: AVPlayerItem(url: URL(fileURLWithPath: path)))
        }
        .onDisappear { player.pause() }
    }
}

private struct Thumbnail: View {
    let url: URL
    @State private var image: NSImage?

    var body: some View {
        Group {
            if let image { Image(nsImage: image).resizable().scaledToFill() } else { Image(systemName: "photo") }
        }
        .frame(width: 44, height: 44).clipShape(RoundedRectangle(cornerRadius: 5))
        .task(id: url) {
            let options = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceThumbnailMaxPixelSize: 120] as CFDictionary
            guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
                  let cg = CGImageSourceCreateThumbnailAtIndex(src, 0, options) else { return }
            image = NSImage(cgImage: cg, size: .zero)
        }
    }
}

/// The spoken script, scene by scene, instead of its JSON.
private struct ScriptText: View {
    let script: Script

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(script.title).font(.title3.weight(.semibold))
            ForEach(Array(script.scenes.enumerated()), id: \.offset) { i, scene in
                VStack(alignment: .leading, spacing: 2) {
                    Text("Scene \(i + 1), \(scene.beat)").font(.callout).foregroundStyle(.secondary)
                    Text(scene.lines.map(\.say).joined(separator: " "))
                }
            }
        }
        .frame(maxWidth: 620, alignment: .leading)
    }
}
