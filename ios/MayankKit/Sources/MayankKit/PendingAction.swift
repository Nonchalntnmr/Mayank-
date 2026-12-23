import Foundation

public enum PendingKind: Codable, Hashable, Sendable {
    case assumption(assumptionID: String, action: String, text: String?)
    case addAssumption(text: String)
    case decide(objectionID: String, decision: DecisionKind, why: String, to: String?)
    case note(text: String)

    public var summary: String {
        switch self {
        case .assumption(let id, let action, let text):
            return "\(action) assumption \(id)" + (text.map { ": \($0)" } ?? "")
        case .addAssumption(let t): return "add assumption: \(t)"
        case .decide(let o, let d, let why, let to):
            return "\(d.raw) \(o): \(why)" + (to.map { " -> \($0)" } ?? "")
        case .note(let t): return "note: \(t)"
        }
    }
}

public enum PendingError: Error, Equatable, LocalizedError {
    case reasonRequired, newWordingRequired, correctionTextRequired, textRequired, unknownDecision
    public var errorDescription: String? {
        switch self {
        case .reasonRequired: "Reasons are required."
        case .newWordingRequired: "A revision needs the new wording."
        case .correctionTextRequired: "A correction needs the corrected words."
        case .textRequired: "Text is required."
        case .unknownDecision: "Choose retain or revise."
        }
    }
}

/// A draft kept on this phone only. Never sent anywhere in this version.
public struct PendingAction: Codable, Hashable, Sendable, Identifiable {
    public static let label = "not sent: no secure connection yet"
    public var id: UUID
    public var createdAt: Date
    public var watchID: String?
    public var kind: PendingKind

    public init(id: UUID = UUID(), createdAt: Date = Date(), watchID: String?, kind: PendingKind) {
        self.id = id; self.createdAt = createdAt; self.watchID = watchID; self.kind = kind
    }
}

/// Drafts persisted as JSON in a file.
public final class PendingStore {
    public let fileURL: URL
    public private(set) var actions: [PendingAction]

    public static func defaultURL() -> URL {
        let dir = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        return dir.appendingPathComponent("mayank-pending.json")
    }

    public init(fileURL: URL) {
        self.fileURL = fileURL
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        if let data = try? Data(contentsOf: fileURL),
           let list = try? dec.decode([PendingAction].self, from: data) {
            actions = list
        } else {
            actions = []
        }
    }

    @discardableResult
    public func add(_ kind: PendingKind, watchID: String?) throws -> PendingAction {
        try Self.validate(kind)
        let a = PendingAction(watchID: watchID, kind: kind)
        actions.append(a)
        try save()
        return a
    }

    public func remove(id: UUID) throws {
        actions.removeAll { $0.id == id }
        try save()
    }

    public static func validate(_ kind: PendingKind) throws {
        func blank(_ s: String?) -> Bool { (s ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
        switch kind {
        case .assumption(_, let action, let text):
            if action == "correct" && blank(text) { throw PendingError.correctionTextRequired }
        case .addAssumption(let t), .note(let t):
            if blank(t) { throw PendingError.textRequired }
        case .decide(_, let d, let why, let to):
            if blank(why) { throw PendingError.reasonRequired }
            switch d {
            case .revise: if blank(to) { throw PendingError.newWordingRequired }
            case .retain: break
            case .unknown: throw PendingError.unknownDecision
            }
        }
    }

    private func save() throws {
        let enc = JSONEncoder()
        enc.dateEncodingStrategy = .iso8601
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        try enc.encode(actions).write(to: fileURL, options: .atomic)
    }
}
