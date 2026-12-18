import SwiftUI

enum Theme {
    /// Butter Sun: the one accent, for selection, enabled controls and focus.
    static let butter = Color(red: 0xF2 / 255, green: 0xD6 / 255, blue: 0x6B / 255)
    /// Dark ink that reads on Butter Sun in light and dark mode.
    static let butterInk = Color(red: 0x30 / 255, green: 0x2A / 255, blue: 0x33 / 255)
}

struct PayloadError: Error, CustomStringConvertible {
    let description: String
    init(_ description: String) { self.description = description }
}

extension JSONValue {
    func required(_ key: String) throws -> JSONValue {
        guard let value = self[key] else { throw PayloadError("missing \(key)") }
        return value
    }

    func requiredString(_ key: String) throws -> String {
        guard let value = self[key]?.stringValue else { throw PayloadError("missing \(key)") }
        return value
    }
}
