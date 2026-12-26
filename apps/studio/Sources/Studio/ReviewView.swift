import StudioCore
import SwiftUI

extension ContentStatus {
    var label: String {
        switch self {
        case .draft: "Being made"
        case .needsReview: "Needs review"
        case .ready: "Approved"
        case .scheduled: "Scheduled"
        case .published: "Posted"
        case .rejected: "Rejected"
        case .unknown: "Unknown"
        }
    }
    var icon: String {
        switch self {
        case .draft: "hammer"
        case .needsReview: "eye"
        case .ready, .scheduled: "calendar.badge.clock"
        case .published: "checkmark.circle.fill"
        case .rejected: "xmark.circle"
        case .unknown: "questionmark.circle"
        }
    }
    var color: Color {
        switch self {
        case .needsReview: .orange
        case .draft, .ready, .scheduled: .accentColor
        case .published: .green
        case .rejected, .unknown: .secondary
        }
    }
}

struct ReviewView: View {
    @Environment(AppModel.self) private var model
    @State private var filter: Filter = .needsReview

    enum Filter: String, CaseIterable, Identifiable {
        case needsReview, upcoming, posted, rejected, all
        var id: String { rawValue }
        var title: String {
            switch self {
            case .needsReview: "Needs review"
            case .upcoming: "Approved"
            case .posted: "Posted"
            case .rejected: "Rejected"
            case .all: "All"
            }
        }
        func matches(_ s: ContentStatus) -> Bool {
            switch self {
            case .needsReview: s == .needsReview
            case .upcoming: s == .ready || s == .scheduled
            case .posted: s == .published
            case .rejected: s == .rejected
            case .all: true
            }
        }
    }

    private var shown: [ContentItem] { model.contents.filter { filter.matches($0.status) } }

    var body: some View {
        HSplitView {
            VStack(spacing: 0) {
                Picker("Show", selection: $filter) {
                    ForEach(Filter.allCases) { Text($0.title).tag($0) }
                }
                .labelsHidden().padding(10)
                List(selection: Bindable(model).selectedContent) {
                    ForEach(shown) { c in ContentRow(item: c).tag(c.id) }
                }
                .overlay {
                    if shown.isEmpty {
                        ContentUnavailableView(filter == .needsReview ? "Nothing to review" : "No videos here",
                                               systemImage: "checkmark.rectangle.stack",
                                               description: Text("Finished videos wait here for your approval before they are scheduled."))
                    }
                }
            }
            .frame(minWidth: 260, idealWidth: 300, maxWidth: 360)
            Group {
                if let id = model.selectedContent { ContentDetail(contentId: id).id(id) }
                else {
                    ContentUnavailableView("No video selected", systemImage: "film",
                                           description: Text("Choose a video to watch it, edit its caption and approve it."))
                }
            }
            .frame(minWidth: 560, maxWidth: .infinity, maxHeight: .infinity)
        }
        .task { await model.reloadContent() }
        .onAppear {
            if model.selectedContent == nil { model.selectedContent = shown.first?.id }
        }
        .toolbar {
            ToolbarItem {
                Button { Task { await model.reloadContent() } } label: { Label("Reload", systemImage: "arrow.clockwise") }
                    .help("Reload (⌘R)").keyboardShortcut("r")
            }
        }
    }
}

private struct ContentRow: View {
    @Environment(AppModel.self) private var model
    let item: ContentItem

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(item.title.isEmpty ? "Untitled" : item.title).lineLimit(2)
            HStack(spacing: 8) {
                Label { Text(item.status.label) } icon: { Image(systemName: item.status.icon).foregroundStyle(item.status.color) }
                    .labelStyle(TightLabel())
                if let s = item.qcScore { Text("QC \(s, specifier: "%g")") }
                Text(model.channelName(item.channelId))
            }
            .font(.caption).foregroundStyle(.secondary)
        }
        .padding(.vertical, 3)
    }
}

struct ContentDetail: View {
    @Environment(AppModel.self) private var model
    let contentId: Int
    @State private var item: ContentItem?
    @State private var caption = ""
    @State private var tags = ""
    @State private var title = ""
    @State private var redo = false
    @State private var reject = false
    @State private var saving = false

    private var tagList: [String] { tags.split(whereSeparator: { $0 == " " || $0 == "," }).map(String.init) }
    private var dirty: Bool {
        guard let item else { return false }
        return caption != item.caption || title != item.title || tagList != item.hashtags
    }

    var body: some View {
        Group {
            if let item {
                HStack(alignment: .top, spacing: 0) {
                    VideoPreview(videos: item.videoList, version: "\(item.id)|\(item.status.rawValue)")
                        .frame(minWidth: 240, idealWidth: 300, maxWidth: 380)
                    Divider()
                    ScrollView { form(item).padding(16) }
                }
            } else {
                ProgressView()
            }
        }
        .task(id: model.contentVersion[contentId]) { await load() }
        .toolbar {
            if let item, item.status == .needsReview {
                ToolbarItemGroup(placement: .primaryAction) {
                    Button { reject = true } label: { Label("Reject", systemImage: "xmark").labelStyle(.titleAndIcon) }
                        .help("Reject this video")
                    Button { redo = true } label: { Label("Redo", systemImage: "arrow.uturn.backward").labelStyle(.titleAndIcon) }
                        .help("Make it again from the script or the storyboard, with a note")
                    Button { approve() } label: { Label("Approve", systemImage: "checkmark").labelStyle(.titleAndIcon) }
                        .buttonStyle(.borderedProminent).keyboardShortcut(.return, modifiers: .command)
                        .help("Approve and put it on the calendar (⌘↩)")
                }
            }
        }
        .sheet(isPresented: $redo) { RedoSheet(contentId: contentId) }
        .sheet(isPresented: $reject) { RejectSheet(contentId: contentId) }
    }

