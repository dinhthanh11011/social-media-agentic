import StudioCore
import SwiftUI

struct WorkflowsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HSplitView {
            List(model.workflows, selection: Bindable(model).selectedWorkflow) { w in
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text(Naming.humanize(w.name)).fontWeight(.semibold)
                        if model.workflowDrafts[w.name] != nil {
                            Text("Edited").font(.callout).foregroundStyle(.secondary)
                        }
                    }
                    Text(w.steps == 1 ? "1 step" : "\(w.steps) steps").font(.callout).foregroundStyle(.secondary)
                }
                .padding(.vertical, 4).listRowSeparator(.hidden).tag(w.name)
                .contextMenu { Button("Run…") { model.newRun = NewRunRequest(workflow: w.name) } }
            }
            .frame(minWidth: 200, idealWidth: 230, maxWidth: 250)
            Group {
                if let name = model.selectedWorkflow { WorkflowEditor(name: name).id(name) }
                else {
                    ContentUnavailableView("No workflow selected", systemImage: "point.3.connected.trianglepath.dotted",
                                           description: Text("Choose a workflow to change its steps."))
                }
            }
            .frame(minWidth: 560, maxWidth: .infinity, maxHeight: .infinity)
        }
        .onAppear { if model.selectedWorkflow == nil { model.selectedWorkflow = model.workflows.first?.name } }
    }
}
