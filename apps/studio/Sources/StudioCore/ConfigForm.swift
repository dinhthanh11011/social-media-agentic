import Foundation

public struct ConfigField: Identifiable, Equatable, Sendable {
    public enum Kind: Equatable, Sendable { case bool, int, double, string, enumeration([String]), choices([String]), stringList, numberList, map(numeric: Bool), json }
    public var id: String { key }
    public let key: String
    public let group: String
    public let title: String
    public let kind: Kind
    public let value: JSONValue
    /// "default" or the scope the effective value comes from.
    public let source: String
    public let isOverridden: Bool
    public let readOnly: Bool
}

public enum ConfigForm {
    static let precedence = ["default": 0, "global": 1, "platform": 2, "account": 3, "channel": 4]

    /// Builds editable fields from the engine's JSON schema, the effective config and its provenance.
    public static func fields(schema: JSONValue, effective: JSONValue, source: [String: String],
                              scope: String) -> [ConfigField] {
        guard let groups = schema["properties"]?.objectValue, let defs = schema["$defs"]?.objectValue else { return [] }
        let groupOrder = schemaOrder(schema["properties"])
        var out: [ConfigField] = []
        for g in groupOrder {
            guard let ref = groups[g]?["$ref"]?.stringValue,
                  let def = defs[String(ref.split(separator: "/").last ?? "")],
                  let props = def["properties"]?.objectValue else { continue }
            let names = props.keys.sorted {
                let (a, b) = (ConfigCatalog.position["\(g).\($0)"] ?? .max, ConfigCatalog.position["\(g).\($1)"] ?? .max)
                return a == b ? $0 < $1 : a < b
            }
            for f in names {
                guard let p = props[f] else { continue }
                let key = "\(g).\(f)"
                let src = sourceFor(key, source)
                out.append(ConfigField(key: key, group: g, title: p["title"]?.stringValue ?? f, kind: kind(p),
                                       value: effective[g]?[f] ?? .null, source: src,
                                       isOverridden: src == scope, readOnly: p["const"] != nil))
            }
        }
        return out
    }

    static func kind(_ p: JSONValue) -> ConfigField.Kind {
        if let e = p["enum"]?.arrayValue { return .enumeration(e.compactMap(\.stringValue)) }
        switch p["type"]?.stringValue {
        case "boolean": return .bool
        case "integer": return .int
        case "number": return .double
        case "string": return .string
        case "array":
            if let e = p["items"]?["enum"]?.arrayValue { return .choices(e.compactMap(\.stringValue)) }
            switch p["items"]?["type"]?.stringValue {
            case "string": return .stringList
            case "number", "integer": return .numberList
            default: return .json
            }
        case "object":
            guard let t = p["additionalProperties"]?["type"]?.stringValue else { return .json }
            return .map(numeric: t != "string")
        default: return .json
        }
    }

    static func sourceFor(_ key: String, _ source: [String: String]) -> String {
        if let s = source[key] { return s }
        let children = source.filter { $0.key.hasPrefix(key + ".") }.map(\.value)
        return children.max { (precedence[$0] ?? 0) < (precedence[$1] ?? 0) } ?? "default"
    }

    /// JSONValue objects lose key order; the schema's order comes from the Pydantic field order, so we
    /// re-derive it from a fixed list of groups and fall back to alphabetical.
    static func schemaOrder(_ v: JSONValue?) -> [String] {
        guard let o = v?.objectValue else { return [] }
        let preferred = ["content", "autonomy", "self_improve", "cadence", "budget", "models", "limits", "video",
                         "research", "engagement", "publishing", "notifications"]
        let keys = Array(o.keys)
        if keys.allSatisfy({ preferred.contains($0) }) { return preferred.filter { keys.contains($0) } }
        return keys.sorted()
    }
}
