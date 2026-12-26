import Foundation

/// One step as edited in Studio's workflow editor.
public struct EditableStep: Identifiable, Equatable, Sendable {
    public var id: String
    public var type: String
    public var needs: [String]
    public var params: JSONValue
    public var gate: Bool
    /// "config:<setting>=<value>": the engine asks for approval only while the setting has that value.
    public var gateRule: String?
    public var enabled: Bool
    public var retries: Int
    public var slot: String?

    public static func from(def: JSONValue) -> [EditableStep] {
        (def["steps"]?.arrayValue ?? []).map { s in
            EditableStep(id: s["id"]?.stringValue ?? "", type: s["type"]?.stringValue ?? "",
                         needs: s["needs"]?.arrayValue?.compactMap(\.stringValue) ?? [],
                         params: s["params"] ?? .object([:]), gate: s["gate"]?.boolValue ?? false,
                         gateRule: s["gate"]?.stringValue,
                         enabled: s["enabled"]?.boolValue ?? true, retries: s["retries"]?.intValue ?? 0,
                         slot: s["slot"]?.stringValue)
        }
    }

    var json: JSONValue {
        var o: [String: JSONValue] = ["id": .string(id), "type": .string(type), "needs": .array(needs.map { .string($0) }),
                                      "params": params, "gate": gateRule.map { .string($0) } ?? .bool(gate), "enabled": .bool(enabled),
                                      "retries": .number(Double(retries))]
        if let slot, !slot.isEmpty { o["slot"] = .string(slot) }
        return .object(o)
    }
}

/// Writes workflow YAML using JSON flow style for each step (JSON is valid YAML).
public enum WorkflowYAML {
    static func json(_ v: JSONValue) -> String {
        let e = JSONEncoder(); e.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return String(decoding: (try? e.encode(v)) ?? Data(), as: UTF8.self)
    }

    public static func emit(name: String, description: String, steps: [EditableStep],
                            trigger: JSONValue? = nil) -> String {
        var out = "name: \(json(.string(name)))\ndescription: \(json(.string(description)))\n"
        if let t = trigger?.objectValue, !t.isEmpty { out += "trigger: \(json(.object(t)))\n" }
        out += "steps:\n"
        for s in steps { out += "  - \(json(s.json))\n" }
        return out
    }
}
