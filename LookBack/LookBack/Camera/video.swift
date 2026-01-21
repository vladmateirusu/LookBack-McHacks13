////
////  video.swift
////  LookBack
////
////  Created by Jacob Leader on 2026-01-18.
////
//
//import AVFoundation
//import Combine
//import SwiftUI
//
//
//final class VideoFileService: NSObject, ObservableObject, VideoSource {
//
//    @Published private(set) var status: CameraStatus = .idle
//
//    let player = AVPlayer()
//    private let output = AVPlayerItemVideoOutput(
//        pixelBufferAttributes: [
//            kCVPixelBufferPixelFormatTypeKey as String:
//                kCVPixelFormatType_32BGRA
//        ]
//    )
//
//    private var displayLink: CADisplayLink?
//    private weak var delegate: AVCaptureVideoDataOutputSampleBufferDelegate?
//    private var delegateQueue: DispatchQueue?
//
//    init(filename: String, fileExtension: String) {
//        super.init()
//
//        guard let url = Bundle.main.url(
//            forResource: filename,
//            withExtension: fileExtension
//        ) else {
//            fatalError("Missing video file in bundle")
//        }
//
//        let item = AVPlayerItem(url: url)
//        item.add(output)
//        player.replaceCurrentItem(with: item)
//    }
//
//    func start() {
//        status = .ready
//        player.play()
//
//        displayLink = CADisplayLink(
//            target: self,
//            selector: #selector(tick)
//        )
//        displayLink?.add(to: .main, forMode: .common)
//    }
//
//    func stop() {
//        displayLink?.invalidate()
//        displayLink = nil
//        player.pause()
//        status = .idle
//    }
//
//    func setVideoOutputDelegate(
//        _ delegate: AVCaptureVideoDataOutputSampleBufferDelegate,
//        queue: DispatchQueue
//    ) {
//        self.delegate = delegate
//        self.delegateQueue = queue
//    }
//
//    @objc private func tick() {
//        let time = player.currentTime()
//
//        guard
//            output.hasNewPixelBuffer(forItemTime: time),
//            let pb = output.copyPixelBuffer(
//                forItemTime: time,
//                itemTimeForDisplay: nil
//            ),
//            let delegate,
//            let queue
//        else { return }
//
//        var timing = CMSampleTimingInfo(
//            duration: .invalid,
//            presentationTimeStamp: time,
//            decodeTimeStamp: .invalid
//        )
//
//        var format: CMFormatDescription?
//        CMVideoFormatDescriptionCreateForImageBuffer(
//            allocator: kCFAllocatorDefault,
//            imageBuffer: pb,
//            formatDescriptionOut: &format
//        )
//
//        var sampleBuffer: CMSampleBuffer?
//        CMSampleBufferCreateReadyWithImageBuffer(
//            allocator: kCFAllocatorDefault,
//            imageBuffer: pb,
//            formatDescription: format!,
//            sampleTiming: &timing,
//            sampleBufferOut: &sampleBuffer
//        )
//
//        queue.async {
//            delegate.captureOutput(
//                AVCaptureVideoDataOutput(),
//                didOutput: sampleBuffer!,
//                from: AVCaptureConnection(inputPorts: [], output: AVCaptureVideoDataOutput())
//            )
//        }
//    }
//}
//
//
//struct VideoPreview: UIViewRepresentable {
//
//    let player: AVPlayer
//    let onLayerReady: (AVCaptureVideoPreviewLayer) -> Void
//
//    func makeUIView(context: Context) -> UIView {
//        let view = UIView()
//        let layer = AVCaptureVideoPreviewLayer()
//        layer.videoGravity = .resizeAspectFill
//        layer.frame = view.bounds
//
//        let playerLayer = AVPlayerLayer(player: player)
//        playerLayer.frame = view.bounds
//        playerLayer.videoGravity = .resizeAspectFill
//
//        view.layer.addSublayer(playerLayer)
//
//        // Fake preview layer for coordinate mapping
//        onLayerReady(layer)
//
//        return view
//    }
//
//    func updateUIView(_ uiView: UIView, context: Context) {}
//}
