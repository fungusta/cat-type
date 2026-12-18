import XCTest
@testable import CatTypeUI

@MainActor
final class SettingsModelTests: XCTestCase {
    private var events: [UIEvent] = []

    static func payload(settings: [String: JSONValue] = [:]) -> JSONValue {
        var values: [String: JSONValue] = [
            "enabled": .bool(true), "animations": .bool(true), "launch_at_startup": .bool(false),
            "cat_style": .string("alternate"), "placement": .string("above-right"),
            "size_percent": .number(100), "hold_seconds": .number(1.5),
            "sounds": .bool(false), "sound_volume": .number(50), "metrics_view": .string("line"),
        ]
        values.merge(settings) { $1 }
        return .object([
            "title": .string("Cat Type Settings"),
            "app_version": .string("1.0.66"),
            "beta": .bool(false),
            "page": .string("Settings"),
            "pages": .array([.string("Settings"), .string("Metrics"), .string("Wardrobe")]),
            "sections": .array([
                .object(["title": .string("COMPANION"), "rows": .array([
                    .object(["key": .string("enabled"), "title": .string("Show my cat while I type"), "subtitle": .string("Keep it")]),
                ])]),
            ]),
            "about_title": .string("About & Updates"),
            "release_notes_label": .string("Release Notes"),
            "settings": .object(values),
            "options": .object([
                "cat_style": .array([.array([.string("Mix it up"), .string("alternate")])]),
                "placement": .array([.array([.string("Above · right"), .string("above-right")])]),
            ]),
            "privacy": .string("Privacy: …"),
            "input_monitoring": .null,
            "update": .object(["label": .string("Check for Updates"), "enabled": .bool(true), "busy": .bool(false)]),
            "update_status": .string("Up to date"),
            "stage": .object([:]),
            "metrics": .object([:]),
            "wardrobe": .object([:]),
        ])
    }

    private func model(settings: [String: JSONValue] = [:]) throws -> SettingsModel {
        try SettingsModel(payload: Self.payload(settings: settings)) { [weak self] in self?.events.append($0) }
    }

    private var savedSettings: [JSONValue] {
        events.filter { $0.name == "settings-changed" }.compactMap { $0.fields["settings"] }
    }

    func testDecodesPayload() throws {
        let model = try model()
        XCTAssertEqual(model.page, "Settings")
        XCTAssertEqual(model.sections.first?.rows.first?.title, "Show my cat while I type")
        XCTAssertEqual(model.catStyleOptions.first?.label, "Mix it up")
        XCTAssertNil(model.inputMonitoring)
        XCTAssertEqual(model.config.title, "Cat Type Settings")
        XCTAssertTrue(model.config.resizable)
    }

    func testToggleEmitsSettingsChanged() throws {
        let model = try model()
        model.setBool("animations", false)
        XCTAssertEqual(savedSettings.count, 1)
        XCTAssertEqual(savedSettings.first?["animations"]?.boolValue, false)
        XCTAssertEqual(savedSettings.first?["enabled"]?.boolValue, true)
        XCTAssertFalse(model.bool("animations"))
    }

    func testPickerEmitsSettingsChanged() throws {
        let model = try model()
        model.setString("placement", "below-left")
        XCTAssertEqual(savedSettings.first?["placement"]?.stringValue, "below-left")
    }

    func testExternalChangeUpdatesWithoutEcho() throws {
        let model = try model()
        model.apply(.object(["settings": .object(["enabled": .bool(false)])]))
        XCTAssertFalse(model.bool("enabled"))
        XCTAssertEqual(model.number("size_percent"), 100)
        XCTAssertTrue(events.isEmpty)
    }

    func testSliderEmitsOnlyOnRelease() throws {
        let model = try model()
        model.dragSlider("size_percent", 120)
        model.dragSlider("size_percent", 130)
        XCTAssertEqual(model.number("size_percent"), 130)
        XCTAssertTrue(events.isEmpty)
        model.commitSlider()
        XCTAssertEqual(savedSettings.count, 1)
        XCTAssertEqual(savedSettings.first?["size_percent"]?.doubleValue, 130)
        model.commitSlider()
        XCTAssertEqual(savedSettings.count, 1, "a release with no drag saves nothing")
    }

