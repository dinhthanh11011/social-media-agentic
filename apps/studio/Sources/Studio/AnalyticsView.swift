import Charts
import StudioCore
import SwiftUI

/// How each channel grows and which videos work: followers over time, the top five, and every video by age.
struct AnalyticsView: View {
    @Environment(AppModel.self) private var model
    @State private var channel: Int?
    @State private var account: Int?
    @State private var posts: [PostMetrics] = []
    @State private var series: [SeriesPoint] = []
    @State private var experiments: [Experiment] = []
    @State private var loaded = false

    private var accountsOfChannel: [Account] {
        guard let ch = model.channels.first(where: { $0.id == channel }) else { return model.accounts }
        let ids = [ch.accountId] + ch.alsoPostTo
        return model.accounts.filter { ids.contains($0.id) }
    }

    var body: some View {
        Group {
            if loaded && posts.isEmpty && series.isEmpty && experiments.isEmpty {
                ContentUnavailableView {
                    Label("No numbers yet", systemImage: "chart.xyaxis.line")
                } description: {
                    Text("Views and followers appear one hour after the first video is posted, and every day after that.")
                } actions: {
                    Button("Open calendar") { model.page = .calendar }
                }
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 24) {
                        if !experiments.isEmpty { Experiments(items: experiments, reload: { await load() }) }
                        FollowersChart(points: series, account: accountsOfChannel.first { $0.id == account })
                        TopVideos(posts: PostMetrics.top(posts))
                        VideoTable(posts: posts)
                    }
                    .padding(20)
                }
            }
        }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                Picker("Channel", selection: $channel) {
                    Text("All channels").tag(Int?.none)
                    ForEach(model.channels) { Text($0.name).tag(Int?.some($0.id)) }
                }
                .help("Show one channel")
                Picker("Account", selection: $account) {
                    ForEach(accountsOfChannel) { Text(label($0)).tag(Int?.some($0.id)) }
                }
                .help("Whose followers the chart shows")
                Button { Task { await load() } } label: { Label("Reload", systemImage: "arrow.clockwise") }
                    .help("Read the numbers again (⌘R)").keyboardShortcut("r")
            }
        }
        .task(id: channel) {
            if account == nil || !accountsOfChannel.contains(where: { $0.id == account }) { account = accountsOfChannel.first?.id }
            await load()
        }
        .task(id: account) { await loadSeries() }
    }

    private func label(_ a: Account) -> String { a.displayName.isEmpty ? a.handle : a.displayName }

    private func load() async {
        guard let client = model.client else { return }
        posts = (try? await client.postMetrics(channel: channel)) ?? []
        experiments = (try? await client.experiments(channel: channel)) ?? []
        await loadSeries()
        loaded = true
    }

    private func loadSeries() async {
        guard let client = model.client, let account else { series = []; return }
        series = (try? await client.followerSeries(account: account)) ?? []
    }
}

private struct FollowersChart: View {
    let points: [SeriesPoint]
    let account: Account?
    @State private var hover: SeriesPoint?

