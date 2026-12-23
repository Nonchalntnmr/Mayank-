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

    func request(_ method: String, _ path: String, body: [String: String]? = nil) throws -> URLRequest {
        var req = URLRequest(url: baseURL.appendingPathComponent("v1/mayank/" + path))
        req.httpMethod = method
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONEncoder().encode(body)
        }
        return req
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
        let data = try await send(request("GET", "watches/\(watchID)"))
        return try JSONDecoder().decode(WatchRecord.self, from: data)
    }

    public func actOnAssumption(watchID: String, assumptionID: String, action: String, text: String? = nil) async throws {
        var body = ["action": action]
        if let text { body["text"] = text }
        _ = try await send(request("POST", "watches/\(watchID)/assumptions/\(assumptionID)", body: body))
    }

    public func addAssumption(watchID: String, text: String) async throws {
        _ = try await send(request("POST", "watches/\(watchID)/assumptions", body: ["text": text]))
    }

    public func decide(watchID: String, ref: String, decision: String, why: String, to: String? = nil) async throws {
        var body = ["decision": decision, "why": why]
        if let to { body["to"] = to }
        _ = try await send(request("POST", "watches/\(watchID)/alerts/\(ref)/decision", body: body))
    }
}
