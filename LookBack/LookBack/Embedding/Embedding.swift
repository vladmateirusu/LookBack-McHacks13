////
////  Embedding.swift
////  LookBack
////
////  Created by Jacob Leader on 2026-01-17.
////
//
//import Vision
//import CoreImage
//
//// Add property
//private var faceRecognitionModel: VNCoreMLModel?   // load once
//
//// In init or viewDidLoad
//func loadModel() {
//    guard let url = Bundle.main.url(forResource: "arcface_resnet50", withExtension: "mlmodelc") else { return }
//    do {
//        let config = MLModelConfiguration()
//        config.computeUnits = .all   // or .cpuAndNeuralEngine
//        let model = try MLModel(contentsOf: url, configuration: config)
//        faceRecognitionModel = try VNCoreMLModel(for: model)
//    } catch { print(error) }
//}
//
//// In detectAndAssociate or after track update
//func extractEmbedding(pixelBuffer: CVPixelBuffer, bbox: CGRect) -> [Float]? {
//    guard let model = faceRecognitionModel else { return nil }
//
//    // Crop + resize + normalize (BGR→RGB, mean/std from insightface, usually /127.5 -1)
//    guard let cropped = cropResizeNormalize(pixelBuffer: pixelBuffer, rect: bbox) else { return nil }
//
//    let request = VNCoreMLRequest(model: model) { request, error in
//        // handle async if needed
//    }
//    request.imageCropAndScaleOption = .scaleFill   // usually not needed if pre-cropped
//
//    let handler = VNImageRequestHandler(cvPixelBuffer: cropped)
//    try? handler.perform([request])
//
//    guard let result = request.results?.first as? VNCoreMLFeatureValueObservation,
//          let embedding = result.featureValue.multiArrayValue else { return nil }
//
//    // Convert MLMultiArray → [Float]
//    let ptr = try? UnsafeBufferPointer<Float>(embedding)
//    return ptr.map { Array($0) }   // 512 floats
//}