    private var data: [(Date, Int)] { points.compactMap { p in p.followers.map { (p.ts, $0) } } }
    /// Growth is the story: the axis spans the readings with some room, not from zero.
    private var yDomain: ClosedRange<Int> {
        let v = data.map(\.1), lo = v.min() ?? 0, hi = v.max() ?? 1, pad = max(2, (hi - lo) / 8)
        return max(0, lo - pad)...(hi + pad)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Followers").font(.headline)
            Text(account.map { "\($0.handle), last 30 days" } ?? "Pick an account").font(.callout).foregroundStyle(.secondary)
            if data.count < 2 {
                Text(data.isEmpty ? "No follower count yet: it is read once a day." : "One reading so far: \(data[0].1) followers. A line appears after the second day.")
                    .foregroundStyle(.secondary).frame(maxWidth: .infinity, minHeight: 120)
            } else {
                Chart {
                    ForEach(data, id: \.0) { d in
                        LineMark(x: .value("Day", d.0), y: .value("Followers", d.1))
                            .lineStyle(StrokeStyle(lineWidth: 2)).interpolationMethod(.monotone)
                        PointMark(x: .value("Day", d.0), y: .value("Followers", d.1)).symbolSize(30)
                    }
                    if let hover, let f = hover.followers {
                        RuleMark(x: .value("Day", hover.ts)).foregroundStyle(.secondary.opacity(0.5))
                            .annotation(position: .top, overflowResolution: .init(x: .fit, y: .disabled)) {
                                VStack(spacing: 2) {
                                    Text("\(f) followers").font(.callout.weight(.semibold))
                                    Text(hover.ts.formatted(date: .abbreviated, time: .omitted)).font(.caption).foregroundStyle(.secondary)
                                }
                                .padding(6).background(.regularMaterial, in: RoundedRectangle(cornerRadius: 6))
                            }
                    }
                }
                .chartYScale(domain: yDomain)
                .chartXAxis { AxisMarks(values: .stride(by: .day, count: 7)) { _ in AxisGridLine().foregroundStyle(.quaternary); AxisValueLabel(format: .dateTime.month().day()) } }
                .chartYAxis { AxisMarks { _ in AxisGridLine().foregroundStyle(.quaternary); AxisValueLabel() } }
                .chartOverlay { proxy in
                    GeometryReader { geo in
                        Rectangle().fill(.clear).contentShape(Rectangle())
                            .onContinuousHover { phase in
                                guard case .active(let at) = phase, let frame = proxy.plotFrame,
                                      let day: Date = proxy.value(atX: at.x - geo[frame].origin.x) else { hover = nil; return }
                                hover = points.filter { $0.followers != nil }
                                    .min { abs($0.ts.timeIntervalSince(day)) < abs($1.ts.timeIntervalSince(day)) }
                            }
                    }
                }
                .frame(height: 220)
                .accessibilityLabel("Followers over the last 30 days")
                .accessibilityValue("From \(data.first!.1) to \(data.last!.1)")
            }
        }
    }
}

/// A/B tests: each new video takes the next variant; the 72-hour views decide.
private struct Experiments: View {
    let items: [Experiment]
    let reload: () async -> Void
    @Environment(AppModel.self) private var model

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Experiments").font(.headline)
            ForEach(items) { e in
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text("Testing \(e.dimension ?? "?")").font(.subheadline.weight(.semibold))
                        Text(status(e)).foregroundStyle(.secondary)
                        Spacer()
                        if e.status == "running" {
                            Button("Stop") { model.act { try await $0.stopExperiment(e.id); await reload() } }
                                .help("End it now: later videos are made without a variant")
                        }
                    }
                    Grid(alignment: .leading, horizontalSpacing: 16, verticalSpacing: 4) {
                        GridRow {
                            Text("Variant").foregroundStyle(.secondary)
                            Text("What the writers do").foregroundStyle(.secondary)
                            Text("Videos").foregroundStyle(.secondary).gridColumnAlignment(.trailing)
                            Text("Views at 72 h").foregroundStyle(.secondary).gridColumnAlignment(.trailing)
                        }
                        .font(.caption)
                        ForEach(e.variants, id: \.name) { v in
                            GridRow {
                                Label(v.name, systemImage: e.result?.winner == v.name ? "trophy" : "circle.dashed")
                                    .labelStyle(.titleAndIcon)
                                Text(v.hint).lineLimit(2)
                                Text("\(e.counts[v.name] ?? 0)").monospacedDigit()
                                Text(e.result?.views[v.name].map { String(format: "%.0f", $0) } ?? "–").monospacedDigit()
                            }
                        }
                    }
                }
                .padding(12)
                .background(.quaternary.opacity(0.4), in: RoundedRectangle(cornerRadius: 8))
            }
        }
    }

    private func status(_ e: Experiment) -> String {
        switch e.status {
        case "running": "running · decided when each variant has \(e.minPerVariant) videos three days old"
        case "finished":
            if let w = e.result?.winner { "finished · \(w) won by \(Int(((e.result?.lift ?? 0) * 100).rounded())) %" }
            else { "finished · no clear winner (under 20 % apart)" }
        case "expired": "ended after 30 days without enough videos"
        case "stopped": "stopped"
        default: e.status
        }
    }
}

