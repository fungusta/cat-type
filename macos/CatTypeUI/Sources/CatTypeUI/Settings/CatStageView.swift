import AppKit
import SwiftUI

/// Pictures from Python's per-run art cache, read from disk once.
@MainActor
enum StageImages {
    private static let cache = NSCache<NSString, NSImage>()

    static func image(at path: String) -> NSImage? {
        if let image = cache.object(forKey: path as NSString) { return image }
        guard let image = NSImage(contentsOfFile: path) else { return nil }
        cache.setObject(image, forKey: path as NSString)
        return image
    }
}

/// The cat card at the top of the sidebar: the cat in its outfit, playing a
/// short loop, or wearing whatever tile the pointer is over.
struct CatStageView: View {
    static let frameSeconds = 0.35

    let model: SettingsModel
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    static func tick(at date: Date) -> Int {
        Int(date.timeIntervalSinceReferenceDate / frameSeconds)
    }

    private var still: Bool { !model.stage.animate || reduceMotion }

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            RoundedRectangle(cornerRadius: 12)
                .fill(Theme.butter.opacity(0.25))
            TimelineView(.periodic(from: .now, by: Self.frameSeconds)) { context in
                cat(tick: still ? 0 : Self.tick(at: context.date))
            }
            .padding(8)
            if model.page == "Wardrobe" {
                Button { model.mixItUp() } label: {
                    // Drawn by hand: a tinted borderless icon is Butter Sun
                    // on a Butter Sun stage, which nobody can see.
                    Image(systemName: "shuffle")
                        .font(.system(size: 11, weight: .semibold))
                        .foregroundStyle(Theme.butterInk)
                        .frame(width: 24, height: 24)
                        .background(Color.white.opacity(0.85), in: Circle())
                        .overlay(Circle().strokeBorder(Theme.butterInk.opacity(0.15)))
                        .contentShape(Circle())
                }
                    .buttonStyle(.plain)
                    .padding(6)
                    .help("Mix it up")
                    .accessibilityLabel("Mix it up")
            }
        }
        .frame(maxWidth: 168)
        .frame(height: 112)
        .frame(maxWidth: .infinity)
    }

    @ViewBuilder private func cat(tick: Int) -> some View {
        if let path = model.stageFrame(tick: tick, reduceMotion: reduceMotion),
           let image = StageImages.image(at: path) {
            Image(nsImage: image)
                .resizable()
                .interpolation(.high)
                .scaledToFit()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .accessibilityLabel("Your cat")
        } else {
            Image(systemName: "cat.fill")
                .font(.system(size: 44))
                .foregroundStyle(Theme.butter)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .accessibilityLabel("Your cat")
        }
    }
}
