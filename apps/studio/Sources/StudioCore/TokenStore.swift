import Foundation
import Security

public enum TokenStore {
    public static var engineURL: URL {
        ProcessInfo.processInfo.environment["SMA_ENGINE_URL"].flatMap(URL.init(string:)) ?? URL(string: "http://127.0.0.1:8765")!
    }

    public static var dataDir: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/SocialAgentic", isDirectory: true)
    }

    /// The engine writes `engine.token` (0600); the Keychain item is the fallback.
    /// `SMA_TOKEN` (with `SMA_ENGINE_URL`) points Studio at another engine, for testing with throwaway data.
    public static func engineToken() -> String? {
        if let t = ProcessInfo.processInfo.environment["SMA_TOKEN"], !t.isEmpty { return t }
        if let s = try? String(contentsOf: dataDir.appendingPathComponent("engine.token"), encoding: .utf8),
           !s.isEmpty { return s.trimmingCharacters(in: .whitespacesAndNewlines) }
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: "SocialAgentic",
                                kSecAttrAccount as String: "engine-token",
                                kSecReturnData as String: true]
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
}
