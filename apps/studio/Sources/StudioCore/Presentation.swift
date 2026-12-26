import Foundation

public enum Naming {
    /// "research_facts" → "Research facts".
    public static func humanize(_ id: String) -> String {
        let s = id.replacingOccurrences(of: "_", with: " ").replacingOccurrences(of: "-", with: " ")
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}

public enum StepFocus {
    /// The step worth showing first: one that needs the user, then a failure, then live work, then the last result.
    public static func pick(_ steps: [StepRun]) -> StepRun? {
        for s in [StepStatus.waitingApproval, .failed, .running, .waitingLimit] {
            if let hit = steps.first(where: { $0.status == s }) { return hit }
        }
        return steps.last { $0.status == .succeeded } ?? steps.first
    }
}

/// Parses the comma-separated text used to edit list settings.
public enum FieldText {
    public static func strings(_ t: String) -> [String] {
        t.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }
    public static func numbers(_ t: String) -> [Double]? {
        let parts = strings(t)
        let out = parts.compactMap { Double($0) }
        return out.count == parts.count ? out : nil
    }
}
