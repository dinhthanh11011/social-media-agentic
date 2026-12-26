import AVKit
import StudioCore
import SwiftUI

/// A player with a shape picker when a video was made in several shapes.
struct VideoPreview: View {
    let videos: [VideoFile]
    /// Changes when the files are made again under the same paths, so that the player reloads.
    var version: String = ""
    @State private var chosen: String?
    @State private var player = AVPlayer()

    private var path: String? { chosen.flatMap { c in videos.first { $0.path == c }?.path } ?? videos.first?.path }

    var body: some View {
        VStack(spacing: 8) {
            if videos.isEmpty {
                ContentUnavailableView("No video file", systemImage: "film", description: Text("The files may have been moved or deleted."))
            } else {
                VideoPlayer(player: player)
                if videos.count > 1 {
                    Picker("Shape", selection: Binding(get: { path ?? "" }, set: { chosen = $0 })) {
                        ForEach(videos) { Text(ConfigCatalog.choice($0.format)).tag($0.path) }
                    }
                    .pickerStyle(.segmented).labelsHidden()
                }
            }
        }
        .padding(12)
        .task(id: "\(path ?? "")|\(version)") {
            player.replaceCurrentItem(with: path.map { AVPlayerItem(url: URL(fileURLWithPath: $0)) })
        }
        .onDisappear { player.pause() }
    }
}
