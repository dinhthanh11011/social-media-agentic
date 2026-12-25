import XCTest
@testable import StudioCore

final class ConfigFormTests: XCTestCase {
    func load() throws -> (JSONValue, ConfigResponse) {
        (try JSONDecoder().decode(JSONValue.self, from: fixture("schema")),
         try JSONDecoder().decode(ConfigResponse.self, from: fixture("config")))
    }

    func testConfigFormBuildsEnumAndSource() throws {
        let (schema, cfg) = try load()
        var source = cfg.source
        source["autonomy.publish_mode"] = "global"
        let fields = ConfigForm.fields(schema: schema, effective: cfg.effective, source: source, scope: "channel")
        let f = fields.first { $0.key == "autonomy.publish_mode" }!
        XCTAssertEqual(f.kind, .enumeration(["auto", "review"]))
        XCTAssertEqual(f.source, "global")
        XCTAssertFalse(f.isOverridden)
        XCTAssertEqual(f.value.stringValue, "review")
    }

    func testKindsAndReadOnly() throws {
        let (schema, cfg) = try load()
        let fields = ConfigForm.fields(schema: schema, effective: cfg.effective, source: cfg.source, scope: "global")
        let byKey = Dictionary(uniqueKeysWithValues: fields.map { ($0.key, $0) })
        XCTAssertEqual(byKey["cadence.videos"]?.kind, .int)
        XCTAssertEqual(byKey["budget.monthly_cap_usd"]?.kind, .double)
        XCTAssertEqual(byKey["cadence.posting_windows"]?.kind, .stringList)
        XCTAssertEqual(byKey["video.voice"]?.kind, .map(numeric: false))
        XCTAssertEqual(byKey["content.words_per_second"]?.kind, .map(numeric: true))
        XCTAssertEqual(byKey["engagement.human_delay_range"]?.kind, .numberList)
        XCTAssertEqual(byKey["video.music"]?.kind, .bool)
        XCTAssertEqual(byKey["content.language"]?.kind, .enumeration(["en", "vi"]))
        XCTAssertTrue(byKey["publishing.ai_label"]!.readOnly)
        XCTAssertEqual(fields.first?.group, "content")
    }

    func testDictFieldSourceFromChildKey() throws {
        let (schema, cfg) = try load()
        var source = cfg.source
        source["video.voice.vi"] = "channel"
        let f = ConfigForm.fields(schema: schema, effective: cfg.effective, source: source, scope: "channel")
            .first { $0.key == "video.voice" }!
        XCTAssertEqual(f.source, "channel")
        XCTAssertTrue(f.isOverridden)
    }
}
