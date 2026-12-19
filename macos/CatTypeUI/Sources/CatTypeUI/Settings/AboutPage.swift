import AppKit
import SwiftUI

/// What the About page shows; every word comes from Python.
struct AboutData: Equatable {
    struct Link: Identifiable, Equatable {
        var id: String { label }
        let label: String
        let url: String
    }

    var section = ""
    var heading = ""
    var version = ""
    var text = ""
    var links: [Link] = []
    var codeSection = ""
    var codePrompt = ""
    var codePlaceholder = ""
    var codeAction = ""
    /// Unlock codes are offered only when the app can redeem them.
    var codesEnabled = false

    init() {}

    init(_ value: JSONValue) {
        section = value["section"]?.stringValue ?? ""
        heading = value["heading"]?.stringValue ?? ""
        version = value["version"]?.stringValue ?? ""
        text = value["text"]?.stringValue ?? ""
        links = (value["links"]?.arrayValue ?? []).compactMap { link in
            guard let label = link["label"]?.stringValue, let url = link["url"]?.stringValue else { return nil }
            return Link(label: label, url: url)
        }
        codeSection = value["code_section"]?.stringValue ?? ""
        codePrompt = value["code_prompt"]?.stringValue ?? ""
        codePlaceholder = value["code_placeholder"]?.stringValue ?? ""
        codeAction = value["code_action"]?.stringValue ?? ""
        codesEnabled = value["codes_enabled"]?.boolValue ?? false
    }
}

/// A few words about Cat Type, its links, and a box for unlock codes.
struct AboutPage: View {
    @Bindable var model: SettingsModel
    @FocusState private var codeFocused: Bool

    private var about: AboutData { model.about }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                CardSection(about.section) {
                    VStack(alignment: .leading, spacing: 10) {
                        HStack(spacing: 12) {
                            Image(nsImage: NSApp.applicationIconImage ?? NSImage())
                                .resizable()
                                .frame(width: 44, height: 44)
                                .accessibilityHidden(true)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(about.heading)
                                    .font(.system(size: 17, weight: .bold))
                                Text(about.version)
                                    .font(.system(size: 12))
                                    .foregroundStyle(Theme.muted)
                            }
                        }
                        Text(about.text)
                            .font(.system(size: 13))
                            .fixedSize(horizontal: false, vertical: true)
                        HStack(spacing: 14) {
                            ForEach(about.links) { link in
                                Button(link.label) { open(link.url) }
                                    .buttonStyle(FooterLinkStyle(color: Theme.ink))
                                    .font(.system(size: 12))
                                    .help(link.url)
                            }
                        }
                    }
                    .padding(14)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .card()
                }
                if about.codesEnabled {
                    CardSection(about.codeSection) {
                        VStack(alignment: .leading, spacing: 10) {
                            Text(about.codePrompt)
                                .font(.system(size: 13))
                                .fixedSize(horizontal: false, vertical: true)
                            HStack(spacing: 10) {
                                TextField(about.codePlaceholder, text: $model.codeText)
                                    .textFieldStyle(.plain)
                                    .font(.system(size: 13, design: .monospaced))
                                    .autocorrectionDisabled()
                                    .focused($codeFocused)
                                    .onSubmit { model.redeemCode() }
                                    .padding(.horizontal, 8)
                                    .frame(width: 200, height: 28)
                                    .background(Theme.canvas, in: RoundedRectangle(cornerRadius: 7, style: .continuous))
                                    .overlay(
                                        RoundedRectangle(cornerRadius: 7, style: .continuous)
                                            .strokeBorder(codeFocused ? Theme.butterStroke : Theme.border,
                                                          lineWidth: codeFocused ? 2 : 1)
                                    )
                                    .accessibilityLabel(about.codeSection)
                                Button(about.codeAction) { model.redeemCode() }
                                    .buttonStyle(ButterButtonStyle(font: .system(size: 13, weight: .bold)))
                                    .frame(height: 28)
                            }
                            if !model.codeFeedback.isEmpty {
                                Text(model.codeFeedback)
                                    .font(.system(size: 12))
                                    .foregroundStyle(model.codeStatus == "unlocked" ? Theme.granted : Theme.muted)
                                    .fixedSize(horizontal: false, vertical: true)
                                    .accessibilityAddTraits(.updatesFrequently)
                            }
                        }
                        .padding(14)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .card()
                    }
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 16)
        }
        .scrollBounceBehavior(.basedOnSize)
    }

    private func open(_ address: String) {
        guard let url = URL(string: address) else { return }
        NSWorkspace.shared.open(url)
    }
}
