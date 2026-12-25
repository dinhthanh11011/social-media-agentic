import StudioCore
import SwiftUI

enum Page: String, CaseIterable, Identifiable {
    case dashboard, channels, workflows, terminals, review, calendar, analytics, trends, proposals, settings
    var id: String { rawValue }
    var title: String {
        switch self {
        case .dashboard: "Dashboard"
        case .channels: "Channels"
        case .workflows: "Workflows"
        case .terminals: "Terminals"
        case .review: "Review"
        case .calendar: "Calendar"
        case .analytics: "Analytics"
        case .trends: "Trends"
        case .proposals: "Proposals"
        case .settings: "Settings"
        }
    }
    var icon: String {
        switch self {
        case .dashboard: "gauge.with.dots.needle.33percent"
        case .channels: "person.2.crop.square.stack"
        case .workflows: "point.3.connected.trianglepath.dotted"
        case .terminals: "terminal"
        case .review: "checkmark.rectangle.stack"
        case .calendar: "calendar"
        case .analytics: "chart.xyaxis.line"
        case .trends: "flame"
        case .proposals: "lightbulb"
        case .settings: "slider.horizontal.3"
        }
    }
    /// Phase in which the page gets real content (nil = built).
    var comingIn: Int? {
        switch self {
        case .review, .calendar: 3
        case .analytics, .trends: 4
        case .proposals: 5
        default: nil
        }
    }
}

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        NavigationSplitView {
            List(Page.allCases, selection: Bindable(model).page) { p in
                Label(p.title, systemImage: p.icon)
                    .badge(p == .workflows ? model.waitingApprovals : 0)
                    .tag(p)
            }
            .navigationSplitViewColumnWidth(min: 180, ideal: 200)
            .safeAreaInset(edge: .bottom) { footer }
        } detail: {
            Group {
                switch model.page {
                case .dashboard: DashboardView()
                case .channels: ChannelsView()
                case .workflows: WorkflowsView()
                case .terminals: TerminalsView()
                case .settings: SettingsView()
                default: Placeholder(page: model.page)
                }
            }
            .navigationTitle(model.page.title)
        }
        .alert("Error", isPresented: Binding(get: { model.lastError != nil }, set: { if !$0 { model.lastError = nil } })) {
            Button("OK") { model.lastError = nil }
        } message: { Text(model.lastError ?? "") }
    }

    var footer: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button {
                model.newClaudeTerminal()
            } label: { Label("New Claude terminal", systemImage: "terminal") }
                .buttonStyle(.borderless)
            HStack(spacing: 6) {
                Circle().fill(model.online ? Color.green : Color.red).frame(width: 8, height: 8)
                Text(model.online ? "Engine online" : "Engine offline").font(.caption).foregroundStyle(.secondary)
            }
        }
        .padding(12)
    }
}

struct Placeholder: View {
    let page: Page
    var body: some View {
        ContentUnavailableView(page.title, systemImage: page.icon,
                               description: Text("Coming in phase \(page.comingIn ?? 0)."))
    }
}

struct DashboardView: View {
    @Environment(AppModel.self) private var model
    var body: some View {
        let runs = model.store.sortedRuns
        Form {
            Section("Engine") {
                LabeledContent("Status", value: model.online ? "Online" : "Offline")
                LabeledContent("Runs in progress", value: "\(model.activeRuns)")
                LabeledContent("Waiting approval", value: "\(model.waitingApprovals)")
                LabeledContent("Failed (last 200)", value: "\(runs.filter { $0.status == .failed }.count)")
                LabeledContent("Channels", value: "\(model.channels.count)")
            }
            Section("Coming later") {
                Text("Views, followers and growth per channel arrive with analytics in phase 4.")
                    .foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
    }
}
