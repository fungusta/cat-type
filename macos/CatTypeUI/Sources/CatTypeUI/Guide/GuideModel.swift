import Observation
import SwiftUI

/// The Input Monitoring setup guide. Python owns the stage and every word;
/// this model only shows them and reports button presses.
@MainActor
@Observable
final class GuideModel: HostedWindowModel {
    enum StepState: String { case todo, current, done }

    struct Step: Identifiable, Equatable {
        let id: Int
        var title: String
        var body: String
        var state: StepState
    }

    var title = ""
    var heading = ""
    var intro = ""
    var steps: [Step] = []
    var stage = "start"
    var status = ""
    var primaryLabel = ""
    var secondaryLabel: String?
    var helpLabel = ""

    @ObservationIgnored private let emit: EventSink

    init(payload: JSONValue, emit: @escaping EventSink) throws {
        self.emit = emit
        guard payload["steps"]?.arrayValue != nil else { throw PayloadError("missing steps") }
        apply(payload)
    }

    func apply(_ patch: JSONValue) {
        if let value = patch["title"]?.stringValue { title = value }
        if let value = patch["heading"]?.stringValue { heading = value }
        if let value = patch["intro"]?.stringValue { intro = value }
        if let value = patch["stage"]?.stringValue { stage = value }
        if let value = patch["status"]?.stringValue { status = value }
        if let value = patch["primary_label"]?.stringValue { primaryLabel = value }
        if let value = patch["help_label"]?.stringValue { helpLabel = value }
        if let value = patch["secondary_label"] { secondaryLabel = value.stringValue }
        if let items = patch["steps"]?.arrayValue {
            steps = items.enumerated().map { index, item in
                Step(
                    id: index + 1,
                    title: item["title"]?.stringValue ?? "",
                    body: item["body"]?.stringValue ?? "",
                    state: StepState(rawValue: item["state"]?.stringValue ?? "") ?? .todo
                )
            }
        }
    }

    var granted: Bool { stage == "granted" }
    var waiting: Bool { stage == "waiting" }

    func primary() { emit(UIEvent(granted ? "done" : "open-system-settings")) }
    func secondary() { emit(UIEvent("not-now")) }
    func help() { emit(UIEvent("help")) }

    /// The status line; while waiting, dots count up to three and repeat.
    func statusText(tick: Int) -> String {
        guard waiting else { return status }
        return status + String(repeating: ".", count: tick % 4)
    }

    func makeView() -> AnyView { AnyView(GuideView(model: self)) }

    var config: WindowConfig {
        WindowConfig(title: title, size: CGSize(width: GuideView.width, height: 0))
    }
}
