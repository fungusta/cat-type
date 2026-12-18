import SwiftUI

/// One carousel per slot: five tiles a page, ‹ › to turn the page.
struct WardrobePage: View {
    let model: SettingsModel
    @State private var pages: [String: Int] = [:]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                ForEach(model.wardrobeSlots) { slot in
                    SlotCarousel(model: model, slot: slot, page: page(slot))
                }
            }
            .padding(.horizontal, 20)
            .padding(.vertical, 14)
        }
        .scrollBounceBehavior(.basedOnSize)
        .onAppear(perform: showFocusItem)
        .onChange(of: model.focusItem) { showFocusItem() }
    }

    private func page(_ slot: SettingsModel.WardrobeSlot) -> Binding<Int> {
        Binding(
            get: { min(pages[slot.slot] ?? 0, slot.pageCount - 1) },
            set: { pages[slot.slot] = $0 }
        )
    }

    /// Turn each carousel to the page holding a new item to show off.
    private func showFocusItem() {
        guard let item = model.focusItem else { return }
        for slot in model.wardrobeSlots {
            if let page = slot.page(of: item) { pages[slot.slot] = page }
        }
    }
}

private struct SlotCarousel: View {
    let model: SettingsModel
    let slot: SettingsModel.WardrobeSlot
    @Binding var page: Int

    private let columns = Array(
        repeating: GridItem(.flexible(minimum: 60), spacing: 6),
        count: SettingsModel.WardrobeSlot.pageSize
    )

    var body: some View {
        CardSection(slot.label) {
            if slot.pageCount > 1 {
                Text("\(page + 1) / \(slot.pageCount)")
                    .font(.system(size: 11))
                    .monospacedDigit()
                    .foregroundStyle(Theme.muted)
                    .accessibilityLabel("Page \(page + 1) of \(slot.pageCount)")
            }
        } content: {
            HStack(spacing: 6) {
                arrow("chevron.left", label: "Previous \(slot.label)", enabled: page > 0) { page -= 1 }
                LazyVGrid(columns: columns, spacing: 6) {
                    ForEach(slot.items(onPage: page)) { item in
                        WardrobeTile(model: model, item: item, slot: slot.slot)
                    }
                }
                .frame(maxWidth: .infinity)
                .id(page)
                .transition(.opacity)
                arrow("chevron.right", label: "Next \(slot.label)", enabled: page < slot.pageCount - 1) { page += 1 }
            }
            .animation(.easeOut(duration: 0.15), value: page)
        }
    }

    private func arrow(_ symbol: String, label: String, enabled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 14, weight: .semibold))
                .foregroundStyle(enabled ? Theme.ink : Theme.faint.opacity(0.5))
                .frame(width: 22, height: 76)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .opacity(slot.pageCount > 1 ? 1 : 0)
        .accessibilityHidden(slot.pageCount <= 1)
        .accessibilityLabel(label)
    }
}

/// Tile colours. Item art is drawn with dark outlines for a light
/// background, so in dark mode the tile is dark but the art keeps a small
/// light patch behind it; in light mode the patch is the tile itself.
private enum TilePaper {
    static let open = Theme.card
    static let locked = Theme.color(0xF3EFEA, dark: 0x312F2C)
    static let border = Theme.border
    static let lockedBorder = Theme.color(0xE8E1DA, dark: 0x3F3C39)
    static let hoverBorder = Theme.color(0xC9BFB5, dark: 0x6A655F)
    static let artPatch = Theme.color(0xFFFFFF, dark: 0xE4DCD1)
    static let lockedArtPatch = Theme.color(0xF3EFEA, dark: 0x8F8880)
    static let lock = Theme.faint
}

private struct WardrobeTile: View {
    let model: SettingsModel
    let item: SettingsModel.WardrobeItem
    let slot: String
    @State private var hovering = false

    private var locked: Bool { item.state == .locked }
    private var worn: Bool { item.state == .worn }

    var body: some View {
        Button { model.activate(item) } label: { face }
            .buttonStyle(.plain)
            .help(item.tooltip)
            .onHover { inside in
                hovering = inside
                model.hover(item, slot: slot, inside: inside, tick: CatStageView.tick(at: .now))
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(item.name)
            .accessibilityValue(worn ? "Wearing" : locked ? "Locked" : item.isNew ? "New" : "")
            .accessibilityHint(item.tooltip)
            .accessibilityAddTraits(worn ? .isSelected : [])
    }

    private var face: some View {
        let shape = RoundedRectangle(cornerRadius: 8, style: .continuous)
        return ZStack(alignment: .topTrailing) {
            shape.fill(locked ? TilePaper.locked : TilePaper.open)
            VStack(spacing: 4) {
                art
                    .frame(height: 34)
                    .saturation(locked ? 0 : 1)
                    .opacity(locked ? 0.4 : 1)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 2)
                    .background(
                        locked ? TilePaper.lockedArtPatch : TilePaper.artPatch,
                        in: RoundedRectangle(cornerRadius: 6, style: .continuous)
                    )
                Text(item.name)
                    .font(.system(size: 11))
                    .foregroundStyle(locked ? Theme.muted : Theme.ink)
                    .lineLimit(1)
                    .truncationMode(.tail)
            }
            .padding(.horizontal, 4)
            .padding(.vertical, 6)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            shape.strokeBorder(
                worn ? Theme.butterRing
                    : locked ? TilePaper.lockedBorder
                    : hovering ? TilePaper.hoverBorder : TilePaper.border,
                lineWidth: worn ? 2 : 1
            )
            badge.padding(4)
        }
        .frame(height: 76)
        .scaleEffect(hovering && !locked ? 1.03 : 1)
        .animation(.easeOut(duration: 0.12), value: hovering)
        .contentShape(shape)
    }

    @ViewBuilder private var art: some View {
        if let path = item.thumbnail, let image = StageImages.image(at: path) {
            Image(nsImage: image).resizable().interpolation(.high).scaledToFit()
        } else {
            ProgressView().controlSize(.small)
                .colorScheme(.light)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }

    @ViewBuilder private var badge: some View {
        if worn {
            Image(systemName: "checkmark")
                .font(.system(size: 8, weight: .heavy))
                .foregroundStyle(Theme.butterInk)
                .frame(width: 16, height: 16)
                .background(Theme.butter, in: Circle())
        } else if locked {
            Image(systemName: "lock.fill")
                .font(.system(size: 10))
                .foregroundStyle(TilePaper.lock)
                .padding(1)
        } else if item.isNew {
            Text("New")
                .font(.system(size: 9, weight: .bold))
                .padding(.horizontal, 5)
                .padding(.vertical, 1)
                .background(Theme.butter, in: Capsule())
                .foregroundStyle(Theme.butterInk)
        }
    }
}
