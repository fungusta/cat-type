import SwiftUI

struct WardrobePage: View {
    let model: SettingsModel

    private let columns = [GridItem(.adaptive(minimum: 72, maximum: 96), spacing: 12)]

    var body: some View {
        ScrollViewReader { proxy in
            Form {
                ForEach(model.wardrobeSlots) { slot in
                    Section(slot.label) {
                        LazyVGrid(columns: columns, spacing: 12) {
                            ForEach(slot.items) { item in
                                WardrobeTile(model: model, item: item, slot: slot.slot)
                                    .id(item.id)
                            }
                        }
                        .padding(.vertical, 6)
                    }
                }
            }
            .formStyle(.grouped)
            .onAppear { scroll(proxy) }
            .onChange(of: model.focusItem) { scroll(proxy) }
        }
    }

    private func scroll(_ proxy: ScrollViewProxy) {
        guard let item = model.focusItem else { return }
        withAnimation(.easeInOut(duration: 0.25)) { proxy.scrollTo(item, anchor: .center) }
    }
}

/// Item art is drawn with dark outlines for a light background, so tiles
/// keep the Tk window's paper colours in dark mode too.
private enum TilePaper {
    static let plain = Color(red: 0xFA / 255, green: 0xF7 / 255, blue: 0xF3 / 255)
    static let worn = Color(red: 0xFF / 255, green: 0xFB / 255, blue: 0xEA / 255)
    static let ink = Color(red: 0x8C / 255, green: 0x84 / 255, blue: 0x90 / 255)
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
        ZStack(alignment: .topTrailing) {
            RoundedRectangle(cornerRadius: 10)
                .fill(worn ? TilePaper.worn : TilePaper.plain)
            art
                .padding(8)
                .saturation(locked ? 0 : 1)
                .opacity(locked ? 0.45 : 1)
            RoundedRectangle(cornerRadius: 10)
                .strokeBorder(
                    worn ? Theme.butterStroke : TilePaper.ink.opacity(hovering ? 0.6 : 0.25),
                    lineWidth: worn ? 2 : 1
                )
            badge.padding(4)
        }
        .aspectRatio(1, contentMode: .fit)
        .scaleEffect(hovering && !locked ? 1.04 : 1)
        .animation(.easeOut(duration: 0.12), value: hovering)
        .contentShape(RoundedRectangle(cornerRadius: 10))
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
            Image(systemName: "checkmark.circle.fill")
                .symbolRenderingMode(.palette)
                .foregroundStyle(Theme.butterInk, Theme.butter)
                .font(.body)
        } else if locked {
            Image(systemName: "lock.fill")
                .font(.caption)
                .foregroundStyle(TilePaper.ink)
        } else if item.isNew {
            Text("New")
                .font(.caption2.weight(.semibold))
                .padding(.horizontal, 6)
                .padding(.vertical, 1)
                .background(Theme.butter, in: Capsule())
                .foregroundStyle(Theme.butterInk)
        }
    }
}
