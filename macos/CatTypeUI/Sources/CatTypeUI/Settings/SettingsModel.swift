import Observation
import SwiftUI

/// The Settings window (Settings, Metrics, Wardrobe and About pages).
///
/// Python owns the saved settings and every word. Applying Python's payload
/// never reports anything back; only the person's own edits send
/// `settings-changed`, with the whole settings object.
@MainActor
@Observable
final class SettingsModel: HostedWindowModel {
    struct Row: Identifiable, Equatable {
        var id: String { key }
        let key: String
        let title: String
        let subtitle: String
    }

    struct Section: Identifiable, Equatable {
        var id: String { title }
        let title: String
        let rows: [Row]
    }

    struct Option: Identifiable, Equatable {
        var id: String { value }
        let label: String
        let value: String
    }

    struct UpdateAction: Equatable {
        /// How the footer draws the update link.
        enum Tone: String { case link, prominent, failed, busy }

        var label = ""
        var enabled = true
        var busy = false
        var tone = Tone.link
        /// Offer "Open release page" beside it.
        var releaseLink = false
    }

    struct InputMonitoring: Equatable {
        var granted: Bool
        var hint: String
        var actionLabel: String
        var actionEnabled: Bool
    }

    var title = ""
    var appVersion = ""
    var beta = false
    var page = "Settings"
    var pages: [String] = []
    var sections: [Section] = []
    var aboutTitle = ""
    var releaseNotesLabel = ""
    var settings: [String: JSONValue] = [:]
    var catStyleOptions: [Option] = []
    var placementOptions: [Option] = []
    var privacy = ""
    var inputMonitoring: InputMonitoring?
    var update = UpdateAction()
    var updateStatus = ""
    var stage = StageData()
    var wardrobeSlots: [WardrobeSlot] = []
    var focusItem: String?
    var chart = MetricsChartData()
    var about = AboutData()
    /// The unlock code being typed on the About page.
    var codeText = ""
    /// What the last code did, from Python, and its status ("unlocked", ...).
    var codeFeedback = ""
    var codeStatus = ""
    /// The highlighted chart point, from hovering or the arrow keys.
    var chartSelection: Int?

    @ObservationIgnored let emit: EventSink
    /// How long the stage keeps a try-on after the pointer leaves a tile.
    @ObservationIgnored var tryOnRestoreDelay: Double = 0.09
    @ObservationIgnored var pendingRestore: Task<Void, Never>?
    /// The slider being moved and not yet saved.
    @ObservationIgnored private var draggingKey: String?
    /// How long a slider rests before its value saves without a release:
    /// arrow keys and VoiceOver change a slider without ever releasing it.
    @ObservationIgnored var sliderCommitDelay: Double = 0.4
    @ObservationIgnored private var pendingCommit: Task<Void, Never>?

    init(payload: JSONValue, emit: @escaping EventSink) throws {
        self.emit = emit
        guard payload["settings"]?.objectValue != nil else { throw PayloadError("missing settings") }
        apply(payload)
    }

