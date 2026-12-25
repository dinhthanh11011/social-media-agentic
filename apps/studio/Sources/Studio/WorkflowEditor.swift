import StudioCore
import SwiftUI

struct WorkflowEditor: View {
    let name: String
    @Environment(AppModel.self) private var model
    @State private var detail: WorkflowDetail?
    @State private var steps: [EditableStep] = []
    @State private var description = ""
    @State private var yaml = ""
    @State private var advanced = false
    @State private var error: String?
    @State private var saved: Int?
    @State private var showRun = false
    @State private var paramsText: [String: String] = [:]

    var dirty: Bool {
        guard let detail else { return false }
        return advanced ? yaml != detail.yaml
            : steps != EditableStep.from(def: detail.def) || description != (detail.def["description"]?.stringValue ?? "")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            Divider()
            if advanced {
                TextEditor(text: $yaml).font(.system(.body, design: .monospaced)).padding(6)
            } else {
                stepTable
            }
            if let error {
                Text(error).foregroundStyle(.red).font(.callout).padding(8).textSelection(.enabled)
            }
        }
        .task { await load() }
        .sheet(isPresented: $showRun) { RunNowSheet(workflow: name) }
    }

    var header: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading) {
                Text(name).font(.title2.bold())
                Text("version \(detail?.version ?? 0)" + (saved.map { " · saved v\($0)" } ?? ""))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Toggle("Advanced: YAML", isOn: $advanced)
                .toggleStyle(.switch).controlSize(.small)
                .onChange(of: advanced) { _, on in
                    if on { yaml = WorkflowYAML.emit(name: name, description: description, steps: steps) }
                }
            Button("Revert") { Task { await load() } }.disabled(!dirty)
            Button("Save") { Task { await save() } }.keyboardShortcut("s").disabled(!dirty)
            Button { showRun = true } label: { Label("Run now", systemImage: "play.fill") }
                .buttonStyle(.borderedProminent)
        }
        .padding(12)
    }

    var stepTable: some View {
        List {
            Section {
                TextField("Description", text: $description, axis: .vertical)
            }
            Section("Steps (drag to reorder; dependencies stay as declared)") {
                ForEach($steps) { $s in
                    StepEditorRow(step: $s, stepTypes: detail?.stepTypes ?? [],
                                  paramsText: Binding(get: { paramsText[s.id] ?? s.params.display },
                                                      set: { paramsText[s.id] = $0 }),
                                  onParamsCommit: { text in
                                      if let v = try? JSONDecoder().decode(JSONValue.self, from: Data(text.utf8)) {
                                          s.params = v; error = nil
                                      } else { error = "Params of \(s.id) are not valid JSON" }
                                  })
                }
                .onMove { steps.move(fromOffsets: $0, toOffset: $1) }
            }
        }
    }

    func load() async {
        guard let d = try? await model.client?.workflow(name) else { return }
        detail = d
        steps = EditableStep.from(def: d.def)
        description = d.def["description"]?.stringValue ?? ""
        yaml = d.yaml
        paramsText = [:]
        error = nil
    }

    func save() async {
        guard let client = model.client else { return }
        let text = advanced ? yaml : WorkflowYAML.emit(name: name, description: description, steps: steps)
        do {
            saved = try await client.saveWorkflow(name, yaml: text)
            await load()
        } catch let e as EngineError {
            error = e.fieldError?.message ?? e.localizedDescription
        } catch { self.error = error.localizedDescription }
    }
}

struct StepEditorRow: View {
    @Binding var step: EditableStep
    let stepTypes: [String]
    @Binding var paramsText: String
    let onParamsCommit: (String) -> Void
    @State private var expanded = false

    var body: some View {
        DisclosureGroup(isExpanded: $expanded) {
            Grid(alignment: .leading, verticalSpacing: 6) {
                GridRow {
                    Text("Type").foregroundStyle(.secondary)
                    Picker("", selection: $step.type) {
                        ForEach(stepTypes.contains(step.type) ? stepTypes : stepTypes + [step.type], id: \.self) { Text($0) }
                    }.labelsHidden().frame(maxWidth: 260)
                }
                GridRow {
                    Text("Needs").foregroundStyle(.secondary)
                    Text(step.needs.isEmpty ? "—" : step.needs.joined(separator: ", "))
                }
                GridRow {
                    Text("Retries").foregroundStyle(.secondary)
                    Stepper("\(step.retries)", value: $step.retries, in: 0...10).frame(maxWidth: 120)
                }
                GridRow {
                    Text("Slot").foregroundStyle(.secondary)
                    Picker("", selection: Binding(get: { step.slot ?? "" }, set: { step.slot = $0.isEmpty ? nil : $0 })) {
                        Text("none").tag("")
                        Text("renders").tag("renders")
                        Text("agents").tag("agents")
                        Text("browsers").tag("browsers")
                    }.labelsHidden().frame(maxWidth: 160)
                }
                GridRow(alignment: .top) {
                    Text("Params").foregroundStyle(.secondary)
                    TextField("{}", text: $paramsText, axis: .vertical)
                        .font(.system(.callout, design: .monospaced))
                        .onSubmit { onParamsCommit(paramsText) }
                        .onChange(of: paramsText) { _, t in onParamsCommit(t) }
                }
            }
            .padding(.leading, 4).padding(.vertical, 4)
        } label: {
            HStack {
                Toggle("", isOn: $step.enabled).labelsHidden().help("Enabled")
                Text(step.id).font(.body.monospaced()).strikethrough(!step.enabled)
                Text(step.type).font(.caption).foregroundStyle(.secondary)
                Spacer()
                Toggle(isOn: $step.gate) { Label("Approval gate", systemImage: "hand.raised") }
                    .toggleStyle(.button).controlSize(.small)
            }
        }
    }
}

struct RunNowSheet: View {
    let workflow: String
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var channel: Int?

    var body: some View {
        Form {
            Picker("Channel", selection: $channel) {
                Text("No channel").tag(Int?.none)
                ForEach(model.channels) { Text($0.name).tag(Int?.some($0.id)) }
            }
        }
        .formStyle(.grouped)
        .frame(width: 380)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            ToolbarItem(placement: .confirmationAction) {
                Button("Start \(workflow)") {
                    model.act { c in
                        let id = try await c.startRun(workflow: workflow, channelId: channel)
                        await model.loadRun(id)
                    }
                    dismiss()
                }
            }
        }
    }
}
