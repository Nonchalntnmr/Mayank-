import Foundation

public enum SnapshotError: Error, Equatable, LocalizedError {
    case notJSON
    case noRecords
    case unsupportedContract(String)
    case missingSample

    public var errorDescription: String? {
        switch self {
        case .notJSON: "The file is not a MAYANK record or snapshot."
        case .noRecords: "The snapshot holds no records."
        case .unsupportedContract(let c): "This build reads \(mayankContract); the file says \(c)."
        case .missingSample: "The bundled sample data is missing."
        }
    }
}

/// One or more mayank/1 records. Read-only.
public struct Snapshot: Equatable, Sendable {
    public var records: [WatchRecord]
    public init(records: [WatchRecord]) { self.records = records }

    private struct Envelope: Decodable {
        var contract: String
        var records: [WatchRecord]
    }
    private struct Probe: Decodable { var contract: String? }

    /// Accepts `{"contract":"mayank/1","records":[...]}` or a single record.
    public static func parse(_ data: Data) throws -> Snapshot {
        let dec = JSONDecoder()
        guard let probe = try? dec.decode(Probe.self, from: data) else { throw SnapshotError.notJSON }
        guard let contract = probe.contract else { throw SnapshotError.notJSON }
        guard contract == mayankContract else { throw SnapshotError.unsupportedContract(contract) }
        let records: [WatchRecord]
        if let env = try? dec.decode(Envelope.self, from: data) {
            records = env.records
        } else if let one = try? dec.decode(WatchRecord.self, from: data) {
            records = [one]
        } else {
            throw SnapshotError.notJSON
        }
        for r in records where r.contract != mayankContract {
            throw SnapshotError.unsupportedContract(r.contract)
        }
        guard !records.isEmpty else { throw SnapshotError.noRecords }
        return Snapshot(records: records)
    }

    /// The synthetic sample bundled with the library.
    public static func bundledSample() throws -> Snapshot {
        guard let url = Bundle.module.url(forResource: "mayank-v1-sample", withExtension: "json") else {
            throw SnapshotError.missingSample
        }
        return try parse(Data(contentsOf: url))
    }

    public static func load(fileURL: URL) throws -> (Snapshot, Date) {
        let data = try Data(contentsOf: fileURL)
        let date = (try? fileURL.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? Date()
        return (try parse(data), date)
    }
}
