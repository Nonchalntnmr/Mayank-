import Testing
import Foundation
@testable import MayankKit

@Suite struct MayankKitTests {
    func sampleData() throws -> Data {
        let url = try #require(Bundle.module.url(forResource: "mayank-v1-sample", withExtension: "json"))
        return try Data(contentsOf: url)
    }
    func sample() throws -> WatchRecord { try JSONDecoder().decode(WatchRecord.self, from: sampleData()) }

    @Test func testDecodeSample() throws {
        let r = try sample()
        #expect(r.contract == "mayank/1")
        #expect(r.hypothesis == "Street trees cool city blocks")
        #expect(r.versions.count == 1)
        #expect(r.assumptions.map(\.status) == [.corrected, .confirmed])
        #expect(r.assumptions[0].was == "the loggers read true")
        #expect(r.objections.count == 2)
        #expect(r.objections[0].state == .open)
        #expect(r.objections[0].strength == .strong)
        #expect(r.objections[0].sha256?.count == 64)
        #expect(r.objections[1].state == .resolved)
        #expect(r.objections[1].decisions.first?.decision == .retain)
        #expect(r.support.count == 1)
        #expect(r.history.count == 1)
        #expect(r.assumptionLog.count == 2)
        #expect(r.counts?.open == 1)
        #expect(r.counts?.resolved == 1)
        #expect(r.counts?.assumptions["corrected"] == 1)
        #expect(r.test?.considered == 4)
    }

    @Test func testBundledSampleLoads() throws {
        #expect(try Snapshot.bundledSample().records.count == 1)
    }

    @Test func testUnknownEnumAndFieldDecode() throws {
        var json = try JSONSerialization.jsonObject(with: sampleData()) as! [String: Any]
        json["brand_new_field"] = ["x": 1]
        var objs = json["objections"] as! [[String: Any]]
        objs[0]["state"] = "snoozed"
        objs[0]["strength"] = "catastrophic"
        objs[0]["another_new_field"] = 7
        json["objections"] = objs
        var asm = json["assumptions"] as! [[String: Any]]
        asm[0]["status"] = "disputed"
        json["assumptions"] = asm
        let r = try JSONDecoder().decode(WatchRecord.self, from: JSONSerialization.data(withJSONObject: json))
        #expect(r.objections[0].state == .unknown("snoozed"))
        #expect(r.objections[0].strength == .unknown("catastrophic"))
        #expect(r.assumptions[0].status == .unknown("disputed"))
        #expect(r.assumptions[0].status.raw == "disputed")
    }

    @Test func testSnapshotFormats() throws {
        let one = try Snapshot.parse(sampleData())
        #expect(one.records.count == 1)
        let rec = String(data: try sampleData(), encoding: .utf8)!
        let env = "{\"contract\":\"mayank/1\",\"records\":[\(rec),\(rec)]}"
        #expect(try Snapshot.parse(Data(env.utf8)).records.count == 2)
        #expect(throws: (any Error).self) { try Snapshot.parse(Data("{\"contract\":\"mayank/2\",\"records\":[]}".utf8)) }
        #expect(throws: (any Error).self) { try Snapshot.parse(Data("nope".utf8)) }
    }

    @Test func testInboxOrder() throws {
        let base = try sample()
        func rec(_ id: String, _ objs: [(String, ObjectionState, Strength)]) -> WatchRecord {
            var r = base
            r.id = id
            r.objections = objs.map { (oid, st, sg) in
                var o = base.objections[0]; o.id = oid; o.state = st; o.strength = sg; return o
            }
            return r
        }
        let a = rec("w1", [("a-slight", .open, .slight), ("a-strong", .open, .strong), ("a-done", .resolved, .strong)])
        let b = rec("w2", [("b-mod", .open, .moderate), ("b-strong-reopen", .reopened, .strong)])
        let ids = InboxBuilder.now([a, b]).map(\.objection.id)
        #expect(ids == ["b-strong-reopen", "a-strong", "b-mod", "a-slight"])
    }

    @Test func testPendingRoundTrip() throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("pending-\(UUID()).json")
        defer { try? FileManager.default.removeItem(at: url) }
        let s = PendingStore(fileURL: url)
        try s.add(.assumption(assumptionID: "a1", action: "correct", text: "within 0.2 C"), watchID: "w1")
        try s.add(.decide(objectionID: "obj_1", decision: .revise, why: "drift", to: "new wording"), watchID: "w1")
        try s.add(.note(text: "check the loggers"), watchID: nil)
        let again = PendingStore(fileURL: url)
        #expect(again.actions.count == 3)
        #expect(again.actions.map(\.kind) == s.actions.map(\.kind))
        try again.remove(id: again.actions[0].id)
        #expect(PendingStore(fileURL: url).actions.count == 2)
    }

    @Test func testPendingValidation() {
        #expect(throws: (any Error).self) { try PendingStore.validate(.decide(objectionID: "o", decision: .retain, why: " ", to: nil)) }
        #expect(throws: (any Error).self) { try PendingStore.validate(.decide(objectionID: "o", decision: .revise, why: "r", to: nil)) }
        #expect(throws: (any Error).self) { try PendingStore.validate(.assumption(assumptionID: "a", action: "correct", text: "")) }
        #expect(throws: Never.self) { try PendingStore.validate(.decide(objectionID: "o", decision: .retain, why: "r", to: nil)) }
    }

    @Test func testNoLiveState() {
        // Exhaustive switch: adding a live case would break this compile.
        let states: [ConnectionState] = [.sampleData, .snapshot(Date()), .defaultLiveOff]
        for s in states {
            switch s {
            case .sampleData, .snapshot, .liveDisabled: #expect(!(s.isLive))
            }
        }
        #expect(ConnectionState.liveOffReason.contains("127.0.0.1"))
    }

    @Test func testAPIClientRejectsInsecure() throws {
        #expect(throws: APIClientError.insecureBaseURL) { try APIClient(baseURL: URL(string: "http://example.test")!, token: "t") }
        #expect(throws: (any Error).self) { try APIClient(baseURL: URL(string: "ws://example.test")!, token: "t") }
        let c = try APIClient(baseURL: URL(string: "https://example.test")!, token: "t")
        let req = try c.request("GET", "watches/w1")
        #expect(req.url?.absoluteString == "https://example.test/v1/mayank/watches/w1")
        #expect(req.value(forHTTPHeaderField: "Authorization") == "Bearer t")
    }

    @Test @MainActor func testAppModelDraftsStayLocal() throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("pending-\(UUID()).json")
        defer { try? FileManager.default.removeItem(at: url) }
        let m = AppModel(store: PendingStore(fileURL: url))
        #expect(m.connection == .sampleData)
        #expect(m.inbox.count == 1)
        #expect(m.draft(.note(text: "hi"), watchID: nil))
        #expect(!(m.draft(.note(text: ""), watchID: nil)))
        #expect(m.pending.count == 1)
    }
}
