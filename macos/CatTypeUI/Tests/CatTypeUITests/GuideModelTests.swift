import XCTest
@testable import CatTypeUI

@MainActor
final class GuideModelTests: XCTestCase {
    private var events: [UIEvent] = []

    private func payload(stage: String, primary: String = "Open System Settings") -> JSONValue {
        .object([
            "title": .string("Set Up Cat Type"),
            "heading": .string("Let your cat see you type"),
            "intro": .string("Intro"),
            "steps": .array([
                .object(["title": .string("One"), "body": .string("Body 1"), "state": .string("current")]),
                .object(["title": .string("Two"), "body": .string("Body 2"), "state": .string("todo")]),
                .object(["title": .string("Three"), "body": .string("Body 3"), "state": .string("todo")]),
            ]),
            "stage": .string(stage),
            "status": .string("Waiting for Cat Type to be switched on"),
            "primary_label": .string(primary),
            "secondary_label": stage == "granted" ? .null : .string("Not Now"),
            "help_label": .string("Having trouble?"),
        ])
    }

    private func model(stage: String = "start") throws -> GuideModel {
        try GuideModel(payload: payload(stage: stage)) { [weak self] in self?.events.append($0) }
    }

    func testDecodesPayload() throws {
        let model = try model()
        XCTAssertEqual(model.heading, "Let your cat see you type")
        XCTAssertEqual(model.steps.map(\.state), [.current, .todo, .todo])
        XCTAssertEqual(model.secondaryLabel, "Not Now")
        XCTAssertEqual(model.config.title, "Set Up Cat Type")
    }

    func testPrimaryOpensSettingsUntilGranted() throws {
        let model = try model(stage: "waiting")
        model.primary()
        XCTAssertEqual(events, [UIEvent("open-system-settings")])
    }

    func testPrimaryIsDoneWhenGranted() throws {
        let model = try model(stage: "granted")
        XCTAssertNil(model.secondaryLabel)
        model.primary()
        XCTAssertEqual(events, [UIEvent("done")])
    }

    func testSecondaryAndHelpEmit() throws {
        let model = try model()
        model.secondary()
        model.help()
        XCTAssertEqual(events, [UIEvent("not-now"), UIEvent("help")])
    }

    func testPartialUpdateChangesOnlyGivenFields() throws {
        let model = try model()
        model.apply(.object(["primary_label": .string("Done")]))
        XCTAssertEqual(model.primaryLabel, "Done")
        XCTAssertEqual(model.heading, "Let your cat see you type")
        XCTAssertEqual(model.steps.count, 3)
    }

    func testWaitingDotsCycle() throws {
        let model = try model(stage: "waiting")
        XCTAssertEqual((0..<5).map { model.statusText(tick: $0) }, [
            "Waiting for Cat Type to be switched on",
            "Waiting for Cat Type to be switched on.",
            "Waiting for Cat Type to be switched on..",
            "Waiting for Cat Type to be switched on...",
            "Waiting for Cat Type to be switched on",
        ])
        model.apply(.object(["stage": .string("granted"), "status": .string("All set.")]))
        XCTAssertEqual(model.statusText(tick: 2), "All set.")
    }

    func testMissingStepsIsAnError() {
        XCTAssertThrowsError(try GuideModel(payload: .object([:])) { _ in })
    }
}
