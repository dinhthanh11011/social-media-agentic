import StudioCore
import SwiftUI
import UniformTypeIdentifiers

extension PostStatus {
    var label: String {
        switch self {
        case .scheduled: "Scheduled"
        case .publishing: "Posting"
        case .published: "Posted"
        case .failed: "Failed"
        case .needsHuman: "Needs you"
        case .cancelled: "Cancelled"
        case .unknown: "Unknown"
        }
    }
    var icon: String {
        switch self {
        case .scheduled: "clock"
        case .publishing: "arrow.up.circle"
        case .published: "checkmark.circle.fill"
        case .failed: "exclamationmark.triangle.fill"
        case .needsHuman: "hand.raised.fill"
        case .cancelled, .unknown: "minus.circle"
        }
    }
    var color: Color {
        switch self {
        case .scheduled, .publishing: .accentColor
        case .published: .green
        case .failed: .red
        case .needsHuman: .orange
        case .cancelled, .unknown: .secondary
        }
    }
}

struct CalendarView: View {
    @Environment(AppModel.self) private var model
    @State private var start = Calendar.current.startOfDay(for: .now)
    @State private var selected: Int?

    private var days: [CalendarDay] { Week.days(from: start, posts: model.posts) }
    private var waiting: [PostItem] { model.posts.filter { $0.status == .needsHuman || $0.status == .failed } }

    var body: some View {
        VStack(spacing: 0) {
            if !waiting.isEmpty { needsYou }
            ScrollView(.horizontal) {
                HStack(alignment: .top, spacing: 1) {
                    ForEach(days) { d in DayColumn(day: d, selected: $selected).frame(minWidth: 150, maxWidth: .infinity) }
                }
                .frame(minWidth: 1060)
            }
            .background(.separator)
        }
        .task(id: start) { await model.reloadPosts(around: start) }
        .toolbar {
            ToolbarItemGroup {
                Button { shift(-7) } label: { Label("Previous week", systemImage: "chevron.left") }.help("Previous week")
                Button("Today") { start = Calendar.current.startOfDay(for: .now) }.help("Back to this week")
                Button { shift(7) } label: { Label("Next week", systemImage: "chevron.right") }.help("Next week")
                Button {
                    let root = URL(fileURLWithPath: NSHomeDirectory() + "/Movies/SocialAgentic")
                    try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
                    NSWorkspace.shared.open(root)
                } label: { Label("Post folders", systemImage: "folder") }
                    .help("Open the folder where ready-to-post videos are written")
            }
        }
    }

    private func shift(_ days: Int) { start = Calendar.current.date(byAdding: .day, value: days, to: start)! }

    private var needsYou: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(waiting) { p in
                HStack(spacing: 8) {
                    Image(systemName: p.status.icon).foregroundStyle(p.status.color)
                    Text(p.title ?? "Post \(p.id)").lineLimit(1)
                    Text(p.error ?? "").foregroundStyle(.secondary).lineLimit(1)
                    Spacer()
                    Button("It is online") { model.act { try await $0.resolvePost(p.id, published: true); await model.reloadPosts(around: start) } }
                        .help("You posted it, or found it online: mark it as posted")
                    Button("Try again") { model.act { try await $0.resolvePost(p.id, published: false); await model.reloadPosts(around: start) } }
                        .help("Post it again now")
                }
            }
        }
        .font(.callout).padding(.horizontal, 16).padding(.vertical, 10)
        .background(.orange.opacity(0.12))
        .overlay(alignment: .bottom) { Divider() }
    }
}

private struct DayColumn: View {
    @Environment(AppModel.self) private var model
    let day: CalendarDay
    @Binding var selected: Int?
    @State private var targeted = false

    private var isToday: Bool { Calendar.current.isDateInToday(day.date) }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text(day.date.formatted(.dateTime.weekday(.abbreviated))).foregroundStyle(.secondary)
                Text(day.date.formatted(.dateTime.day())).font(.title3.weight(isToday ? .bold : .regular))
                    .foregroundStyle(isToday ? Color.accentColor : .primary)
            }
            ForEach(day.posts) { p in PostCard(post: p, selected: selected == p.id).onTapGesture { selected = p.id } }
            if day.posts.isEmpty {
                Text("No posts").font(.callout).foregroundStyle(.tertiary)
            }
            Spacer(minLength: 0)
        }
        .padding(10)
        .frame(maxHeight: .infinity, alignment: .top)
        .background(targeted ? Color.accentColor.opacity(0.12) : Color(nsColor: .controlBackgroundColor))
        .dropDestination(for: String.self) { items, _ in
            guard let id = items.first.flatMap(Int.init), let p = model.posts.first(where: { $0.id == id }),
                  p.status == .scheduled, let old = p.scheduledDate else { return false }
            // Keep the time of day, change the day.
            let cal = Calendar.current
            let t = cal.dateComponents([.hour, .minute], from: old)
            guard let new = cal.date(bySettingHour: t.hour ?? 12, minute: t.minute ?? 0, second: 0, of: day.date) else { return false }
            model.act { try await $0.movePost(id, to: new); await model.reloadPosts(around: day.date) }
            return true
        } isTargeted: { targeted = $0 }
    }
}

private struct PostCard: View {
    @Environment(AppModel.self) private var model
    let post: PostItem
    let selected: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 4) {
                Image(systemName: post.status.icon).foregroundStyle(post.status.color)
                Text((post.postedDate ?? post.scheduledDate)?.formatted(date: .omitted, time: .shortened) ?? "")
                    .monospacedDigit()
                Spacer()
                Text(post.format.replacingOccurrences(of: "x", with: ":")).foregroundStyle(.secondary)
            }
            .font(.caption)
            Text(post.title ?? "Post \(post.id)").font(.callout).lineLimit(3)
            Text("\(post.status.label) · \(model.channelName(post.channelId))").font(.caption).foregroundStyle(.secondary)
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 7).fill(Color(nsColor: .windowBackgroundColor)))
        .overlay(RoundedRectangle(cornerRadius: 7).stroke(selected ? Color.accentColor : Color.secondary.opacity(0.25)))
        .draggable(String(post.id)) { Text(post.title ?? "Post").padding(6) }
        .contextMenu {
            if post.status == .scheduled || post.status == .failed {
                Button("Post now") { model.act { try await $0.postNow(post.id); await model.reloadPosts(around: .now) } }
            }
            if [.scheduled, .failed, .needsHuman].contains(post.status) {
                Button("Cancel post", role: .destructive) {
                    model.act { try await $0.cancelPost(post.id); await model.reloadPosts(around: .now) }
                }
            }
            if let u = post.folderURL { Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([u]) } }
            Button("Open in Review") { model.page = .review; model.selectedContent = post.contentId }
        }
        .help(post.error ?? "Drag to another day to move it")
    }
}
