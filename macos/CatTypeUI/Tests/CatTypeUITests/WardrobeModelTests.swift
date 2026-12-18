import XCTest
@testable import CatTypeUI

@MainActor
final class WardrobeModelTests: XCTestCase {
    private var events: [UIEvent] = []

    private func item(_ id: String, _ state: String, new: Bool = false) -> JSONValue {
        .object([
            "id": .string(id), "name": .string(id.capitalized), "thumbnail": .null,
            "state": .string(state), "tooltip": .string("\(id) tip"), "is_new": .bool(new),
        ])
    }

    private func stage(animate: Bool = true, variants: [String] = ["gray", "ginger"]) -> JSONValue {
        func frames(_ variant: String) -> JSONValue {
            .object(Dictionary(uniqueKeysWithValues: ["idle", "tap-left", "tap-right", "excited"].map {
                ($0, JSONValue.string("/\(variant)/\($0).png"))
            }))
        }
        return .object([
            "variants": .array(variants.map { .string($0) }),
            "frames": .object(Dictionary(uniqueKeysWithValues: variants.map { ($0, frames($0)) })),
            "sequence": .array(["idle", "tap-left", "idle"].map { .string($0) }),
            "animate": .bool(animate),
            "try_on": .null,
        ])
    }

    private func model(stage: JSONValue? = nil) throws -> SettingsModel {
        var payload = SettingsModelTests.payload(settings: ["hat": .string("beanie"), "glasses": .string("none")])
        if case .object(var fields) = payload {
            fields["wardrobe"] = .object([
                "slots": .array([
                    .object(["slot": .string("hat"), "label": .string("Hats"), "items": .array([
                        item("beanie", "worn"), item("crown", "locked"), item("party-hat", "unlocked", new: true),
                    ])]),
                ]),
                "focus_item": .null,
            ])
            fields["stage"] = stage ?? self.stage()
            payload = .object(fields)
        }
        let model = try SettingsModel(payload: payload) { [weak self] in self?.events.append($0) }
        model.tryOnRestoreDelay = 0
        return model
    }

    private var tiles: [SettingsModel.WardrobeItem] { (try? model().wardrobeSlots.first?.items) ?? [] }

    func testSlotsPageFiveTilesAtATime() {
        func item(_ id: String) -> SettingsModel.WardrobeItem {
            .init(id: id, name: id, thumbnail: nil, state: .unlocked, tooltip: "", isNew: false)
        }
        let ids = (1...12).map { "item\($0)" }
        let slot = SettingsModel.WardrobeSlot(slot: "hat", label: "Hats", items: ids.map(item))
        XCTAssertEqual(slot.pageCount, 3)
        XCTAssertEqual(slot.items(onPage: 0).map(\.id), Array(ids[0..<5]))
        XCTAssertEqual(slot.items(onPage: 2).map(\.id), ["item11", "item12"])
        XCTAssertEqual(slot.items(onPage: 9).map(\.id), ["item11", "item12"], "past the end shows the last page")
        XCTAssertEqual(slot.page(of: "item7"), 1)
        XCTAssertNil(slot.page(of: "nope"))
        XCTAssertEqual(SettingsModel.WardrobeSlot(slot: "x", label: "X", items: []).pageCount, 1)
    }

    func testDecodesWardrobe() throws {
        let model = try model()
        XCTAssertEqual(model.wardrobeSlots.first?.label, "Hats")
        XCTAssertEqual(model.wardrobeSlots.first?.items.map(\.state), [.worn, .locked, .unlocked])
        XCTAssertEqual(model.wardrobeSlots.first?.items.last?.isNew, true)
        XCTAssertNil(model.focusItem)
    }

    func testClickingUnlockedTileWearsIt() throws {
        let model = try model()
        model.activate(model.wardrobeSlots[0].items[2])
        XCTAssertEqual(events.first?.name, "settings-changed")
        XCTAssertEqual(events.first?.fields["settings"]?["hat"]?.stringValue, "party-hat")
    }

    func testClickingWornTileTakesItOff() throws {
        let model = try model()
        model.activate(model.wardrobeSlots[0].items[0])
        XCTAssertEqual(events.first?.fields["settings"]?["hat"]?.stringValue, "none")
    }

    func testClickingLockedTileDoesNothing() throws {
        let model = try model()
        model.activate(model.wardrobeSlots[0].items[1])
        XCTAssertTrue(events.isEmpty)
    }

    func testHoverTriesOnAndExitEnds() throws {
        let model = try model()
        let crown = model.wardrobeSlots[0].items[1]
        model.hover(crown, slot: "hat", inside: true, tick: 0)
        model.hover(crown, slot: "hat", inside: false, tick: 0)
        XCTAssertEqual(events, [
            UIEvent("try-on", ["slot": .string("hat"), "item": .string("crown"), "variant": .string("gray")]),
            UIEvent("try-on-ended"),
        ])
    }

    func testTryOnNamesTheCatOnStage() throws {
        let model = try model()
        let crown = model.wardrobeSlots[0].items[1]
        model.hover(crown, slot: "hat", inside: true, tick: 3)
        XCTAssertEqual(events.first?.fields["variant"]?.stringValue, "ginger")
    }

    func testStageStepsThroughSequenceAndVariants() throws {
        let model = try model()
        XCTAssertEqual((0..<6).map { model.stageFrame(tick: $0, reduceMotion: false) }, [
            "/gray/idle.png", "/gray/tap-left.png", "/gray/idle.png",
            "/ginger/idle.png", "/ginger/tap-left.png", "/ginger/idle.png",
        ])
    }

    func testStageStillWhenAnimationsOffOrReduceMotion() throws {
        let still = try model(stage: stage(animate: false))
        XCTAssertEqual(Set((0..<6).map { still.stageFrame(tick: $0, reduceMotion: false) }), ["/gray/idle.png"])
        let reduced = try model()
        XCTAssertEqual(Set((0..<6).map { reduced.stageFrame(tick: $0, reduceMotion: true) }), ["/gray/idle.png"])
    }

    func testStageShowsTryOnAndFallsBackForMissingVariant() throws {
        let model = try model()
        model.apply(.object(["stage": .object(["try_on": .string("/try.png")])]))
        XCTAssertEqual(model.stageFrame(tick: 4, reduceMotion: false), "/try.png")
        XCTAssertEqual(model.stage.variants, ["gray", "ginger"], "a partial stage patch keeps the rest")
        model.apply(.object(["stage": .object(["try_on": .null])]))
        model.apply(.object(["stage": .object([
            "variants": .array([.string("gray"), .string("white")]),
            "frames": .object(["gray": .object(["idle": .string("/g.png")])]),
        ])]))
        XCTAssertEqual(model.stageFrame(tick: 3, reduceMotion: false), "/g.png", "white isn't drawn yet")
    }

    func testMixItUp() throws {
        let model = try model()
        model.mixItUp()
        XCTAssertEqual(events, [UIEvent("mix-it-up")])
    }
}
