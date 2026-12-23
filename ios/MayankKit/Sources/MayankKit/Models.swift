import Foundation

/// Contract version this build understands.
public let mayankContract = "mayank/1"

// MARK: - Lenient enums (unknown values decode to .unknown)

public protocol LenientEnum: Codable, Hashable, Sendable {
    init(raw: String)
    var raw: String { get }
}

public extension LenientEnum {
    init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        self.init(raw: try c.decode(String.self))
    }
    func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        try c.encode(raw)
    }
}

public enum AssumptionStatus: LenientEnum {
    case proposed, confirmed, corrected, dropped, added, unknown(String)
    public init(raw: String) {
        switch raw {
        case "proposed": self = .proposed
        case "confirmed": self = .confirmed
        case "corrected": self = .corrected
        case "dropped": self = .dropped
        case "added": self = .added
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .proposed: "proposed"
        case .confirmed: "confirmed"
        case .corrected: "corrected"
        case .dropped: "dropped"
        case .added: "added"
        case .unknown(let s): s
        }
    }
}

public enum ObjectionState: LenientEnum {
    case open, resolved, reopened, unknown(String)
    public init(raw: String) {
        switch raw {
        case "open": self = .open
        case "resolved": self = .resolved
        case "reopened": self = .reopened
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .open: "open"
        case .resolved: "resolved"
        case .reopened: "reopened"
        case .unknown(let s): s
        }
    }
    public var isLive: Bool { self == .open || self == .reopened }
}

public enum Strength: LenientEnum {
    case slight, moderate, strong, unknown(String)
    public init(raw: String) {
        switch raw {
        case "slight": self = .slight
        case "moderate": self = .moderate
        case "strong": self = .strong
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .slight: "slight"
        case .moderate: "moderate"
        case .strong: "strong"
        case .unknown(let s): s
        }
    }
    /// Sort weight; unknown values rank lowest.
    public var rank: Int {
        switch self {
        case .strong: 3
        case .moderate: 2
        case .slight: 1
        case .unknown: 0
        }
    }
}

public enum DecisionKind: LenientEnum {
    case retain, revise, unknown(String)
    public init(raw: String) {
        switch raw {
        case "retain": self = .retain
        case "revise": self = .revise
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .retain: "retain"
        case .revise: "revise"
        case .unknown(let s): s
        }
    }
}

/// How a watch checks each new note: `retrieval` (the default since #256: one call with the kept notes nearest it)
/// or `two-step` (detect a threat, then look for an answer among the kept notes).
public enum WatchMethod: LenientEnum {
    case retrieval, twoStep, unknown(String)
    public init(raw: String) {
        switch raw {
        case "retrieval": self = .retrieval
        case "two-step": self = .twoStep
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .retrieval: "retrieval"
        case .twoStep: "two-step"
        case .unknown(let s): s
        }
    }
    public var plain: String {
        switch self {
        case .retrieval: "one call with the kept notes nearest each new note"
        case .twoStep: "two steps: find a threat, then look for an answer among the kept notes"
        case .unknown(let s): s
        }
    }
}

/// The person's own verdict when they stopped watching: what their earlier prediction is scored against.
public enum OutcomeValue: LenientEnum {
    case held, failed, unknown(String)
    public init(raw: String) {
        switch raw {
        case "held": self = .held
        case "failed": self = .failed
        default: self = .unknown(raw)
        }
    }
    public var raw: String {
        switch self {
        case .held: "held"
        case .failed: "failed"
        case .unknown(let s): s
        }
    }
}

// MARK: - Loose JSON for fields whose shape the contract leaves open

public enum JSONValue: Codable, Hashable, Sendable {
    case null, bool(Bool), number(Double), string(String), array([JSONValue]), object([String: JSONValue])
    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let v = try? c.decode(Bool.self) { self = .bool(v) }
        else if let v = try? c.decode(Double.self) { self = .number(v) }
        else if let v = try? c.decode(String.self) { self = .string(v) }
        else if let v = try? c.decode([JSONValue].self) { self = .array(v) }
        else { self = .object(try c.decode([String: JSONValue].self)) }
    }
    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .null: try c.encodeNil()
        case .bool(let v): try c.encode(v)
        case .number(let v): try c.encode(v)
        case .string(let v): try c.encode(v)
        case .array(let v): try c.encode(v)
        case .object(let v): try c.encode(v)
        }
    }
    /// Python's truth test, which is how the server reads these fields: null, false, 0, "", [] and {} are false.
    public var truthy: Bool {
        switch self {
        case .null: false
        case .bool(let v): v
        case .number(let v): v != 0
        case .string(let v): !v.isEmpty
        case .array(let v): !v.isEmpty
        case .object(let v): !v.isEmpty
        }
    }
}

// MARK: - Records