    func testPatchDuringADragKeepsTheDraggedValue() throws {
        // The menu bar or the permission poll can patch "enabled" mid-drag.
        let model = try model()
        model.dragSlider("size_percent", 130)
        model.apply(.object(["settings": .object(["enabled": .bool(false), "size_percent": .number(100)])]))
        XCTAssertEqual(model.number("size_percent"), 130)
        XCTAssertEqual(model.bool("enabled"), false)
        model.commitSlider()
        XCTAssertEqual(savedSettings.first?["size_percent"]?.doubleValue, 130)
    }

    func testSliderSavesAfterAPauseWithoutRelease() async throws {
        // Arrow keys and VoiceOver change a slider without a drag ending.
        let model = try model()
        model.sliderCommitDelay = 0.01
        model.dragSlider("sound_volume", 70)
        try await Task.sleep(for: .milliseconds(150))
        XCTAssertEqual(savedSettings.count, 1)
        XCTAssertEqual(savedSettings.first?["sound_volume"]?.doubleValue, 70)
    }

    func testClosingSavesAPendingSlider() throws {
        let model = try model()
        model.dragSlider("hold_seconds", 2.5)
        model.willClose()
        XCTAssertEqual(savedSettings.count, 1)
        XCTAssertEqual(savedSettings.first?["hold_seconds"]?.doubleValue, 2.5)
    }

    func testUpdateToneAndReleaseLinkComeFromThePayload() throws {
        let model = try model()
        XCTAssertEqual(model.update.tone, .link)
        XCTAssertFalse(model.update.releaseLink)
        model.apply(.object(["update": .object([
            "label": .string("Update to 2.0.0"), "enabled": .bool(true), "busy": .bool(false),
            "tone": .string("prominent"), "release_link": .bool(true),
        ])]))
        XCTAssertEqual(model.update.tone, .prominent)
        XCTAssertTrue(model.update.releaseLink)
        model.apply(.object(["update": .object(["label": .string("?"), "tone": .string("sparkly")])]))
        XCTAssertEqual(model.update.tone, .link, "an unknown tone reads as a plain link")
    }

    func testVolumeDisabledWhenSoundsOff() throws {
        XCTAssertFalse(try model().volumeEnabled)
        XCTAssertTrue(try model(settings: ["sounds": .bool(true)]).volumeEnabled)
    }

    func testUpdateButtonUsesPayloadLabel() throws {
        let model = try model()
        XCTAssertEqual(model.update.label, "Check for Updates")
        model.apply(.object(["update": .object(["label": .string("Checking…"), "enabled": .bool(false), "busy": .bool(true)])]))
        XCTAssertEqual(model.update.label, "Checking…")
        XCTAssertFalse(model.update.enabled)
        XCTAssertTrue(model.update.busy)
        model.checkForUpdates()
        XCTAssertEqual(events, [UIEvent("check-updates")])
    }

    func testPageSelectionEmitsOnlyForUserChoice() throws {
        let model = try model()
        model.apply(.object(["page": .string("Metrics")]))
        XCTAssertEqual(model.page, "Metrics")
        XCTAssertTrue(events.isEmpty)
        model.selectPage("Wardrobe")
        XCTAssertEqual(events, [UIEvent("page-changed", ["page": .string("Wardrobe")])])
        model.selectPage("Wardrobe")
        XCTAssertEqual(events.count, 1)
    }

    func testInputMonitoringRow() throws {
        let model = try model()
        model.apply(.object(["input_monitoring": .object([
            "granted": .bool(false), "hint": .string("Needs it"),
            "action_label": .string("Set Up…"), "action_enabled": .bool(true),
        ])]))
        XCTAssertEqual(model.inputMonitoring?.actionLabel, "Set Up…")
        model.requestInputMonitoring()
        model.openReleaseNotes()
        XCTAssertEqual(events, [UIEvent("request-input-monitoring"), UIEvent("open-release-page")])
    }
}
