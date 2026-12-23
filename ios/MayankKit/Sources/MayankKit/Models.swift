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

    enum CodingKeys: String, CodingKey {
        case id, origin, state, note, text, source, file, sha256, why, type, strength, target, assumption
        case assumptionStatus = "assumption_status"
        case decision, decisions, feedback, addressed, doubted, edited
        case clearedByEdit = "cleared_by_edit"
        case reopened, at
    }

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
    }
}

public struct Answered: Codable, Hashable, Sendable {
    public var note: String?
    public var text: String?
    public var why: String?
    public var answeredBy: String?
    public var origin: String?
    public var at: String?
    enum CodingKeys: String, CodingKey {
        case note, text, why, origin, at
        case answeredBy = "answered_by"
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

    enum CodingKeys: String, CodingKey {
        case contract, id, created, hypothesis, versions, stopped, provider, model, assumptions
        case assumptionsUnknown = "assumptions_unknown"
        case objections, answered, support, test, history
        case assumptionLog = "assumption_log"
        case counts, checked, calls
        case costUSD = "cost_usd"
    }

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
    }
}