public struct Version: Codable, Hashable, Sendable {
    public var wording: String
    public var at: String?
    public var why: String?
}

public struct Assumption: Codable, Hashable, Sendable, Identifiable {
    public var id: String
    public var text: String
    public var status: AssumptionStatus
    public var was: String?
}

public struct Decision: Codable, Hashable, Sendable {
    public var decision: DecisionKind
    public var why: String?
    public var at: String?
    public var to: String?
    /// What would change the person's mind, in their words. Later notes are checked against it.
    public var unless: String?
}

public struct Objection: Codable, Hashable, Sendable, Identifiable {
    public var id: String
    public var origin: String?
    public var state: ObjectionState
    public var note: String?
    public var text: String
    public var source: String?
    public var file: String?
    public var sha256: String?
    public var why: String?
    public var type: String?
    public var strength: Strength
    public var target: String?
    public var assumption: String?
    public var assumptionStatus: AssumptionStatus?
    public var decision: Decision?
    public var decisions: [Decision]
    public var feedback: JSONValue?
    public var addressed: JSONValue?
    public var doubted: JSONValue?
    public var edited: JSONValue?
    public var clearedByEdit: JSONValue?
    public var reopened: JSONValue?
    public var at: String?
    /// Which argument of the last test this objection belongs to (threats that make the same argument share one).
    public var argument: String?
    /// As the server sent it; read `isMaterial`, which also covers a record from before the field existed.
    public var material: Bool?

    enum CodingKeys: String, CodingKey {
        case id, origin, state, note, text, source, file, sha256, why, type, strength, target, assumption
        case assumptionStatus = "assumption_status"
        case decision, decisions, feedback, addressed, doubted, edited
        case clearedByEdit = "cleared_by_edit"
        case reopened, at, argument, material
    }

    /// Whether it could change the conclusion: not slight, and not doubted by the person. The server's rule, applied
    /// here when an older record has no `material` field.
    public var isMaterial: Bool { material ?? (strength != .slight && !(doubted?.truthy ?? false)) }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        origin = try c.decodeIfPresent(String.self, forKey: .origin)
        state = try c.decode(ObjectionState.self, forKey: .state)
        note = try c.decodeIfPresent(String.self, forKey: .note)
        text = try c.decode(String.self, forKey: .text)
        source = try c.decodeIfPresent(String.self, forKey: .source)
        file = try c.decodeIfPresent(String.self, forKey: .file)
        sha256 = try c.decodeIfPresent(String.self, forKey: .sha256)
        why = try c.decodeIfPresent(String.self, forKey: .why)
        type = try c.decodeIfPresent(String.self, forKey: .type)
        strength = try c.decodeIfPresent(Strength.self, forKey: .strength) ?? .unknown("")
        target = try c.decodeIfPresent(String.self, forKey: .target)
        assumption = try c.decodeIfPresent(String.self, forKey: .assumption)
        assumptionStatus = try c.decodeIfPresent(AssumptionStatus.self, forKey: .assumptionStatus)
        decision = try c.decodeIfPresent(Decision.self, forKey: .decision)
        decisions = try c.decodeIfPresent([Decision].self, forKey: .decisions) ?? []
        feedback = try c.decodeIfPresent(JSONValue.self, forKey: .feedback)
        addressed = try c.decodeIfPresent(JSONValue.self, forKey: .addressed)
        doubted = try c.decodeIfPresent(JSONValue.self, forKey: .doubted)
        edited = try c.decodeIfPresent(JSONValue.self, forKey: .edited)
        clearedByEdit = try c.decodeIfPresent(JSONValue.self, forKey: .clearedByEdit)
        reopened = try c.decodeIfPresent(JSONValue.self, forKey: .reopened)
        at = try c.decodeIfPresent(String.self, forKey: .at)
        argument = try c.decodeIfPresent(String.self, forKey: .argument)
        material = try c.decodeIfPresent(Bool.self, forKey: .material)
    }
}

public struct Answered: Codable, Hashable, Sendable {
    public var note: String?
    public var text: String?
    public var why: String?
    public var answeredBy: String?
    public var origin: String?
    public var at: String?
    /// The threat was kept quiet only by the person's own earlier reasons. A reason is not evidence, so every
    /// interface shows these instead of hiding them, and the person can open one again.
    public var byYourReasons: Bool
    enum CodingKeys: String, CodingKey {
        case note, text, why, origin, at
        case answeredBy = "answered_by"
        case byYourReasons = "by_your_reasons"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        note = try c.decodeIfPresent(String.self, forKey: .note)
        text = try c.decodeIfPresent(String.self, forKey: .text)
        why = try c.decodeIfPresent(String.self, forKey: .why)
        answeredBy = try c.decodeIfPresent(String.self, forKey: .answeredBy)
        origin = try c.decodeIfPresent(String.self, forKey: .origin)
        at = try c.decodeIfPresent(String.self, forKey: .at)
        byYourReasons = try c.decodeIfPresent(Bool.self, forKey: .byYourReasons) ?? false
    }
}