    @ViewBuilder private func form(_ item: ContentItem) -> some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Label { Text(item.status.label) } icon: { Image(systemName: item.status.icon).foregroundStyle(item.status.color) }
                if let s = item.qcScore { Text("·  QC score \(s, specifier: "%g") of 10").foregroundStyle(.secondary) }
                Spacer()
                if let run = item.runId {
                    Button("Open run") { model.open(.run(run)) }.buttonStyle(.link)
                }
            }
            if let note = item.reviewNote, !note.isEmpty {
                FormNote("Your last note: \(note)")
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("Title").font(.headline)
                TextField("Title", text: $title).textFieldStyle(.roundedBorder)
            }
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Caption").font(.headline)
                    Spacer()
                    let n = CaptionLimits.count(caption + item.credits.map { "\n" + $0 }.joined(), hashtags: tagList)
                    Text("\(n) / \(CaptionLimits.tiktok)").monospacedDigit()
                        .foregroundStyle(n > CaptionLimits.tiktok ? .red : .secondary)
                        .help("Characters with the credits and hashtags. TikTok allows \(CaptionLimits.tiktok).")
                }
                TextEditor(text: $caption).font(.body).frame(minHeight: 90)
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(.quaternary))
                TextField("Hashtags, separated by spaces", text: $tags).textFieldStyle(.roundedBorder)
                if !item.credits.isEmpty {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Credits, added under the caption (the licences ask for them):").font(.callout).foregroundStyle(.secondary)
                        ForEach(item.credits, id: \.self) { Text($0).font(.callout) }
                    }
                }
                FormNote("Every post carries the AI-generated label; it cannot be turned off.")
                HStack {
                    Spacer()
                    if saving { ProgressView().controlSize(.small) }
                    Button("Revert") { fill(item) }.disabled(!dirty)
                    Button("Save") { save() }.disabled(!dirty).keyboardShortcut("s")
                }
            }
            if !item.qcIssues.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Quality check").font(.headline)
                    ForEach(item.qcIssues, id: \.self) { i in
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Scene \(i.scene + 1)").font(.callout.weight(.semibold))
                            Text(i.problem)
                            Text("Fix: \(i.fix)").foregroundStyle(.secondary)
                        }
                    }
                }
            }
            if !item.posts.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Posts").font(.headline)
                    ForEach(item.posts) { p in PostLine(post: p) }
                }
            }
        }
        .frame(maxWidth: 640, alignment: .leading)
    }

    private func fill(_ c: ContentItem) {
        caption = c.caption; title = c.title; tags = CaptionLimits.tags(c.hashtags)
    }

    private func load() async {
        guard let c = try? await model.client?.content(contentId) else { return }
        let first = item == nil || !dirty
        item = c
        if first { fill(c) }
    }

    private func save() {
        saving = true
        let (cap, t, h) = (caption, title, tagList)
        model.act { c in
            defer { Task { @MainActor in saving = false } }
            let new = try await c.editContent(contentId, caption: cap, hashtags: h, title: t)
            await MainActor.run { item = new; fill(new) }
        }
    }

    private func approve() {
        let (cap, t, h, d) = (caption, title, tagList, dirty)
        model.act { c in
            if d { try await c.editContent(contentId, caption: cap, hashtags: h, title: t) }
            try await c.approveContent(contentId)
            await model.reloadContent()
        }
    }
}

struct PostLine: View {
    let post: PostItem
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: post.status.icon).foregroundStyle(post.status.color)
            Text(post.status.label)
            if let d = post.postedDate ?? post.scheduledDate {
                Text(d.formatted(date: .abbreviated, time: .shortened)).foregroundStyle(.secondary)
            }
            Text(post.adapter == "folder" ? "to a folder" : post.adapter).foregroundStyle(.secondary)
            if let u = post.folderURL {
                Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([u]) }.buttonStyle(.link)
            } else if let s = post.url, let u = URL(string: s) {
                Link("Open", destination: u)
            }
        }
        .font(.callout)
    }
}

private struct RedoSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let contentId: Int
    @State private var from = "script"
    @State private var note = ""

    var body: some View {
        Form {
            Picker("Start again from", selection: $from) {
                Text("Script: new words").tag("script")
                Text("Storyboard: same words, new pictures").tag("storyboard")
            }
            .pickerStyle(.radioGroup)
            TextField("What should change?", text: $note, axis: .vertical).lineLimit(3...6)
            FormNote("The note goes to that step, like the quality check's own notes. Everything after it is made again.")
        }
        .formStyle(.grouped).frame(width: 460)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            ToolbarItem(placement: .confirmationAction) {
                Button("Make it again") {
                    let (f, n) = (from, note)
                    model.act { c in try await c.redoContent(contentId, from: f, note: n); await model.reloadContent() }
                    dismiss()
                }
                .disabled(note.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
    }
}

private struct RejectSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let contentId: Int
    @State private var reason = ""

    var body: some View {
        Form {
            TextField("Why? (optional, kept for learning later)", text: $reason, axis: .vertical).lineLimit(2...4)
            FormNote("A rejected video is never posted.")
        }
        .formStyle(.grouped).frame(width: 420)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            ToolbarItem(placement: .confirmationAction) {
                Button("Reject", role: .destructive) {
                    let r = reason
                    model.act { c in try await c.rejectContent(contentId, reason: r); await model.reloadContent() }
                    dismiss()
                }
            }
        }
    }
}
