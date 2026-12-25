import Foundation
import Security

public enum TokenStore {
    public static var dataDir: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/SocialAgentic", isDirectory: true)
    }

    /// The engine writes `engine.token` (0600); the Keychain item is the fallback.
    public static func engineToken() -> String? {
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
