import SwiftUI

/// The wireframe's switch: a Butter Sun track when on. Drawn here because
/// the system switch only takes its tint in a focused window, and goes grey
/// the moment the window is in the background. VoiceOver sees a real toggle.
struct ButterToggleStyle: ToggleStyle {
    static let offTrack = Theme.color(0xE8E1DA, dark: 0x4A4743)

    func makeBody(configuration: Configuration) -> some View {
        ButterSwitch(configuration: configuration)
    }
}

private struct ButterSwitch: View {
    let configuration: ToggleStyleConfiguration
    @Environment(\.isEnabled) private var isEnabled

    var body: some View {
        let on = configuration.isOn
        Capsule()
            .fill(on ? Theme.butter : ButterToggleStyle.offTrack)
            .frame(width: 36, height: 20)
            .overlay(alignment: on ? .trailing : .leading) {
                Circle()
                    .fill(Color.white)
                    .overlay(Circle().strokeBorder(Theme.color(0xE2D9D0)))
                    .frame(width: 16, height: 16)
                    .shadow(color: .black.opacity(0.12), radius: 1, y: 0.5)
                    .padding(2)
            }
            .animation(.easeOut(duration: 0.15), value: on)
            .opacity(isEnabled ? 1 : 0.5)
            .contentShape(Capsule())
            .onTapGesture { if isEnabled { configuration.isOn.toggle() } }
            .focusable(isEnabled)
            .onKeyPress(.space) { configuration.isOn.toggle(); return .handled }
            .accessibilityRepresentation {
                Toggle(isOn: configuration.$isOn) { configuration.label }
            }
    }
}

/// The wireframe's slider: a thin track filled with Butter Sun to a white
/// knob. VoiceOver and the arrow keys treat it as a real slider.
struct ButterSlider: View {
    @Binding var value: Double
    let range: ClosedRange<Double>
    var step: Double = 1
    /// True when a drag starts, false when it ends or a key moves the knob.
    var onEditingChanged: (Bool) -> Void = { _ in }

    @Environment(\.isEnabled) private var isEnabled
    @State private var dragging = false

    private static let knob: CGFloat = 14
    private static let track = Theme.color(0xEFE8E1, dark: 0x4A4743)

    private var fraction: CGFloat {
        let span = range.upperBound - range.lowerBound
        guard span > 0 else { return 0 }
        return CGFloat(min(max((value - range.lowerBound) / span, 0), 1))
    }

    var body: some View {
        GeometryReader { geometry in
            let width = geometry.size.width
            let travel = max(1, width - Self.knob)
            ZStack(alignment: .leading) {
                Capsule().fill(Self.track).frame(height: 4)
                Capsule().fill(Theme.butter).frame(width: max(4, fraction * travel + Self.knob / 2), height: 4)
                Circle()
                    .fill(Color.white)
                    .overlay(Circle().strokeBorder(Theme.butterStroke, lineWidth: 2))
                    .frame(width: Self.knob, height: Self.knob)
                    .offset(x: fraction * travel)
            }
            .frame(maxHeight: .infinity)
            .contentShape(Rectangle())
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { drag in
                        if !dragging {
                            dragging = true
                            onEditingChanged(true)
                        }
                        let picked = min(max((drag.location.x - Self.knob / 2) / travel, 0), 1)
                        value = range.lowerBound + Double(picked) * (range.upperBound - range.lowerBound)
                    }
                    .onEnded { _ in
                        dragging = false
                        onEditingChanged(false)
                    }
            )
        }
        .frame(height: 18)
        .opacity(isEnabled ? 1 : 0.45)
        .allowsHitTesting(isEnabled)
        .focusable(isEnabled)
        .onKeyPress(.leftArrow) { nudge(-1) }
        .onKeyPress(.rightArrow) { nudge(1) }
        .onKeyPress(.downArrow) { nudge(-1) }
        .onKeyPress(.upArrow) { nudge(1) }
        .accessibilityRepresentation {
            Slider(value: $value, in: range, step: step) { editing in
                if !editing { onEditingChanged(false) }
            }
        }
    }

    private func nudge(_ direction: Double) -> KeyPress.Result {
        value = min(max(value + direction * step, range.lowerBound), range.upperBound)
        onEditingChanged(false)
        return .handled
    }
}