public struct Support: Codable, Hashable, Sendable {
    public var note: String?
    public var text: String
    public var source: String?
    public var origin: String?
    public var sha256: String?
    public var why: String?
    public var target: String?
    public var assumption: String?
    /// A second read confirmed the support; absent in records from before the field existed.
    public var verified: Bool?
}

/// What the person expected: how sure they were that the hypothesis holds (0 to 100) and the threat they expected
/// most, matched against the objections found. MAYANK measuring the person, not itself.
public struct Prediction: Codable, Hashable, Sendable {
    public var at: String?
    public var confidence: Int?
    public var expected: String?
    /// The objection the expected threat matched, if any: the person saw the main threat coming.
    public var matched: String?
    public var similarity: Double?
    /// Given before any result was shown. Phone and web both record theirs as after results.
    public var beforeResults: Bool
    enum CodingKeys: String, CodingKey {
        case at, confidence, expected, matched, similarity
        case beforeResults = "before_results"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        at = try c.decodeIfPresent(String.self, forKey: .at)
        if let n = try? c.decodeIfPresent(Int.self, forKey: .confidence) {
            confidence = n
        } else if let x = try? c.decodeIfPresent(Double.self, forKey: .confidence), x.isFinite {
            confidence = Int(x.rounded())    // 70.0 is still 70: a number written as a float never breaks a record
        } else {
            confidence = nil
        }
        expected = try c.decodeIfPresent(String.self, forKey: .expected)
        matched = try c.decodeIfPresent(String.self, forKey: .matched)
        similarity = try? c.decodeIfPresent(Double.self, forKey: .similarity)
        beforeResults = (try? c.decodeIfPresent(Bool.self, forKey: .beforeResults)) ?? false
    }
}

public struct Outcome: Codable, Hashable, Sendable {
    public var value: OutcomeValue
    public var at: String?
}

public struct TestSummary: Codable, Hashable, Sendable {
    public var id: String?
    public var at: String?
    public var calls: Int?
    public var costUSD: Double?
    public var considered: Int?
    public var notes: Int?
    public var unread: [JSONValue]
    public var unjudged: Int?
    public var unverified: Int?
    public var uncovered: [JSONValue]
    enum CodingKeys: String, CodingKey {
        case id, at, calls, considered, notes, unread, unjudged, unverified, uncovered
        case costUSD = "cost_usd"
    }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = try c.decodeIfPresent(String.self, forKey: .id)
        at = try c.decodeIfPresent(String.self, forKey: .at)
        calls = try c.decodeIfPresent(Int.self, forKey: .calls)
        costUSD = try c.decodeIfPresent(Double.self, forKey: .costUSD)
        considered = try c.decodeIfPresent(Int.self, forKey: .considered)
        notes = try c.decodeIfPresent(Int.self, forKey: .notes)
        unread = try c.decodeIfPresent([JSONValue].self, forKey: .unread) ?? []
        unjudged = try c.decodeIfPresent(Int.self, forKey: .unjudged)
        unverified = try c.decodeIfPresent(Int.self, forKey: .unverified)
        uncovered = try c.decodeIfPresent([JSONValue].self, forKey: .uncovered) ?? []
    }
}

public struct HistoryEntry: Codable, Hashable, Sendable {
    public var at: String?
    public var decision: DecisionKind
    public var objection: String?
    public var alert: String?
    public var alertText: String?
    public var why: String?
    public var hypothesis: String?
    public var to: String?
    enum CodingKeys: String, CodingKey {
        case at, decision, objection, alert, why, hypothesis, to
        case alertText = "alert_text"
    }
}

public struct AssumptionLogEntry: Codable, Hashable, Sendable {
    public var at: String?
    public var assumption: String?
    public var action: String
    public var text: String?
}

public struct Counts: Codable, Hashable, Sendable {
    public var open: Int
    public var resolved: Int
    public var reopened: Int
    public var support: Int
    public var answered: Int
    public var assumptions: [String: Int]
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        open = try c.decodeIfPresent(Int.self, forKey: .open) ?? 0
        resolved = try c.decodeIfPresent(Int.self, forKey: .resolved) ?? 0
        reopened = try c.decodeIfPresent(Int.self, forKey: .reopened) ?? 0
        support = try c.decodeIfPresent(Int.self, forKey: .support) ?? 0
        answered = try c.decodeIfPresent(Int.self, forKey: .answered) ?? 0
        assumptions = try c.decodeIfPresent([String: Int].self, forKey: .assumptions) ?? [:]
    }
}

