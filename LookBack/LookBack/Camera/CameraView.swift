import SwiftUI

struct CameraView: View {
    @Environment(\.dismiss) private var dismiss

    @StateObject private var camera = CameraService()
    @StateObject private var faceTracker = FaceBoxTracker(peopleStore: .shared)

    @State private var showPeople = false
    @State private var didBindVideoOutputDelegate = false

    var body: some View {
        ZStack {
            CameraPreview(session: camera.session) { layer in
                faceTracker.setPreviewLayer(layer)
            }
            .ignoresSafeArea()

            hudOverlay

            // IMPORTANT: value, not Binding
            FaceBoxesOverlay(boxes: faceTracker.boxes)
                .ignoresSafeArea()

            statusOverlay
        }
        .onAppear {
            faceTracker.reset()
            faceTracker.markDelegateQueue()

            didBindVideoOutputDelegate = false
            camera.start()
        }
        .onDisappear {
            camera.stop()
            faceTracker.reset()
            didBindVideoOutputDelegate = false
        }
        .onReceive(camera.$status) { status in
            guard status == .ready else {
                didBindVideoOutputDelegate = false
                return
            }

            // Bind exactly once per camera session
            if !didBindVideoOutputDelegate {
//                $faceTracker.markDelegateQueue
                camera.setVideoOutputDelegate(
                    faceTracker,
                    queue: faceTracker.sampleQueue
                )

                faceTracker.reset()
                didBindVideoOutputDelegate = true
            }
        }
        .sheet(isPresented: $showPeople) {
            PeopleListView(store: .shared)
        }
    }

    // MARK: - HUD

    private var hudOverlay: some View {
        ZStack {
            LinearGradient(
                colors: [
                    .black.opacity(0.55),
                    .clear,
                    .clear,
                    .black.opacity(0.55)
                ],
                startPoint: .top,
                endPoint: .bottom
            )
            .ignoresSafeArea()

            VStack {
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("LOOKBACK // LIVE")
                            .font(.system(size: 14, weight: .semibold, design: .monospaced))
                        Text("BACK CAM")
                            .font(.system(size: 12, design: .monospaced))
                            .opacity(0.7)
                    }
                    .foregroundStyle(Color.green.opacity(0.85))

                    Spacer()

                    Button {
                        showPeople = true
                    } label: {
                        hudButton("PEOPLE")
                    }

                    Button {
                        dismiss()
                    } label: {
                        hudButton("CLOSE")
                    }
                }
                .padding(.top, 14)
                .padding(.horizontal, 14)

                Spacer()

                HStack {
                    Text(camera.status == .ready ? "STREAM: ON" : "STREAM: OFF")
                        .font(.system(size: 12, weight: .semibold, design: .monospaced))
                        .foregroundStyle(Color.green.opacity(0.85))

                    Spacer()

                    Text(Date.now, style: .time)
                        .font(.system(size: 12, design: .monospaced))
                        .foregroundStyle(Color.green.opacity(0.65))
                }
                .padding(.horizontal, 14)
                .padding(.bottom, 16)
            }
        }
    }

    private func hudButton(_ title: String) -> some View {
        Text(title)
            .font(.system(size: 12, weight: .semibold, design: .monospaced))
            .padding(.vertical, 8)
            .padding(.horizontal, 10)
            .background(Color.black.opacity(0.35))
            .overlay(
                RoundedRectangle(cornerRadius: 12)
                    .stroke(Color.green.opacity(0.45), lineWidth: 1)
            )
            .cornerRadius(12)
            .foregroundStyle(Color.green.opacity(0.9))
    }

    // MARK: - Status Overlay

    @ViewBuilder
    private var statusOverlay: some View {
        switch camera.status {
        case .idle, .configuring, .ready:
            EmptyView()

        case .requestingPermission:
            banner("Requesting camera permission…")

        case .unauthorized:
            VStack(spacing: 10) {
                banner("Camera access denied.")
                Text("Enable it in Settings → Privacy & Security → Camera.")
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundStyle(Color.green.opacity(0.75))
            }

        case .failed(let msg):
            banner("Camera error: \(msg)")
        }
    }

    private func banner(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 12, weight: .semibold, design: .monospaced))
            .foregroundStyle(Color.green.opacity(0.9))
            .padding(.vertical, 10)
            .padding(.horizontal, 12)
            .background(Color.black.opacity(0.55))
            .overlay(
                RoundedRectangle(cornerRadius: 14)
                    .stroke(Color.green.opacity(0.45), lineWidth: 1)
            )
            .cornerRadius(14)
            .padding(.top, 60)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
    }
}
