import XCTest
@testable import CatTypeUI

@MainActor
final class AboutModelTests: XCTestCase {
    private var events: [UIEvent] = []

    private func model() throws -> SettingsModel {
        let model = try SettingsModel(payload: SettingsModelTests.payload()) { [weak self] in
            self?.events.append($0)
        }
        model.apply(.object(["about_page": .object([
            "section": .string("ABOUT"),
            "heading": .string("Cat Type"),
            "version": .string("Version 1.2.0"),
            "text": .string("A small cat."),
            "links": .array([.object(["label": .string("Help"), "url": .string("https://example.com/help")])]),
            "code_section": .string("UNLOCK CODES"),
            "code_prompt": .string("Got a code?"),
            "code_placeholder": .string("Enter a code"),
            "code_action": .string("Redeem"),
            "codes_enabled": .bool(true),
        ])]))
        return model
    }

    func testDecodesTheAboutPage() throws {
        let about = try model().about
        XCTAssertEqual(about.heading, "Cat Type")
        XCTAssertEqual(about.version, "Version 1.2.0")
        XCTAssertEqual(about.links, [AboutData.Link(label: "Help", url: "https://example.com/help")])
        XCTAssertEqual(about.codeAction, "Redeem")
        XCTAssertTrue(about.codesEnabled)
    }

    func testRedeemingSendsTheTypedCode() throws {
        let model = try model()
        model.codeText = "mew mew"
        model.redeemCode()
        XCTAssertEqual(events.last?.name, "redeem-code")
        XCTAssertEqual(events.last?.fields["code"], .string("mew mew"))
    }

    func testAnUnlockClearsTheFieldAndOtherResultsKeepIt() throws {
        let model = try model()
        model.codeText = "TYPO"
        model.apply(.object(["code_result": .object([
            "status": .string("unknown"), "message": .string("That code didn't work."),
        ])]))
        XCTAssertEqual(model.codeText, "TYPO")
        XCTAssertEqual(model.codeFeedback, "That code didn't work.")
        model.codeText = "MEWMEW"
        model.apply(.object(["code_result": .object([
            "status": .string("unlocked"), "message": .string("Unlocked: Paw print tee."),
        ])]))
        XCTAssertEqual(model.codeText, "")
        XCTAssertEqual(model.codeStatus, "unlocked")
    }
}
