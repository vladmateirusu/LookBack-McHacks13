//
//  IdentifyResponse.swift
//  LookBack
//
//  Created by Jacob Leader on 2026-01-18.
//

import Foundation

// MARK: - API Models

/// Enqueue response from POST /summary when server uses async jobs
struct SummaryEnqueueResponse: Codable {
    let ok: Bool
    let job_id: String?
    let status: String?
    let linkedin_url: String?
    let error: String?
}

/// Status response from GET /summary/<job_id> when server uses async jobs
struct SummaryJobStatusResponse: Codable {
    let ok: Bool
    let job_id: String?
    let status: String?
    let linkedin_url: String?
    let summary: String?
    let error: String?
}

/// Response from /identify (API #1)
struct IdentifyResponse: Codable {
    let match: Bool
    let name: String?
    let confidence: Float?
    let linkedin_url: String?
    let error: String?
}

/// Request body for /summary (API #2)
struct SummaryRequest: Codable {
    let linkedin_url: String
}

/// Response from /summary (API #2) when server returns summary directly
struct SummaryResponse: Codable {
    let ok: Bool
    let linkedin_url: String?
    let summary: String?
    let error: String?
}

// MARK: - API Result Wrapper

struct APIResult<T: Decodable> {
    let value: T?
    let rawBody: String
    let statusCode: Int?
    let networkError: Error?
    let decodeError: Error?

    /// Transport-level success: request succeeded and decoded into T
    var transportOK: Bool { networkError == nil && decodeError == nil && value != nil }
}

// MARK: - Client

final class FaceAPIClient {
    let identifyURL: URL
    let summaryURL: URL
    private let session: URLSession

    init(baseURL: URL, session: URLSession = .shared) {
        self.identifyURL = baseURL.appendingPathComponent("identify")
        self.summaryURL = baseURL.appendingPathComponent("summary")
        self.session = session
    }

    // MARK: /identify (multipart image upload)

    @MainActor
    func identify(imageData: Data, completion: @escaping (APIResult<IdentifyResponse>) -> Void) {
        let boundary = "Boundary-\(UUID().uuidString)"

        var request = URLRequest(url: identifyURL)
        request.httpMethod = "POST"
        request.timeoutInterval = 60
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        request.httpBody = Self.makeMultipartBody(
            boundary: boundary,
            fieldName: "image",
            filename: "face.jpg",
            mimeType: "image/jpeg",
            fileData: imageData
        )

        session.dataTask(with: request) { data, resp, err in
            let http = resp as? HTTPURLResponse
            let status = http?.statusCode
            let raw = data.flatMap { String(data: $0, encoding: .utf8) } ?? "<no body / non-utf8>"

            func finish(_ result: APIResult<IdentifyResponse>) {
                DispatchQueue.main.async { completion(result) }
            }

            if let err {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: err, decodeError: nil))
                return
            }

            guard let data else {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
                return
            }

