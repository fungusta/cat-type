import Foundation

/// The cat on the sidebar stage: picture paths Python rendered for each cat
/// and pose, and the order to step through them.
struct StageData: Equatable {
    var variants: [String] = []
    var frames: [String: [String: String]] = [:]
    var sequence: [String] = ["idle"]
    var animate = true
    var tryOn: String?

    /// Python sends the whole stage or just a part (a try-on); keep the rest.
    mutating func merge(_ json: JSONValue) {
        if let items = json["variants"]?.arrayValue { variants = items.compactMap(\.stringValue) }
        if let items = json["frames"]?.objectValue {
            for (variant, poses) in items {
                frames[variant] = (poses.objectValue ?? [:]).compactMapValues(\.stringValue)
            }
        }
        if let items = json["sequence"]?.arrayValue {
            let poses = items.compactMap(\.stringValue)
            sequence = poses.isEmpty ? ["idle"] : poses
        }
        if let value = json["animate"]?.boolValue { animate = value }
        if let value = json["try_on"] { tryOn = value.stringValue }
    }
}

extension SettingsModel {
    enum TileState: String { case worn, unlocked, locked }

    struct WardrobeItem: Identifiable, Equatable {
        let id: String
        let name: String
        let thumbnail: String?
        let state: TileState
        let tooltip: String
        let isNew: Bool
    }

    struct WardrobeSlot: Identifiable, Equatable {
        /// Tiles in one page of a slot's carousel.
        static let pageSize = 5

        var id: String { slot }
        let slot: String
        let label: String
        let items: [WardrobeItem]

        var pageCount: Int { max(1, (items.count + Self.pageSize - 1) / Self.pageSize) }

        /// A page's tiles; a page past the end shows the last one.
        func items(onPage page: Int) -> ArraySlice<WardrobeItem> {
            let start = min(max(0, page), pageCount - 1) * Self.pageSize
            return items[min(start, items.count)..<min(start + Self.pageSize, items.count)]
        }

        func page(of itemID: String) -> Int? {
            items.firstIndex { $0.id == itemID }.map { $0 / Self.pageSize }
        }
    }

    func applyWardrobe(_ json: JSONValue) {
        if let slots = json["slots"]?.arrayValue {
            wardrobeSlots = slots.map { slot in
                WardrobeSlot(
                    slot: slot["slot"]?.stringValue ?? "",
                    label: slot["label"]?.stringValue ?? "",
                    items: (slot["items"]?.arrayValue ?? []).map { item in
                        WardrobeItem(
                            id: item["id"]?.stringValue ?? "",
                            name: item["name"]?.stringValue ?? "",
                            thumbnail: item["thumbnail"]?.stringValue,
                            state: TileState(rawValue: item["state"]?.stringValue ?? "") ?? .locked,
                            tooltip: item["tooltip"]?.stringValue ?? "",
                            isNew: item["is_new"]?.boolValue ?? false
                        )
                    }
                )
            }
        }
        if let value = json["focus_item"] { focusItem = value.stringValue }
    }

    func slot(of item: WardrobeItem) -> String? {
        wardrobeSlots.first { $0.items.contains { $0.id == item.id } }?.slot
    }

    /// Wear an unlocked item, or take off the one being worn.
    func activate(_ item: WardrobeItem) {
        guard item.state != .locked, let slot = slot(of: item) else { return }
        setString(slot, item.state == .worn ? "none" : item.id)
    }

    // MARK: Stage

    /// Which cat is on stage: "Mix it up" shows each cat for one loop.
    func stageVariant(tick: Int, reduceMotion: Bool) -> String? {
        guard !stage.variants.isEmpty else { return nil }
        guard stage.animate, !reduceMotion else { return stage.variants[0] }
        let loop = max(0, tick) / max(1, stage.sequence.count)
        return stage.variants[loop % stage.variants.count]
    }

    func stageFrame(tick: Int, reduceMotion: Bool) -> String? {
        if let tryOn = stage.tryOn { return tryOn }
        guard let variant = stageVariant(tick: tick, reduceMotion: reduceMotion) else { return nil }
        let still = !stage.animate || reduceMotion
        let pose = still ? "idle" : stage.sequence[max(0, tick) % stage.sequence.count]
        if let path = stage.frames[variant]?[pose] { return path }
        // A cat still being drawn: show the first one, standing.
        let first = stage.variants.first.flatMap { stage.frames[$0] }
        return first?[pose] ?? first?["idle"]
    }

    // MARK: Try-on

    func hover(_ item: WardrobeItem, slot: String, inside: Bool, tick: Int) {
        pendingRestore?.cancel()
        pendingRestore = nil
        if inside {
            let variant = stageVariant(tick: tick, reduceMotion: false) ?? ""
            emit(UIEvent("try-on", [
                "slot": .string(slot), "item": .string(item.id), "variant": .string(variant),
            ]))
        } else if tryOnRestoreDelay <= 0 {
            emit(UIEvent("try-on-ended"))
        } else {
            // Moving straight to the next tile shouldn't flash the saved outfit.
            let delay = tryOnRestoreDelay
            pendingRestore = Task { [weak self] in
                try? await Task.sleep(for: .seconds(delay))
                guard !Task.isCancelled else { return }
                self?.emit(UIEvent("try-on-ended"))
            }
        }
    }

    func mixItUp() { emit(UIEvent("mix-it-up")) }
}
