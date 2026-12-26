import StudioCore
import SwiftUI

enum Page: String, CaseIterable, Identifiable {
    case dashboard, runs, workflows, channels, terminals, review, calendar, analytics, inbox, trends, proposals, settings
    var id: String { rawValue }
    var title: String { rawValue.capitalized }
    var icon: String {
        switch self {
        case .dashboard: "house"
        case .runs: "film.stack"
        case .workflows: "point.3.connected.trianglepath.dotted"
        case .channels: "person.2.crop.square.stack"
        case .terminals: "terminal"
        case .review: "checkmark.rectangle.stack"
        case .calendar: "calendar"
        case .analytics: "chart.xyaxis.line"
        case .inbox: "bubble.left.and.bubble.right"
        case .trends: "flame"
        case .proposals: "lightbulb"
        case .settings: "gearshape"
        }
    }
    /// Phase in which the page gets real content (nil = built).
    var comingIn: Int? {
        switch self {
        case .trends: 4
        default: nil
        }
    }
    /// What the page will do, shown until it is built.
    var promise: String {
        switch self {
        case .review: "Watch finished videos and approve them before they are posted."
        case .calendar: "See when each video goes out, and move posts around."
        case .analytics: "Views, followers and watch time for each channel and video."
        case .inbox: "Comments under your videos and the replies drafted for them."
        case .trends: "Topics that are rising now in each channel's niche."
        case .proposals: "Improvements the app suggests, for you to accept or decline."
        default: ""
        }
    }

    static let main: [Page] = [.dashboard, .review, .calendar, .analytics, .inbox, .proposals, .runs, .workflows, .channels, .terminals]
    static let later: [Page] = allCases.filter { $0.comingIn != nil }
}

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        NavigationSplitView {
            List(selection: Bindable(model).page) {
                Section { ForEach(Page.main) { row($0) } }
                Section { row(.settings) }
                Section("Coming later") {
                    ForEach(Page.later) { row($0).foregroundStyle(.secondary).listItemTint(.monochrome) }
                }
            }
            .navigationSplitViewColumnWidth(min: 180, ideal: 200, max: 260)
        } detail: {
            VStack(spacing: 0) {
                if !model.online { OfflineBanner() }
                Group {
                    switch model.page {
                    case .dashboard: DashboardView()
                    case .runs: RunsView()
                    case .workflows: WorkflowsView()
                    case .channels: ChannelsView()
                    case .terminals: TerminalsView()
                    case .review: ReviewView()
                    case .calendar: CalendarView()
                    case .analytics: AnalyticsView()
                    case .inbox: InboxView()
                    case .proposals: ProposalsView()
                    case .settings: SettingsView()
                    default: Placeholder(page: model.page)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .navigationTitle(model.page.title)
        }
        .sheet(item: Bindable(model).newRun) { NewRunSheet(request: $0) }
        .alert("That didn't work", isPresented: Binding(get: { model.lastError != nil }, set: { if !$0 { model.lastError = nil } })) {
            Button("OK") { model.lastError = nil }
        } message: { Text(model.lastError ?? "") }
    }

    private func row(_ p: Page) -> some View {
        Label(p.title, systemImage: p.icon).badge(badge(p)).tag(p)
    }

    private func badge(_ p: Page) -> Int {
        switch p {
        case .runs: model.waitingApprovals
        case .review: model.waitingReview
        case .calendar: model.postsNeedingYou
        case .inbox: model.repliesNeedingYou
        case .proposals: model.proposalsWaiting
        default: 0
        }
    }
}

struct OfflineBanner: View {
    @State private var starting = false
    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "bolt.slash.fill").foregroundStyle(.orange)
            Text("The engine is not running. What you see may be out of date.")
            Spacer()
            if starting { ProgressView().controlSize(.small) }
            Button("Start engine") {
                starting = true
                Task.detached {
                    EngineControl.start()
                    try? await Task.sleep(for: .seconds(8))
                    await MainActor.run { starting = false }
                }
            }
            .disabled(starting)
        }
        .padding(.horizontal, 16).padding(.vertical, 8)
        .background(.orange.opacity(0.12))
        .overlay(alignment: .bottom) { Divider() }
    }
}

struct Placeholder: View {
    let page: Page
    var body: some View {
        ContentUnavailableView {
            Label(page.title, systemImage: page.icon)
        } description: {
            Text(page.promise + "\nPlanned for phase \(page.comingIn ?? 0).")
        }
    }
}
