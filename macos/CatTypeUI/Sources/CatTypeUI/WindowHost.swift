import AppKit
import SwiftUI

/// How a window kind looks from the outside.
struct WindowConfig {
    var title: String
    var size: CGSize
    var minSize: CGSize? = nil
    var resizable: Bool = false
}

/// One window kind (guide, settings…): builds its view from Python's
/// snapshot, applies partial updates, and reports user actions as events.
@MainActor
protocol HostedWindowModel: AnyObject {
    init(payload: JSONValue, emit: @escaping EventSink) throws
    func apply(_ patch: JSONValue)
    func makeView() -> AnyView
    var config: WindowConfig { get }
    /// Last chance to send events before `closed`.
    func willClose()
}

extension HostedWindowModel {
    func willClose() {}
}

/// A blank window: Task 2's bridge test target and a smoke check.
@MainActor
final class ProbeModel: HostedWindowModel {
    private(set) var title: String
    init(payload: JSONValue, emit: @escaping EventSink) throws {
        title = payload["title"]?.stringValue ?? "Cat Type"
    }
    func apply(_ patch: JSONValue) { title = patch["title"]?.stringValue ?? title }
    func makeView() -> AnyView { AnyView(Text("Cat Type").padding(40)) }
    var config: WindowConfig { WindowConfig(title: title, size: CGSize(width: 320, height: 200)) }
}

/// Escape and ⌘W close the window, as in every Mac app.
final class CatTypeWindow: NSWindow {
    override func cancelOperation(_ sender: Any?) {
        performClose(sender)
    }

    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        let flags = event.modifierFlags.intersection(.deviceIndependentFlagsMask)
        if flags == .command, event.charactersIgnoringModifiers == "w" {
            performClose(nil)
            return true
        }
        return super.performKeyEquivalent(with: event)
    }

    // A window with no close button still closes on Escape and ⌘W.
    override func performClose(_ sender: Any?) {
        if styleMask.contains(.closable) { super.performClose(sender) } else { close() }
    }
}

@MainActor
final class WindowHost: NSObject, NSWindowDelegate {
    static var kinds: [String: HostedWindowModel.Type] = [
        "probe": ProbeModel.self,
        "guide": GuideModel.self,
        "settings": SettingsModel.self,
    ]

    let handle: Int64
    let window: CatTypeWindow
    let model: HostedWindowModel
    private let onClosed: (Int64) -> Void
    private var hosting: NSView?
    private var closed = false

    init(handle: Int64, model: HostedWindowModel, onClosed: @escaping (Int64) -> Void) {
        self.handle = handle
        self.model = model
        self.onClosed = onClosed
        let config = model.config
        var style: NSWindow.StyleMask = [.titled, .closable, .miniaturizable]
        if config.resizable { style.insert(.resizable) }
        window = CatTypeWindow(
            contentRect: NSRect(origin: .zero, size: config.size),
            styleMask: style,
            backing: .buffered,
            defer: false
        )
        super.init()
        window.title = config.title
        window.isReleasedWhenClosed = false
        window.tabbingMode = .disallowed
        let hosting = NSHostingView(rootView: model.makeView())
        window.contentView = hosting
        self.hosting = hosting
        if let minSize = config.minSize { window.contentMinSize = minSize }
        window.setContentSize(contentSize(config))
        window.delegate = self
        window.center()
    }

    func show(activate: Bool) {
        if activate { NSApp.activate(ignoringOtherApps: true) }
        window.makeKeyAndOrderFront(nil)
    }

    func apply(_ patch: JSONValue) {
        model.apply(patch)
        let config = model.config
        window.title = config.title
        if !config.resizable { window.setContentSize(contentSize(config)) }
    }

    /// A height of 0 means "as tall as the content".
    private func contentSize(_ config: WindowConfig) -> CGSize {
        guard config.size.height == 0, let hosting else { return config.size }
        hosting.layoutSubtreeIfNeeded()
        return CGSize(width: config.size.width, height: hosting.fittingSize.height)
    }

    func close() {
        window.close()
    }

    func windowWillClose(_ notification: Notification) {
        guard !closed else { return }
        closed = true
        model.willClose()
        onClosed(handle)
    }
}
