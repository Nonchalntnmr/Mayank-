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
        // Fields the server added after the first iOS build, as the contract's own sample carries them
        #expect(r.method == .retrieval)
        #expect(r.objections.allSatisfy { $0.argument != nil && $0.isMaterial })
        #expect(r.support[0].verified == false)
        #expect(r.prediction == nil && r.outcome == nil && r.brier == nil)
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

    // MARK: - Fields added to mayank/1 after the first iOS build (#256-#260)

    func json() throws -> [String: Any] { try JSONSerialization.jsonObject(with: sampleData()) as! [String: Any] }
    func decode(_ j: [String: Any]) throws -> WatchRecord {
        try JSONDecoder().decode(WatchRecord.self, from: JSONSerialization.data(withJSONObject: j))
    }

    @Test func testDecodeNewFields() throws {
        var j = try json()
        j["method"] = "retrieval"
        j["prediction"] = ["at": "2026-12-23T01:00:00+00:00", "confidence": 70, "expected": "the loggers drift",
                           "matched": "obj_x", "similarity": 0.61, "before_results": false]
        j["outcome"] = ["value": "failed", "at": "2026-12-23T02:00:00+00:00"]
        var objs = j["objections"] as! [[String: Any]]
        objs[0]["argument"] = "inv_1:1"
        objs[0]["material"] = false
        var d = (objs[1]["decisions"] as! [[String: Any]])[0]
        d["unless"] = "a replication with calibrated loggers"
        objs[1]["decisions"] = [d]
        objs[1]["decision"] = d
        j["objections"] = objs
        j["answered"] = [["note": "mem_1", "text": "kept quiet by my reason", "answered_by": "mem_9", "by_your_reasons": true],
                         ["note": "mem_2", "text": "answered by a paper"]]
        var sup = j["support"] as! [[String: Any]]
        sup[0]["verified"] = true
        j["support"] = sup
        let r = try decode(j)
        #expect(r.method == .retrieval)
        #expect(r.prediction?.confidence == 70)
        #expect(r.prediction?.matched == "obj_x")
        #expect(r.prediction?.beforeResults == false)
        #expect(r.outcome?.value == .failed)
        #expect(abs((r.brier ?? -1) - 0.49) < 1e-9)          // (0.70 - 0)^2
        #expect(r.objections[0].argument == "inv_1:1")
        #expect(r.objections[0].isMaterial == false)        // the server's word wins over the fallback rule
        #expect(r.objections[1].decision?.unless == "a replication with calibrated loggers")
        #expect(r.objections[1].decisions.first?.unless == "a replication with calibrated loggers")
        #expect(r.answered.map(\.byYourReasons) == [true, false])
        #expect(r.quietByYourReasons.map(\.note) == ["mem_1"])
        #expect(r.support[0].verified == true)
    }

    @Test func testRecordFromBeforeTheNewFields() throws {
        var j = try json()
        for k in ["method", "prediction", "outcome"] { j.removeValue(forKey: k) }
        var objs = j["objections"] as! [[String: Any]]
        for i in objs.indices { objs[i].removeValue(forKey: "material"); objs[i].removeValue(forKey: "argument") }
        objs[0]["strength"] = "strong"
        objs[1]["strength"] = "slight"
        j["objections"] = objs
        var sup = j["support"] as! [[String: Any]]
        sup[0].removeValue(forKey: "verified")
        j["support"] = sup
        let r = try decode(j)
        #expect(r.method == nil && r.prediction == nil && r.outcome == nil && r.brier == nil)
        #expect(r.objections[0].isMaterial == true)         // strong, not doubted
        #expect(r.objections[1].isMaterial == false)        // slight
        objs[0]["doubted"] = ["at": "2026-12-23T00:00:00+00:00", "why": "the instrument was fine"]
        j["objections"] = objs
        #expect(try decode(j).objections[0].isMaterial == false)    // doubted by the person
        #expect(r.support[0].verified == nil)
    }

    @Test func testNullsAndOddValuesNeverBreakARecord() throws {
        var j = try json()
        j["prediction"] = ["confidence": 70.0, "expected": NSNull(), "matched": NSNull(), "similarity": NSNull(),
                           "before_results": true]
        j["outcome"] = NSNull()
        j["method"] = "three-step"
        let r = try decode(j)
        #expect(r.prediction?.confidence == 70)             // 70.0 is still 70
        #expect(r.prediction?.beforeResults == true)
        #expect(r.outcome == nil && r.brier == nil)
        #expect(r.method == .unknown("three-step"))
        j["outcome"] = ["value": "maybe"]
        #expect(try decode(j).outcome?.value == .unknown("maybe"))
        #expect(try decode(j).brier == nil)                 // an unknown verdict is not scored
        j["prediction"] = NSNull()
        #expect(try decode(j).prediction == nil)
    }

    @Test func testCalibrationMatchesTheServerTotals() throws {
        var j = try json()
        func rec(_ id: String, _ pred: [String: Any]?, _ out: String?) throws -> WatchRecord {
            j["id"] = id
            j["prediction"] = pred ?? NSNull()
            j["outcome"] = out.map { ["value": $0] as [String: Any] } ?? NSNull()
            return try decode(j)
        }
        let rs = [try rec("a", ["confidence": 70, "expected": "drift", "matched": "obj_1", "before_results": true], "held"),
                  try rec("b", ["confidence": 40, "expected": "shade"], "failed"),
                  try rec("c", ["expected": "wind"], "held"),
                  try rec("d", nil, nil)]
        let c = Calibration(rs)
        #expect(c.predictions == 3)
        #expect(c.beforeResults == 1)
        #expect(c.expectedThreatGiven == 3)
        #expect(c.expectedThreatFound == 1)
        #expect(c.outcomes == 3)
        #expect(c.scored == 2)                              // c has no confidence; d has nothing
        #expect(abs((c.brier ?? -1) - 0.125) < 1e-9)        // ((0.7-1)^2 + (0.4-0)^2) / 2
        #expect(Calibration([]).brier == nil)
    }

    @Test func testNewDraftKindsRoundTripAndValidate() throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("pending-\(UUID()).json")
        defer { try? FileManager.default.removeItem(at: url) }
        let s = PendingStore(fileURL: url)
        let kinds: [PendingKind] = [
            .decide(objectionID: "obj_1", decision: .retain, why: "checked", to: nil, unless: "a calibrated replication"),
            .predict(confidence: 70, expected: "drift"), .predict(confidence: nil, expected: "drift"),
            .predict(confidence: 0, expected: nil), .stop(outcome: .held), .stop(outcome: nil),
            .reopen(ref: "mem_1", why: "a reason is not evidence"), .method(.twoStep)]
        for k in kinds { try s.add(k, watchID: "w1") }
        #expect(PendingStore(fileURL: url).actions.map(\.kind) == kinds)
        for bad: PendingKind in [.predict(confidence: nil, expected: nil), .predict(confidence: nil, expected: "  "),
                                 .predict(confidence: 101, expected: nil), .predict(confidence: -1, expected: "x"),
                                 .stop(outcome: .unknown("maybe")), .reopen(ref: "mem_1", why: " "),
                                 .method(.unknown("three-step"))] {
            #expect(throws: (any Error).self) { try PendingStore.validate(bad) }
        }
        #expect(PendingKind.predict(confidence: 70, expected: "drift").summary == "predict: 70% sure it holds, expect: drift")
        #expect(PendingKind.stop(outcome: .failed).summary == "stop watching: it failed")
    }

    @Test func testDraftsKeptByTheEarlierBuildStillLoad() throws {
        // A decision draft as the previous build wrote it: no `unless`, `to` absent or null.
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("pending-\(UUID()).json")
        defer { try? FileManager.default.removeItem(at: url) }
        let old = """
        [{"createdAt":"2026-12-20T10:00:00Z","id":"6F1C2D3E-0000-4000-8000-000000000001","kind":{"decide":{"decision":"retain","objectionID":"obj_1","why":"checked"}},"watchID":"w1"},
         {"createdAt":"2026-12-20T10:01:00Z","id":"6F1C2D3E-0000-4000-8000-000000000002","kind":{"decide":{"decision":"revise","objectionID":"obj_2","to":"new words","why":"drift"}},"watchID":"w1"},
         {"createdAt":"2026-12-20T10:02:00Z","id":"6F1C2D3E-0000-4000-8000-000000000003","kind":{"decide":{"decision":"retain","objectionID":"obj_3","to":null,"why":"ok"}},"watchID":"w1"}]
        """
        try Data(old.utf8).write(to: url)
        let s = PendingStore(fileURL: url)
        #expect(s.actions.count == 3)
        #expect(s.actions[0].kind == .decide(objectionID: "obj_1", decision: .retain, why: "checked", to: nil, unless: nil))
        #expect(s.actions[1].kind == .decide(objectionID: "obj_2", decision: .revise, why: "drift", to: "new words", unless: nil))
        #expect(s.actions[2].kind == .decide(objectionID: "obj_3", decision: .retain, why: "ok", to: nil, unless: nil))
    }

    func body(_ r: URLRequest?) throws -> [String: Any] {
        let data = try #require(r?.httpBody)
        return try JSONSerialization.jsonObject(with: data) as! [String: Any]
    }

    @Test func testEachDraftBecomesTheRouteTheServerServes() throws {
        let c = try APIClient(baseURL: URL(string: "https://example.test")!, token: "t")
        func req(_ k: PendingKind, _ w: String? = "w1") throws -> URLRequest? { try c.request(for: PendingAction(watchID: w, kind: k)) }

        let p = try req(.predict(confidence: 70, expected: "  the loggers drift "))
        #expect(p?.httpMethod == "POST")
        #expect(p?.url?.absoluteString == "https://example.test/v1/mayank/watches/w1/prediction")
        let raw = String(data: try #require(p?.httpBody), encoding: .utf8) ?? ""
        #expect(raw.contains("\"confidence\":70") && !raw.contains("70.0"))     // the server accepts only a whole number
        #expect(try body(p)["expected"] as? String == "the loggers drift")
        #expect(try body(req(.predict(confidence: nil, expected: "x")))["confidence"] == nil)   // left out, not null

        #expect(try body(req(.stop(outcome: .held))) as NSDictionary == ["outcome": "held"])
        #expect(try body(req(.stop(outcome: nil))).isEmpty)
        #expect(try req(.stop(outcome: nil))?.url?.path == "/v1/mayank/watches/w1/stop")

        let keep = try body(req(.decide(objectionID: "obj_1", decision: .retain, why: "ok", to: "ignored", unless: "  ")))
        #expect(keep as NSDictionary == ["decision": "retain", "why": "ok"])
        let rev = try body(req(.decide(objectionID: "obj_1", decision: .revise, why: "drift", to: "new", unless: "a replication")))
        #expect(rev as NSDictionary == ["decision": "revise", "why": "drift", "to": "new", "unless": "a replication"])

        #expect(try body(req(.method(.twoStep))) as NSDictionary == ["method": "two-step"])
        #expect(try body(req(.reopen(ref: "mem_1", why: "should stand"))) as NSDictionary == ["why": "should stand"])
        #expect(try body(req(.assumption(assumptionID: "a1", action: "confirm", text: nil))) as NSDictionary == ["action": "confirm"])
        #expect(try req(.addAssumption(text: "x"))?.url?.path == "/v1/mayank/watches/w1/assumptions")

        #expect(try req(.note(text: "hi"), nil) == nil)     // no route in mayank/1: a note stays a draft
        #expect(throws: (any Error).self) { try req(.predict(confidence: 1, expected: nil), nil) }
    }

    @Test func testAnIDCannotChangeTheRoute() throws {
        let c = try APIClient(baseURL: URL(string: "https://example.test")!, token: "t")
        let r = try c.request(for: PendingAction(watchID: "w1", kind: .reopen(ref: "mem/../x?y#z", why: "w")))
        let u = try #require(r?.url)
        #expect(u.query == nil && u.fragment == nil)
        #expect(u.absoluteString == "https://example.test/v1/mayank/watches/w1/alerts/mem%2F%2E%2E%2Fx%3Fy%23z/reopen")
        // On the wire the id is one segment (Foundation's `pathComponents` decodes before splitting, so it is not used)
        let raw = try #require(URLComponents(url: u, resolvingAgainstBaseURL: false)).percentEncodedPath.split(separator: "/")
        #expect(raw.count == 7)
        #expect(raw[5].removingPercentEncoding == "mem/../x?y#z")
        let dots = try #require(try c.request(for: PendingAction(watchID: "..", kind: .method(.retrieval)))?.url)
        #expect(dots.absoluteString == "https://example.test/v1/mayank/watches/%2E%2E/method")
        #expect(APIClient.segment("obj_331947156a44") == "obj_331947156a44")      // real ids pass through
        #expect(APIClient.segment("é %") == "%C3%A9%20%25")                       // UTF-8 bytes, "%" itself too
        let sub = try APIClient(baseURL: URL(string: "https://example.test/alter/")!, token: "t")
        #expect(try sub.request("GET", "watches/w1").url?.absoluteString == "https://example.test/alter/v1/mayank/watches/w1")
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
