import Foundation
import SwiftUI
import Combine

// MARK: - People / Instances

enum IdentifyState: String, Codable {
    case tracking
    case identifying
    case identified
    case unknown
    case failed
}

enum SummaryState: String, Codable {
    case none
    case fetching
    case ready
    case failed
}

struct PersonInstance: Identifiable, Equatable, Codable {
    let id: UUID

    var name: String?
    var linkedinURL: String?

    var identifyConfidence: Float?

    var identifyState: IdentifyState
    var summaryState: SummaryState

    var summary: String?
    var lastError: String?

    var firstSeen: Date
    var lastSeen: Date

    // Optional thumbnail (small JPEG) for viewer UI
    var thumbnailJPEG: Data?
}

final class PeopleStore: ObservableObject {

    static let shared = PeopleStore()

    @Published private(set) var people: [PersonInstance] = []

    private let q = DispatchQueue(label: "lookback.people.store")

    private var byID: [UUID: PersonInstance] = [:]
    // IMPORTANT: this dictionary key MUST be a canonical LinkedIn URL string.
    private var linkedInToID: [String: UUID] = [:]

    // MARK: - LinkedIn Canonicalization

    /// Canonicalize LinkedIn URLs so you don't treat minor string differences as different people.
    /// Examples canonicalized:
    /// - http -> https
    /// - linkedin.com -> www.linkedin.com
    /// - strips query/fragment
    /// - removes trailing slash
    /// - tries to reduce to /in/... or /pub/... when present
    func canonicalLinkedInURL(_ raw: String) -> String? {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }

        var s = trimmed
        let lower = s.lowercased()
        if !(lower.hasPrefix("http://") || lower.hasPrefix("https://")) {
            s = "https://\(s)"
        }

        guard var comps = URLComponents(string: s) else {
            return trimmed
        }

        var path = comps.path
        if let r = path.range(of: "/in/") {
            path = String(path[r.lowerBound...])
        } else if let r = path.range(of: "/pub/") {
            path = String(path[r.lowerBound...])
        }

        // Normalize slashes + trailing slash
        while path.contains("//") { path = path.replacingOccurrences(of: "//", with: "/") }
        if path.count > 1 && path.hasSuffix("/") { path.removeLast() }

        comps.scheme = "https"
        comps.host = "www.linkedin.com"
        comps.port = nil
        comps.user = nil
        comps.password = nil
        comps.query = nil
        comps.fragment = nil
        comps.path = path

