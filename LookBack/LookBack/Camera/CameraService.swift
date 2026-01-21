import AVFoundation
import Combine

final class CameraService: ObservableObject, @unchecked Sendable {
    enum Status: Equatable {
        case idle
        case requestingPermission
        case unauthorized
        case configuring
        case ready
        case failed(String)
    }

    @Published private(set) var status: Status = .idle

    let session = AVCaptureSession()

    private let sessionQueue = DispatchQueue(label: "lookback.camera.session")
    private var isConfigured = false

    private let videoOutput = AVCaptureVideoDataOutput()

    func start() {
        Task { await ensurePermissionAndStart() }
    }

    func stop() {
        sessionQueue.async { [weak self] in
            guard let self else { return }
            if self.session.isRunning { self.session.stopRunning() }
        }
    }

    func setVideoOutputDelegate(
        _ delegate: AVCaptureVideoDataOutputSampleBufferDelegate?,
        queue: DispatchQueue
    ) {
        sessionQueue.async { [weak self] in
            guard let self else { return }
            self.videoOutput.setSampleBufferDelegate(delegate, queue: queue)
        }
    }

    // MARK: - Permission

    private func ensurePermissionAndStart() async {
        let auth = AVCaptureDevice.authorizationStatus(for: .video)

        switch auth {
        case .authorized:
            configureAndRunIfNeeded()

        case .notDetermined:
            setStatus(.requestingPermission)
            let granted = await requestCameraAccess()
            if granted { configureAndRunIfNeeded() }
            else { setStatus(.unauthorized) }

        case .denied, .restricted:
            setStatus(.unauthorized)

        @unknown default:
            setStatus(.failed("Unknown camera authorization state."))
        }
    }

    private func requestCameraAccess() async -> Bool {
        await withCheckedContinuation { continuation in
            AVCaptureDevice.requestAccess(for: .video) { granted in
                continuation.resume(returning: granted)
            }
        }
    }

    // MARK: - Session setup

    private func configureAndRunIfNeeded() {
        if isConfigured {
            runSession()
            return
        }

        setStatus(.configuring)

        sessionQueue.async { [weak self] in
            guard let self else { return }

            self.session.beginConfiguration()
            self.session.sessionPreset = .high

            // Back camera input
            guard let device = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: .back) else {
                self.session.commitConfiguration()
                self.setStatus(.failed("No back camera found."))
                return
            }

            do {
                let input = try AVCaptureDeviceInput(device: device)
                if self.session.canAddInput(input) {
                    self.session.addInput(input)
                } else {
                    self.session.commitConfiguration()
                    self.setStatus(.failed("Cannot add camera input."))
                    return
                }
            } catch {
                self.session.commitConfiguration()
                self.setStatus(.failed("Camera input error: \(error.localizedDescription)"))
                return
            }

            // Video frames output (Vision)
            self.videoOutput.alwaysDiscardsLateVideoFrames = true
            self.videoOutput.videoSettings = [
                kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_420YpCbCr8BiPlanarFullRange)
            ]

            if self.session.canAddOutput(self.videoOutput) {
                self.session.addOutput(self.videoOutput)
            } else {
                self.session.commitConfiguration()
                self.setStatus(.failed("Cannot add video output."))
                return
            }

            // Lock to portrait (scope feel)
            if let connection = self.videoOutput.connection(with: .video),
               connection.isVideoOrientationSupported {
                connection.videoOrientation = .portrait
            }

            self.session.commitConfiguration()
            self.isConfigured = true

            self.setStatus(.ready)
            self.runSession()
        }
    }

    private func runSession() {
        sessionQueue.async { [weak self] in
            guard let self else { return }
            if !self.session.isRunning { self.session.startRunning() }
        }
    }

    private func setStatus(_ newStatus: Status) {
        DispatchQueue.main.async { [weak self] in
            self?.status = newStatus
        }
    }
}
