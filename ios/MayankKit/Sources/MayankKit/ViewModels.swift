import Foundation
import Combine

@MainActor
public final class AppModel: ObservableObject {
    @Published public private(set) var records: [WatchRecord] = []
    @Published public private(set) var connection: ConnectionState = .sampleData
    @Published public private(set) var pending: [PendingAction] = []
    @Published public var lastError: String?

    public let store: PendingStore

    public init(store: PendingStore = PendingStore(fileURL: PendingStore.defaultURL())) {
        self.store = store
        self.pending = store.actions
        loadSample()
    }

    public var inbox: [InboxItem] { InboxBuilder.now(records) }

    public func record(id: String) -> WatchRecord? { records.first { $0.id == id } }

    public func loadSample() {
        do {
            records = try Snapshot.bundledSample().records
            connection = .sampleData
        } catch { lastError = error.localizedDescription }
    }

    public func importSnapshot(data: Data, date: Date = Date()) {
        do {
            records = try Snapshot.parse(data).records
            connection = .snapshot(date)
            lastError = nil
        } catch { lastError = error.localizedDescription }
    }

    public func importSnapshot(fileURL: URL) {
        let scoped = fileURL.startAccessingSecurityScopedResource()
        defer { if scoped { fileURL.stopAccessingSecurityScopedResource() } }
        do {
            let (snap, date) = try Snapshot.load(fileURL: fileURL)
            records = snap.records
            connection = .snapshot(date)
            lastError = nil
        } catch { lastError = error.localizedDescription }
    }

    /// Keeps a draft on this phone. Returns false (and sets lastError) when it is invalid.
    @discardableResult
    public func draft(_ kind: PendingKind, watchID: String?) -> Bool {
        do {
            try store.add(kind, watchID: watchID)
            pending = store.actions
            lastError = nil
            return true
        } catch {
            lastError = error.localizedDescription
            return false
        }
    }

    public func discard(_ id: UUID) {
        try? store.remove(id: id)
        pending = store.actions
    }

    public func drafts(forAssumption aid: String, watchID: String) -> [PendingAction] {
        pending.filter {
            if $0.watchID == watchID, case .assumption(let a, _, _) = $0.kind { return a == aid }
            return false
        }
    }
}