public struct WatchRecord: Codable, Hashable, Sendable, Identifiable {
    public var contract: String
    public var id: String
    public var created: String?
    public var hypothesis: String
    public var versions: [Version]
    public var stopped: Bool
    public var provider: String?
    public var model: String?
    public var assumptions: [Assumption]
    public var assumptionsUnknown: Bool
    public var objections: [Objection]
    public var answered: [Answered]
    public var support: [Support]
    public var test: TestSummary?
    public var history: [HistoryEntry]
    public var assumptionLog: [AssumptionLogEntry]
    public var counts: Counts?
    public var checked: Int?
    public var calls: Int?
    public var costUSD: Double?
    /// Absent in records from before the field existed; the server read those as `two-step`.
    public var method: WatchMethod?
    public var prediction: Prediction?
    public var outcome: Outcome?

    enum CodingKeys: String, CodingKey {
        case contract, id, created, hypothesis, versions, stopped, provider, model, assumptions
        case assumptionsUnknown = "assumptions_unknown"
        case objections, answered, support, test, history
        case assumptionLog = "assumption_log"
        case counts, checked, calls
        case costUSD = "cost_usd"
        case method, prediction, outcome
    }

    /// The squared error of the person's stated confidence against their own verdict (a Brier score for one
    /// hypothesis), as the server scores it. Nil until both exist. 0 is perfect; always saying 50 scores 0.25.
    public var brier: Double? {
        guard let c = prediction?.confidence, let o = outcome?.value else { return nil }
        let hit: Double
        switch o {
        case .held: hit = 1
        case .failed: hit = 0
        case .unknown: return nil
        }
        let d = Double(c) / 100 - hit
        return d * d
    }

    /// Threats kept quiet only by the person's own earlier reasons, never hidden (see `Answered.byYourReasons`).
    public var quietByYourReasons: [Answered] { answered.filter(\.byYourReasons) }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        contract = try c.decode(String.self, forKey: .contract)
        id = try c.decode(String.self, forKey: .id)
        created = try c.decodeIfPresent(String.self, forKey: .created)
        hypothesis = try c.decode(String.self, forKey: .hypothesis)
        versions = try c.decodeIfPresent([Version].self, forKey: .versions) ?? []
        stopped = try c.decodeIfPresent(Bool.self, forKey: .stopped) ?? false
        provider = try c.decodeIfPresent(String.self, forKey: .provider)
        model = try c.decodeIfPresent(String.self, forKey: .model)
        assumptions = try c.decodeIfPresent([Assumption].self, forKey: .assumptions) ?? []
        assumptionsUnknown = try c.decodeIfPresent(Bool.self, forKey: .assumptionsUnknown) ?? false
        objections = try c.decodeIfPresent([Objection].self, forKey: .objections) ?? []
        answered = try c.decodeIfPresent([Answered].self, forKey: .answered) ?? []
        support = try c.decodeIfPresent([Support].self, forKey: .support) ?? []
        test = try c.decodeIfPresent(TestSummary.self, forKey: .test)
        history = try c.decodeIfPresent([HistoryEntry].self, forKey: .history) ?? []
        assumptionLog = try c.decodeIfPresent([AssumptionLogEntry].self, forKey: .assumptionLog) ?? []
        counts = try c.decodeIfPresent(Counts.self, forKey: .counts)
        checked = try c.decodeIfPresent(Int.self, forKey: .checked)
        calls = try c.decodeIfPresent(Int.self, forKey: .calls)
        costUSD = try c.decodeIfPresent(Double.self, forKey: .costUSD)
        method = try c.decodeIfPresent(WatchMethod.self, forKey: .method)
        prediction = try c.decodeIfPresent(Prediction.self, forKey: .prediction)
        outcome = try c.decodeIfPresent(Outcome.self, forKey: .outcome)
    }
}

/// The person measured alone, across records: what the server's watch report totals, from the same fields.
public struct Calibration: Hashable, Sendable {
    public var predictions: Int
    public var beforeResults: Int
    public var expectedThreatGiven: Int
    public var expectedThreatFound: Int
    public var outcomes: Int
    public var scored: Int
    /// Mean Brier score over the records with both a confidence and a verdict; nil when there are none.
    public var brier: Double?

    public init(_ records: [WatchRecord]) {
        let preds = records.compactMap(\.prediction)
        predictions = preds.count
        beforeResults = preds.filter(\.beforeResults).count
        expectedThreatGiven = preds.filter { ($0.expected ?? "").isEmpty == false }.count
        expectedThreatFound = preds.filter { $0.matched != nil }.count
        outcomes = records.filter { $0.outcome != nil }.count
        let scores = records.compactMap(\.brier)
        scored = scores.count
        brier = scores.isEmpty ? nil : scores.reduce(0, +) / Double(scores.count)
    }
}
