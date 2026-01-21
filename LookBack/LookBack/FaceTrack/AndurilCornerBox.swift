import SwiftUI

struct AndurilCornerBox: Shape {
    var corner: CGFloat = 14

    func path(in rect: CGRect) -> Path {
        var p = Path()
        let c = min(corner, min(rect.width, rect.height) * 0.5)

        // top-left
        p.move(to: CGPoint(x: rect.minX, y: rect.minY + c))
        p.addLine(to: CGPoint(x: rect.minX, y: rect.minY))
        p.addLine(to: CGPoint(x: rect.minX + c, y: rect.minY))

        // top-right
        p.move(to: CGPoint(x: rect.maxX - c, y: rect.minY))
        p.addLine(to: CGPoint(x: rect.maxX, y: rect.minY))
        p.addLine(to: CGPoint(x: rect.maxX, y: rect.minY + c))

        // bottom-right
        p.move(to: CGPoint(x: rect.maxX, y: rect.maxY - c))
        p.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
        p.addLine(to: CGPoint(x: rect.maxX - c, y: rect.maxY))

        // bottom-left
        p.move(to: CGPoint(x: rect.minX + c, y: rect.maxY))
        p.addLine(to: CGPoint(x: rect.minX, y: rect.maxY))
        p.addLine(to: CGPoint(x: rect.minX, y: rect.maxY - c))

        return p
    }
}

struct FaceBoxesOverlay: View {
    let boxes: [FaceBox]

    var body: some View {
        GeometryReader { geo in
            ZStack {
                ForEach(boxes) { b in
                    // Corner brackets
                    AndurilCornerBox(corner: 16)
                        .stroke(Color.green.opacity(0.85), lineWidth: 2)
                        .shadow(color: Color.green.opacity(0.25), radius: 6)
                        .frame(width: b.rect.width, height: b.rect.height)
                        .position(x: b.rect.midX, y: b.rect.midY)

                    // Label pill (not constrained to box width)
                    labelPill(for: b)
                        .frame(width: 210, alignment: .leading)
                        .position(
                            x: clampedLabelX(for: b, in: geo.size),
                            y: clampedLabelY(for: b, in: geo.size)
                        )
                }
            }
        }
        .allowsHitTesting(false)
    }

    private func labelPill(for b: FaceBox) -> some View {
        HStack(spacing: 8) {
            Text(b.label)
                .lineLimit(1)
                .minimumScaleFactor(0.6)

            Spacer(minLength: 6)

            Text(String(format: "%0.0f%%", b.confidence * 100))
                .opacity(0.7)
        }
        .font(.system(size: 11, weight: .semibold, design: .monospaced))
        .foregroundStyle(Color.green.opacity(0.95))
        .padding(.vertical, 5)
        .padding(.horizontal, 8)
        .background(Color.black.opacity(0.55))
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(Color.green.opacity(0.45), lineWidth: 1)
        )
        .cornerRadius(10)
    }

    private func clampedLabelX(for b: FaceBox, in size: CGSize) -> CGFloat {
        let desired = b.rect.minX + 105
        return min(max(desired, 110), size.width - 110)
    }

    private func clampedLabelY(for b: FaceBox, in size: CGSize) -> CGFloat {
        let desired = b.rect.minY - 14
        return min(max(desired, 18), size.height - 18)
    }
}
