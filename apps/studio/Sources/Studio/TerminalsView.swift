import StudioCore
import SwiftUI

/// Terminals page: the engine's terminals on the left, the selected one live on the right.
struct TerminalsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HSplitView {
            if !model.terminals.isEmpty { list }
            pane
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button { model.newClaudeTerminal() } label: { Label("New Claude terminal", systemImage: "plus") }
                    .help("New Claude terminal in this project (⌘T)")
            }
        }
        .task {
            model.terminals = (try? await model.client?.terminals()) ?? model.terminals
            if model.selectedTerminal == nil { model.selectedTerminal = model.terminals.last?.id }
        }
    }

    private var list: some View {
        List(model.terminals.reversed(), selection: Bindable(model).selectedTerminal) { t in
            HStack(spacing: 10) {
                Image(systemName: t.interactive ? "keyboard" : "sparkles").foregroundStyle(.secondary).frame(width: 20)
                VStack(alignment: .leading, spacing: 2) {
                    Text(t.interactive ? "\(t.title) (\(t.id))" : t.title).lineLimit(1)
                    Text(status(t)).font(.callout).foregroundStyle(failed(t) ? AnyShapeStyle(.red) : AnyShapeStyle(.secondary))
                }
            }
            .padding(.vertical, 3).tag(t.id)
        }
        .frame(minWidth: 190, idealWidth: 220, maxWidth: 240)
    }

    private var pane: some View {
        Group {
            if let tid = model.selectedTerminal, let client = model.client {
                TerminalPane(client: client, terminalId: tid).id(tid)
                    .padding(8).background(Color(nsColor: TerminalPane.background))
            } else {
                ContentUnavailableView {
                    Label("No terminal open", systemImage: "terminal")
                } description: {
                    Text("Agent steps open a terminal while they work. You can also talk to Claude directly.")
                } actions: { Button("New Claude terminal") { model.newClaudeTerminal() } }
            }
        }
        .frame(minWidth: 480, maxWidth: .infinity, maxHeight: .infinity)
    }

    private func failed(_ t: TerminalInfo) -> Bool { !t.running && (t.exitCode ?? 0) != 0 }

    private func status(_ t: TerminalInfo) -> String {
        if t.running { return t.interactive ? "Open, you can type" : "Working" }
        return failed(t) ? "Ended with error \(t.exitCode ?? 0)" : "Ended"
    }
}
