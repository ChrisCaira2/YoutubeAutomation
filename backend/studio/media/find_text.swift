// Finds writing in pictures with the text recognition built into macOS. Free and offline.
// Usage: find_text PICTURE...   Prints one JSON line per picture: {"file", "found": [{"text", "confidence", "box": [x, y, w, h]}]}
// Boxes are fractions of the picture, measured from the top left.
import Foundation
import Vision

for path in CommandLine.arguments.dropFirst() {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false  // the writing is gibberish, so don't turn it into real words
    request.minimumTextHeight = 0.012
    var line: [String: Any] = ["file": path]
    do {
        try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([request])
        line["found"] = (request.results ?? []).compactMap { seen -> [String: Any]? in
            guard let best = seen.topCandidates(1).first else { return nil }
            let b = seen.boundingBox
            return ["text": best.string, "confidence": Double(best.confidence), "box": [b.minX, 1 - b.maxY, b.width, b.height].map { Double($0) }]
        }
    } catch {
        line["error"] = error.localizedDescription
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: line), encoding: .utf8)!)
}