            do {
                let decoded = try JSONDecoder().decode(IdentifyResponse.self, from: data)
                finish(APIResult(value: decoded, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
            } catch {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: error))
            }
        }.resume()
    }

    // MARK: /summary (json)
    //
    // Supports BOTH server behaviors:
    //  (A) direct response: { ok, linkedin_url, summary }
    //  (B) enqueue response: { ok, job_id, status, ... } then poll GET /summary/<job_id>
    //

    func summary(linkedinURL: String, completion: @escaping (APIResult<SummaryResponse>) -> Void) {
        var request = URLRequest(url: summaryURL) // POST /summary
        request.httpMethod = "POST"
        request.timeoutInterval = 180
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let payload = SummaryRequest(linkedin_url: linkedinURL)
        do {
            request.httpBody = try JSONEncoder().encode(payload)
        } catch {
            DispatchQueue.main.async {
                completion(APIResult(value: nil, rawBody: "<encode failed>", statusCode: nil, networkError: nil, decodeError: error))
            }
            return
        }

        session.dataTask(with: request) { [weak self] data, resp, err in
            guard let self else { return }

            let http = resp as? HTTPURLResponse
            let status = http?.statusCode
            let raw = data.flatMap { String(data: $0, encoding: .utf8) } ?? "<no body / non-utf8>"

            func finish(_ result: APIResult<SummaryResponse>) {
                DispatchQueue.main.async { completion(result) }
            }

            if let err {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: err, decodeError: nil))
                return
            }

            guard let data else {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
                return
            }

            // Peek at JSON keys to decide: direct vs job-enqueue
            let jsonObj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            let jobID = jsonObj?["job_id"] as? String

            if let jobID, !jobID.isEmpty {
                // --- Enqueue-style server: decode enqueue and poll
                let enqueue: SummaryEnqueueResponse
                do {
                    enqueue = try JSONDecoder().decode(SummaryEnqueueResponse.self, from: data)
                } catch {
                    finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: error))
                    return
                }

                guard enqueue.ok else {
                    let final = SummaryResponse(ok: false,
                                               linkedin_url: enqueue.linkedin_url ?? linkedinURL,
                                               summary: nil,
                                               error: enqueue.error ?? "Failed to enqueue summary job")
                    finish(APIResult(value: final, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
                    return
                }

                self.pollSummaryJob(jobID: jobID, linkedinURL: linkedinURL, attempt: 0, completion: completion)
                return
            }

            // --- Direct-style server: decode SummaryResponse and return
            do {
                let decoded = try JSONDecoder().decode(SummaryResponse.self, from: data)
                finish(APIResult(value: decoded, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
            } catch {
                finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: error))
            }

        }.resume()
    }

    private func pollSummaryJob(
        jobID: String,
        linkedinURL: String,
        attempt: Int,
        completion: @escaping (APIResult<SummaryResponse>) -> Void
    ) {
        // backoff: 0.6s, 0.8s, 1.0s, ... capped at 2.0
        let delay = min(2.0, 0.6 + Double(attempt) * 0.2)

        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self else { return }

            let pollURL = self.summaryURL.appendingPathComponent(jobID) // GET /summary/<job_id>
            var req = URLRequest(url: pollURL)
            req.httpMethod = "GET"
            req.timeoutInterval = 180
            req.setValue("application/json", forHTTPHeaderField: "Accept")

            self.session.dataTask(with: req) { data, resp, err in
                let http = resp as? HTTPURLResponse
                let status = http?.statusCode
                let raw = data.flatMap { String(data: $0, encoding: .utf8) } ?? "<no body / non-utf8>"

                func finish(_ result: APIResult<SummaryResponse>) {
                    DispatchQueue.main.async { completion(result) }
                }

                if let err {
                    finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: err, decodeError: nil))
                    return
                }

                guard let data else {
                    finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
                    return
                }

                let job: SummaryJobStatusResponse
                do {
                    job = try JSONDecoder().decode(SummaryJobStatusResponse.self, from: data)
                } catch {
                    finish(APIResult(value: nil, rawBody: raw, statusCode: status, networkError: nil, decodeError: error))
                    return
                }

                if job.status == "running" || job.status == "queued" {
                    self.pollSummaryJob(jobID: jobID, linkedinURL: linkedinURL, attempt: attempt + 1, completion: completion)
                    return
                }

                if job.status == "done", job.ok {
                    let final = SummaryResponse(ok: true,
                                               linkedin_url: job.linkedin_url ?? linkedinURL,
                                               summary: job.summary,
                                               error: nil)
                    finish(APIResult(value: final, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
                    return
                }

                let final = SummaryResponse(ok: false,
                                           linkedin_url: job.linkedin_url ?? linkedinURL,
                                           summary: nil,
                                           error: job.error ?? "Summary job failed")
                finish(APIResult(value: final, rawBody: raw, statusCode: status, networkError: nil, decodeError: nil))
            }.resume()
        }
    }

    // MARK: - Multipart builder

    private static func makeMultipartBody(
        boundary: String,
        fieldName: String,
        filename: String,
        mimeType: String,
        fileData: Data
    ) -> Data {
        var body = Data()
        body.appendString("--\(boundary)\r\n")
        body.appendString("Content-Disposition: form-data; name=\"\(fieldName)\"; filename=\"\(filename)\"\r\n")
        body.appendString("Content-Type: \(mimeType)\r\n\r\n")
        body.append(fileData)
        body.appendString("\r\n")
        body.appendString("--\(boundary)--\r\n")
        return body
    }
}

// MARK: - Data helper

private extension Data {
    mutating func appendString(_ s: String) {
        if let d = s.data(using: .utf8) { append(d) }
    }
}
