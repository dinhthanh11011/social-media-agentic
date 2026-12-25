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
                .frame(minWidth: 1100, minHeight: 700)
                .task { model.start() }
                .onOpenURL { url in if let l = DeepLink(url: url) { model.open(l) } }
        }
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
        Text(model.online ? "Engine online" : "Engine offline")
        Text("\(model.activeRuns) running · \(model.waitingApprovals) waiting approval")
        Divider()
        Button("Open Studio") {
            openWindow(id: "main")
            NSApp.activate(ignoringOtherApps: true)
        }
        Button("Start Engine") { EngineControl.start() }
        Button("Stop Engine") { EngineControl.stop() }
        Divider()
        Button("Quit Studio") { NSApp.terminate(nil) }
    }
}
