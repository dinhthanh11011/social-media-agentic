import AppKit
import StudioCore
import SwiftUI

struct ChannelsView: View {
    @Environment(AppModel.self) private var model
    @State private var adding = false

    var body: some View {
        Group {
            if model.channels.isEmpty {
                ContentUnavailableView {
                    Label("No channels yet", systemImage: "person.2.crop.square.stack")
                } description: {
                    Text("A channel is one TikTok account with its own topic, language and voice.")
                } actions: { Button("New channel") { adding = true }.buttonStyle(.borderedProminent) }
            } else { split }
        }
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Button { adding = true } label: { Label("New channel", systemImage: "plus") }.help("New channel")
            }
        }
        .sheet(isPresented: $adding) { NewChannelSheet() }
    }

    private var split: some View {
        HSplitView {
            List(selection: Bindable(model).selectedChannel) {
                ForEach(model.accounts) { a in
                    let own = model.channels.filter { $0.accountId == a.id }
                    if !own.isEmpty {
                        Section("@\(a.handle)") {
                            ForEach(own) { c in
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(c.name).fontWeight(.semibold)
                                    Text(c.active ? (c.topic.isEmpty ? "No topic" : c.topic) : "Paused")
                                        .font(.callout).foregroundStyle(.secondary).lineLimit(1)
                                }
                                .padding(.vertical, 4).listRowSeparator(.hidden).tag(c.id)
                            }
                        }
                    }
                }
            }
            .frame(minWidth: 200, idealWidth: 230, maxWidth: 250)
            Group {
                if let c = model.channels.first(where: { $0.id == model.selectedChannel }) { ChannelEditor(channel: c).id(c.id) }
                else {
                    ContentUnavailableView("No channel selected", systemImage: "person.2.crop.square.stack",
                                           description: Text("Choose a channel to change its topic, voice and look."))
                }
            }
            .frame(minWidth: 520, maxWidth: .infinity, maxHeight: .infinity)
        }
        .onAppear { if model.selectedChannel == nil { model.selectedChannel = model.channels.first?.id } }
    }
}

struct ChannelForm: Equatable {
    var name = "", topic = "", active = true
    var tone = "", pointOfView = "", banned = ""
    var brandName = "", logo = "", accent = "#FF4D4D", accent2 = "#FFC24D"
    var alsoPostTo: Set<Int> = []

    init() {}
    init(_ c: Channel) {
        name = c.name; topic = c.topic; active = c.active; alsoPostTo = Set(c.alsoPostTo)
        tone = c.persona["tone"]?.stringValue ?? ""
        pointOfView = c.persona["point_of_view"]?.stringValue ?? ""
        banned = (c.persona["banned_words"]?.arrayValue ?? []).compactMap(\.stringValue).joined(separator: ", ")
        brandName = c.brand["name"]?.stringValue ?? ""
        logo = c.brand["logo"]?["text"]?.stringValue ?? ""
        accent = c.brand["acc"]?.stringValue ?? accent
        accent2 = c.brand["acc2"]?.stringValue ?? accent2
    }

    /// Keeps keys this form does not know about.
    func persona(over old: JSONValue) -> JSONValue {
        var o = old.objectValue ?? [:]
        o["tone"] = .string(tone)
        o["point_of_view"] = .string(pointOfView)
        o["banned_words"] = .array(FieldText.strings(banned).map { .string($0) })
        return .object(o)
    }
    func brand(over old: JSONValue) -> JSONValue {
        var o = old.objectValue ?? [:]
        var l = o["logo"]?.objectValue ?? [:]
        l["text"] = .string(logo)
        o["name"] = .string(brandName); o["logo"] = .object(l)
        o["acc"] = .string(accent); o["acc2"] = .string(accent2)
        return .object(o)
    }
}

struct ChannelEditor: View {
    let channel: Channel
    @Environment(AppModel.self) private var model
    @State private var form = ChannelForm()
    @State private var language = ""
    @State private var languageSource = ""
    @State private var saving = false

    private var dirty: Bool { form != ChannelForm(channel) }

