//
//  PeopleListView.swift
//  LookBack
//
//  Created by Jacob Leader on 2026-01-18.
//

import SwiftUI
import UIKit

// MARK: - UIImage rotation helper (90° counter-clockwise)
private extension UIImage {
    func rotated90CCW() -> UIImage {
        let newSize = CGSize(width: size.height, height: size.width)

        UIGraphicsBeginImageContextWithOptions(newSize, false, scale)
        defer { UIGraphicsEndImageContext() }

        guard let ctx = UIGraphicsGetCurrentContext() else { return self }

        // Move origin to center of new canvas, rotate, then draw centered
        ctx.translateBy(x: newSize.width / 2, y: newSize.height / 2)
        ctx.rotate(by: -.pi / 2)

        draw(in: CGRect(
            x: -size.width / 2,
            y: -size.height / 2,
            width: size.width,
            height: size.height
        ))

        return UIGraphicsGetImageFromCurrentImageContext() ?? self
    }
}

struct PeopleListView: View {
    @ObservedObject var store: PeopleStore = .shared

    @State private var search = ""

    var filtered: [PersonInstance] {
        let q = search.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if q.isEmpty { return store.people }
        return store.people.filter {
            ($0.name ?? "").lowercased().contains(q) ||
            ($0.linkedinURL ?? "").lowercased().contains(q) ||
            $0.identifyState.rawValue.lowercased().contains(q) ||
            $0.summaryState.rawValue.lowercased().contains(q) ||
            $0.identifyState != .tracking
        }
    }

    var body: some View {
        NavigationStack {
            ZStack {
                Color.black.ignoresSafeArea()

                List {
                    ForEach(filtered) { p in
                        
                        NavigationLink {
                            PersonDetailView(personID: p.id, store: store)
                        } label: {
                            PersonRow(person: p)
                        }
                        .listRowBackground(Color.black.opacity(0.85))
                    }
                }
                .scrollContentBackground(.hidden)
            }
            .navigationTitle("People")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarColorScheme(.dark, for: .navigationBar)
            .toolbarBackground(Color.black, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always))
        }
        .tint(.green.opacity(0.9))
    }
}

private struct PersonRow: View {
    let person: PersonInstance

    var body: some View {
        HStack(spacing: 12) {

            if let d = person.thumbnailJPEG,
               let ui0 = UIImage(data: d) {

                let ui = ui0.rotated90CCW()

                Image(uiImage: ui)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 42, height: 42)
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                    .overlay(
                        RoundedRectangle(cornerRadius: 10)
                            .stroke(Color.green.opacity(0.35), lineWidth: 1)
                    )
            } else {
                RoundedRectangle(cornerRadius: 10)
                    .fill(Color.green.opacity(0.10))
                    .frame(width: 42, height: 42)
                    .overlay(
                        RoundedRectangle(cornerRadius: 10)
                            .stroke(Color.green.opacity(0.35), lineWidth: 1)
                    )
                    .overlay(
                        Text("LB")
                            .font(.system(size: 12, weight: .semibold, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.8))
                    )
            }

            VStack(alignment: .leading, spacing: 4) {
                Text(((person.name?.isEmpty == false) ? person.name! : "UNKNOWN")
                    .replacingOccurrences(of: "-", with: " ")
                    .uppercased()
                )
                .font(.system(size: 14, weight: .semibold, design: .monospaced))
                    .foregroundStyle(Color.green.opacity(0.9))

                Text(statusLine(person))
                    .font(.system(size: 12, design: .monospaced))
                    .foregroundStyle(Color.green.opacity(0.65))
                    .lineLimit(2)
            }

            Spacer()

            Text(timeAgo(person.lastSeen))
                .font(.system(size: 11, design: .monospaced))
                .foregroundStyle(Color.green.opacity(0.55))
        }
        .padding(.vertical, 6)
    }

    private func statusLine(_ p: PersonInstance) -> String {
        let id = "ID:\(p.identifyState.rawValue.uppercased())"
        let sm = "SUM:\(p.summaryState.rawValue.uppercased())"
        if let li = p.linkedinURL, !li.isEmpty {
            return "\(id)  \(sm)  •  \(li)"
        }
        return "\(id)  \(sm)"
    }

    private func timeAgo(_ d: Date) -> String {
        let s = Int(Date().timeIntervalSince(d))
        if s < 60 { return "\(s)s" }
        let m = s / 60
        if m < 60 { return "\(m)m" }
        let h = m / 60
        return "\(h)h"
    }
}

private struct PersonDetailView: View {
    let personID: UUID
    @ObservedObject var store: PeopleStore

    var person: PersonInstance? { store.person(id: personID) }

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let p = person {

                        // ✅ Show image in expanded person view (rotated 90° CCW)
                        if let d = p.thumbnailJPEG, let ui0 = UIImage(data: d) {
                            let ui = ui0.rotated90CCW()

                            Image(uiImage: ui)
                                .resizable()
                                .scaledToFit()
                                .frame(maxWidth: .infinity)
                                .frame(height: 220)
                                .clipShape(RoundedRectangle(cornerRadius: 18))
                                .overlay(
                                    RoundedRectangle(cornerRadius: 18)
                                        .stroke(Color.green.opacity(0.35), lineWidth: 1)
                                )
                                .padding(.bottom, 6)
                        }

                        Text((p.name?.isEmpty == false) ? p.name! : "UNKNOWN")
                            .font(.system(size: 18, weight: .semibold, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.9))

                        Text("Identify: \(p.identifyState.rawValue.uppercased())")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.7))

                        Text("Summary: \(p.summaryState.rawValue.uppercased())")
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.7))

                        if let li = p.linkedinURL, !li.isEmpty {
                            Text("LinkedIn: \(li)")
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundStyle(Color.green.opacity(0.7))
                                .textSelection(.enabled)
                        }

                        Divider().opacity(0.35)

                        Text(p.summary ?? (p.summaryState == .fetching ? "Fetching summary…" : "No summary"))
                            .font(.system(size: 13, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.85))
                            .textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .leading)

                    } else {
                        Text("Missing person.")
                            .font(.system(size: 14, design: .monospaced))
                            .foregroundStyle(Color.green.opacity(0.8))
                    }
                }
                .padding(16)
            }
        }
        .navigationTitle("Details")
        .navigationBarTitleDisplayMode(.inline)
    }
}