        return comps.url?.absoluteString ?? "https://www.linkedin.com\(path)"
    }

    private func canonicalKey(_ raw: String?) -> String? {
        guard let raw, !raw.isEmpty else { return nil }
        return canonicalLinkedInURL(raw) ?? raw
    }

    // MARK: - Read helpers

    func person(id: UUID) -> PersonInstance? {
        q.sync { byID[id] }
    }

    func summaryIfReady(id: UUID) -> String? {
        q.sync {
            guard let p = byID[id], p.summaryState == .ready else { return nil }
            return p.summary
        }
    }

    func hasReadySummary(forLinkedIn url: String) -> Bool {
        let key = canonicalKey(url) ?? url
        return q.sync {
            guard let id = linkedInToID[key], let p = byID[id] else { return false }
            return p.summaryState == .ready
        }
    }

    func readySummary(forLinkedIn url: String) -> String? {
        let key = canonicalKey(url) ?? url
        return q.sync {
            guard let id = linkedInToID[key], let p = byID[id], p.summaryState == .ready else { return nil }
            return p.summary
        }
    }

    // Returns false if already fetching or already ready.
    func beginSummaryIfNeeded(id: UUID) -> Bool {
        var started = false
        let snapshot: [PersonInstance] = q.sync {
            guard var p = byID[id] else { return self.sortedPeopleLocked() }

            // ✅ If already ready/fetching, do nothing.
            if p.summaryState == .fetching || p.summaryState == .ready {
                return self.sortedPeopleLocked()
            }

            // ✅ If another instance for the same canonical LinkedIn already has a ready summary, reuse it.
            if let liKey = canonicalKey(p.linkedinURL),
               let otherID = linkedInToID[liKey],
               otherID != id,
               let other = byID[otherID],
               other.summaryState == .ready {
                p.summaryState = .ready
                p.summary = other.summary
                p.lastError = nil
                byID[id] = p
                started = false
                return self.sortedPeopleLocked()
            }

            // Otherwise, start fetching.
            p.summaryState = .fetching
            p.lastError = nil
            byID[id] = p
            started = true
            return self.sortedPeopleLocked()
        }
        publish(snapshot)
        return started
    }

    // MARK: - Write helpers

    @discardableResult
    func ensureTempPerson(id: UUID, now: Date) -> UUID {
        let snapshot: [PersonInstance] = q.sync {
            if var existing = byID[id] {
                existing.lastSeen = now
                byID[id] = existing
                return self.sortedPeopleLocked()
            }

            let p = PersonInstance(
                id: id,
                name: nil,
                linkedinURL: nil,
                identifyConfidence: nil,
                identifyState: .tracking,
                summaryState: .none,
                summary: nil,
                lastError: nil,
                firstSeen: now,
                lastSeen: now,
                thumbnailJPEG: nil
            )

            byID[id] = p
            return self.sortedPeopleLocked()
        }
        publish(snapshot)
        return id
    }

    func touch(id: UUID, now: Date) {
        let snapshot: [PersonInstance] = q.sync {
            guard var p = byID[id] else { return self.sortedPeopleLocked() }
            p.lastSeen = now
            byID[id] = p
            return self.sortedPeopleLocked()
        }
        publish(snapshot)
    }

    func beginIdentify(id: UUID, now: Date) {
        let snapshot: [PersonInstance] = q.sync {
            guard var p = byID[id] else { return self.sortedPeopleLocked() }
            p.lastSeen = now
            p.identifyState = .identifying
            p.lastError = nil
            byID[id] = p
            return self.sortedPeopleLocked()
        }
        publish(snapshot)
    }

    func setThumbnail(id: UUID, jpeg: Data?) {
        guard let jpeg else { return }
        let snapshot: [PersonInstance] = q.sync {
            guard var p = byID[id] else { return self.sortedPeopleLocked() }
            if p.thumbnailJPEG == nil { p.thumbnailJPEG = jpeg }
            byID[id] = p
            return self.sortedPeopleLocked()
        }
        publish(snapshot)
    }

    /// Apply identify result to the *temp* person id. If `linkedin_url` matches an existing person, merges into it and returns the canonical person id.
    @discardableResult
    func applyIdentifyResult(tempID: UUID, response: IdentifyResponse, now: Date) -> UUID {
        var canonicalID = tempID

        let canonicalLI = canonicalKey(response.linkedin_url)

        let snapshot: [PersonInstance] = q.sync {
            guard var temp = byID[tempID] else { return self.sortedPeopleLocked() }

            temp.lastSeen = now

            if response.match, let liKey = canonicalLI, !liKey.isEmpty {
                // If someone already exists for this canonical LinkedIn, merge into them.
                if let existingID = linkedInToID[liKey], existingID != tempID, var existing = byID[existingID] {
                    existing.lastSeen = max(existing.lastSeen, temp.lastSeen)
                    existing.name = response.name ?? existing.name
                    existing.linkedinURL = liKey
                    existing.identifyConfidence = response.confidence ?? existing.identifyConfidence
                    existing.identifyState = .identified

                    // Preserve ready summary if it exists on either side.
                    if existing.summaryState != .ready, temp.summaryState == .ready {
                        existing.summaryState = .ready
                        existing.summary = temp.summary
                        existing.lastError = nil
                    }

                    if existing.thumbnailJPEG == nil { existing.thumbnailJPEG = temp.thumbnailJPEG }
                    byID[existingID] = existing

                    byID.removeValue(forKey: tempID)

                    canonicalID = existingID
                    return self.sortedPeopleLocked()
                } else {
                    // Promote temp -> canonical
                    temp.name = response.name
                    temp.linkedinURL = liKey
                    temp.identifyConfidence = response.confidence
                    temp.identifyState = .identified

                    // If summary already ready under some prior mapping (rare), keep it.
                    linkedInToID[liKey] = tempID
                    byID[tempID] = temp

                    canonicalID = tempID
                    return self.sortedPeopleLocked()
                }
            } else {
                // No match
                temp.identifyState = .unknown
                temp.name = nil
                temp.linkedinURL = nil
                temp.identifyConfidence = response.confidence
                temp.summaryState = .none
                temp.summary = nil
                byID[tempID] = temp

                canonicalID = tempID
                return self.sortedPeopleLocked()
            }
        }

        publish(snapshot)
        return canonicalID
    }

    func applySummaryResult(id: UUID, response: APIResult<SummaryResponse>, now: Date) {
        let snapshot: [PersonInstance] = q.sync {
            guard var p = byID[id] else { return self.sortedPeopleLocked() }
            p.lastSeen = now

            if let decoded = response.value {
                if decoded.ok {
                    p.summaryState = .ready
                    p.summary = decoded.summary
                    p.lastError = nil
                } else {
                    p.summaryState = .failed
                    p.summary = decoded.error
                    p.lastError = decoded.error
                }
            } else {
                p.summaryState = .failed
                p.lastError = response.networkError?.localizedDescription
                    ?? response.decodeError?.localizedDescription
                    ?? "Summary failed"
                p.summary = p.lastError
            }

            // If we have a canonical LinkedIn URL, make sure mapping exists (helps reuse).
            if let liKey = canonicalKey(p.linkedinURL) {
                linkedInToID[liKey] = id
                p.linkedinURL = liKey
            }

            byID[id] = p
            return self.sortedPeopleLocked()
        }

        publish(snapshot)
    }

    // MARK: - Sorting / publish

    private func sortedPeopleLocked() -> [PersonInstance] {
        byID.values.sorted { a, b in
            let ra = rank(a)
            let rb = rank(b)
            if ra != rb { return ra < rb }
            return a.lastSeen > b.lastSeen
        }
    }

    private func rank(_ p: PersonInstance) -> Int {
        if p.summaryState == .ready { return 0 }
        if p.summaryState == .fetching { return 1 }
        if p.identifyState == .identified { return 2 }
        if p.identifyState == .identifying { return 3 }
        if p.identifyState == .tracking { return 4 }
        return 5
    }

    private func publish(_ snapshot: [PersonInstance]) {
        DispatchQueue.main.async { [weak self] in
            self?.people = snapshot
        }
    }
}
