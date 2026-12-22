import Foundation

/// Where the data on screen came from. There is deliberately no live case:
/// a live connection needs per-device pairing over TLS, which does not exist yet.
public enum ConnectionState: Equatable, Sendable {
    case sampleData
    case snapshot(Date)
    case liveDisabled(reason: String)

    public static let liveOffReason =
        "Live connection is off. The MAYANK server listens on 127.0.0.1 only, and there is no secure pairing "
        + "(a per-device token over TLS) yet. Exposing the local API to the network is not allowed."

    public static var defaultLiveOff: ConnectionState { .liveDisabled(reason: liveOffReason) }

    public var isLive: Bool { false }

    public var banner: String {
        switch self {
        case .sampleData: "Sample data"
        case .snapshot(let d): "Imported snapshot from \(Self.dayFormatter.string(from: d))"
        case .liveDisabled: "Live connection off"
        }
    }

    private static let dayFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateStyle = .medium
        f.timeStyle = .none
        return f
    }()
}
