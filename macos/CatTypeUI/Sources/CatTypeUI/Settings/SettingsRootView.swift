import SwiftUI

struct SettingsRootView: View {
    @Bindable var model: SettingsModel

    private static let symbols = [
        "Settings": "gearshape",
        "Metrics": "chart.xyaxis.line",
        "Wardrobe": "tshirt",
    ]

    private var selection: Binding<String?> {
        Binding(get: { model.page }, set: { if let page = $0 { model.selectPage(page) } })
    }

    var body: some View {
        NavigationSplitView {
            List(selection: selection) {
                CatStageView(model: model)
                    .listRowSeparator(.hidden)
                    .listRowInsets(EdgeInsets(top: 4, leading: 8, bottom: 12, trailing: 8))
                    .selectionDisabled()
                ForEach(model.pages, id: \.self) { page in
                    Label(page, systemImage: Self.symbols[page] ?? "circle")
                        .tag(page)
                }
            }
            .frame(minWidth: 200)
            .navigationSplitViewColumnWidth(min: 200, ideal: 200, max: 200)
            .toolbar(removing: .sidebarToggle)
        } detail: {
            detail
        }
        .tint(Theme.butter)
    }

    @ViewBuilder private var detail: some View {
        switch model.page {
        case "Metrics":
            PagePlaceholder(symbol: "chart.xyaxis.line")
        case "Wardrobe":
            PagePlaceholder(symbol: "tshirt")
        default:
            SettingsPage(model: model)
        }
    }
}

/// Stands in for a page until its own view is built.
private struct PagePlaceholder: View {
    let symbol: String

    var body: some View {
        Image(systemName: symbol)
            .font(.largeTitle)
            .foregroundStyle(.tertiary)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
