import StudioCore
import SwiftUI

/// Comments under the channel's videos. In review mode each waits here with its drafted reply: edit, send or skip.
struct InboxView: View {
    @Environment(AppModel.self) private var model
    @State private var filter: Filter = .needsYou
    @State private var selected: Int?

    enum Filter: String, CaseIterable, Identifiable {
        case needsYou, sent, skipped, all
        var id: String { rawValue }
        var title: String {
            switch self {
            case .needsYou: "Needs you"
            case .sent: "Answered"
            case .skipped: "Skipped"
            case .all: "All"
            }
        }
        func matches(_ c: CommentItem) -> Bool {
            switch self {
            case .needsYou: c.needsUser
            case .sent: ["approved", "sending", "sent"].contains(c.status)
            case .skipped: c.status == "skipped"
            case .all: true
            }
        }
    }

    private var shown: [CommentItem] { model.comments.filter(filter.matches) }

    var body: some View {
        HSplitView {
            List(selection: $selected) {
                ForEach(shown) { CommentRow(c: $0).tag($0.id) }
            }
            .frame(minWidth: 260, idealWidth: 320)
            .overlay {
                if shown.isEmpty {
                    ContentUnavailableView(filter == .needsYou ? "No replies to check" : "No comments here",
                                           systemImage: "bubble.left.and.bubble.right",
                                           description: Text(filter == .needsYou
                                                             ? "Comments on your YouTube videos appear here. In review mode their drafted replies wait for you."
                                                             : "Pick another filter above."))
                }
            }
            Group {
                if let c = model.comments.first(where: { $0.id == selected }) {
                    CommentDetail(c: c).id(c.id)
                } else {
                    ContentUnavailableView("No comment selected", systemImage: "bubble.left",
                                           description: Text("Pick a comment to see it with its reply."))
                }
            }
            .frame(minWidth: 380, maxWidth: .infinity, maxHeight: .infinity)
        }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                Picker("Show", selection: $filter) { ForEach(Filter.allCases) { Text($0.title).tag($0) } }
                    .pickerStyle(.segmented).help("Which comments to list")
                Button { Task { await model.reloadComments() } } label: { Label("Reload", systemImage: "arrow.clockwise") }
                    .help("Read the comments again (⌘R)").keyboardShortcut("r")
            }
        }
        .task {
            await model.reloadComments()
            if selected == nil { selected = shown.first?.id }
        }
        .onChange(of: filter) { if !shown.contains(where: { $0.id == selected }) { selected = shown.first?.id } }
    }
}

private struct CommentRow: View {
    let c: CommentItem
    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: icon).foregroundStyle(color).accessibilityLabel(c.status)
            VStack(alignment: .leading, spacing: 2) {
                Text(c.text).lineLimit(2)
                Text("\(c.authorName) · \(c.videoTitle ?? "a video")").font(.caption).foregroundStyle(.secondary).lineLimit(1)
            }
        }
        .padding(.vertical, 2)
    }
    private var icon: String {
        switch c.status {
        case "drafted": "pencil.circle"
        case "failed", "unknown": "exclamationmark.triangle"
        case "sent": "checkmark.circle.fill"
        case "approved", "sending": "paperplane"
        case "skipped": "minus.circle"
        default: "circle"
        }
    }
    private var color: Color {
        switch c.status {
        case "drafted": .orange
        case "failed": .red
        case "unknown": .orange
        case "sent": .green
        case "approved", "sending": .accentColor
        default: .secondary
        }
    }
}

private struct CommentDetail: View {
    let c: CommentItem
    @Environment(AppModel.self) private var model
    @State private var draft = ""

    /// A comment by one of your own accounts is never answered, so it cannot be edited or sent either.
    private var editable: Bool {
        ["new", "drafted", "failed", "skipped"].contains(c.status) && c.error != "written by one of your own accounts"
    }

    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 6) {
                    Text(c.text).textSelection(.enabled)
                    Text("\(c.authorName)\(c.publishedAt.map { " · " + $0.formatted(date: .abbreviated, time: .shortened) } ?? "")")
                        .font(.caption).foregroundStyle(.secondary)
                }
            } header: { Text("Comment on “\(c.videoTitle ?? "a video")”") }
            Section {
                if editable {
                    TextEditor(text: $draft).frame(minHeight: 80).font(.body)
                    Text("\(draft.count)/300 · no links or banned words").font(.caption)
                        .foregroundStyle(draft.count > 300 ? .red : .secondary)
                } else {
                    Text(c.replyText ?? "").textSelection(.enabled)
                }
                if let e = c.error, c.status != "sent" {
                    Label(e, systemImage: "info.circle").font(.callout).foregroundStyle(.secondary)
                }
            } header: { Text("Reply") }
            if c.status == "unknown" {
                Section {
                    HStack {
                        Spacer()
                        Button("Mark done") { model.act { try await $0.skipReply(c.id); await model.reloadComments() } }
                            .help("You checked the comment on YouTube; nothing more to do")
                    }
                }
            }
            if editable {
                Section {
                    HStack {
                        Button("Skip") { model.act { try await $0.skipReply(c.id); await model.reloadComments() } }
                            .disabled(c.status == "skipped").help("Do not answer this comment")
                        Spacer()
                        Button("Send reply") {
                            let text = draft
                            model.act {
                                if text != (c.replyText ?? "") { try await $0.editReply(c.id, text: text) }
                                try await $0.sendReply(c.id)
                                await model.reloadComments()
                            }
                        }
                        .buttonStyle(.borderedProminent).keyboardShortcut(.return, modifiers: .command)
                        .disabled(draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || draft.count > 300)
                        .help("Post this reply under the comment (⌘↩)")
                    }
                }
            }
        }
        .formStyle(.grouped)
        .onAppear { draft = c.replyText ?? "" }
    }
}
