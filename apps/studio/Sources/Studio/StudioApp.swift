import AppKit
import StudioCore
import SwiftUI

@main
struct StudioApp: App {
    @State private var model = AppModel()

    init() { NSApplication.shared.setActivationPolicy(.regular) }

    var body: some Scene {
        Window("Studio", id: "main") {
            RootView()
                .environment(model)
                .frame(minWidth: 1000, minHeight: 640)
                .task { model.start() }
                .onOpenURL { url in if let l = DeepLink(url: url) { model.open(l) } }
        }
        .defaultSize(width: 1280, height: 820)
        .commands { StudioCommands(model: model) }
        MenuBarExtra {
            MenuBarContent().environment(model)
        } label: {
            Image(systemName: model.online ? "sparkles.tv.fill" : "sparkles.tv")
        }
    }
}

struct MenuBarContent: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        Text(model.online ? "Engine running" : "Engine not running")
        if model.online { Text("\(model.activeRuns) in progress, \(model.waitingApprovals) need approval") }
        Divider()
        ForEach(waiting) { r in
            Button("Review \(Naming.humanize(r.workflowName ?? "run")) #\(r.id)") { show(); model.open(.run(r.id)) }
        }
        Button("Open Studio", action: show)
        Divider()
        if model.online { Button("Stop engine") { Task.detached { EngineControl.stop() } } }
        else { Button("Start engine") { Task.detached { EngineControl.start() } } }
        Divider()
        Button("Quit Studio") { NSApp.terminate(nil) }
    }

    private var waiting: [Run] { Array(model.store.sortedRuns.filter { $0.status == .waitingApproval }.prefix(5)) }

    private func show() {
        openWindow(id: "main")
        NSApp.activate(ignoringOtherApps: true)
    }
}

struct StudioCommands: Commands {
    let model: AppModel

    var body: some Commands {
        SidebarCommands()
        CommandGroup(replacing: .appSettings) {
            Button("Settings…") { model.page = .settings }.keyboardShortcut(",")
        }
        CommandGroup(replacing: .newItem) {
            Button("New run…") { model.newRun = NewRunRequest() }.keyboardShortcut("n")
            Button("New Claude terminal") { model.newClaudeTerminal() }.keyboardShortcut("t")
        }
        CommandMenu("Go") {
            ForEach(Array(Page.main.enumerated()), id: \.element) { i, p in
                Button(p.title) { model.page = p }  // ⌘1 to ⌘9: the tenth page has none
                    .keyboardShortcut(i < 9 ? KeyboardShortcut(KeyEquivalent(Character("\(i + 1)"))) : nil)
            }
            Divider()
            Button("Reload") { Task { await model.reloadAll() } }.keyboardShortcut("r")
        }
    }
}
