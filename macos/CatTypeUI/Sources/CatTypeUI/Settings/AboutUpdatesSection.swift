import SwiftUI

struct AboutUpdatesSection: View {
    let model: SettingsModel

    var body: some View {
        Section(model.aboutTitle) {
            LabeledContent {
                HStack(spacing: 8) {
                    if model.update.busy {
                        ProgressView().controlSize(.small)
                    }
                    Button(model.update.label) { model.checkForUpdates() }
                        .disabled(!model.update.enabled)
                }
            } label: {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 6) {
                        Text("Cat Type \(model.appVersion)")
                        if model.beta {
                            Text("Beta")
                                .font(.caption2.weight(.semibold))
                                .padding(.horizontal, 6)
                                .padding(.vertical, 1)
                                .background(Theme.butter, in: Capsule())
                                .foregroundStyle(Theme.butterInk)
                        }
                    }
                    if !model.updateStatus.isEmpty {
                        Text(model.updateStatus).font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
            HStack {
                Button(model.releaseNotesLabel) { model.openReleaseNotes() }
                    .buttonStyle(.link)
                Spacer()
            }
            Text(model.privacy)
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
