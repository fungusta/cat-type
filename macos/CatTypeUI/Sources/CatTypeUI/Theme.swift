import AppKit
import SwiftUI

enum Theme {
    /// A colour from its hex value, one for light mode and one for dark.
    static func color(_ light: UInt32, dark: UInt32? = nil) -> Color {
        func ns(_ hex: UInt32) -> NSColor {
            NSColor(
                srgbRed: CGFloat((hex >> 16) & 0xFF) / 255,
                green: CGFloat((hex >> 8) & 0xFF) / 255,
                blue: CGFloat(hex & 0xFF) / 255,
                alpha: 1
            )
        }
        guard let dark else { return Color(nsColor: ns(light)) }
        return Color(nsColor: NSColor(name: nil) { appearance in
            appearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? ns(dark) : ns(light)
        })
    }

    /// Butter Sun: the one accent, for selection, enabled controls and focus.
    /// A little muted in dark mode, where full strength glares on charcoal.
    static let butter = color(0xF2D66B, dark: 0xCDB45C)
    /// Butter Sun for lines and small marks: a deeper gold in light mode so
    /// it stands out from a white card, Butter Sun itself in dark mode.
    static let butterStroke = color(0xD9B63C, dark: 0xD4BC62)
    /// A worn tile's ring.
    static let butterRing = color(0xE0BF3F)
    /// Butter Sun washed out: hover, the chart's fill.
    static let butterWash = color(0xFFF5D1, dark: 0x403A2C)
    /// Dark ink that reads on Butter Sun in light and dark mode.
    static let butterInk = color(0x302A33)

    // The window's warm surfaces, from the wireframe; warm charcoal in dark mode.
    static let canvas = color(0xFFF9F3, dark: 0x2C2B29)
    static let card = color(0xFFFFFF, dark: 0x363431)
    static let border = color(0xE2D9D0, dark: 0x4A4743)
    static let rowDivider = color(0xF1EBE5, dark: 0x403D3A)
    static let ink = color(0x302A33, dark: 0xE6E0D8)
    static let muted = color(0x575059, dark: 0xA39B94)
    static let faint = color(0x8C8490, dark: 0x8C8490)
    static let failure = color(0xB3402F, dark: 0xF08A78)
    static let granted = color(0x2E7D4F, dark: 0x7FD3A0)
    /// The cat's stage: peach, and a warm brown in dark mode. The cat's
    /// filled body still reads against it.
    static let stage = color(0xFDEBD3, dark: 0x4A4036)

    /// Small uppercase heading over a card.
    static let sectionHeading = Font.system(size: 11, weight: .bold)
}

/// A small uppercase heading and a white card under it, as in the wireframe.
struct CardSection<Content: View, Accessory: View>: View {
    let title: String
    @ViewBuilder var accessory: Accessory
    @ViewBuilder var content: Content

    init(_ title: String, @ViewBuilder accessory: () -> Accessory = { EmptyView() },
         @ViewBuilder content: () -> Content) {
        self.title = title
        self.accessory = accessory()
        self.content = content()
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text(title.uppercased())
                    .font(Theme.sectionHeading)
                    .tracking(0.66)
                    .foregroundStyle(Theme.muted)
                    .accessibilityAddTraits(.isHeader)
                Spacer(minLength: 8)
                accessory
            }
            content
        }
    }
}

/// The white rounded card with a warm hairline.
struct Card: ViewModifier {
    var radius: CGFloat = 10

    func body(content: Content) -> some View {
        content
            .background(Theme.card, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .strokeBorder(Theme.border)
            )
    }
}

extension View {
    func card(radius: CGFloat = 10) -> some View { modifier(Card(radius: radius)) }
}

/// A hairline between rows of a card.
struct RowDivider: View {
    var body: some View {
        Rectangle().fill(Theme.rowDivider).frame(height: 1)
    }
}

/// A quiet bordered button: card fill, warm hairline, ink text.
struct QuietButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled
    var height: CGFloat = 28

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 10)
            .frame(minWidth: height, minHeight: height)
            .background(
                RoundedRectangle(cornerRadius: 7, style: .continuous)
                    .fill(configuration.isPressed ? Theme.butterWash : Theme.card)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 7, style: .continuous)
                    .strokeBorder(Theme.border)
            )
            .opacity(isEnabled ? 1 : 0.45)
            .contentShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
    }
}

/// The one prominent button: Butter Sun with dark ink text.
///
/// `.borderedProminent` draws its label white in a real window whatever the
/// foreground style says, and white on Butter Sun is unreadable, so the fill
/// is drawn here. It stays Butter Sun when the window is in the background,
/// like the other Butter Sun marks.
struct ButterButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled
    var font: Font = .body.weight(.medium)

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(font)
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
