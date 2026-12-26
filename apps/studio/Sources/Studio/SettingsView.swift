import AppKit
import StudioCore
import SwiftUI

struct SettingsScope: Hashable {
    var level = "global"
    var id: Int?
}

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @AppStorage("settingsPane") private var pane = "content"
    @State private var schema: JSONValue?
    @State private var config: ConfigResponse?
    @State private var errors: [String: String] = [:]

    private var scope: SettingsScope { model.settingsScope }
    private var fields: [ConfigField] {
        guard let schema, let config else { return [] }
        return ConfigForm.fields(schema: schema, effective: config.effective, source: config.source, scope: scope.level)
    }
    private var isGroup: Bool { pane != "keys" && pane != "engine" }

    var body: some View {
        let fields = fields
        let groups = fields.reduce(into: [String]()) { if !$0.contains($1.group) { $0.append($1.group) } }
        HSplitView {
            List(selection: Binding(get: { pane }, set: { if let v = $0 { pane = v } })) {
                Section {
                    ForEach(groups, id: \.self) { g in
                        let n = scope.level == "global" ? 0 : fields.filter { $0.group == g && $0.isOverridden }.count
                        Label(ConfigCatalog.groups[g]?.title ?? Naming.humanize(g),
                              systemImage: ConfigCatalog.groups[g]?.icon ?? "slider.horizontal.3")
                            .badge(n).listRowSeparator(.hidden).tag(g)
                    }
                }
                Section("This Mac") {
                    Label("API keys", systemImage: "key").listRowSeparator(.hidden).tag("keys")
                    Label("Engine", systemImage: "bolt").listRowSeparator(.hidden).tag("engine")
                }
            }
            .frame(minWidth: 180, idealWidth: 200, maxWidth: 210)
            Group {
                switch pane {
                case "keys": KeysPane()
                case "engine": EnginePane()
                default: groupPane(fields.filter { $0.group == pane })
                }
            }
            .frame(minWidth: 520, maxWidth: .infinity, maxHeight: .infinity)
        }
        .task(id: Reload(scope: scope, online: model.online)) { await load() }
    }

    private struct Reload: Hashable { let scope: SettingsScope; let online: Bool }

    private func groupPane(_ shown: [ConfigField]) -> some View {
        Form {
            Section { scopePicker }
            Section(ConfigCatalog.groups[pane]?.title ?? "") {
                ForEach(shown) { f in
                    ConfigFieldRow(field: f, scope: scope.level, error: errors[f.key],
                                   onSet: { set(f.key, $0) }, onSetEntry: { set("\(f.key).\($0)", $1, field: f.key) }, onReset: { reset(f.key) },
                                   onInvalid: { errors[f.key] = $0 })
                        .id("\(scope.level)/\(scope.id ?? 0)/\(f.key)")
                }
            }
        }
        .formStyle(.grouped)
        .overlay { if config == nil && model.online { ProgressView() } }
    }

    private var scopePicker: some View {
        Picker(selection: Bindable(model).settingsScope) {
            Text("Everything").tag(SettingsScope())
            if !model.platforms.isEmpty {
                Section("Platforms") {
                    ForEach(model.platforms) { Text($0.name).tag(SettingsScope(level: "platform", id: $0.id)) }
                }
            }
            if !model.accounts.isEmpty {
                Section("Accounts") {
                    ForEach(model.accounts) { Text("@\($0.handle)").tag(SettingsScope(level: "account", id: $0.id)) }
                }
            }
            if !model.channels.isEmpty {
                Section("Channels") {
                    ForEach(model.channels) { Text($0.name).tag(SettingsScope(level: "channel", id: $0.id)) }
                }
            }
        } label: {
            Text("Settings for")
            Text(scope.level == "global" ? "Used everywhere, unless a channel has its own."
                 : "Changes here apply only to this \(scope.level). The rest is inherited.")
        }
    }

    private func load() async {
        guard let client = model.client else { return }
        errors = [:]
        do {
            if schema == nil { schema = try await client.configSchema() }
            let s = scope
            let got = try await client.config(scope: s.level, scopeId: s.id)
            if s == scope { config = got }
        } catch EngineError.offline {  // the banner already says so
        } catch { if !Task.isCancelled { model.lastError = error.localizedDescription } }
    }

    private func set(_ key: String, _ value: JSONValue, field: String? = nil) {
        write(field ?? key) { try await $0.setConfig(scope: $1.level, scopeId: $1.id, key: key, value: value) }
    }
    private func reset(_ key: String) {
        write(key) { try await $0.unsetConfig(scope: $1.level, scopeId: $1.id, key: key) }
    }

    private func write(_ key: String, _ f: @escaping (EngineClient, SettingsScope) async throws -> Void) {
        guard let client = model.client else { return }
        let s = scope
        Task {
            do {
                try await f(client, s)
                let got = try await client.config(scope: s.level, scopeId: s.id)
                if s == scope { config = got; errors[key] = nil }
            } catch {
                if s == scope { errors[key] = (error as? EngineError)?.fieldError?.message ?? error.localizedDescription }
            }
        }
    }
}

