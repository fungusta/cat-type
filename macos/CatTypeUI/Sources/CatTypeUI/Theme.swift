import AppKit
import SwiftUI

enum Theme {
    /// Butter Sun: the one accent, for selection, enabled controls and focus.
    static let butter = Color(red: 0xF2 / 255, green: 0xD6 / 255, blue: 0x6B / 255)
    /// Butter Sun for lines and small marks: a deeper gold in light mode so
    /// it stands out from a white background, Butter Sun itself in dark mode.
    static let butterStroke = Color(nsColor: NSColor(name: nil) { appearance in
        appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua
            ? NSColor(srgbRed: 0xF2 / 255, green: 0xD6 / 255, blue: 0x6B / 255, alpha: 1)
            : NSColor(srgbRed: 0xB8 / 255, green: 0x8A / 255, blue: 0x12 / 255, alpha: 1)
    })
    /// Dark ink that reads on Butter Sun in light and dark mode.
    static let butterInk = Color(red: 0x30 / 255, green: 0x2A / 255, blue: 0x33 / 255)
}

/// The one prominent button: Butter Sun with dark ink text.
///
/// `.borderedProminent` draws its label white in a real window whatever the
/// foreground style says, and white on Butter Sun is unreadable, so the fill
/// is drawn here. It stays Butter Sun when the window is in the background,
/// like the other Butter Sun marks.
struct ButterButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body.weight(.medium))
            .foregroundStyle(Theme.butterInk)
            .padding(.horizontal, 10)
            .frame(minHeight: 20)
            .background(
                RoundedRectangle(cornerRadius: 6, style: .continuous)
                    .fill(Theme.butter)
                    .brightness(configuration.isPressed ? -0.08 : 0)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 6, style: .continuous)
                    .strokeBorder(Theme.butterInk.opacity(0.12))
            )
            .opacity(isEnabled ? 1 : 0.5)
            .contentShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
    }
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
