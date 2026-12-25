import AppKit
import StudioCore
import SwiftTerm
import SwiftUI

/// Takes the keyboard as soon as it is shown.
final class RemoteTerminalView: TerminalView {
    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            self.window?.makeFirstResponder(self)
        }
    }
}

struct TerminalPane: NSViewRepresentable {
    let client: EngineClient
    let terminalId: String
    /// Size of the pane when last shown; new terminals start with it.
    static var lastSize: (cols: Int, rows: Int) {
        get {
            let v = UserDefaults.standard.array(forKey: "terminalSize") as? [Int] ?? []
            return v.count == 2 && v[0] >= 20 && v[1] >= 5 ? (min(v[0], 500), min(v[1], 300)) : (110, 45)
        }
        set { UserDefaults.standard.set([newValue.cols, newValue.rows], forKey: "terminalSize") }
    }
    static let background = NSColor(red: 0.08, green: 0.09, blue: 0.11, alpha: 1)

    func makeCoordinator() -> Coordinator { Coordinator(client: client, terminalId: terminalId) }

    func makeNSView(context: Context) -> RemoteTerminalView {
        let v = RemoteTerminalView(frame: NSRect(x: 0, y: 0, width: 300, height: 200))
        v.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        v.nativeForegroundColor = NSColor(white: 0.92, alpha: 1)
        v.nativeBackgroundColor = Self.background
        v.terminalDelegate = context.coordinator
        context.coordinator.attach(v)
        return v
    }

    func updateNSView(_ nsView: RemoteTerminalView, context: Context) {}

    static func dismantleNSView(_ nsView: RemoteTerminalView, coordinator: Coordinator) { coordinator.close() }

    final class Coordinator: TerminalViewDelegate {
        let client: EngineClient
        let terminalId: String
        var task: URLSessionWebSocketTask?
        private var pendingResize: DispatchWorkItem?

        init(client: EngineClient, terminalId: String) { self.client = client; self.terminalId = terminalId }

        func attach(_ view: RemoteTerminalView) {
            let t = URLSession.shared.webSocketTask(with: client.wsURL("/terminals/\(terminalId)"))
            task = t
            t.resume()
            receive(view)
        }

        func receive(_ view: RemoteTerminalView) {
            task?.receive { [weak self, weak view] result in
                guard let self, let view else { return }
                switch result {
                case .success(.data(let d)):
                    DispatchQueue.main.async { view.feed(byteArray: Array(d)[...]); view.needsDisplay = true }
                    self.receive(view)
                case .success(.string(let s)):
                    DispatchQueue.main.async { view.feed(text: s) }
                    self.receive(view)
                case .success:
                    self.receive(view)
                case .failure:
                    DispatchQueue.main.async { view.feed(text: "\r\n[terminal closed]\r\n") }
                }
            }
        }

        // Keystrokes go to the engine instead of a local process.
        func send(source: TerminalView, data: ArraySlice<UInt8>) {
            send(json: ["input": String(decoding: data, as: UTF8.self)])
        }
        /// Keeps the engine's PTY as wide as the pane, so full-screen programs wrap correctly.
        func sizeChanged(source: TerminalView, newCols: Int, newRows: Int) {
            guard newCols > 1, newRows > 1 else { return }
            // Layout passes through several sizes; only the one it settles on is sent.
            pendingResize?.cancel()
            let work = DispatchWorkItem { [weak self] in
                TerminalPane.lastSize = (newCols, newRows)
                self?.send(json: ["resize": [newCols, newRows]])
            }
            pendingResize = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15, execute: work)
        }
        func setTerminalTitle(source: TerminalView, title: String) {}
        func hostCurrentDirectoryUpdate(source: TerminalView, directory: String?) {}
        func scrolled(source: TerminalView, position: Double) {}
        func rangeChanged(source: TerminalView, startY: Int, endY: Int) {}

        func send(json: [String: Any]) {
            guard let data = try? JSONSerialization.data(withJSONObject: json) else { return }
            task?.send(.string(String(decoding: data, as: UTF8.self))) { _ in }
        }

        func close() { task?.cancel(with: .goingAway, reason: nil) }
    }
}
