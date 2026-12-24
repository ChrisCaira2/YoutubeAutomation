// Finds what a viewer looks at in each picture, with the vision tools built into macOS. Free and offline.
// Usage: find_focus PICTURE...   Prints one JSON line per picture: {"file", "faces": [[x, y, w, h]], "eyes": [[x, y, w, h]]}
// Boxes are fractions of the picture, measured from the top left. "eyes" is where attention lands, strongest first.
import Foundation
import Vision

func box(_ b: CGRect) -> [Double] { [b.minX, 1 - b.maxY, b.width, b.height].map { Double($0) } }

for path in CommandLine.arguments.dropFirst() {
    let faces = VNDetectFaceRectanglesRequest()
    let eyes = VNGenerateAttentionBasedSaliencyImageRequest()
    var line: [String: Any] = ["file": path]
    do {
        try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([faces, eyes])
        line["faces"] = (faces.results ?? []).map { box($0.boundingBox) }
        line["eyes"] = (eyes.results?.first?.salientObjects ?? []).sorted { $0.confidence > $1.confidence }.map { box($0.boundingBox) }
    } catch {
        line["error"] = error.localizedDescription
    }
    print(String(data: try! JSONSerialization.data(withJSONObject: line), encoding: .utf8)!)
}
