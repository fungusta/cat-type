import AppKit
import SwiftUI

/// A picture of the System Settings row to look for, with its switch
/// flipping on while Cat Type waits. Still when Reduce Motion is on.
struct SwitchIllustration: View {
    let granted: Bool
    let animating: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var on = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 6) {
                Image(systemName: "hand.raised.fill").foregroundStyle(.blue)
                Text("Input Monitoring").font(.callout.weight(.semibold))
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 9)
            Divider()
            HStack(spacing: 10) {
                Image(nsImage: NSApp.applicationIconImage ?? NSImage())
                    .resizable()
                    .frame(width: 22, height: 22)
                Text("Cat Type")
                Spacer()
                Toggle("Cat Type", isOn: .constant(granted || on))
                    .labelsHidden()
                    .toggleStyle(.switch)
                    .controlSize(.small)
                    .allowsHitTesting(false)
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 9)
        }
        .background(.background, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).strokeBorder(.separator))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("In System Settings, Privacy & Security, Input Monitoring: switch on Cat Type")
        .task(id: animating && !granted && !reduceMotion) {
            guard animating, !granted, !reduceMotion else { on = granted; return }
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1.2))
                withAnimation(.easeOut(duration: 0.17)) { on.toggle() }
            }
        }
    }
}
