import Foundation

public protocol WebSocketConnection: AnyObject, Sendable {
    func receive() async throws -> String
    func cancel()
}

public protocol WebSocketConnecting: Sendable {
    func connect(_ url: URL) -> WebSocketConnection
}

final class URLSessionWS: WebSocketConnection, @unchecked Sendable {
    let task: URLSessionWebSocketTask
    init(_ t: URLSessionWebSocketTask) { task = t; t.resume() }
    func receive() async throws -> String {
        switch try await task.receive() {
        case .string(let s): return s
        case .data(let d): return String(decoding: d, as: UTF8.self)
        @unknown default: return ""
        }
    }
    func cancel() { task.cancel(with: .goingAway, reason: nil) }
}

public struct URLSessionConnector: WebSocketConnecting {
    public init() {}
    public func connect(_ url: URL) -> WebSocketConnection { URLSessionWS(URLSession.shared.webSocketTask(with: url)) }
}

/// Engine events with automatic reconnect; resumes from the last seen id so nothing is missed.
public final class EventStream: @unchecked Sendable {
    let baseURL: URL, token: String, connector: WebSocketConnecting, backoff: [Double]
    public private(set) var lastId: Int
    public var onConnectionChange: (@Sendable (Bool) -> Void)?

    public init(baseURL: URL, token: String, connector: WebSocketConnecting = URLSessionConnector(),
                backoff: [Double] = [1, 2, 4, 8, 16, 30], sinceId: Int = 0) {
        self.baseURL = baseURL; self.token = token; self.connector = connector; self.backoff = backoff
        lastId = sinceId
    }

    func url() -> URL {
        var c = URLComponents(url: baseURL.appendingPathComponent("/events"), resolvingAgainstBaseURL: false)!
        c.scheme = baseURL.scheme == "https" ? "wss" : "ws"
        c.queryItems = [URLQueryItem(name: "since_id", value: String(lastId)), URLQueryItem(name: "token", value: token)]
        return c.url!
    }

    public func events() -> AsyncStream<EngineEvent> {
        AsyncStream { cont in
            let task = Task {
                var attempt = 0
                while !Task.isCancelled {
                    let conn = connector.connect(url())
                    var announced = false
                    do {
                        while !Task.isCancelled {
                            let text = try await conn.receive()
                            // The engine greets every connection, so this also covers an engine with nothing to say.
                            if !announced { announced = true; onConnectionChange?(true) }
                            guard let e = try? JSONDecoder().decode(EngineEvent.self, from: Data(text.utf8)) else { continue }
                            attempt = 0
                            if e.id <= lastId { continue }
                            lastId = e.id
                            cont.yield(e)
                        }
                    } catch {
                        conn.cancel()
                        onConnectionChange?(false)
                        let delay = backoff[min(attempt, backoff.count - 1)]
                        attempt += 1
                        if delay > 0 { try? await Task.sleep(nanoseconds: UInt64(delay * 1e9)) } else { await Task.yield() }
                    }
                }
                cont.finish()
            }
            cont.onTermination = { _ in task.cancel() }
        }
    }
}
