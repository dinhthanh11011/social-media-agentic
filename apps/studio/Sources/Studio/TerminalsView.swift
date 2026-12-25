import StudioCore
import SwiftUI

/// Terminals page: the engine's terminals on the left, the selected one live on the right.
struct TerminalsView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        HStack(spacing: 0) {
            List(model.terminals, selection: Bindable(model).selectedTerminal) { t in
                HStack(spacing: 8) {
                    Circle().fill(t.running ? Color.green : Color.secondary.opacity(0.5))
                        .frame(width: 8, height: 8)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(t.title).lineLimit(1)
                        Text(status(t)).font(.caption).foregroundStyle(.secondary)
                    }
                    Spacer()
                    if t.interactive { Image(systemName: "keyboard").foregroundStyle(.secondary) }
                }
                .tag(t.id)
            }
            .frame(width: 240)
            .overlay {
                if model.terminals.isEmpty {
                    ContentUnavailableView("No terminals", systemImage: "terminal",
                                           description: Text("Agent steps open one when they run."))
                }
            }

            Divider()
            Group {
                if let tid = model.selectedTerminal, let client = model.client {
                    TerminalPane(client: client, terminalId: tid)
                        .id(tid)
                } else {
                    ContentUnavailableView("Select a terminal", systemImage: "terminal",
                                           description: Text("Or start a new Claude terminal."))
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .toolbar {
            ToolbarItem {
                Button { model.newClaudeTerminal() } label: {
                    Label("New Claude terminal", systemImage: "plus.rectangle.on.rectangle")
                }
                .help("Start an interactive Claude terminal in the repo")
            }
        }
        .task { model.terminals = (try? await model.client?.terminals()) ?? model.terminals }
    }

    private func status(_ t: TerminalInfo) -> String {
        if t.running { return t.interactive ? "Interactive · running" : "Running" }
        return "Exited \(t.exitCode.map(String.init) ?? "–")"
    }
}
