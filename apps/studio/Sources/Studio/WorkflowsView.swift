import StudioCore
import SwiftUI

struct WorkflowsView: View {
    enum Tab: String, CaseIterable { case runs = "Runs", templates = "Templates" }
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(spacing: 0) {
            Picker("", selection: Bindable(model).runsTab) {
                ForEach(Tab.allCases, id: \.self) { Text($0.rawValue) }
            }
            .pickerStyle(.segmented).labelsHidden().frame(width: 260).padding(10)
            Divider()
            switch model.runsTab {
            case .runs: RunsBrowser()
            case .templates: TemplatesBrowser()
            }
        }
    }
}

// MARK: runs

struct RunsBrowser: View {
    @Environment(AppModel.self) private var model
    @State private var channelFilter: Int? = nil
    @State private var statusFilter: RunStatus? = nil

    var filtered: [Run] {
        model.store.sortedRuns.filter {
            (channelFilter == nil || $0.channelId == channelFilter) && (statusFilter == nil || $0.status == statusFilter)
        }
    }

    var body: some View {
        HSplitView {
            VStack(spacing: 0) {
                HStack {
                    Picker("Channel", selection: $channelFilter) {
                        Text("All channels").tag(Int?.none)
                        ForEach(model.channels) { Text($0.name).tag(Int?.some($0.id)) }
                    }
                    Picker("Status", selection: $statusFilter) {
                        Text("Any status").tag(RunStatus?.none)
                        ForEach(RunStatus.allCases.filter { $0 != .unknown }, id: \.self) { Text($0.label).tag(RunStatus?.some($0)) }
                    }
                }
                .labelsHidden().padding(8)
                List(filtered, selection: Bindable(model).selectedRun) { r in
                    RunRow(run: r, channel: model.channelName(r.channelId)).tag(r.id)
                }
                .overlay { if filtered.isEmpty { ContentUnavailableView("No runs", systemImage: "tray") } }
            }
            .frame(minWidth: 300, idealWidth: 340, maxWidth: 420)
            Group {
                if let selection = model.selectedRun { RunDetailView(runId: selection).id(selection) }
                else { ContentUnavailableView("Select a run", systemImage: "point.3.connected.trianglepath.dotted") }
            }
            .frame(minWidth: 560, maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

struct RunRow: View {
    let run: Run
    let channel: String
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text("#\(run.id) \(run.workflowName ?? "")").font(.headline)
                Spacer()
                StatusPill(status: run.status)
            }
            ProgressView(value: run.progress, total: 100).controlSize(.small)
            HStack {
                Text(channel)
                if let s = run.currentStep { Text("· \(s)") }
                Spacer()
                Text(Fmt.time(run.createdAt))
            }
            .font(.caption).foregroundStyle(.secondary)
        }
        .padding(.vertical, 4)
    }
}

// MARK: templates

struct TemplatesBrowser: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HSplitView {
            List(model.workflows, selection: Bindable(model).selectedWorkflow) { w in
                VStack(alignment: .leading, spacing: 2) {
                    Text(w.name).font(.headline)
                    Text("v\(w.version) · \(w.steps) steps").font(.caption).foregroundStyle(.secondary)
                    if !w.description.isEmpty {
                        Text(w.description).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                    }
                }
                .padding(.vertical, 3).tag(w.name)
            }
            .frame(minWidth: 220, idealWidth: 260, maxWidth: 340)
            Group {
                if let selection = model.selectedWorkflow { WorkflowEditor(name: selection).id(selection) }
                else { ContentUnavailableView("Select a workflow", systemImage: "list.bullet.rectangle") }
            }
            .frame(minWidth: 600, maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}
