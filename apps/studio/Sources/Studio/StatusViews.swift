import StudioCore
import SwiftUI

extension StepStatus {
    var label: String {
        switch self {
        case .pending: "Not started"
        case .running: "Running"
        case .succeeded: "Done"
        case .failed: "Failed"
        case .skipped: "Skipped"
        case .waitingApproval: "Needs approval"
        case .waitingLimit: "Waiting for usage limit"
        case .cancelled: "Cancelled"
        case .unknown: "Unknown"
        }
    }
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
        case .waitingApproval, .waitingLimit: .orange
        default: .secondary
        }
    }
}

extension RunStatus {
    var label: String {
        switch self {
        case .queued: "Queued"
        case .running: "Running"
        case .waitingApproval: "Needs approval"
        case .waitingLimit: "Waiting for usage limit"
        case .blockedBudget: "Over budget"
        case .succeeded: "Done"
        case .failed: "Failed"
        case .cancelled: "Cancelled"
        case .unknown: "Unknown"
        }
    }
    var icon: String {
        switch self {
        case .queued: "clock"
        case .running: "circle.dotted.circle"
        case .waitingApproval: "hand.raised.circle.fill"
        case .waitingLimit: "hourglass.circle.fill"
        case .blockedBudget: "dollarsign.circle.fill"
        case .succeeded: "checkmark.circle.fill"
        case .failed: "xmark.octagon.fill"
        case .cancelled: "slash.circle"
        case .unknown: "questionmark.circle"
        }
    }
    var color: Color {
        switch self {
        case .succeeded: .green
        case .failed: .red
        case .running, .queued: .accentColor
        case .waitingApproval, .waitingLimit, .blockedBudget: .orange
        default: .secondary
        }
    }
    var needsUser: Bool { self == .waitingApproval || self == .blockedBudget }
    var isLive: Bool { isActive || self == .waitingLimit }
}

/// Icon carries the colour; the words stay in the primary text colour so they are readable in both appearances.
struct StatusBadge: View {
    let status: RunStatus
    var body: some View {
        Label { Text(status.label) } icon: { Image(systemName: status.icon).foregroundStyle(status.color) }
            .labelStyle(TightLabel())
            .lineLimit(1).fixedSize()
    }
}

/// Explanation under a form section.
struct FormNote: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(text).font(.callout).foregroundStyle(.secondary).multilineTextAlignment(.leading)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct TightLabel: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 4) { configuration.icon; configuration.title }
    }
}

/// A run drawn like clips on an editing timeline: one segment per step, filled by its state.
struct PipelineStrip: View {
    let steps: [StepRun]
    var height: CGFloat = 6
    var selected: String?
    var onSelect: ((String) -> Void)?
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: height > 8 ? 3 : 2) {
            ForEach(steps) { s in
                if let onSelect {
                    Button { onSelect(s.stepId) } label: { segment(s).contentShape(Rectangle()) }
                        .buttonStyle(.plain)
                        .help("\(Naming.humanize(s.stepId)): \(s.status.label)")
                        .accessibilityLabel("\(Naming.humanize(s.stepId)), \(s.status.label)")
                } else { segment(s) }
            }
        }
        .frame(height: height)
        .accessibilityElement(children: onSelect == nil ? .ignore : .contain)
        .accessibilityLabel("\(steps.filter { $0.status == .succeeded }.count) of \(steps.count) steps done")
    }

    private func segment(_ s: StepRun) -> some View {
        let shape = RoundedRectangle(cornerRadius: min(3, height / 2))
        return GeometryReader { g in
            ZStack(alignment: .leading) {
                shape.fill(.quaternary)
                switch s.status {
                case .running:
                    Rectangle().fill(s.status.color).frame(width: max(height, g.size.width * s.progress / 100))
                        .animation(reduceMotion ? nil : .easeOut(duration: 0.3), value: s.progress)
                case .succeeded, .failed, .waitingApproval, .waitingLimit:
                    Rectangle().fill(s.status.color)
                default: EmptyView()
                }
            }
            .clipShape(shape)
            .overlay { if selected == s.stepId { shape.strokeBorder(.primary.opacity(0.7), lineWidth: 1.5) } }
        }
    }
}

/// The strip for a run; loads the run's steps the first time it appears.
struct RunStrip: View {
    let runId: Int
    @Environment(AppModel.self) private var model
    var body: some View {
        PipelineStrip(steps: model.store.steps[runId] ?? [])
            .task(id: runId) { await model.loadStepsIfNeeded(runId) }
    }
}

/// Elapsed time that keeps counting while the work is still going.
struct Elapsed: View {
    let start: String?
    let end: String?
    var body: some View {
        if end == nil, start != nil {
            TimelineView(.periodic(from: .now, by: 1)) { _ in Text(Fmt.duration(start, nil)).monospacedDigit() }
        } else {
            Text(Fmt.duration(start, end)).monospacedDigit()
        }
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
        let secs = max(0, Int((date(end) ?? Date()).timeIntervalSince(a)))
        if secs >= 3600 { return "\(secs / 3600)h \(secs % 3600 / 60)m" }
        return secs >= 60 ? "\(secs / 60)m \(secs % 60)s" : "\(secs)s"
    }

    static func time(_ s: String?) -> String {
        guard let d = date(s) else { return s ?? "" }
        if Calendar.current.isDateInToday(d) { return d.formatted(date: .omitted, time: .shortened) }
        return d.formatted(date: .abbreviated, time: .shortened)
    }

    static func usd(_ v: Double?) -> String { String(format: "$%.2f", v ?? 0) }
}
