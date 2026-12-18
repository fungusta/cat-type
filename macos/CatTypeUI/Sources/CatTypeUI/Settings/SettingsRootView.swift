import SwiftUI

/// The Settings window, drawn to the wireframe: a cat stage and page list
/// down the left, the page on the right, the update link along the bottom.
struct SettingsRootView: View {
    @Bindable var model: SettingsModel

    static let sidebarWidth: CGFloat = 176

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                sidebar
                Rectangle().fill(Theme.border).frame(width: 1)
                detail
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            Rectangle().fill(Theme.border).frame(height: 1)
            UpdateFooter(model: model)
        }
        .background(Theme.canvas)
        .foregroundStyle(Theme.ink)
        .tint(Theme.butter)
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 6) {
            CatStageView(model: model)
                .padding(.bottom, 8)
            ForEach(model.pages, id: \.self) { page in
                SidebarItem(
                    title: page,
                    symbol: Self.symbols[page] ?? "circle",
                    selected: model.page == page
                ) { model.selectPage(page) }
            }
            Spacer(minLength: 0)
        }
        .padding(12)
        .frame(width: Self.sidebarWidth)
        .onKeyPress(.upArrow) { step(-1) }
        .onKeyPress(.downArrow) { step(1) }
    }

    private static let symbols = [
        "Settings": "gearshape",
        "Metrics": "chart.bar",
        "Wardrobe": "tshirt",
        "About": "info.circle",
    ]

    private func step(_ offset: Int) -> KeyPress.Result {
        guard let index = model.pages.firstIndex(of: model.page) else { return .ignored }
        let next = index + offset
        guard model.pages.indices.contains(next) else { return .handled }
        model.selectPage(model.pages[next])
        return .handled
    }

    @ViewBuilder private var detail: some View {
        switch model.page {
        case "Metrics":
            MetricsPage(model: model)
        case "Wardrobe":
            WardrobePage(model: model)
        case "About":
            AboutPage(model: model)
        default:
            SettingsPage(model: model)
        }
    }
}

/// One page in the sidebar: a Butter Sun pill when it is the page shown.
private struct SidebarItem: View {
    let title: String
    let symbol: String
    let selected: Bool
    let action: () -> Void
    @State private var hovering = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: symbol)
                    .font(.system(size: 14, weight: .medium))
                    .frame(width: 16)
                Text(title)
                    .font(.system(size: 14, weight: selected ? .bold : .medium))
                Spacer(minLength: 0)
            }
            .foregroundStyle(selected ? Theme.butterInk : Theme.ink)
            .padding(.horizontal, 12)
            .frame(height: 40)
            .background(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(selected ? Theme.butter : hovering ? Theme.butterWash : .clear)
            )
            .contentShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
        }
        .buttonStyle(.plain)
        .onHover { hovering = $0 }
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// The footer: the whole updater, as a link beside the version.
struct UpdateFooter: View {
    let model: SettingsModel
    /// A status with nothing to act on shows for a moment, then the link returns.
    @State private var statusShown = false

    static let statusSeconds = 4.0

    private var update: SettingsModel.UpdateAction { model.update }

    var body: some View {
        HStack(spacing: 6) {
            Spacer(minLength: 0)
            updateControl
            if update.releaseLink {
                separator
                Button(model.releaseNotesLabel) { model.openReleaseNotes() }
                    .buttonStyle(FooterLinkStyle(color: Theme.muted, weight: .regular))
            }
            separator
            Text("v\(model.appVersion)")
                .foregroundStyle(Theme.muted)
            if model.beta {
                Text("Beta")
                    .font(.system(size: 10, weight: .bold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 1)
                    .background(Theme.butter, in: Capsule())
                    .foregroundStyle(Theme.butterInk)
            }
        }
        .font(.system(size: 12))
        .padding(.horizontal, 16)
        .frame(height: 36)
        .task(id: model.updateStatus) {
            statusShown = !model.updateStatus.isEmpty
            guard statusShown else { return }
            try? await Task.sleep(for: .seconds(Self.statusSeconds))
            if !Task.isCancelled { statusShown = false }
        }
    }

    private var separator: some View {
        Text("·").foregroundStyle(Theme.muted)
    }

    @ViewBuilder private var updateControl: some View {
        switch update.tone {
        case .busy:
            HStack(spacing: 6) {
                ProgressView().controlSize(.mini)
                Text(update.label).foregroundStyle(Theme.faint)
            }
            .accessibilityElement(children: .combine)
        case .prominent:
            Button(update.label) { model.checkForUpdates() }
                .buttonStyle(ButterButtonStyle(font: .system(size: 12, weight: .bold)))
                .disabled(!update.enabled)
        case .failed:
            Button(update.label) { model.checkForUpdates() }
                .buttonStyle(FooterLinkStyle(color: Theme.failure))
                .disabled(!update.enabled)
        case .link:
            if statusShown {
                Text(model.updateStatus)
                    .foregroundStyle(Theme.ink)
                    .transition(.opacity)
            } else {
                Button(update.label) { model.checkForUpdates() }
                    .buttonStyle(FooterLinkStyle(color: Theme.ink))
                    .disabled(!update.enabled)
                    .help(model.updateStatus)
                    .transition(.opacity)
            }
        }
    }
}

/// An underlined text link.
struct FooterLinkStyle: ButtonStyle {
    var color: Color
    var weight: Font.Weight = .semibold
    @State private var hovering = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .fontWeight(weight)
            .underline()
            .foregroundStyle(color)
            .opacity(configuration.isPressed ? 0.6 : hovering ? 0.8 : 1)
            .onHover { hovering = $0 }
            .contentShape(Rectangle())
    }
}
