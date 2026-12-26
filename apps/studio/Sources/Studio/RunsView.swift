import StudioCore
import SwiftUI

struct RunsView: View {
    @Environment(AppModel.self) private var model
    @State private var channelFilter: Int?
    @State private var statusFilter: RunStatus?

    private var filtered: [Run] {
        model.store.sortedRuns.filter {
            (channelFilter == nil || $0.channelId == channelFilter) && (statusFilter == nil || $0.status == statusFilter)
        }
    }
    private var isFiltering: Bool { channelFilter != nil || statusFilter != nil }

    var body: some View {
        HSplitView {
            VStack(spacing: 0) {
                if isFiltering { filterBar }
                List(selection: Bindable(model).selectedRun) {
                    section("Needs you", filtered.filter(\.status.needsUser))
                    section("In progress", filtered.filter(\.status.isLive))
                    section("Finished", filtered.filter { !$0.status.needsUser && !$0.status.isLive })
                }
                .overlay { if filtered.isEmpty { empty } }
            }
            .frame(minWidth: 260, idealWidth: 300, maxWidth: 340)
            Group {
                if let id = model.selectedRun { RunDetailView(runId: id).id(id) }
                else {
                    ContentUnavailableView("No run selected", systemImage: "film.stack",
                                           description: Text("Choose a run to see its steps, logs and files."))
                }
            }
            .frame(minWidth: 520, maxWidth: .infinity, maxHeight: .infinity)
        }
        .onAppear {
            if model.selectedRun == nil {
                model.selectedRun = (filtered.first(where: \.status.needsUser) ?? filtered.first)?.id
            }
        }
        .toolbar {
            ToolbarItem { filterMenu }
            ToolbarItem(placement: .primaryAction) {
                Button { model.newRun = NewRunRequest() } label: { Label("New run", systemImage: "plus") }
                    .help("Start a workflow (⌘N)")
            }
        }
    }

    @ViewBuilder private func section(_ title: String, _ runs: [Run]) -> some View {
        if !runs.isEmpty {
            Section(title) { ForEach(runs) { r in RunRow(run: r).padding(.vertical, 4).tag(r.id) } }
        }
    }

    private var filterMenu: some View {
        Menu {
            Picker("Status", selection: $statusFilter) {
                Text("Any status").tag(RunStatus?.none)
                ForEach(RunStatus.allCases.filter { $0 != .unknown }, id: \.self) { Text($0.label).tag(RunStatus?.some($0)) }
            }
            Picker("Channel", selection: $channelFilter) {
                Text("All channels").tag(Int?.none)
                ForEach(model.channels) { Text($0.name).tag(Int?.some($0.id)) }
            }
        } label: { Label("Filter", systemImage: "line.3.horizontal.decrease") }
            .help("Filter runs by status or channel")
    }

    private var filterBar: some View {
        HStack {
            Text([statusFilter?.label, channelFilter.map(model.channelName)].compactMap { $0 }.joined(separator: ", "))
                .lineLimit(1)
            Spacer()
            Button("Clear filter", action: clear).buttonStyle(.link)
        }
        .font(.callout).padding(.horizontal, 12).padding(.vertical, 8)
        .overlay(alignment: .bottom) { Divider() }
    }

    private func clear() { statusFilter = nil; channelFilter = nil }

    @ViewBuilder private var empty: some View {
        if isFiltering {
            ContentUnavailableView {
                Label("No matching runs", systemImage: "line.3.horizontal.decrease")
            } actions: { Button("Clear filter", action: clear) }
        } else {
            ContentUnavailableView {
                Label("No runs yet", systemImage: "film.stack")
            } description: { Text("A run is one pass through a workflow.")
            } actions: { Button("New run") { model.newRun = NewRunRequest() } }
        }
    }
}

struct RunRow: View {
    let run: Run
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text(Naming.humanize(run.workflowName ?? "Run")).fontWeight(.semibold).lineLimit(1)
                Text("#\(run.id)").foregroundStyle(.secondary).monospacedDigit()
                Spacer(minLength: 8)
                StatusBadge(status: run.status).font(.callout)
            }
            RunStrip(runId: run.id)
            HStack {
                Text(detail).lineLimit(1)
                Spacer(minLength: 8)
                Text(Fmt.time(run.createdAt)).fixedSize()
            }
            .font(.callout).foregroundStyle(.secondary)
        }
        .accessibilityElement(children: .combine)
    }

    private var detail: String {
        if let step = StepFocus.pick(model.store.steps[run.id] ?? []),
           run.status.needsUser || run.status.isLive || run.status == .failed {
            return Naming.humanize(step.stepId) + (step.status == .running && !step.message.isEmpty ? ": \(step.message)" : "")
        }
        return run.channelId == nil ? "No channel" : model.channelName(run.channelId)
    }
}

struct NewRunSheet: View {
    let request: NewRunRequest
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var workflow = ""
    @State private var channel: Int?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("New run").font(.title3.weight(.semibold)).padding([.top, .horizontal], 20)
            Form {
                Picker("Workflow", selection: $workflow) {
                    ForEach(model.workflows) { Text(Naming.humanize($0.name)).tag($0.name) }
                }
                if let d = model.workflows.first(where: { $0.name == workflow })?.description, !d.isEmpty {
                    Text(d).font(.callout).foregroundStyle(.secondary)
                }
                Picker("Channel", selection: $channel) {
                    Text("No channel").tag(Int?.none)
                    ForEach(model.channels) { Text($0.name).tag(Int?.some($0.id)) }
                }
            }
            .formStyle(.grouped).scrollDisabled(true)
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Start run") { model.startRun(workflow: workflow, channel: channel); dismiss() }
                    .keyboardShortcut(.defaultAction).disabled(workflow.isEmpty)
            }
            .padding([.bottom, .horizontal], 20)
        }
        .frame(width: 440).fixedSize(horizontal: false, vertical: true)
        .onAppear {
            workflow = request.workflow ?? model.workflows.first?.name ?? ""
            channel = request.channel ?? (model.channels.count == 1 ? model.channels.first?.id : nil)
        }
    }
}
