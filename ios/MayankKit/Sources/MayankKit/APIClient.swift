import Foundation

public enum APIClientError: Error, Equatable {
    case insecureBaseURL
    case badStatus(Int)
    case unauthorized, notFound, noModelAvailable, unprocessable(String)
}

/// Written against docs/MAYANK_API_V1.md for a later version with secure pairing.
/// Not reachable from the UI in this version. Refuses any base URL that is not https.
public struct APIClient: Sendable {
    public let baseURL: URL
    private let token: String
    private let session: URLSession

    public init(baseURL: URL, token: String, session: URLSession = .shared) throws {
        guard baseURL.scheme?.lowercased() == "https", baseURL.host != nil else {
            throw APIClientError.insecureBaseURL
        }
        self.baseURL = baseURL
        self.token = token
        self.session = session
    }

    func request(_ method: String, _ path: String) throws -> URLRequest {
        try request(method, path, body: Optional<[String: String]>.none)
    }

    func request<B: Encodable>(_ method: String, _ path: String, body: B?) throws -> URLRequest {
        // `path` arrives with each id already encoded by `segment`. appendingPathComponent would encode the "%" again
        // (an id would reach the server as different words) and would let a "/" in an id add path segments.
        guard var comps = URLComponents(url: baseURL, resolvingAgainstBaseURL: false) else {
            throw APIClientError.insecureBaseURL
        }
        let base = comps.percentEncodedPath.hasSuffix("/") ? String(comps.percentEncodedPath.dropLast()) : comps.percentEncodedPath
        comps.percentEncodedPath = base + "/v1/mayank/" + path
        guard let url = comps.url else { throw APIClientError.unprocessable("not a usable address: \(path)") }
        var req = URLRequest(url: url)
        req.httpMethod = method
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONEncoder().encode(body)
        }
        return req
    }

    /// The request a draft becomes once there is a secure connection: the same route and body the web page sends.
    /// Nil for a captured note, which has no route in mayank/1 (it stays a draft on the phone).
    public func request(for action: PendingAction) throws -> URLRequest? {
        guard let w = action.watchID.map(Self.segment) else {
            if case .note = action.kind { return nil }
            throw APIClientError.unprocessable("this draft names no hypothesis")
        }
        switch action.kind {
        case .note:
            return nil
        case .assumption(let aid, let act, let text):
            return try request("POST", "watches/\(w)/assumptions/\(Self.segment(aid))", body: AssumptionBody(action: act, text: text))
        case .addAssumption(let text):
            return try request("POST", "watches/\(w)/assumptions", body: ["text": text])
        case .decide(let ref, let d, let why, let to, let unless):
            return try request("POST", "watches/\(w)/alerts/\(Self.segment(ref))/decision",
                               body: DecideBody(decision: d.raw, why: why, to: d == .revise ? to : nil, unless: Self.nonBlank(unless)))
        case .predict(let c, let e):
            return try request("POST", "watches/\(w)/prediction", body: PredictBody(confidence: c, expected: Self.nonBlank(e)))
        case .stop(let o):
            return try request("POST", "watches/\(w)/stop", body: StopBody(outcome: o?.raw))
        case .reopen(let ref, let why):
            return try request("POST", "watches/\(w)/alerts/\(Self.segment(ref))/reopen", body: ["why": why])
        case .method(let m):
            return try request("POST", "watches/\(w)/method", body: ["method": m.raw])
        }
    }

    // Bodies with optional fields: a nil is left out, never sent as null, as the web page does.
    struct AssumptionBody: Encodable { let action: String; let text: String? }
    struct DecideBody: Encodable { let decision: String; let why: String; let to: String?; let unless: String? }
    struct PredictBody: Encodable { let confidence: Int?; let expected: String? }   // an Int, never 70.0: the server checks
    struct StopBody: Encodable { let outcome: String? }

    static func nonBlank(_ s: String?) -> String? {
        guard let t = s?.trimmingCharacters(in: .whitespacesAndNewlines), !t.isEmpty else { return nil }
        return t
    }

    /// One path segment: every byte outside letters, digits, "-", "_" and "~" is percent-encoded, so an id can never
    /// add a "/", "?" or "#" to the route, nor be a "." or ".." that a client could resolve away (the server decodes
    /// it back). Total by construction: URLComponents crashes on a path that is not correctly encoded.
    static func segment(_ s: String) -> String {
        s.utf8.map { b in
            switch b {
            case UInt8(ascii: "a")...UInt8(ascii: "z"), UInt8(ascii: "A")...UInt8(ascii: "Z"),
                 UInt8(ascii: "0")...UInt8(ascii: "9"), UInt8(ascii: "-"), UInt8(ascii: "_"), UInt8(ascii: "~"):
                return String(UnicodeScalar(b))
            default:
                return String(format: "%%%02X", b)
            }
        }.joined()
    }

    private func send(_ req: URLRequest) async throws -> Data {
        let (data, resp) = try await session.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        switch code {
        case 200..<300: return data
        case 401: throw APIClientError.unauthorized
        case 404: throw APIClientError.notFound
        case 409: throw APIClientError.noModelAvailable
        case 422: throw APIClientError.unprocessable(String(data: data, encoding: .utf8) ?? "")
        default: throw APIClientError.badStatus(code)
        }
    }

    public func record(watchID: String) async throws -> WatchRecord {
        let data = try await send(request("GET", "watches/\(Self.segment(watchID))"))
        return try JSONDecoder().decode(WatchRecord.self, from: data)
    }

    public func actOnAssumption(watchID: String, assumptionID: String, action: String, text: String? = nil) async throws {
        try await perform(.assumption(assumptionID: assumptionID, action: action, text: text), watchID: watchID)
    }

    public func addAssumption(watchID: String, text: String) async throws {
        try await perform(.addAssumption(text: text), watchID: watchID)
    }

    public func decide(watchID: String, ref: String, decision: String, why: String, to: String? = nil,
                       unless: String? = nil) async throws {
        try await perform(.decide(objectionID: ref, decision: DecisionKind(raw: decision), why: why, to: to, unless: unless),
                          watchID: watchID)
    }

    public func predict(watchID: String, confidence: Int?, expected: String?) async throws {
        try await perform(.predict(confidence: confidence, expected: expected), watchID: watchID)
    }

    public func stop(watchID: String, outcome: OutcomeValue?) async throws {
        try await perform(.stop(outcome: outcome), watchID: watchID)
    }

    public func reopen(watchID: String, ref: String, why: String) async throws {
        try await perform(.reopen(ref: ref, why: why), watchID: watchID)
    }

    public func setMethod(watchID: String, method: WatchMethod) async throws {
        try await perform(.method(method), watchID: watchID)
    }

    /// Validated the way a draft is, then sent: the server is never asked to accept what the phone would refuse.
    func perform(_ kind: PendingKind, watchID: String) async throws {
        try PendingStore.validate(kind)
        guard let req = try request(for: PendingAction(watchID: watchID, kind: kind)) else { return }
        _ = try await send(req)
    }
}