    func apply(_ patch: JSONValue) {
        if let value = patch["title"]?.stringValue { title = value }
        if let value = patch["app_version"]?.stringValue { appVersion = value }
        if let value = patch["beta"]?.boolValue { beta = value }
        if let value = patch["page"]?.stringValue { page = value }
        if let value = patch["pages"]?.arrayValue { pages = value.compactMap(\.stringValue) }
        if let value = patch["about_title"]?.stringValue { aboutTitle = value }
        if let value = patch["release_notes_label"]?.stringValue { releaseNotesLabel = value }
        if let value = patch["privacy"]?.stringValue { privacy = value }
        if let value = patch["update_status"]?.stringValue { updateStatus = value }
        if var values = patch["settings"]?.objectValue {
            // A patch mid-drag (the menu bar, the permission poll) mustn't
            // snap the slider back under the pointer.
            if let key = draggingKey { values[key] = nil }
            settings.merge(values) { $1 }
        }
        if let items = patch["sections"]?.arrayValue {
            sections = items.map { section in
                Section(
                    title: section["title"]?.stringValue ?? "",
                    rows: (section["rows"]?.arrayValue ?? []).map { row in
                        Row(
                            key: row["key"]?.stringValue ?? "",
                            title: row["title"]?.stringValue ?? "",
                            subtitle: row["subtitle"]?.stringValue ?? ""
                        )
                    }
                )
            }
        }
        if let options = patch["options"] {
            if let items = options["cat_style"]?.arrayValue { catStyleOptions = Self.options(items) }
            if let items = options["placement"]?.arrayValue { placementOptions = Self.options(items) }
        }
        if let value = patch["update"] {
            update = UpdateAction(
                label: value["label"]?.stringValue ?? update.label,
                enabled: value["enabled"]?.boolValue ?? update.enabled,
                busy: value["busy"]?.boolValue ?? update.busy,
                tone: value["tone"]?.stringValue.map { UpdateAction.Tone(rawValue: $0) ?? .link } ?? update.tone,
                releaseLink: value["release_link"]?.boolValue ?? update.releaseLink
            )
        }
        if let value = patch["input_monitoring"] {
            if value.objectValue == nil {
                inputMonitoring = nil
            } else {
                inputMonitoring = InputMonitoring(
                    granted: value["granted"]?.boolValue ?? false,
                    hint: value["hint"]?.stringValue ?? "",
                    actionLabel: value["action_label"]?.stringValue ?? "",
                    actionEnabled: value["action_enabled"]?.boolValue ?? true
                )
            }
        }
        if let value = patch["stage"] { stage.merge(value) }
        if let value = patch["metrics"] {
            chart = MetricsChartData(value)
            if let selected = chartSelection, selected >= chart.points.count { chartSelection = nil }
        }
        if let value = patch["wardrobe"] { applyWardrobe(value) }
        if let value = patch["about_page"] { about = AboutData(value) }
        if let value = patch["code_result"] {
            codeFeedback = value["message"]?.stringValue ?? ""
            codeStatus = value["status"]?.stringValue ?? ""
            if codeStatus == "unlocked" { codeText = "" }
        }
    }

    private static func options(_ items: [JSONValue]) -> [Option] {
        items.compactMap { item in
            guard let pair = item.arrayValue, pair.count == 2,
                  let label = pair[0].stringValue, let value = pair[1].stringValue else { return nil }
            return Option(label: label, value: value)
        }
    }

    // MARK: Reading settings

    func bool(_ key: String) -> Bool { settings[key]?.boolValue ?? false }
    func number(_ key: String) -> Double { settings[key]?.doubleValue ?? 0 }
    func string(_ key: String) -> String { settings[key]?.stringValue ?? "" }

    var volumeEnabled: Bool { bool("sounds") }

    // MARK: The person's edits

    func setBool(_ key: String, _ value: Bool) { set(key, .bool(value)) }
    func setString(_ key: String, _ value: String) { set(key, .string(value)) }

    /// Moves a slider without saving; `commitSlider` saves on release.
    func dragSlider(_ key: String, _ value: Double) {
        guard settings[key]?.doubleValue != value else { return }
        if let other = draggingKey, other != key { commitSlider() }
        settings[key] = .number(value)
        draggingKey = key
        pendingCommit?.cancel()
        let delay = sliderCommitDelay
        pendingCommit = Task { [weak self] in
            try? await Task.sleep(for: .seconds(delay))
            guard !Task.isCancelled else { return }
            self?.commitSlider()
        }
    }

    func commitSlider() {
        pendingCommit?.cancel()
        pendingCommit = nil
        guard draggingKey != nil else { return }
        draggingKey = nil
        emitSettings()
    }

    /// Saves a slider value still waiting for its pause, before the window's
    /// closed event goes out.
    func willClose() {
        commitSlider()
    }

    private func set(_ key: String, _ value: JSONValue) {
        guard settings[key] != value else { return }
        settings[key] = value
        emitSettings()
    }

    private func emitSettings() {
        emit(UIEvent("settings-changed", ["settings": .object(settings)]))
    }

    func selectPage(_ name: String) {
        guard name != page else { return }
        page = name
        emit(UIEvent("page-changed", ["page": .string(name)]))
    }

    func checkForUpdates() { emit(UIEvent("check-updates")) }
    func openReleaseNotes() { emit(UIEvent("open-release-page")) }
    func requestInputMonitoring() { emit(UIEvent("request-input-monitoring")) }
    func redeemCode() { emit(UIEvent("redeem-code", ["code": .string(codeText)])) }

    // MARK: Window

    func makeView() -> AnyView { AnyView(SettingsRootView(model: self)) }

    var config: WindowConfig {
        WindowConfig(
            title: title,
            size: CGSize(width: 720, height: 600),
            minSize: CGSize(width: 660, height: 540),
            resizable: true
        )
    }
}
