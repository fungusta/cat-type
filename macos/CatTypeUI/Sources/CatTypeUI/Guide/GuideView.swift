import SwiftUI

struct GuideView: View {
    static let width: CGFloat = 460

    let model: GuideModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 6) {
                Text(model.heading).font(.title2.weight(.semibold))
                Text(model.intro).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            SwitchIllustration(granted: model.granted, animating: true)
            VStack(alignment: .leading, spacing: 12) {
                ForEach(model.steps) { step in StepRow(step: step) }
            }
            TimelineView(.periodic(from: .now, by: 0.5)) { context in
                Text(model.statusText(tick: Int(context.date.timeIntervalSinceReferenceDate * 2)))
                    .font(.callout)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 9)
                    .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                    .accessibilityLabel(model.status)
            }
            HStack {
                Button(model.helpLabel) { model.help() }
                    .buttonStyle(.link)
                Spacer()
                if let secondary = model.secondaryLabel {
                    Button(secondary) { model.secondary() }
                        .keyboardShortcut(.cancelAction)
                }
                Button(model.primaryLabel) { model.primary() }
                    .buttonStyle(.borderedProminent)
                    .tint(Theme.butter)
                    .foregroundStyle(Theme.butterInk)
                    .keyboardShortcut(.defaultAction)
            }
        }
        .padding(24)
        .frame(width: Self.width)
        .fixedSize(horizontal: false, vertical: true)
    }
}

private struct StepRow: View {
    let step: GuideModel.Step

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            mark.font(.title3)
            VStack(alignment: .leading, spacing: 2) {
                Text(step.title)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(step.state == .todo ? .secondary : .primary)
                Text(step.body)
                    .font(.callout)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .accessibilityElement(children: .combine)
        .accessibilityValue(step.state == .done ? "Done" : step.state == .current ? "Current step" : "")
    }

    @ViewBuilder private var mark: some View {
        switch step.state {
        case .done:
            Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
        case .current:
            Image(systemName: "\(step.id).circle.fill").foregroundStyle(.primary)
        case .todo:
            Image(systemName: "\(step.id).circle").foregroundStyle(.tertiary)
        }
    }
}
