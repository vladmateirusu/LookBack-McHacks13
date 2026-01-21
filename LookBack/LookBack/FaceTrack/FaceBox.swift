//import Foundation
//import AVFoundation
//import Vision
//import CoreImage
//import Combine
//import UIKit
//import ImageIO
//import QuartzCore
//
//// MARK: - UI Models
//
//struct FaceBox: Identifiable {
//    let id: UUID
//    let rect: CGRect
//    let label: String
//    let confidence: Float
//    let summary: String?
//}
//struct FaceTrackerTuning {
//    // Detect often so we can re-lock quickly
//    var detectEveryNFrames: Int = 1
//
//    // Make tracking accept almost anything
//    var minTrackConfidence: Float = 0.05
//    var maxTracks: Int = 1
//
//    // Allow smaller faces
//    var minFaceArea: CGFloat = 0.003
//
//    // Smoothing: keep it a bit responsive
//    var smoothAlpha: CGFloat = 0.45
//
//    // Crop generously so the server gets enough context
//    var cropPaddingFrac: CGFloat = 0.30
//    var trackingPadFrac: CGFloat = 0.35
//
//    // Re-association: super forgiving
//    var detectionMatchIoU: CGFloat = 0.01
//    var detectionMaxCenterDist: CGFloat = 0.30
//    var detectionSnapAlpha: CGFloat = 0.85
//
//    // Don’t force reacquire too aggressively
//    var edgeReacquireMargin: CGFloat = 0.01
//    var lowConfReacquireThreshold: Float = 0.12
//
//    // "Stable" basically means "present briefly"
//    var minStableSecondsBeforeIdentify: CFTimeInterval = 0.25
//    var stableGapResetSeconds: CFTimeInterval = 1.25
//
//    // Retry fast
//    var minIdentifyInterval: CFTimeInterval = 0.25
//    var staleTrackSeconds: CFTimeInterval = 2.5
//}
//
//final class FaceBoxTracker: NSObject, ObservableObject, AVCaptureVideoDataOutputSampleBufferDelegate {
//
//    // MARK: Published outputs
//    @Published private(set) var boxes: [FaceBox] = []
//
//    @Published private(set) var lastIdentifyResponse: IdentifyResponse? = nil
//    @Published private(set) var lastIdentifyRawBody: String = ""
//    @Published private(set) var lastIdentifyStatusCode: Int? = nil
//
//    @Published private(set) var lastSummaryResponse: SummaryResponse? = nil
//    @Published private(set) var lastSummaryRawBody: String = ""
//    @Published private(set) var lastSummaryStatusCode: Int? = nil
//
//    @Published private(set) var lastIdentifySummary: String? = nil
//
//    @Published var tuning = FaceTrackerTuning()
//
//    // MARK: Internals
//    private let api: FaceAPIClient
//    private let peopleStore: PeopleStore
//
//    private let sequenceHandler = VNSequenceRequestHandler()
//    private weak var previewLayer: AVCaptureVideoPreviewLayer?
//
//    let sampleQueue = DispatchQueue(label: "lookback.vision.sample", qos: .userInteractive)
//    private let recognitionQueue = DispatchQueue(label: "lookback.recognition", qos: .userInitiated)
//
//    private var frameIndex: Int = 0
//    private let ciContext = CIContext(options: [.useSoftwareRenderer: false])
//
//    private var tracks: [UUID: Track] = [:]
//
//    private var isMirrored: Bool = false
//    private var forceDetectNextFrame: Bool = false
//
//    private struct Track {
//        var trackingBox: CGRect
//        var trackingObservation: VNDetectedObjectObservation
//
//        var faceBox: CGRect
//
//        var confidence: Float
//
//        // UI
//        var label: String
//        var summary: String?
//
//        // identity
//        var linkedinURL: String?
//        var personID: UUID
//
//        var firstSeen: CFTimeInterval
//        var lastSeen: CFTimeInterval
//
//        var stableStart: CFTimeInterval
//        var lastGoodSeen: CFTimeInterval
//
//        var isProcessing: Bool
//        var lastIdentifyRequest: CFTimeInterval
//    }
//
//    // MARK: Init
//    init(
//        serverBaseURL: URL = URL(string: "http://10.122.115.4:8000")!,
//        peopleStore: PeopleStore = .shared
//    ) {
//        self.api = FaceAPIClient(baseURL: serverBaseURL)
//        self.peopleStore = peopleStore
//        super.init()
//    }
//
//    func setPreviewLayer(_ layer: AVCaptureVideoPreviewLayer) {
//        self.previewLayer = layer
//    }
//
//    // MARK: AVCaptureVideoDataOutputSampleBufferDelegate
//    func captureOutput(_ output: AVCaptureOutput,
//                       didOutput sampleBuffer: CMSampleBuffer,
//                       from connection: AVCaptureConnection) {
//        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
//
//        frameIndex += 1
//        isMirrored = connection.isVideoMirrored
//        let orientation = cgOrientation(for: connection)
//        let now = CACurrentMediaTime()
//
//        if !tracks.isEmpty {
//            trackExistingFaces(pixelBuffer: pixelBuffer, orientation: orientation, now: now)
//        }
//
//        let shouldDetect =
//            tracks.isEmpty ||
//            forceDetectNextFrame ||
//            (frameIndex % max(1, tuning.detectEveryNFrames) == 0)
//
//        if shouldDetect {
//            detectAndReassociateFaces(pixelBuffer: pixelBuffer, orientation: orientation, now: now)
//            forceDetectNextFrame = false
//        }
//
//        suppressOverlappingTracks()
//        pruneStaleTracks(now: now)
//        publishBoxesOnMain()
//    }
//
//    // MARK: Tracking
//    private func trackExistingFaces(pixelBuffer: CVPixelBuffer,
//                                    orientation: CGImagePropertyOrientation,
//                                    now: CFTimeInterval) {
//        var requests: [(UUID, VNTrackObjectRequest)] = []
//        requests.reserveCapacity(tracks.count)
//
//        for (id, tr) in tracks {
//            let req = VNTrackObjectRequest(detectedObjectObservation: tr.trackingObservation)
//            req.trackingLevel = .accurate
//            requests.append((id, req))
//        }
//
//        do {
//            try sequenceHandler.perform(requests.map { $0.1 }, on: pixelBuffer, orientation: orientation)
//        } catch {
//            forceDetectNextFrame = true
//            return
//        }
//
//        for (id, req) in requests {
//            guard var tr = tracks[id],
//                  let result = req.results?.first as? VNDetectedObjectObservation else {
//                forceDetectNextFrame = true
//                continue
//            }
//
//            tr.confidence = result.confidence
//
//            if tr.confidence < tuning.lowConfReacquireThreshold {
//                forceDetectNextFrame = true
//            }
//
//            if result.confidence >= tuning.minTrackConfidence {
//                let newTrackingBox = clampNormalizedRect(result.boundingBox)
//
//                let estimatedFace = clampNormalizedRect(unexpandNormalizedRect(newTrackingBox, padFrac: tuning.trackingPadFrac))
//                tr.faceBox = lerpRect(from: tr.faceBox, to: estimatedFace, alpha: tuning.smoothAlpha)
//
//                tr.trackingBox = clampNormalizedRect(expandNormalizedRect(tr.faceBox, padFrac: tuning.trackingPadFrac))
//                tr.trackingObservation = VNDetectedObjectObservation(boundingBox: tr.trackingBox)
//
//                tr.lastSeen = now
//                markGood(&tr, now: now)
//
//                peopleStore.touch(id: tr.personID, now: Date())
//
//                if touchesEdge(tr.faceBox, margin: tuning.edgeReacquireMargin) {
//                    forceDetectNextFrame = true
//                }
//
//                let stableEnough = (now - tr.stableStart) >= tuning.minStableSecondsBeforeIdentify
//                let retryOK = (tr.lastIdentifyRequest == 0) || ((now - tr.lastIdentifyRequest) >= tuning.minIdentifyInterval)
//
//                let shouldIdentify =
//                    stableEnough &&
//                    retryOK &&
//                    !tr.isProcessing &&
//                    (tr.label == "TRACKING..." || tr.label == "UNKNOWN")
//
//                if shouldIdentify {
//                    tr.lastIdentifyRequest = now
//                    tr.isProcessing = true
//                    tr.label = "IDENTIFYING..."
//                    tr.summary = nil
//
//                    peopleStore.beginIdentify(id: tr.personID, now: Date())
//
//                    tracks[id] = tr
//                    uploadFaceImage(trackID: id, personID: tr.personID, faceBox: tr.faceBox, buffer: pixelBuffer, orientation: orientation)
//                    continue
//                }
//            }
//
//            tracks[id] = tr
//        }
//    }
//
//    // MARK: Detection + reassociation
//    private func detectAndReassociateFaces(pixelBuffer: CVPixelBuffer,
//                                           orientation: CGImagePropertyOrientation,
//                                           now: CFTimeInterval) {
//        let request = VNDetectFaceRectanglesRequest()
//        request.regionOfInterest = CGRect(x: 0, y: 0, width: 1, height: 1)
//
//        do {
//            try VNImageRequestHandler(cvPixelBuffer: pixelBuffer, orientation: orientation).perform([request])
//        } catch {
//            return
//        }
//
//        guard let detections = request.results, !detections.isEmpty else { return }
//
//        var candidates: [CGRect] = []
//        candidates.reserveCapacity(detections.count)
//
//        for face in detections {
//            let b = clampNormalizedRect(face.boundingBox)
//            if (b.width * b.height) < tuning.minFaceArea { continue }
//            candidates.append(b)
//        }
//
//        if candidates.isEmpty { return }
//
//        candidates.sort { ($0.width * $0.height) > ($1.width * $1.height) }
//        var kept: [CGRect] = []
//        for b in candidates {
//            if kept.contains(where: { overlapsAny($0, b) }) { continue }
//            kept.append(b)
//        }
//
//        var unmatchedDetections = kept
//        var updatedTracks: [UUID: Track] = tracks
//
//        let sortedTrackIDs = tracks.keys.sorted { a, b in
//            guard let ta = tracks[a], let tb = tracks[b] else { return false }
//            if ta.confidence != tb.confidence { return ta.confidence > tb.confidence }
//            return ta.firstSeen < tb.firstSeen
//        }
//
//        for id in sortedTrackIDs {
//            guard var tr = updatedTracks[id] else { continue }
//            if unmatchedDetections.isEmpty { break }
//
//            var bestIdx: Int? = nil
//            var bestIoU: CGFloat = 0
//
//            for i in 0..<unmatchedDetections.count {
//                let d = unmatchedDetections[i]
//                let score = iou(tr.faceBox, d)
//                if score > bestIoU {
//                    bestIoU = score
//                    bestIdx = i
//                }
//            }
//
//            if bestIoU < tuning.detectionMatchIoU {
//                var nearestIdx: Int? = nil
//                var bestDist: CGFloat = .greatestFiniteMagnitude
//                for i in 0..<unmatchedDetections.count {
//                    let d = unmatchedDetections[i]
//                    let dist = centerDistance(tr.faceBox, d)
//                    if dist < bestDist {
//                        bestDist = dist
//                        nearestIdx = i
//                    }
//                }
//
//                if let ni = nearestIdx, bestDist <= tuning.detectionMaxCenterDist {
//                    bestIdx = ni
//                } else {
//                    continue
//                }
//            }
//
//            guard let idx = bestIdx else { continue }
//            let det = unmatchedDetections.remove(at: idx)
//
//            tr.faceBox = lerpRect(from: tr.faceBox, to: det, alpha: tuning.detectionSnapAlpha)
//
//            tr.trackingBox = clampNormalizedRect(expandNormalizedRect(tr.faceBox, padFrac: tuning.trackingPadFrac))
//            tr.trackingObservation = VNDetectedObjectObservation(boundingBox: tr.trackingBox)
//
//            tr.lastSeen = now
//            tr.confidence = max(tr.confidence, 0.9)
//            markGood(&tr, now: now)
//
//            updatedTracks[id] = tr
//        }
//
//        for det in unmatchedDetections {
//            if updatedTracks.count >= tuning.maxTracks { break }
//            if updatedTracks.values.contains(where: { overlapsAny($0.faceBox, det) }) { continue }
//
//            let trackID = UUID()
//            let faceBox = det
//            let trackingBox = clampNormalizedRect(expandNormalizedRect(faceBox, padFrac: tuning.trackingPadFrac))
//
//            // Create a temp person instance immediately (instance == track at first)
//            let personID = peopleStore.ensureTempPerson(id: trackID, now: Date())
//
//            updatedTracks[trackID] = Track(
//                trackingBox: trackingBox,
//                trackingObservation: VNDetectedObjectObservation(boundingBox: trackingBox),
//                faceBox: faceBox,
//                confidence: 1.0,
//                label: "TRACKING...",
//                summary: nil,
//                linkedinURL: nil,
//                personID: personID,
//                firstSeen: now,
//                lastSeen: now,
//                stableStart: now,
//                lastGoodSeen: now,
//                isProcessing: false,
//                lastIdentifyRequest: 0
//            )
//        }
//
//        tracks = updatedTracks
//    }
//
//    private func markGood(_ tr: inout Track, now: CFTimeInterval) {
//        if (now - tr.lastGoodSeen) > tuning.stableGapResetSeconds {
//            tr.stableStart = now
//        }
//        tr.lastGoodSeen = now
//    }
//
//    // MARK: Cropping + Upload
//    private func uploadFaceImage(trackID: UUID,
//                                 personID: UUID,
//                                 faceBox: CGRect,
//                                 buffer: CVPixelBuffer,
//                                 orientation: CGImagePropertyOrientation) {
//        guard let safeBuffer = copyPixelBuffer(buffer) else {
//            sampleQueue.async { [weak self] in self?.tracks[trackID]?.isProcessing = false }
//            return
//        }
//
//        recognitionQueue.async { [weak self] in
//            guard let self,
//                  let jpegData = self.extractFaceJpeg(pixelBuffer: safeBuffer, rect: faceBox, orientation: orientation) else {
//                self?.sampleQueue.async { self?.tracks[trackID]?.isProcessing = false }
//                return
//            }
//
//            let thumb = self.makeThumbnailJPEG(from: jpegData, maxSide: 160)
//            self.peopleStore.setThumbnail(id: personID, jpeg: thumb)
//
//            self.sendIdentify(trackID: trackID, tempPersonID: personID, imageData: jpegData)
//        }
//    }
//
//    private func extractFaceJpeg(pixelBuffer: CVPixelBuffer,
//                                 rect: CGRect,
//                                 orientation: CGImagePropertyOrientation) -> Data? {
//        let ciImage = CIImage(cvPixelBuffer: pixelBuffer)
//            .oriented(forExifOrientation: Int32(orientation.rawValue))
//
//        let padded = clampNormalizedRect(expandNormalizedRect(rect, padFrac: tuning.cropPaddingFrac))
//
//        let extent = ciImage.extent
//        let cropRect = CGRect(
//            x: extent.origin.x + padded.origin.x * extent.width,
//            y: extent.origin.y + padded.origin.y * extent.height,
//            width: padded.width * extent.width,
//            height: padded.height * extent.height
//        ).integral
//
//        let cropped = ciImage.cropped(to: cropRect)
//
//        return ciContext.jpegRepresentation(
//            of: cropped,
//            colorSpace: CGColorSpaceCreateDeviceRGB(),
//            options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: 0.82]
//        )
//    }
//
//    private func makeThumbnailJPEG(from jpeg: Data, maxSide: CGFloat) -> Data? {
//        guard let img = UIImage(data: jpeg) else { return nil }
//        let w = img.size.width, h = img.size.height
//        let scale = min(maxSide / max(w, h), 1.0)
//        let newSize = CGSize(width: w * scale, height: h * scale)
//
//        UIGraphicsBeginImageContextWithOptions(newSize, true, 1.0)
//        defer { UIGraphicsEndImageContext() }
//        img.draw(in: CGRect(origin: .zero, size: newSize))
//        let resized = UIGraphicsGetImageFromCurrentImageContext()
//        return resized?.jpegData(compressionQuality: 0.70)
//    }
//
//    // MARK: API Orchestration
//    private func sendIdentify(trackID: UUID, tempPersonID: UUID, imageData: Data) {
//        print("SENDING FACE PIC TO IDENTIFY API")
//
//        api.identify(imageData: imageData) { [weak self] result in
//            guard let self else { return }
//
//            DispatchQueue.main.async {
//                self.lastIdentifyStatusCode = result.statusCode
//                self.lastIdentifyRawBody = result.rawBody
//                self.lastIdentifyResponse = result.value
//            }
//
//            guard let decoded = result.value else {
//                self.sampleQueue.async {
//                    if var tr = self.tracks[trackID] {
//                        tr.isProcessing = false
//                        tr.label = "UNKNOWN"
//                        tr.summary = nil
//                        tr.linkedinURL = nil
//                        self.tracks[trackID] = tr
//                    }
//                    self.publishBoxesOnMain()
//                }
//                return
//            }
//
//            // Normalize LinkedIn *before* using it as a cache key or API input.
//            let normalizedLI: String? = {
//                guard let raw = decoded.linkedin_url, !raw.isEmpty else { return nil }
//                return self.peopleStore.canonicalLinkedInURL(raw) ?? raw
//            }()
//
//            // Update PeopleStore, possibly merging temp -> existing by LinkedIn
//            let canonicalPersonID = self.peopleStore.applyIdentifyResult(
//                tempID: tempPersonID,
//                response: decoded,
//                now: Date()
//            )
//
//            self.sampleQueue.async {
//                guard var tr = self.tracks[trackID] else { return }
//
//                // Track must point to the canonical person
//                tr.personID = canonicalPersonID
//
//                if decoded.match {
//                    let name = decoded.name?.uppercased() ?? "FOUND"
//                    tr.label = name
//                    tr.linkedinURL = normalizedLI
//
//                    // ✅ HARD STOP: if this person already has a READY summary, never refetch.
//                    if let readyByID = self.peopleStore.summaryIfReady(id: canonicalPersonID) {
//                        tr.summary = readyByID
//                        tr.isProcessing = false
//                        self.tracks[trackID] = tr
//                        self.publishBoxesOnMain()
//                        return
//                    }
//                    if let li = normalizedLI, let cached = self.peopleStore.readySummary(forLinkedIn: li) {
//                        tr.summary = cached
//                        tr.isProcessing = false
//                        self.tracks[trackID] = tr
//                        self.publishBoxesOnMain()
//                        return
//                    }
//
//                    // Otherwise: start summary fetch if needed
//                    if let li = normalizedLI, !li.isEmpty {
//                        tr.summary = "Fetching summary…"
//                        self.tracks[trackID] = tr
//                        self.publishBoxesOnMain()
//
//                        let started = self.peopleStore.beginSummaryIfNeeded(id: canonicalPersonID)
//                        if started {
//                            self.sendSummary(trackID: trackID, personID: canonicalPersonID, linkedinURL: li)
//                        } else {
//                            // Someone else is fetching OR it became ready; stop processing.
//                            tr.isProcessing = false
//                            tr.summary = self.peopleStore.summaryIfReady(id: canonicalPersonID)
//                                ?? self.peopleStore.readySummary(forLinkedIn: li)
//                                ?? "Fetching summary…"
//                            self.tracks[trackID] = tr
//                            self.publishBoxesOnMain()
//                        }
//                        return
//                    }
//
//                    tr.isProcessing = false
//                    tr.summary = nil
//                    self.tracks[trackID] = tr
//                    self.publishBoxesOnMain()
//                    return
//                } else {
//                    tr.label = "UNKNOWN"
//                    tr.linkedinURL = nil
//                    tr.summary = nil
//                    tr.isProcessing = false
//                    self.tracks[trackID] = tr
//                    self.publishBoxesOnMain()
//                    return
//                }
//            }
//        }
//    }
//
//    private func sendSummary(trackID: UUID, personID: UUID, linkedinURL: String) {
//        // Always call summary with the canonical LinkedIn URL
//        let canonicalLI = peopleStore.canonicalLinkedInURL(linkedinURL) ?? linkedinURL
//
//        api.summary(linkedinURL: canonicalLI) { [weak self] result in
//            guard let self else { return }
//
//            DispatchQueue.main.async {
//                self.lastSummaryStatusCode = result.statusCode
//                self.lastSummaryRawBody = result.rawBody
//                self.lastSummaryResponse = result.value
//                self.lastIdentifySummary = result.value?.summary
//            }
//
//            self.peopleStore.applySummaryResult(id: personID, response: result, now: Date())
//
//            self.sampleQueue.async {
//                if var tr = self.tracks[trackID] {
//                    let text: String?
//                    if let decoded = result.value {
//                        text = decoded.summary ?? (decoded.ok ? nil : decoded.error)
//                    } else {
//                        text = nil
//                    }
//
//                    tr.summary = text ?? self.peopleStore.summaryIfReady(id: personID) ?? tr.summary
//                    tr.isProcessing = false
//                    self.tracks[trackID] = tr
//                }
//                self.publishBoxesOnMain()
//            }
//        }
//    }
//
//    // MARK: - NO-OVERLAP ENFORCEMENT
//
//    private func suppressOverlappingTracks() {
//        if tracks.count <= 1 { return }
//
//        let sorted: [(UUID, Track)] = tracks.sorted { a, b in
//            if a.value.confidence != b.value.confidence { return a.value.confidence > b.value.confidence }
//            return a.value.firstSeen < b.value.firstSeen
//        }
//
//        var kept: [UUID: Track] = [:]
//        var keptBoxes: [CGRect] = []
//
//        for (id, tr) in sorted {
//            if keptBoxes.contains(where: { overlapsAny($0, tr.faceBox) }) { continue }
//            kept[id] = tr
//            keptBoxes.append(tr.faceBox)
//        }
//
//        tracks = kept
//    }
//
//    private func overlapsAny(_ a: CGRect, _ b: CGRect) -> Bool {
//        let inter = a.intersection(b)
//        if inter.isNull { return false }
//        return inter.width > 0 && inter.height > 0
//    }
//
//    // MARK: - Geometry
//
//    private func lerpRect(from: CGRect, to: CGRect, alpha: CGFloat) -> CGRect {
//        CGRect(
//            x: from.origin.x + (to.origin.x - from.origin.x) * alpha,
//            y: from.origin.y + (to.origin.y - from.origin.y) * alpha,
//            width: from.size.width + (to.size.width - from.size.width) * alpha,
//            height: from.size.height + (to.size.height - from.size.height) * alpha
//        )
//    }
//
//    private func iou(_ a: CGRect, _ b: CGRect) -> CGFloat {
//        let inter = a.intersection(b)
//        if inter.isNull { return 0 }
//        let interArea = inter.width * inter.height
//        let unionArea = (a.width * a.height) + (b.width * b.height) - interArea
//        return unionArea > 0 ? (interArea / unionArea) : 0
//    }
//
//    private func centerDistance(_ a: CGRect, _ b: CGRect) -> CGFloat {
//        let ax = a.midX, ay = a.midY
//        let bx = b.midX, by = b.midY
//        let dx = ax - bx
//        let dy = ay - by
//        return sqrt(dx*dx + dy*dy)
//    }
//
//    private func touchesEdge(_ r: CGRect, margin: CGFloat) -> Bool {
//        r.minX < margin || r.minY < margin || r.maxX > (1 - margin) || r.maxY > (1 - margin)
//    }
//
//    private func clampNormalizedRect(_ r: CGRect) -> CGRect {
//        let x = max(0, min(1, r.origin.x))
//        let y = max(0, min(1, r.origin.y))
//        return CGRect(
//            x: x,
//            y: y,
//            width: max(0, min(1 - x, r.size.width)),
//            height: max(0, min(1 - y, r.size.height))
//        )
//    }
//
//    private func expandNormalizedRect(_ r: CGRect, padFrac: CGFloat) -> CGRect {
//        r.insetBy(dx: -r.width * padFrac, dy: -r.height * padFrac)
//    }
//
//    private func unexpandNormalizedRect(_ r: CGRect, padFrac p: CGFloat) -> CGRect {
//        let denom = (1 + 2*p)
//        guard denom > 0 else { return r }
//        let dx = r.width  * (p / denom)
//        let dy = r.height * (p / denom)
//        return r.insetBy(dx: dx, dy: dy)
//    }
//
//    // MARK: Orientation
//    private func cgOrientation(for connection: AVCaptureConnection) -> CGImagePropertyOrientation {
//        let mirrored = connection.isVideoMirrored
//        switch connection.videoOrientation {
//        case .portrait:
//            return mirrored ? .leftMirrored : .right
//        case .portraitUpsideDown:
//            return mirrored ? .rightMirrored : .left
//        case .landscapeLeft:
//            return mirrored ? .upMirrored : .up
//        case .landscapeRight:
//            return mirrored ? .downMirrored : .down
//        @unknown default:
//            return mirrored ? .leftMirrored : .right
//        }
//    }
//
//    // MARK: PixelBuffer copy
//    private func copyPixelBuffer(_ src: CVPixelBuffer) -> CVPixelBuffer? {
//        let width = CVPixelBufferGetWidth(src)
//        let height = CVPixelBufferGetHeight(src)
//        let format = CVPixelBufferGetPixelFormatType(src)
//
//        var dst: CVPixelBuffer?
//        let attrs: CFDictionary = [kCVPixelBufferIOSurfacePropertiesKey: [:] as CFDictionary] as CFDictionary
//        let status = CVPixelBufferCreate(kCFAllocatorDefault, width, height, format, attrs, &dst)
//        guard status == kCVReturnSuccess, let dst else { return nil }
//
//        CVPixelBufferLockBaseAddress(src, .readOnly)
//        CVPixelBufferLockBaseAddress(dst, [])
//
//        defer {
//            CVPixelBufferUnlockBaseAddress(dst, [])
//            CVPixelBufferUnlockBaseAddress(src, .readOnly)
//        }
//
//        if CVPixelBufferIsPlanar(src), CVPixelBufferIsPlanar(dst) {
//            let planeCount = CVPixelBufferGetPlaneCount(src)
//            for i in 0..<planeCount {
//                guard let srcBase = CVPixelBufferGetBaseAddressOfPlane(src, i),
//                      let dstBase = CVPixelBufferGetBaseAddressOfPlane(dst, i) else { continue }
//                let srcBpr = CVPixelBufferGetBytesPerRowOfPlane(src, i)
//                let dstBpr = CVPixelBufferGetBytesPerRowOfPlane(dst, i)
//                let planeHeight = CVPixelBufferGetHeightOfPlane(src, i)
//                let rowBytes = min(srcBpr, dstBpr)
//
//                for row in 0..<planeHeight {
//                    memcpy(dstBase.advanced(by: row * dstBpr),
//                           srcBase.advanced(by: row * srcBpr),
//                           rowBytes)
//                }
//            }
//        } else {
//            guard let srcBase = CVPixelBufferGetBaseAddress(src),
//                  let dstBase = CVPixelBufferGetBaseAddress(dst) else { return dst }
//            let srcBpr = CVPixelBufferGetBytesPerRow(src)
//            let dstBpr = CVPixelBufferGetBytesPerRow(dst)
//            let rowBytes = min(srcBpr, dstBpr)
//
//            for row in 0..<height {
//                memcpy(dstBase.advanced(by: row * dstBpr),
//                       srcBase.advanced(by: row * srcBpr),
//                       rowBytes)
//            }
//        }
//
//        return dst
//    }
//
//    // MARK: Publish boxes
//    private func publishBoxesOnMain() {
//        let currentTracks = self.tracks
//        let mirrored = self.isMirrored
//
//        DispatchQueue.main.async { [weak self] in
//            guard let self, let layer = self.previewLayer else { return }
//
//            self.boxes = currentTracks.map { (id, tr) in
//                let v = tr.faceBox
//
//                let x = mirrored ? (1.0 - v.origin.x - v.size.width) : v.origin.x
//                let metadataRect = CGRect(
//                    x: x,
//                    y: 1.0 - v.origin.y - v.size.height,
//                    width: v.size.width,
//                    height: v.size.height
//                )
//
//                return FaceBox(
//                    id: id,
//                    rect: layer.layerRectConverted(fromMetadataOutputRect: metadataRect),
//                    label: tr.label,
//                    confidence: tr.confidence,
//                    summary: tr.summary
//                )
//            }
//        }
//    }
//
//    // MARK: Prune
//    private func pruneStaleTracks(now: CFTimeInterval) {
//        tracks = tracks.filter { (now - $0.value.lastSeen) < tuning.staleTrackSeconds }
//    }
//}