struct ConfigFieldRow: View {
    let field: ConfigField
    let scope: String
    let error: String?
    let onSet: (JSONValue) -> Void
    /// Saves one entry of a map, so the other entries stay inherited.
    let onSetEntry: (String, JSONValue) -> Void
    let onReset: () -> Void
    let onInvalid: (String) -> Void

    private var text: ConfigCatalog.Text? { ConfigCatalog.fields[field.key] }
    private var title: String { text?.title ?? field.title }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            LabeledContent {
                HStack(spacing: 8) {
                    if case .map = field.kind {} else { control }
                    if field.isOverridden && !field.readOnly {
                        Button(action: onReset) { Label("Reset", systemImage: "arrow.uturn.backward").labelStyle(.iconOnly) }
                            .buttonStyle(.borderless)
                            .help(scope == "global" ? "Go back to the default" : "Remove this change and inherit again")
                    }
                }
            } label: {
                Text(title)
                if let help = text?.help { Text(help) }
                if let origin { Text(origin) }
            }
            if case .map(let numeric) = field.kind { mapEditor(numeric) }
            if let error {
                Label(error, systemImage: "exclamationmark.circle.fill").font(.callout).foregroundStyle(.red)
            }
        }
    }

    /// Where the value comes from; silent when it is simply the default.
    private var origin: String? {
        if field.readOnly { return nil }
        if field.isOverridden { return scope == "global" ? "Changed from the default." : "Set for this \(scope)." }
        switch field.source {
        case "default": return nil
        case "global": return "From the settings for everything."
        default: return "From the \(field.source)."
        }
    }

    @ViewBuilder private var control: some View {
        switch field.kind {
        case .bool:
            Toggle(title, isOn: Binding(get: { field.value.boolValue ?? false }, set: { onSet(.bool($0)) }))
                .labelsHidden().toggleStyle(.switch).disabled(field.readOnly)
        case .enumeration(let options):
            Picker(title, selection: Binding(get: { field.value.stringValue ?? "" }, set: { onSet(.string($0)) })) {
                ForEach(options, id: \.self) { Text(ConfigCatalog.choice($0)).tag($0) }
            }
            .labelsHidden().fixedSize()
        case .choices(let options):
            let chosen = (field.value.arrayValue ?? []).compactMap(\.stringValue)
            Menu(chosen.map(ConfigCatalog.choice).joined(separator: ", ")) {
                ForEach(options, id: \.self) { o in
                    Toggle(ConfigCatalog.choice(o), isOn: Binding(get: { chosen.contains(o) }, set: { on in
                        onSet(.array((on ? chosen + [o] : chosen.filter { $0 != o }).map { .string($0) }))
                    }))
                    .disabled(chosen == [o])
                }
            }
            .fixedSize()
        case .int:
            CommitField(title: title, value: field.value.display, width: 70) { t in
                guard let v = Int(t) else { return onInvalid("Enter a whole number.") }
                onSet(.number(Double(v)))
            }
            Stepper(title, onIncrement: { step(1) }, onDecrement: { step(-1) }).labelsHidden()
        case .double:
            CommitField(title: title, value: field.value.display, width: 80) { t in
                guard let v = Double(t) else { return onInvalid("Enter a number, such as 1.5.") }
                onSet(.number(v))
            }
        case .string:
            CommitField(title: title, value: field.value.stringValue ?? "", width: 200) { onSet(.string($0)) }
        case .stringList:
            CommitField(title: title, value: (field.value.arrayValue ?? []).map(\.display).joined(separator: ", "), width: 260) {
                onSet(.array(FieldText.strings($0).map { .string($0) }))
            }
        case .numberList:
            CommitField(title: title, value: (field.value.arrayValue ?? []).map(\.display).joined(separator: ", "), width: 120) { t in
                guard let n = FieldText.numbers(t) else { return onInvalid("Enter numbers separated by commas.") }
                onSet(.array(n.map { .number($0) }))
            }
        case .map, .json:
            CommitField(title: title, value: field.value.display, width: 260) { t in
                guard let v = try? JSONDecoder().decode(JSONValue.self, from: Data(t.utf8)) else { return onInvalid("Not valid JSON.") }
                onSet(v)
            }
        }
    }

    private func step(_ d: Double) { onSet(.number((field.value.doubleValue ?? 0) + d)) }

    private func mapEditor(_ numeric: Bool) -> some View {
        let map = field.value.objectValue ?? [:]
        return ForEach(map.keys.sorted { $0 == "default" ? $1 != "default" : $1 != "default" && $0 < $1 }, id: \.self) { k in
            LabeledContent(ConfigCatalog.choice(k)) {
                CommitField(title: ConfigCatalog.choice(k), value: map[k]?.display ?? "", width: numeric ? 80 : 200) { t in
                    if numeric {
                        guard let v = Double(t) else { return onInvalid("Enter a number, such as 2.6.") }
                        onSetEntry(k, .number(v))
                    } else { onSetEntry(k, .string(t)) }
                }
            }
            .padding(.leading, 16)
        }
    }
}