    var body: some View {
        Form {
            Section {
                TextField("Name", text: $form.name)
                TextField("Topic", text: $form.topic, prompt: Text("Everyday science questions"), axis: .vertical)
                Picker(selection: Binding(get: { language }, set: setLanguage)) {
                    Text("English").tag("en")
                    Text("Tiếng Việt").tag("vi")
                } label: {
                    Text("Language")
                    Text(languageSource == "channel" ? "Set for this channel." : "Same as your general settings.")
                }
                Toggle(isOn: $form.active) {
                    Text("Active")
                    Text("Paused channels do not make or post videos.")
                }
            }
            Section {
                ForEach(model.accounts) { a in
                    if a.id == channel.accountId {
                        LabeledContent(accountLabel(a)) { Text("Main account").foregroundStyle(.secondary) }
                    } else {
                        Toggle(accountLabel(a), isOn: Binding(
                            get: { form.alsoPostTo.contains(a.id) },
                            set: { on in if on { form.alsoPostTo.insert(a.id) } else { form.alsoPostTo.remove(a.id) } }))
                    }
                }
            } header: { Text("Posts go to") } footer: {
                FormNote("Every approved video gets a post on each account ticked here, in that account's own schedule.")
            }
            Section("Persona") {
                TextField("Tone", text: $form.tone, prompt: Text("Curious, warm, a little playful"), axis: .vertical)
                TextField("Point of view", text: $form.pointOfView, prompt: Text("A friend who loves asking why"), axis: .vertical)
                TextField(text: $form.banned, prompt: Text("Separated by commas"), axis: .vertical) { Text("Words to avoid") }
            }
            Section("Brand") {
                TextField("Name in videos", text: $form.brandName, prompt: Text("WHY?"))
                TextField("Logo text", text: $form.logo, prompt: Text("?"))
                ColorPicker("Main colour", selection: hex($form.accent), supportsOpacity: false)
                ColorPicker("Second colour", selection: hex($form.accent2), supportsOpacity: false)
                LabeledContent("Preview") { BrandPreview(form: form) }
            }
            Section {
                Text(channel.playbookMd.isEmpty ? "Nothing learned yet. After the first videos have numbers, the app writes here what works for this channel." : channel.playbookMd)
                    .foregroundStyle(channel.playbookMd.isEmpty ? .secondary : .primary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                Button("Learn now") {
                    model.act { _ = try await $0.learnNow(channel: channel.id); await model.reloadEntities(); await model.reloadProposals() }
                }
                .help("Read this channel's numbers and update the playbook now (uses your Claude plan)")
            } header: { Text("Playbook") } footer: {
                FormNote("Updated each morning from the numbers. The writers read it before every video. Changes are listed under Proposals.")
            }
            Section {
                Button("Open settings for this channel") {
                    model.settingsScope = SettingsScope(level: "channel", id: channel.id)
                    model.page = .settings
                }
            } footer: { FormNote("Schedule, budget, approvals and voice can be different for each channel.") }
        }
        .formStyle(.grouped)
        .task(id: channel.id) {
            form = ChannelForm(channel)
            await loadLanguage()
        }
        .toolbar {
            ToolbarItem { Spacer() }
            ToolbarItemGroup {
                Button("Revert") { form = ChannelForm(channel) }.disabled(!dirty)
                Button("Save", action: save).keyboardShortcut("s").disabled(!dirty || form.name.isEmpty || saving)
            }
        }
    }

    private func save() {
        guard let client = model.client else { return }
        saving = true
        let f = form
        Task {
            defer { saving = false }
            do {
                _ = try await client.patchChannel(channel.id, [
                    "name": .string(f.name), "topic": .string(f.topic), "active": .bool(f.active),
                    "persona": f.persona(over: channel.persona), "brand": f.brand(over: channel.brand),
                    "also_post_to": .array(f.alsoPostTo.sorted().map { .number(Double($0)) })])
                await model.reloadEntities()
            } catch { model.lastError = error.localizedDescription }
        }
    }

    private func accountLabel(_ a: Account) -> String {
        let platform = model.platforms.first { $0.id == a.platformId }?.name ?? "Account"
        return "\(platform): \(a.handle.hasPrefix("@") || a.handle.contains(" ") ? a.handle : "@" + a.handle)"
    }

    private func loadLanguage() async {
        guard let cfg = try? await model.client?.config(scope: "channel", scopeId: channel.id) else { return }
        language = cfg.effective["content"]?["language"]?.stringValue ?? "en"
        languageSource = cfg.source["content.language"] ?? "default"
    }

    private func setLanguage(_ v: String) {
        guard let client = model.client else { return }
        Task {
            do { try await client.setConfig(scope: "channel", scopeId: channel.id, key: "content.language", value: .string(v)) }
            catch { model.lastError = error.localizedDescription }
            await loadLanguage()
        }
    }

    private func hex(_ s: Binding<String>) -> Binding<Color> {
        Binding(get: { Color(hex: s.wrappedValue) ?? .gray }, set: { s.wrappedValue = $0.hexString ?? s.wrappedValue })
    }
}

/// A small piece of the vertical video frame, so colour choices are judged in context.
private struct BrandPreview: View {
    let form: ChannelForm
    var body: some View {
        let main = Color(hex: form.accent) ?? .gray
        let second = Color(hex: form.accent2) ?? .gray
        HStack(spacing: 10) {
            Text(form.logo.isEmpty ? "?" : form.logo).font(.title2.weight(.black)).foregroundStyle(.black)
                .lineLimit(1).minimumScaleFactor(0.5).padding(4)
                .frame(width: 40, height: 40).background(main, in: RoundedRectangle(cornerRadius: 9))
            VStack(alignment: .leading, spacing: 4) {
                Text(form.brandName.isEmpty ? form.name : form.brandName).font(.headline).foregroundStyle(.white).lineLimit(1)
                Capsule().fill(second).frame(width: 56, height: 4)
            }
        }
        .padding(12)
        .background(Color(red: 0.06, green: 0.07, blue: 0.13), in: RoundedRectangle(cornerRadius: 12))
        .accessibilityLabel("Brand preview")
    }
}

extension Color {
    init?(hex: String) {
        let s = hex.trimmingCharacters(in: CharacterSet(charactersIn: "# "))
        guard s.count == 6, let v = UInt32(s, radix: 16) else { return nil }
        self.init(.sRGB, red: Double(v >> 16 & 255) / 255, green: Double(v >> 8 & 255) / 255, blue: Double(v & 255) / 255)
    }
    var hexString: String? {
        guard let c = NSColor(self).usingColorSpace(.sRGB) else { return nil }
        let p = [c.redComponent, c.greenComponent, c.blueComponent].map { Int((min(max($0, 0), 1) * 255).rounded()) }
        return String(format: "#%02X%02X%02X", p[0], p[1], p[2])
    }
}

struct NewChannelSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    /// nil = create a new account.
    @State private var account: Int?
    @State private var handle = ""
    @State private var name = ""
    @State private var topic = ""
    @State private var language = "en"
    @State private var error: String?
    @State private var saving = false

