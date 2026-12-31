// Reads one page image with macOS Vision; prints each word as: x0 top x1 text (fractions of page size, tab-separated).
import Foundation
import Vision
import AppKit
let img = NSImage(contentsOfFile: CommandLine.arguments[1])!
let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil)!
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
try VNImageRequestHandler(cgImage: cg).perform([req])
for o in req.results ?? [] {
    guard let c = o.topCandidates(1).first else { continue }
    let s = c.string
    var i = s.startIndex
    while i < s.endIndex {
        if s[i] == " " { i = s.index(after: i); continue }
        let e = s[i...].firstIndex(of: " ") ?? s.endIndex
        if let b = try? c.boundingBox(for: i..<e)?.boundingBox {
            print("\(b.minX)\t\(1 - o.boundingBox.midY)\t\(b.maxX)\t\(s[i..<e])")
        }
        i = e
    }
}
