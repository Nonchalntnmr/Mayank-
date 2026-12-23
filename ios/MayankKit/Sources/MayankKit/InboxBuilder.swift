import Foundation

public struct InboxItem: Hashable, Identifiable, Sendable {
    public var watchID: String
    public var hypothesis: String
    public var objection: Objection
    public var id: String { watchID + "/" + objection.id }
}

public enum InboxBuilder {
    /// NOW: open and reopened objections across records, strongest first.
    /// Ties: reopened before open, then the order the records and objections arrive in.
    public static func now(_ records: [WatchRecord]) -> [InboxItem] {
        var items: [(Int, InboxItem)] = []
        for r in records {
            for o in r.objections where o.state.isLive {
                items.append((items.count, InboxItem(watchID: r.id, hypothesis: r.hypothesis, objection: o)))
            }
        }
        return items.sorted { a, b in
            let (sa, sb) = (a.1.objection.strength.rank, b.1.objection.strength.rank)
            if sa != sb { return sa > sb }
            let (ra, rb) = (a.1.objection.state == .reopened, b.1.objection.state == .reopened)
            if ra != rb { return ra }
            return a.0 < b.0
        }.map(\.1)
    }
}
