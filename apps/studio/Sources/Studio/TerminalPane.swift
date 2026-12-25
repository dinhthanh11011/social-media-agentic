import AppKit
import StudioCore
import SwiftTerm
import SwiftUI

/// Terminal view whose keystrokes go to the engine instead of a local process.
final class RemoteTerminalView: TerminalView {
    var onInput: ((ArraySlice<UInt8>) -> Void)?
    nonisolated override func send(source: Terminal, data: ArraySlice<UInt8>) {
        let copy = Array(data)
        DispatchQueue.main.async { [weak self] in self?.onInput?(copy[...]) }
    }
}

struct TerminalPane: NSViewRepresentable {
    let client: EngineClient
    let terminalId: String

    func makeCoordinator() -> Coordinator { Coordinator(client: client, terminalId: terminalId) }

    func makeNSView(context: Context) -> RemoteTerminalView {
        let v = RemoteTerminalView(frame: NSRect(x: 0, y: 0, width: 900, height: 450))
        v.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        v.nativeForegroundColor = NSColor(white: 0.92, alpha: 1)
        v.nativeBackgroundColor = NSColor(red: 0.08, green: 0.09, blue: 0.11, alpha: 1)
        v.onInput = { bytes in context.coordinator.send(input: String(decoding: bytes, as: UTF8.self)) }
        context.coordinator.attach(v)
        return v
    }

    func updateNSView(_ nsView: RemoteTerminalView, context: Context) {}

    static func dismantleNSView(_ nsView: RemoteTerminalView, coordinator: Coordinator) { coordinator.close() }

    final class Coordinator {
        let client: EngineClient
        let terminalId: String
        var task: URLSessionWebSocketTask?

        init(client: EngineClient, terminalId: String) { self.client = client; self.terminalId = terminalId }

        func attach(_ view: RemoteTerminalView) {
            let t = URLSession.shared.webSocketTask(with: client.wsURL("/terminals/\(terminalId)"))
            task = t
            t.resume()
            receive(view)
            send(json: ["resize": [140, 40]])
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

        func send(input: String) { send(json: ["input": input]) }

        func send(json: [String: Any]) {
            guard let data = try? JSONSerialization.data(withJSONObject: json) else { return }
            task?.send(.string(String(decoding: data, as: UTF8.self))) { _ in }
        }

        func close() { task?.cancel(with: .goingAway, reason: nil) }
    }
}
