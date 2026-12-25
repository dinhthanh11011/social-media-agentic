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
    @State private var paramsText: [String: String] = [:]
    @State private var badParams: Set<String> = []

    private var formDirty: Bool {
        guard let detail else { return false }
        return steps != EditableStep.from(def: detail.def) || description != (detail.def["description"]?.stringValue ?? "")
    }
    private var generated: String {
        formDirty ? WorkflowYAML.emit(name: name, description: description, steps: steps, trigger: detail?.def["trigger"])
            : detail?.yaml ?? ""
    }
    private var dirty: Bool { detail != nil && (advanced ? yaml != detail?.yaml : formDirty || !badParams.isEmpty) }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            if let error {
                Label { Text(error).textSelection(.enabled) } icon: {
                    Image(systemName: "xmark.octagon.fill").foregroundStyle(.red)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 16).padding(.vertical, 10).background(.red.opacity(0.1))
            }
            Divider()
            if advanced {
                TextEditor(text: $yaml).font(.body.monospaced()).padding(8)
            } else {
                form
            }
        }
        .task { await load(restoring: model.workflowDrafts[name]) }
        .onDisappear {
            guard detail != nil else { return }  // never loaded: keep the draft that is there
            model.workflowDrafts[name] = dirty
                ? WorkflowDraft(steps: steps, description: description, yaml: yaml, advanced: advanced,
                                paramsText: paramsText, badParams: badParams) : nil
        }
        .toolbar {
            ToolbarItemGroup {
                Button("Revert") { Task { await load(restoring: nil) } }.disabled(!dirty).help("Discard your changes")
                Button("Save") { Task { await save() } }.keyboardShortcut("s").disabled(!dirty || !badParams.isEmpty)
                    .help("Save as a new version (⌘S)")
            }
            ToolbarItem(placement: .primaryAction) {
                Button { model.newRun = NewRunRequest(workflow: name) } label: { Label("Run", systemImage: "play.fill") }
                    .help(dirty ? "Save your changes before running" : "Run this workflow").disabled(dirty)
            }
        }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            VStack(alignment: .leading, spacing: 2) {
                Text(Naming.humanize(name)).font(.title2.weight(.semibold))
                Text("Version \(detail?.version ?? 0)" + (dirty ? ", with unsaved changes" : "")).foregroundStyle(.secondary)
            }
            Spacer()
            Picker("Edit as", selection: Binding(get: { advanced }, set: { on in
                if on { yaml = generated }
                advanced = on
            })) {
                Text("Steps").tag(false)
                Text("YAML").tag(true)
            }
            .pickerStyle(.segmented).labelsHidden().fixedSize()
            .disabled(advanced ? yaml != generated : !badParams.isEmpty)
            .help(advanced && yaml != generated ? "Save or revert the YAML first" : "Edit as a list of steps or as YAML")
        }
        .padding(16)
    }

    private var form: some View {
        List {
            Section("Description") {
                TextField("What this workflow is for", text: $description, axis: .vertical).labelsHidden()
            }
            Section {
                ForEach($steps) { $s in
                    StepEditorRow(step: $s, stepTypes: detail?.stepTypes ?? [],
                                  paramsText: Binding(get: { paramsText[s.id] ?? s.params.display },
                                                      set: { setParams($0, of: $s) }),
                                  paramsInvalid: badParams.contains(s.id))
                }
                .onMove { steps.move(fromOffsets: $0, toOffset: $1) }
            } header: { Text("Steps") } footer: {
                Text("Drag to change the order shown here. A step always waits for the steps listed under Runs after.")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func setParams(_ text: String, of step: Binding<EditableStep>) {
        let id = step.wrappedValue.id
        paramsText[id] = text
        if let v = try? JSONDecoder().decode(JSONValue.self, from: Data(text.utf8)), v.objectValue != nil {
            step.wrappedValue.params = v
            badParams.remove(id)
        } else { badParams.insert(id) }
    }

    private func load(restoring draft: WorkflowDraft?) async {
        do {
            guard let d = try await model.client?.workflow(name) else { return }
            detail = d
            steps = draft?.steps ?? EditableStep.from(def: d.def)
            description = draft?.description ?? d.def["description"]?.stringValue ?? ""
            yaml = draft?.yaml ?? d.yaml
            if let draft { advanced = draft.advanced }
            paramsText = draft?.paramsText ?? [:]; badParams = draft?.badParams ?? []; error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func save() async {
        guard let client = model.client else { return }
        do {
            _ = try await client.saveWorkflow(name, yaml: advanced ? yaml : generated)
            await load(restoring: nil)
        } catch { self.error = error.localizedDescription }
    }
}

struct StepEditorRow: View {
    @Binding var step: EditableStep
    let stepTypes: [String]
    @Binding var paramsText: String
    let paramsInvalid: Bool
    @State private var expanded = false

    var body: some View {
        DisclosureGroup(isExpanded: $expanded) {
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 16, verticalSpacing: 10) {
                GridRow {
                    caption("Type")
                    Picker("Type", selection: $step.type) {
                        ForEach(stepTypes.contains(step.type) ? stepTypes : stepTypes + [step.type], id: \.self) { Text($0) }
                    }.labelsHidden().frame(maxWidth: 260)
                }
                GridRow {
                    caption("Runs after")
                    Text(step.needs.isEmpty ? "Nothing, starts right away" : step.needs.map(Naming.humanize).joined(separator: ", "))
                }
                GridRow {
                    caption("Retries")
                    Stepper("\(step.retries)", value: $step.retries, in: 0...10).monospacedDigit().fixedSize()
                }
                GridRow {
                    caption("Shares limit")
                    Picker("Shares limit", selection: Binding(get: { step.slot ?? "" }, set: { step.slot = $0.isEmpty ? nil : $0 })) {
                        Text("None").tag("")
                        Text("Renders").tag("renders")
                        Text("Agents").tag("agents")
                        Text("Browsers").tag("browsers")
                    }.labelsHidden().frame(maxWidth: 160)
                        .help("Steps that share a limit wait for each other. Set the limits in Settings, Parallel work.")
                }
                GridRow {
                    caption("Parameters")
                    VStack(alignment: .leading, spacing: 4) {
                        TextField("{}", text: $paramsText, axis: .vertical).font(.callout.monospaced())
                            .textFieldStyle(.roundedBorder).labelsHidden()
                        if paramsInvalid {
                            Text("Not a valid JSON object. Check quotes, commas and braces.").font(.callout).foregroundStyle(.red)
                        }
                    }
                }
            }
            .padding(.vertical, 8)
        } label: {
            HStack(spacing: 10) {
                Toggle("Use \(Naming.humanize(step.id))", isOn: $step.enabled).labelsHidden()
                    .toggleStyle(.switch).controlSize(.mini).help(step.enabled ? "Turn this step off" : "Turn this step on")
                Text(Naming.humanize(step.id)).foregroundStyle(step.enabled ? .primary : .secondary)
                Text(step.enabled ? step.type : "Off").foregroundStyle(.secondary)
                Spacer()
                if step.gateRule != nil {
                    Menu("Approval follows settings") {
                        Button("Always ask") { step.gateRule = nil; step.gate = true }
                        Button("Never ask") { step.gateRule = nil; step.gate = false }
                    }
                    .fixedSize().disabled(!step.enabled).help("Asks while Publishing is set to Review in Settings")
                } else {
                    Toggle("Ask for approval", isOn: $step.gate).toggleStyle(.checkbox).disabled(!step.enabled)
                        .help("Pause after this step until you approve it")
                }
            }
            .padding(.vertical, 3)
        }
    }

    private func caption(_ t: String) -> some View { Text(t).foregroundStyle(.secondary).gridColumnAlignment(.trailing) }
}