/// Text field that saves on Return or when focus leaves, and follows outside changes.
struct CommitField: View {
    let title: String
    let value: String
    let width: CGFloat
    let commit: (String) -> Void
    @State private var text = ""
    @FocusState private var focused: Bool

    var body: some View {
        TextField(title, text: $text).labelsHidden().textFieldStyle(.roundedBorder)
            .frame(width: width).focused($focused)
            .onAppear { text = value }
            .onChange(of: value) { text = value }
            .onChange(of: focused) { if !focused { send() } }
            .onSubmit(send)
            .onExitCommand { text = value }
    }

    private func send() { if text != value { commit(text) } }
}

// MARK: this Mac

private struct KeysPane: View {
    @Environment(AppModel.self) private var model
    @State private var present: [String: Bool] = [:]
    @State private var editing: String?
    @State private var testResult: String?

    private struct Info { let id, title, help: String; let link: String }
    private let keys = [
        Info(id: "gemini_api_key", title: "Gemini", help: "Voices and AI pictures.", link: "https://aistudio.google.com/apikey"),
        Info(id: "pexels_api_key", title: "Pexels", help: "Stock photos and clips.", link: "https://www.pexels.com/api/"),
        Info(id: "anthropic_api_key", title: "Anthropic", help: "Only if Claude access is set to API key.",
             link: "https://console.anthropic.com/settings/keys"),
        Info(id: "telegram_bot_token", title: "Telegram bot", help: "Notifications on your phone.", link: "https://t.me/BotFather"),
        Info(id: "youtube_client", title: "YouTube OAuth client",
             help: "Paste the JSON of a \"Desktop app\" OAuth client from your own Google Cloud project (free).",
             link: "https://console.cloud.google.com/apis/credentials"),
        Info(id: "tiktok_client", title: "TikTok app",
             help: "Paste {\"client_key\": \"…\", \"client_secret\": \"…\"} of your TikTok developer app (free).",
             link: "https://developers.tiktok.com/apps"),
    ]

    var body: some View {
        Form {
            Section {
                ForEach(keys, id: \.id) { k in
                    LabeledContent {
                        HStack(spacing: 10) {
                            if present[k.id] == true {
                                Label("Saved", systemImage: "checkmark.circle.fill").foregroundStyle(.green, .primary)
                            } else { Text("Not set").foregroundStyle(.secondary) }
                            Button(present[k.id] == true ? "Replace…" : "Add…") { editing = k.id }
                        }
                    } label: {
                        Text(k.title)
                        Text(k.help)
                        Link("Get a key", destination: URL(string: k.link)!).font(.callout)
                    }
                }
            } header: { Text("API keys") } footer: {
                FormNote("Keys are stored in the macOS Keychain. Studio never shows them again after you save them.")
            }
            Section {
                HStack {
                    Text(testResult ?? "Check that notifications reach this Mac and, when set up, your phone.")
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button("Send test") {
                        Task {
                            guard let c = model.client else { return }
                            do {
                                let to = try await c.testNotification()
                                testResult = to.isEmpty ? "Nothing sent: turn on Mac notifications or Telegram under Notifications."
                                    : "Sent to " + to.map { $0 == "macos" ? "this Mac" : "Telegram" }.joined(separator: " and ") + "."
                            } catch { testResult = error.localizedDescription }
                        }
                    }
                    .help("Send a test notification")
                }
            } header: { Text("Notifications") } footer: {
                FormNote("Telegram needs the bot token above, the chat id and Telegram switched on in the Notifications settings.")
            }
            Section {
                if model.accounts.isEmpty { Text("No accounts yet. Add one with a new channel.").foregroundStyle(.secondary) }
                ForEach(model.accounts) { a in ConnectionRow(account: a) }
            } header: { Text("Accounts") } footer: {
                FormNote("A connected account posts by itself at its calendar times. Until then its videos go to a folder in Movies, ready to post by phone.")
            }
        }
        .formStyle(.grouped)
        .task(id: model.online) { await load() }
        .sheet(item: Binding(get: { editing.map { SecretName(id: $0) } }, set: { editing = $0?.id })) { s in
            SecretSheet(name: s.id, title: keys.first { $0.id == s.id }?.title ?? s.id) { await load() }
        }
    }