private struct TopVideos: View {
    let posts: [PostMetrics]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Top videos at 72 hours").font(.headline)
            if posts.isEmpty {
                Text("Ranked once videos are three days old.").foregroundStyle(.secondary)
            } else {
                Chart(posts) { p in
                    BarMark(x: .value("Views", p.views(at: "72h") ?? 0), y: .value("Video", name(p)), height: .fixed(18))
                        .clipShape(UnevenRoundedRectangle(bottomTrailingRadius: 4, topTrailingRadius: 4))
                        .annotation(position: .trailing) {
                            Text((p.views(at: "72h") ?? 0).formatted()).font(.caption).foregroundStyle(.secondary)
                        }
                }
                .chartXAxis(.hidden)
                .chartYAxis { AxisMarks { _ in AxisValueLabel() } }
                .frame(height: CGFloat(posts.count) * 40 + 10)
            }
        }
    }

    private func name(_ p: PostMetrics) -> String {
        let t = p.title ?? "Video \(p.postId)"
        return "\(t.count > 44 ? t.prefix(43) + "…" : t) · \(p.platform == "youtube" ? "YouTube" : "TikTok")"
    }
}

/// One row per post; numbers are views at each age. A reading taken late shows the age it was really taken at.
private struct VideoTable: View {
    let posts: [PostMetrics]
    @State private var order = [KeyPathComparator(\Row.posted, order: .reverse)]

    struct Row: Identifiable {
        let post: PostMetrics
        var id: Int { post.postId }
        var title: String { post.title ?? "Video \(post.postId)" }
        var platform: String { post.platform == "youtube" ? "YouTube" : "TikTok" }
        var posted: Date { post.postedAt ?? .distantPast }
        func views(_ m: String) -> Int { post.views(at: m) ?? -1 }  // missing sorts last
        var v1: Int { views("1h") }
        var v24: Int { views("24h") }
        var v72: Int { views("72h") }
        var v7d: Int { views("7d") }
    }

    private var rows: [Row] { posts.map(Row.init).sorted(using: order) }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Videos").font(.headline)
            Table(rows, sortOrder: $order) {
                TableColumn("Video", value: \.title) { r in
                    Group {
                        if let u = r.post.url, let url = URL(string: u) { Link(destination: url) { Text(r.title).lineLimit(1).multilineTextAlignment(.leading) }.help("Open on \(r.platform)") } else { Text(r.title) }
                    }
                    .lineLimit(1).truncationMode(.tail).frame(maxWidth: .infinity, alignment: .leading)
                }
                .width(min: 180, ideal: 260)
                TableColumn("Where", value: \.platform).width(70)
                TableColumn("Posted", value: \.posted) { r in Text(r.post.postedAt?.formatted(.dateTime.day().month(.abbreviated).hour().minute()) ?? "–") }
                    .width(110)
                TableColumn("1 h", value: \.v1) { cell($0, "1h") }.width(70)
                TableColumn("24 h", value: \.v24) { cell($0, "24h") }.width(80)
                TableColumn("72 h", value: \.v72) { cell($0, "72h") }.width(80)
                TableColumn("7 d", value: \.v7d) { cell($0, "7d") }.width(80)
            }
            .frame(minHeight: 240)
        }
    }

    @ViewBuilder private func cell(_ r: Row, _ m: String) -> some View {
        if let s = r.post.snapshots[m], let v = s.views {
            VStack(alignment: .trailing, spacing: 0) {
                Text(v.formatted()).monospacedDigit()
                if r.post.isLate(m), let age = s.ageHours {
                    Text("at \(Int(age.rounded())) h").font(.caption2).foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .trailing)
            .help(r.post.isLate(m) ? "Read late, at \(Int((s.ageHours ?? 0).rounded())) hours: the engine was off at \(m)" : "\(v) views at \(m)")
        } else {
            Text("–").foregroundStyle(.tertiary).frame(maxWidth: .infinity, alignment: .trailing)
        }
    }
}
