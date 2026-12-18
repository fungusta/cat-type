import SwiftUI

struct SettingsPage: View {
    @Bindable var model: SettingsModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                ForEach(model.sections) { section in
                    CardSection(section.title) {
                        VStack(spacing: 0) {
                            let rows = section.rows.filter { visible($0) }
                            ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                                if index > 0 { RowDivider() }
                                SettingRow(model: model, row: row)
                            }
                        }
                        .card()
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 16)
        }
        .scrollBounceBehavior(.basedOnSize)
    }

    private func visible(_ row: SettingsModel.Row) -> Bool {
        row.key != "input_monitoring" || model.inputMonitoring != nil
    }
}

/// A row's title, with its description behind an ⓘ.
private struct RowLabel: View {
    let title: String
    var detail = ""

    var body: some View {
        HStack(spacing: 5) {
            Text(title).font(.system(size: 14))
            if !detail.isEmpty {
                Image(systemName: "info.circle")
                    .font(.system(size: 11))
                    .foregroundStyle(Theme.faint)
                    .help(detail)
                    .accessibilityHidden(true)
            }
        }
    }
}

private struct SettingRow: View {
    let model: SettingsModel
    let row: SettingsModel.Row

    var body: some View {
        HStack(spacing: 12) {
            label
            Spacer(minLength: 12)
            control
        }
        .padding(.horizontal, 14)
        .frame(minHeight: 44)
        .contentShape(Rectangle())
    }

    @ViewBuilder private var label: some View {
        if row.key == "input_monitoring", let status = model.inputMonitoring, !status.granted {
            VStack(alignment: .leading, spacing: 2) {
                RowLabel(title: row.title)
                Text(status.hint)
                    .font(.system(size: 12))
                    .foregroundStyle(Theme.muted)
            }
            .padding(.vertical, 8)
        } else {
            RowLabel(title: row.title, detail: row.subtitle)
        }
    }

    @ViewBuilder private var control: some View {
        switch row.key {
        case "cat_style":
            picker(model.catStyleOptions)
        case "placement":
            picker(model.placementOptions)
        case "size_percent":
            slider(range: 60...175, step: 5) { "\(Int($0.rounded()))%" }
        case "hold_seconds":
            slider(range: 0.5...5.0, step: 0.1) { String(format: "%.1fs", $0) }
        case "input_monitoring":
            if let status = model.inputMonitoring {
                InputMonitoringControl(model: model, status: status)
            }
        case "sounds":
            HStack(spacing: 12) {
                VolumeSlider(model: model)
                toggle
            }
        default:
            toggle
        }
    }

    private var toggle: some View {
        Toggle(row.title, isOn: Binding(get: { model.bool(row.key) }, set: { model.setBool(row.key, $0) }))
            .toggleStyle(ButterToggleStyle())
            .accessibilityHint(row.subtitle)
    }

    private func picker(_ options: [SettingsModel.Option]) -> some View {
        Picker(row.title, selection: Binding(get: { model.string(row.key) }, set: { model.setString(row.key, $0) })) {
            ForEach(options) { option in Text(option.label).tag(option.value) }
        }
        .pickerStyle(.menu)
        .buttonStyle(.borderless)
        // A borderless pop-up draws its title in the tint: Butter Sun text
        // can't be read on a white box.
        .tint(Theme.ink)
        .labelsHidden()
        .font(.system(size: 13))
        .padding(.leading, 4)
        .frame(width: 150, height: 30, alignment: .leading)
        // The wireframe's box, drawn here: a bordered pop-up draws itself
        // light in dark mode once it is outside a Form.
        .background(Theme.card, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous).strokeBorder(Theme.border))
        .accessibilityHint(row.subtitle)
    }

    private func slider(
        range: ClosedRange<Double>, step: Double, format: @escaping (Double) -> String
    ) -> some View {
        HStack(spacing: 12) {
            ButterSlider(
                value: Binding(
                    get: { model.number(row.key) },
                    set: { model.dragSlider(row.key, (($0 / step).rounded() * step * 100).rounded() / 100) }
                ),
                range: range,
                step: step,
                onEditingChanged: { editing in if !editing { model.commitSlider() } }
            )
            .frame(width: 120)
            .accessibilityLabel(row.title)
            .accessibilityValue(format(model.number(row.key)))
            .accessibilityHint(row.subtitle)
            Text(format(model.number(row.key)))
                .font(.system(size: 13))
                .monospacedDigit()
                .foregroundStyle(Theme.muted)
                .frame(width: 40, alignment: .trailing)
        }
    }
}

/// Volume sits beside the sounds switch, faded while sounds are off.
private struct VolumeSlider: View {
    let model: SettingsModel

    var body: some View {
        ButterSlider(
            value: Binding(
                get: { model.number("sound_volume") },
                set: { model.dragSlider("sound_volume", $0.rounded()) }
            ),
            range: 0...100,
            step: 5,
            onEditingChanged: { editing in if !editing { model.commitSlider() } }
        )
        .frame(width: 80)
        .disabled(!model.volumeEnabled)
        .help("Volume")
        .accessibilityLabel("Volume")
        .accessibilityValue("\(Int(model.number("sound_volume")))%")
    }
}

/// "Set Up…" until Input Monitoring is on, then a green "On".
private struct InputMonitoringControl: View {
    let model: SettingsModel
    let status: SettingsModel.InputMonitoring

    var body: some View {
        Group {
            if status.granted {
                Text("On")
                    .font(.system(size: 12, weight: .bold))
                    .foregroundStyle(Theme.granted)
                    .padding(.horizontal, 10)
                    .frame(height: 22)
                    .background(Theme.granted.opacity(0.14), in: Capsule())
                    .accessibilityLabel("Input Monitoring is on")
            } else {
                Button(status.actionLabel) { model.requestInputMonitoring() }
                    .buttonStyle(QuietButtonStyle())
                    .disabled(!status.actionEnabled)
            }
        }
        .help(model.privacy)
    }
}
