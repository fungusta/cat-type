import AppKit
import SwiftUI

/// What the About page shows; every word comes from Python.
struct AboutData: Equatable {
    struct Link: Identifiable, Equatable {
        var id: String { label }
        let label: String
        let url: String
        var icon = ""

        var symbol: String {
            switch icon {
            case "website": "globe"
            case "help": "questionmark.circle"
            case "privacy": "lock"
            case "news": "sparkles"
            default: "link"
            }
        }
    }

    var section = ""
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
        links = (value["links"]?.arrayValue ?? []).compactMap { link in
            guard let label = link["label"]?.stringValue, let url = link["url"]?.stringValue else { return nil }
            return Link(label: label, url: url, icon: link["icon"]?.stringValue ?? "")
        }
        codeSection = value["code_section"]?.stringValue ?? ""
        codePrompt = value["code_prompt"]?.stringValue ?? ""
        codePlaceholder = value["code_placeholder"]?.stringValue ?? ""
        codeAction = value["code_action"]?.stringValue ?? ""
        codesEnabled = value["codes_enabled"]?.boolValue ?? false
    }
}

/// Links that open in the browser, and a box for unlock codes.
struct AboutPage: View {
    @Bindable var model: SettingsModel
    @FocusState private var codeFocused: Bool

    private var about: AboutData { model.about }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                CardSection(about.section) {
                    VStack(spacing: 0) {
                        ForEach(Array(about.links.enumerated()), id: \.element.id) { index, link in
                            if index > 0 { RowDivider() }
                            LinkRow(link: link) { open(link.url) }
                        }
                    }
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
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

/// A full-width row that opens a web page: icon, label, and an arrow out.
private struct LinkRow: View {
    let link: AboutData.Link
    let action: () -> Void
    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: link.symbol)
                    .font(.system(size: 14, weight: .medium))
                    .frame(width: 20)
                Text(link.label).font(.system(size: 14))
                Spacer(minLength: 12)
                Image(systemName: "arrow.up.right")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(hovering ? Theme.ink : Theme.faint)
            }
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 14)
            .frame(minHeight: 44)
            .background(hovering ? Theme.butterWash : .clear)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .onHover { hovering = $0 }
        .help(link.url)
        .accessibilityLabel(link.label)
        .accessibilityAddTraits(.isLink)
        .accessibilityRemoveTraits(.isButton)
    }
}