    private var cleanHandle: String { handle.trimmingCharacters(in: CharacterSet(charactersIn: "@ ")) }
    private var ready: Bool { !name.isEmpty && (account != nil || !cleanHandle.isEmpty) && !saving }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("New channel").font(.title3.weight(.semibold)).padding([.top, .horizontal], 20)
            Form {
                Section {
                    TextField("Channel name", text: $name, prompt: Text("Why?"))
                    TextField("Topic", text: $topic, prompt: Text("Everyday science questions"))
                    Picker("Language", selection: $language) {
                        Text("English").tag("en")
                        Text("Tiếng Việt").tag("vi")
                    }
                }
                Section {
                    if !model.accounts.isEmpty {
                        Picker("TikTok account", selection: $account) {
                            ForEach(model.accounts) { Text("@\($0.handle)").tag(Int?.some($0.id)) }
                            Divider()
                            Text("New account").tag(Int?.none)
                        }
                    }
                    if account == nil { TextField("TikTok username", text: $handle, prompt: Text("why.en")) }
                } footer: {
                    if account == nil { FormNote("Only the username for now. You sign in when you set up posting.") }
                }
            }
            .formStyle(.grouped).scrollDisabled(true)
            if let error { Text(error).foregroundStyle(.red).padding(.horizontal, 20).padding(.bottom, 12) }
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Create channel", action: create).keyboardShortcut(.defaultAction).disabled(!ready)
            }
            .padding([.bottom, .horizontal], 20)
        }
        .frame(width: 460).fixedSize(horizontal: false, vertical: true)
        .onAppear { account = model.accounts.first?.id }
    }

    private func create() {
        guard let client = model.client else { error = EngineError.offline.localizedDescription; return }
        saving = true; error = nil
        Task {
            defer { saving = false }
            do {
                if account == nil {
                    let p = try await client.createPlatform(key: "tiktok", name: "TikTok")
                    // Remembered so that a retry after a later failure does not create the account twice.
                    account = try await client.createAccount(platformId: p.id, handle: cleanHandle, displayName: name).id
                }
                let c = try await client.createChannel(accountId: account!, name: name, topic: topic,
                                                       persona: .object([:]), brand: .object([:]))
                do {
                    try await client.setConfig(scope: "channel", scopeId: c.id, key: "content.language", value: .string(language))
                } catch { model.lastError = "The channel was created, but its language was not saved. \(error.localizedDescription)" }
                await model.reloadEntities()
                model.selectedChannel = c.id
                dismiss()
            } catch {
                self.error = error.localizedDescription
                await model.reloadEntities()
            }
        }
    }
}
