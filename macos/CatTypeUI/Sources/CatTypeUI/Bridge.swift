import AppKit
import Foundation

/// The C interface Python loads with ctypes. Python calls every function
/// on the main thread, and events go back on the main thread.
public typealias CatUIEventHandler = @convention(c) (Int64, UnsafePointer<CChar>?) -> Void

let bridgeVersion: Int32 = 1

@MainActor
final class Bridge {
    static let shared = Bridge()

    var handler: CatUIEventHandler?
    private(set) var hosts: [Int64: WindowHost] = [:]
    private var nextHandle: Int64 = 1

    func send(_ handle: Int64, _ event: UIEvent) {
        guard let handler else { return }
        event.json().withCString { handler(handle, $0) }
    }

    func open(kind: String, payload: Data) -> Int64 {
        guard let type = WindowHost.kinds[kind] else {
            NSLog("Cat Type UI: unknown window kind %@", kind)
            return 0
        }
        let handle = nextHandle
        nextHandle += 1
        do {
            let json = try JSONValue.parse(payload)
            let model = try type.init(payload: json) { [weak self] event in self?.send(handle, event) }
            let host = WindowHost(handle: handle, model: model) { [weak self] closed in
                self?.hosts[closed] = nil
                self?.send(closed, .closed)
            }
            hosts[handle] = host
            host.show(activate: true)
            return handle
        } catch {
            NSLog("Cat Type UI: couldn't open %@: %@", kind, String(describing: error))
            return 0
        }
    }

    func update(_ handle: Int64, _ payload: Data) {
        guard let host = hosts[handle] else { return }
        do {
            host.apply(try JSONValue.parse(payload))
        } catch {
            NSLog("Cat Type UI: ignored an update: %@", String(describing: error))
        }
    }

    func show(_ handle: Int64, activate: Bool) { hosts[handle]?.show(activate: activate) }
    func close(_ handle: Int64) { hosts[handle]?.close() }
}

private func data(_ pointer: UnsafePointer<CChar>?) -> Data {
    guard let pointer else { return Data("{}".utf8) }
    return Data(String(cString: pointer).utf8)
}

@_cdecl("catui_version")
public func catui_version() -> Int32 { bridgeVersion }

@_cdecl("catui_set_event_handler")
public func catui_set_event_handler(_ handler: CatUIEventHandler?) {
    MainActor.assumeIsolated { Bridge.shared.handler = handler }
}

@_cdecl("catui_open")
public func catui_open(_ kind: UnsafePointer<CChar>?, _ json: UnsafePointer<CChar>?) -> Int64 {
    let kindName = kind.map { String(cString: $0) } ?? ""
    let payload = data(json)
    return MainActor.assumeIsolated { Bridge.shared.open(kind: kindName, payload: payload) }
}

@_cdecl("catui_update")
public func catui_update(_ handle: Int64, _ json: UnsafePointer<CChar>?) {
    let payload = data(json)
    MainActor.assumeIsolated { Bridge.shared.update(handle, payload) }
}

@_cdecl("catui_show")
public func catui_show(_ handle: Int64, _ activate: Int32) {
    MainActor.assumeIsolated { Bridge.shared.show(handle, activate: activate != 0) }
}

@_cdecl("catui_close")
public func catui_close(_ handle: Int64) {
    MainActor.assumeIsolated { Bridge.shared.close(handle) }
}

/// Debug aid: draw a window's content to a PNG, in light or dark mode.
/// Works off-screen, so previews need no screen recording permission.
@_cdecl("catui_debug_snapshot")
public func catui_debug_snapshot(_ handle: Int64, _ path: UnsafePointer<CChar>?, _ dark: Int32) -> Int32 {
    guard let path else { return 0 }
    let file = URL(fileURLWithPath: String(cString: path))
    return MainActor.assumeIsolated {
        // The frame view includes the title bar and the window's own background.
        guard let host = Bridge.shared.hosts[handle],
              let view = host.window.contentView?.superview ?? host.window.contentView else { return 0 }
        host.window.appearance = NSAppearance(named: dark != 0 ? .darkAqua : .aqua)
        view.layoutSubtreeIfNeeded()
        view.display()
        guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return 0 }
        view.cacheDisplay(in: view.bounds, to: rep)
        guard let data = rep.representation(using: .png, properties: [:]) else { return 0 }
        do { try data.write(to: file) } catch { return 0 }
        return 1
    }
}
