//import SwiftUI
//
//struct FaceTuningPanel: View {
//    @ObservedObject var tracker: FaceBoxTracker
//    @State private var expanded = true
//
//    var body: some View {
//        VStack(alignment: .leading, spacing: 10) {
//            header
//
//            if expanded {
//                Group {
//                    // We bind directly to the @Published tuning property
//                    intSlider(
//                        title: "detectEveryNFrames",
//                        value: tracker.tuning.detectEveryNFrames,
//                        range: 1...20
//                    ) { tracker.tuning.detectEveryNFrames = $0 }
//
//                    floatSlider(
//                        title: "minTrackConfidence",
//                        value: tracker.tuning.minTrackConfidence,
//                        range: 0.05...0.95,
//                        step: 0.01
//                    ) { tracker.tuning.minTrackConfidence = $0 }
//
//                    intSlider(
//                        title: "maxTracks",
//                        value: tracker.tuning.maxTracks,
//                        range: 1...16
//                    ) { tracker.tuning.maxTracks = $0 }
//
//                    cgSlider(
//                        title: "minFaceArea",
//                        value: tracker.tuning.minFaceArea,
//                        range: 0.001...0.05,
//                        step: 0.001
//                    ) { tracker.tuning.minFaceArea = $0 }
//
//                    cgSlider(
//                        title: "iouThreshold",
//                        value: tracker.tuning.iouThreshold,
//                        range: 0.0...0.6,
//                        step: 0.01
//                    ) { tracker.tuning.iouThreshold = $0 }
//
//                    cgSlider(
//                        title: "smoothAlpha",
//                        value: tracker.tuning.smoothAlpha,
//                        range: 0.05...0.90,
//                        step: 0.01
//                    ) { tracker.tuning.smoothAlpha = $0 }
//                }
//            }
//        }
//        .padding(12)
//        .frame(width: 320)
//        .background(Color.black.opacity(0.60))
//        .overlay(
//            RoundedRectangle(cornerRadius: 16)
//                .stroke(Color.green.opacity(0.45), lineWidth: 1)
//        )
//        .cornerRadius(16)
//        .shadow(color: Color.green.opacity(0.18), radius: 14)
//    }
//
//    private var header: some View {
//        HStack {
//            Text("TRACKER // TUNING")
//                .font(.system(size: 12, weight: .semibold, design: .monospaced))
//                .foregroundStyle(Color.green.opacity(0.9))
//
//            Spacer()
//
//            Button {
//                expanded.toggle()
//            } label: {
//                Text(expanded ? "HIDE" : "SHOW")
//                    .font(.system(size: 11, weight: .semibold, design: .monospaced))
//                    .foregroundStyle(Color.green.opacity(0.9))
//                    .padding(.vertical, 6)
//                    .padding(.horizontal, 10)
//                    .background(Color.black.opacity(0.35))
//                    .overlay(
//                        RoundedRectangle(cornerRadius: 10)
//                            .stroke(Color.green.opacity(0.45), lineWidth: 1)
//                    )
//                    .cornerRadius(10)
//            }
//        }
//    }
//
//    // MARK: - Slider builders (No changes needed here, just logic fixes above)
//
//    private func intSlider(title: String, value: Int, range: ClosedRange<Int>, onSet: @escaping (Int) -> Void) -> some View {
//        VStack(alignment: .leading, spacing: 6) {
//            HStack {
//                Text(title)
//                Spacer()
//                Text("\(value)").opacity(0.8)
//            }
//            .font(.system(size: 11, weight: .semibold, design: .monospaced))
//            .foregroundStyle(Color.green.opacity(0.85))
//
//            Slider(
//                value: Binding(
//                    get: { Double(value) },
//                    set: { onSet(Int($0.rounded())) }
//                ),
//                in: Double(range.lowerBound)...Double(range.upperBound),
//                step: 1
//            )
//            .tint(.green.opacity(0.85))
//        }
//    }
//
//    private func floatSlider(title: String, value: Float, range: ClosedRange<Double>, step: Double, onSet: @escaping (Float) -> Void) -> some View {
//        VStack(alignment: .leading, spacing: 6) {
//            HStack {
//                Text(title)
//                Spacer()
//                Text(String(format: "%.2f", value)).opacity(0.8)
//            }
//            .font(.system(size: 11, weight: .semibold, design: .monospaced))
//            .foregroundStyle(Color.green.opacity(0.85))
//
//            Slider(
//                value: Binding(
//                    get: { Double(value) },
//                    set: { onSet(Float($0)) }
//                ),
//                in: range,
//                step: step
//            )
//            .tint(.green.opacity(0.85))
//        }
//    }
//
//    private func cgSlider(title: String, value: CGFloat, range: ClosedRange<Double>, step: Double, onSet: @escaping (CGFloat) -> Void) -> some View {
//        VStack(alignment: .leading, spacing: 6) {
//            HStack {
//                Text(title)
//                Spacer()
//                Text(String(format: "%.3f", Double(value))).opacity(0.8)
//            }
//            .font(.system(size: 11, weight: .semibold, design: .monospaced))
//            .foregroundStyle(Color.green.opacity(0.85))
//
//            Slider(
//                value: Binding(
//                    get: { Double(value) },
//                    set: { onSet(CGFloat($0)) }
//                ),
//                in: range,
//                step: step
//            )
//            .tint(.green.opacity(0.85))
//        }
//    }
//}
