import SwiftUI

struct SettingsPage: View {
    @Bindable var model: SettingsModel

    var body: some View {
        Form {
            ForEach(model.sections) { section in
                SwiftUI.Section(section.title.localizedCapitalized) {
                    ForEach(section.rows) { row in
                        SettingRow(model: model, row: row)
                    }
                }
            }
            AboutUpdatesSection(model: model)
        }
        .formStyle(.grouped)
    }
}

private struct RowLabel: View {
    let row: SettingsModel.Row

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(row.title)
            if !row.subtitle.isEmpty {
                Text(row.subtitle).font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

private struct SettingRow: View {
    let model: SettingsModel
    let row: SettingsModel.Row

    var body: some View {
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
                InputMonitoringRow(model: model, row: row, status: status)
            }
        case "sounds":
            toggle
            VolumeRow(model: model)
        default:
            toggle
        }
    }

    private var toggle: some View {
        Toggle(isOn: Binding(get: { model.bool(row.key) }, set: { model.setBool(row.key, $0) })) {
            RowLabel(row: row)
        }
    }

    private func picker(_ options: [SettingsModel.Option]) -> some View {
        Picker(selection: Binding(get: { model.string(row.key) }, set: { model.setString(row.key, $0) })) {
            ForEach(options) { option in Text(option.label).tag(option.value) }
        } label: {
            RowLabel(row: row)
        }
        .pickerStyle(.menu)
    }

    private func slider(
        range: ClosedRange<Double>, step: Double, format: @escaping (Double) -> String
    ) -> some View {
        LabeledContent {
            HStack(spacing: 10) {
                Slider(
                    value: Binding(
                        get: { model.number(row.key) },
                        set: { model.dragSlider(row.key, (($0 / step).rounded() * step * 100).rounded() / 100) }
                    ),
                    in: range,
                    onEditingChanged: { editing in if !editing { model.commitSlider() } }
                )
                .frame(minWidth: 140, maxWidth: 200)
                .accessibilityLabel(row.title)
                .accessibilityValue(format(model.number(row.key)))
                Text(format(model.number(row.key)))
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
                    .frame(width: 44, alignment: .trailing)
            }
        } label: {
            RowLabel(row: row)
        }
    }
}

private struct VolumeRow: View {
    let model: SettingsModel

    var body: some View {
        LabeledContent("Volume") {
            HStack(spacing: 10) {
                Image(systemName: "speaker.fill").foregroundStyle(.secondary)
                Slider(
                    value: Binding(
                        get: { model.number("sound_volume") },
                        set: { model.dragSlider("sound_volume", $0.rounded()) }
                    ),
                    in: 0...100,
                    onEditingChanged: { editing in if !editing { model.commitSlider() } }
                )
                .frame(minWidth: 140, maxWidth: 200)
                Image(systemName: "speaker.wave.3.fill").foregroundStyle(.secondary)
            }
        }
        .disabled(!model.volumeEnabled)
    }
}

private struct InputMonitoringRow: View {
    let model: SettingsModel
    let row: SettingsModel.Row
    let status: SettingsModel.InputMonitoring

    var body: some View {
        LabeledContent {
            if status.granted {
                Label("On", systemImage: "checkmark.circle.fill")
                    .foregroundStyle(.green)
            } else {
                Button(status.actionLabel) { model.requestInputMonitoring() }
                    .disabled(!status.actionEnabled)
            }
        } label: {
            VStack(alignment: .leading, spacing: 2) {
                Text(row.title)
                if !status.granted {
                    Text(status.hint).font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .help(model.privacy)
    }
}
