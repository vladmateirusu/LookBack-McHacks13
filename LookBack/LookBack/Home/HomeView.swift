import SwiftUI

struct HomeView: View {
    @State private var showCamera = false
    @State private var showPeople = false

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            VStack(spacing: 16) {
                Text("LookBack")
                    .font(.system(size: 28, weight: .semibold, design: .monospaced))
                    .foregroundStyle(.green.opacity(0.9))

                Text("Live view (back camera)")
                    .font(.system(size: 14, design: .monospaced))
                    .foregroundStyle(.green.opacity(0.6))

                Button {
                    showCamera = true
                } label: {
                    Text("Start Streaming")
                        .font(.system(size: 16, weight: .semibold, design: .monospaced))
                        .padding(.vertical, 12)
                        .padding(.horizontal, 18)
                        .background(Color.green.opacity(0.12))
                        .overlay(
                            RoundedRectangle(cornerRadius: 14)
                                .stroke(Color.green.opacity(0.6), lineWidth: 1)
                        )
                        .cornerRadius(14)
                        .foregroundStyle(.green.opacity(0.9))
                }

                Button {
                    showPeople = true
                } label: {
                    Text("People Viewer")
                        .font(.system(size: 14, weight: .semibold, design: .monospaced))
                        .padding(.vertical, 10)
                        .padding(.horizontal, 16)
                        .background(Color.green.opacity(0.08))
                        .overlay(
                            RoundedRectangle(cornerRadius: 14)
                                .stroke(Color.green.opacity(0.45), lineWidth: 1)
                        )
                        .cornerRadius(14)
                        .foregroundStyle(.green.opacity(0.85))
                }
                .padding(.top, 4)

                Spacer()
            }
            .padding(.top, 40)
            .padding(.horizontal, 20)
        }
        .fullScreenCover(isPresented: $showCamera) {
            CameraView()
        }
        .sheet(isPresented: $showPeople) {
            PeopleListView(store: .shared)
        }
    }
}
