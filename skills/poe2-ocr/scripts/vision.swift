import Foundation
import Vision

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en-US"]
request.usesLanguageCorrection = false
let data = FileHandle.standardInput.readDataToEndOfFile()
try VNImageRequestHandler(data: data, options: [:]).perform([request])
for observation in request.results ?? [] {
    if let candidate = observation.topCandidates(1).first {
        let box = observation.boundingBox
        let line: [String: Any] = ["text": candidate.string, "score": candidate.confidence,
            "x": box.minX, "y": 1 - box.midY, "h": box.height]
        let json = try JSONSerialization.data(withJSONObject: line)
        print(String(decoding: json, as: UTF8.self))
    }
}
