import StudioCore
import SwiftUI

extension StepStatus {
    var icon: String {
        switch self {
        case .pending: "circle"
        case .running: "circle.dotted.circle"
        case .succeeded: "checkmark.circle.fill"
        case .failed: "xmark.octagon.fill"
        case .skipped: "arrow.uturn.forward.circle"
        case .waitingApproval: "hand.raised.circle.fill"
        case .waitingLimit: "hourglass.circle.fill"
        case .cancelled: "slash.circle"
        case .unknown: "questionmark.circle"
        }
    }
    var color: Color {
        switch self {
        case .succeeded: .green
        case .failed: .red
        case .running: .accentColor
        case .waitingApproval: .orange
        case .waitingLimit: .yellow
        default: .secondary
        }
    }
}

extension RunStatus {
    var label: String { rawValue.replacingOccurrences(of: "_", with: " ").capitalized }
    var color: Color {
        switch self {
        case .succeeded: .green
        case .failed: .red
        case .running, .queued: .accentColor
        case .waitingApproval: .orange
        case .waitingLimit, .blockedBudget: .yellow
        default: .secondary
        }
    }
}

struct StatusPill: View {
    let status: RunStatus
    var body: some View {
        Text(status.label)
            .font(.caption.weight(.semibold))
            .padding(.horizontal, 8).padding(.vertical, 2)
            .background(status.color.opacity(0.18), in: Capsule())
            .foregroundStyle(status.color)
    }
}

enum Fmt {
    static let iso: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter(); f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]; return f
    }()
    static let isoPlain = ISO8601DateFormatter()

    static func date(_ s: String?) -> Date? {
        guard let s else { return nil }
        return iso.date(from: s) ?? isoPlain.date(from: s) ?? SqlTime.parse(s)
    }

    static func duration(_ start: String?, _ end: String?) -> String {
        guard let a = date(start) else { return "" }
        let secs = Int((date(end) ?? Date()).timeIntervalSince(a))
        return secs >= 60 ? "\(secs / 60)m\(secs % 60)s" : "\(secs)s"
    }

    static func time(_ s: String?) -> String {
        guard let d = date(s) else { return s ?? "" }
        return d.formatted(date: .abbreviated, time: .shortened)
    }

    static func usd(_ v: Double?) -> String { String(format: "$%.2f", v ?? 0) }
}
