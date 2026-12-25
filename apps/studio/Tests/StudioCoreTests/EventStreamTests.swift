import XCTest
@testable import StudioCore

final class MockConnection: WebSocketConnection, @unchecked Sendable {
    var messages: [String]
    init(_ m: [String]) { messages = m }
    func receive() async throws -> String {
        if messages.isEmpty { throw URLError(.networkConnectionLost) }
        return messages.removeFirst()
    }
    func cancel() {}
}

final class MockConnector: WebSocketConnecting, @unchecked Sendable {
    var urls: [URL] = []
    var scripts: [[String]]
    init(_ s: [[String]]) { scripts = s }
    func connect(_ url: URL) -> WebSocketConnection {
        urls.append(url)
        return MockConnection(scripts.isEmpty ? [] : scripts.removeFirst())
    }
}

final class EventStreamTests: XCTestCase {
    func ev(_ id: Int) -> String { #"{"id":\#(id),"ts":"t","type":"x","payload":{}}"# }

    func testIdleReconnectIsReportedAsOnline() async throws {
        let hello = #"{"id":0,"ts":"","type":"hello","payload":{}}"#
        let conn = MockConnector([[hello, ev(5)], [hello], [hello, ev(6)]])
        let stream = EventStream(baseURL: URL(string: "http://127.0.0.1:8765")!, token: "tok", connector: conn, backoff: [0], sinceId: 4)
        let seen = Box()
        stream.onConnectionChange = { seen.add($0) }
        for await e in stream.events() where e.id == 6 { break }
        XCTAssertEqual(Array(seen.values.prefix(5)), [true, false, true, false, true])
    }

    func testReconnectReplaysMissedEvents() async throws {
        let conn = MockConnector([[ev(5)], [ev(6)]])
        let stream = EventStream(baseURL: URL(string: "http://127.0.0.1:8765")!, token: "tok", connector: conn, backoff: [0])
        var got: [Int] = []
        for await e in stream.events() {
            got.append(e.id)
            if got.count == 2 { break }
        }
        XCTAssertEqual(got, [5, 6])
        XCTAssertTrue(conn.urls[0].absoluteString.contains("since_id=0"))
        XCTAssertTrue(conn.urls[1].absoluteString.contains("since_id=5"))
        XCTAssertTrue(conn.urls[1].absoluteString.hasPrefix("ws://"))
        XCTAssertTrue(conn.urls[1].absoluteString.contains("token=tok"))
    }
}

final class Box: @unchecked Sendable {
    private let lock = NSLock()
    private var v: [Bool] = []
    var values: [Bool] { lock.withLock { v } }
    func add(_ b: Bool) { lock.withLock { v.append(b) } }
}