    private struct SecretName: Identifiable { let id: String }
    private func load() async { present = (try? await model.client?.secrets()) ?? present }
}

private struct ConnectionRow: View {
    @Environment(AppModel.self) private var model
    let account: Account
    @State private var state: Connection?
    @State private var busy = false

    private var platform: String { model.platforms.first { $0.id == account.platformId }?.name ?? "Platform" }

    var body: some View {
        LabeledContent {
            HStack(spacing: 10) {
                if busy { ProgressView().controlSize(.small); Text("Finish signing in in your browser").foregroundStyle(.secondary) }
                else if let s = state, s.connected {
                    Label(s.ok == false ? (s.message ?? "Sign in again") : "Connected",
                          systemImage: s.ok == false ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                        .foregroundStyle(s.ok == false ? .orange : .green, .primary)
                    if s.ok == false {
                        Button("Sign in again…") { busy = true; run { try await $0.connect(account: account.id) } }
                            .buttonStyle(.borderedProminent)
                            .help("Opens the sign-in page in your browser; the app asks only for what it needs")
                    }
                    Button("Disconnect") { run { try await $0.disconnect(account: account.id) } }
                } else if state?.supported == true {
                    Text("Posts go to a folder").foregroundStyle(.secondary)
                    Button("Connect…") { busy = true; run { try await $0.connect(account: account.id) } }
                } else {
                    Text("Posts go to a folder").foregroundStyle(.secondary)
                }
            }
        } label: {
            Text("\(platform): \(account.handle)")
        }
        .task(id: model.online) { await load() }
    }

    private func load() async { state = try? await model.client?.connection(account: account.id) }

    private func run(_ f: @escaping (EngineClient) async throws -> Void) {
        model.act { c in
            defer { Task { @MainActor in busy = false; await load() } }
            try await f(c)
        }
    }
}

private struct SecretSheet: View {
    let name: String
    let title: String
    let onSaved: () async -> Void
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var value = ""
    @State private var error: String?

    private var clean: String { value.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("\(title) key").font(.title3.weight(.semibold))
            SecureField("Paste the key", text: $value).textFieldStyle(.roundedBorder)
            if let error { Text(error).foregroundStyle(.red) }
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Save key", action: save).keyboardShortcut(.defaultAction).disabled(clean.isEmpty)
            }
        }
        .padding(20).frame(width: 400)
    }

    private func save() {
        guard let client = model.client else { return }
        Task {
            do { try await client.setSecret(name, clean); await onSaved(); dismiss() }
            catch { self.error = error.localizedDescription }
        }
    }
}

private struct EnginePane: View {
    @Environment(AppModel.self) private var model
    @State private var confirmStop = false

    var body: some View {
        Form {
            Section {
                LabeledContent {
                    HStack(spacing: 10) {
                        Text(model.online ? "Running" : "Not running")
                        if model.online { Button("Stop…") { confirmStop = true } }
                        else { Button("Start") { Task.detached { EngineControl.start() } } }
                    }
                } label: {
                    Text("Engine")
                    Text("Does the work in the background, even when Studio is closed.")
                }
                LabeledContent {
                    Button("Show in Finder") {
                        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: EngineControl.logPath)])
                    }
                } label: {
                    Text("Log file")
                    Text(EngineControl.logPath).textSelection(.enabled)
                }
            }
        }
        .formStyle(.grouped)
        .confirmationDialog("Stop the engine?", isPresented: $confirmStop) {
            Button("Stop engine", role: .destructive) { Task.detached { EngineControl.stop() } }
            Button("Cancel", role: .cancel) {}
        } message: { Text("Runs pause and terminals close. Runs continue when the engine starts again.") }
    }
}
