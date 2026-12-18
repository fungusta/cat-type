import AppKit
import SwiftUI

/// The cat card at the top of the sidebar.
struct CatStageView: View {
    let model: SettingsModel

    private var imagePath: String? { model.stage["image"]?.stringValue }

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Theme.butter.opacity(0.25))
            if let path = imagePath, let image = NSImage(contentsOfFile: path) {
                Image(nsImage: image)
                    .resizable()
                    .interpolation(.high)
                    .scaledToFit()
                    .padding(10)
            } else {
                Image(systemName: "cat.fill")
                    .font(.system(size: 44))
                    .foregroundStyle(Theme.butter)
            }
        }
        .frame(maxWidth: 168)
        .frame(height: 112)
        .frame(maxWidth: .infinity)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(model.stage["label"]?.stringValue ?? "Your cat")
    }
}
