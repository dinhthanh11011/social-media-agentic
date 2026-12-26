import Foundation

public enum DeepLink: Equatable, Sendable {
    case run(Int)
    case workflow(String)
    case terminal(String)
    case page(String)
    case channelSettings(Int)

    public init?(url: URL) {
        guard url.scheme == "socialagentic", let host = url.host else { return nil }
        let arg = url.pathComponents.dropFirst().first ?? ""
        switch host {
        case "run": guard let id = Int(arg) else { return nil }; self = .run(id)
        case "workflow": guard !arg.isEmpty else { return nil }; self = .workflow(arg)
        case "terminal": guard !arg.isEmpty else { return nil }; self = .terminal(arg)
        case "page": guard !arg.isEmpty else { return nil }; self = .page(arg)
        case "channel-settings": guard let id = Int(arg) else { return nil }; self = .channelSettings(id)
        default: return nil
        }
    }
}

/// SQLite CURRENT_TIMESTAMP values ("yyyy-MM-dd HH:mm:ss", UTC).
public enum SqlTime {
    static let f: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX"); f.timeZone = TimeZone(identifier: "UTC")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f
    }()
    public static func parse(_ s: String) -> Date? { f.date(from: s) }
}
