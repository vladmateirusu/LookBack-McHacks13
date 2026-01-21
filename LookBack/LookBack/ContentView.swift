//
//  ContentView.swift
//  LookBack
//
//  Created by Jacob Leader on 2026-01-17.
//

/*
 AVCaptureSession
    ↓ (CMSampleBuffer)
 Vision: Face Detection + Tracking
    ↓ (VNFaceObservation + Track IDs)
 CoreML: Face Recognition (Embeddings)
    ↓ (PersonID)
 Data Layer: Info Resolution
    ↓ (PersonProfile)
 UI Layer: HUD Overlay
 */

import SwiftUI

struct ContentView: View {
    var body: some View {
        ZStack {
            HomeView()
        }
    }
}

#Preview {
    ContentView()
}
