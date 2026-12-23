// Draws the app icon: MayankApp/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png.
// A copper ring left open at the top right, a cyan dot arriving at the opening (a note coming in), and an ivory
// point at the centre (the hypothesis), on the page's warm black. Run from ios/:
//   swift scripts/make-icon.swift MayankApp/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png
import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers
let N: CGFloat = 1024
let cs = CGColorSpace(name: CGColorSpace.sRGB)!
let ctx = CGContext(data: nil, width: Int(N), height: Int(N), bitsPerComponent: 8, bytesPerRow: 0, space: cs,
                    bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
func rgb(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor { CGColor(colorSpace: cs, components: [r, g, b, a])! }
// background: warm black, a little light from above
let bg = CGGradient(colorsSpace: cs, colors: [rgb(0.13, 0.10, 0.075), rgb(0.020, 0.016, 0.012)] as CFArray, locations: [0, 1])!
ctx.drawRadialGradient(bg, startCenter: CGPoint(x: N * 0.5, y: N * 0.62), startRadius: 0,
                       endCenter: CGPoint(x: N * 0.5, y: N * 0.5), endRadius: N * 0.78, options: [.drawsAfterEndLocation])
let c = CGPoint(x: N / 2, y: N / 2), R: CGFloat = 300, W: CGFloat = 62
let gapCentre: CGFloat = 45 * .pi / 180, gap: CGFloat = 52 * .pi / 180
// a faint inner ring for depth
ctx.setStrokeColor(rgb(0.937, 0.910, 0.859, 0.10)); ctx.setLineWidth(5)
ctx.addArc(center: c, radius: 196, startAngle: 0, endAngle: 2 * .pi, clockwise: false); ctx.strokePath()
// the copper ring, open at the top right: a soft glow, then the ring filled with a copper gradient
let arc = CGMutablePath()
arc.addArc(center: c, radius: R, startAngle: gapCentre + gap / 2, endAngle: gapCentre - gap / 2 + 2 * .pi, clockwise: false)
let ring = arc.copy(strokingWithWidth: W, lineCap: .round, lineJoin: .round, miterLimit: 10)
ctx.saveGState()
ctx.setShadow(offset: .zero, blur: 60, color: rgb(0.839, 0.576, 0.373, 0.55))
ctx.addPath(ring); ctx.setFillColor(rgb(0.839, 0.576, 0.373)); ctx.fillPath()
ctx.restoreGState()
ctx.saveGState()
ctx.addPath(ring); ctx.clip()
let copper = CGGradient(colorsSpace: cs, colors: [rgb(0.95, 0.70, 0.49), rgb(0.839, 0.576, 0.373), rgb(0.62, 0.38, 0.21)] as CFArray,
                        locations: [0, 0.5, 1])!
ctx.drawLinearGradient(copper, start: CGPoint(x: N * 0.3, y: N * 0.85), end: CGPoint(x: N * 0.7, y: N * 0.15), options: [])
ctx.restoreGState()
// the cyan dot arriving at the opening
let d = CGPoint(x: c.x + R * cos(gapCentre), y: c.y + R * sin(gapCentre)), r: CGFloat = 44
ctx.saveGState()
ctx.setShadow(offset: .zero, blur: 40, color: rgb(0.525, 0.788, 0.812, 0.7))
ctx.setFillColor(rgb(0.525, 0.788, 0.812)); ctx.fillEllipse(in: CGRect(x: d.x - r, y: d.y - r, width: 2 * r, height: 2 * r))
ctx.restoreGState()
// the hypothesis at the centre: a small ivory point
ctx.setFillColor(rgb(0.937, 0.910, 0.859, 0.92)); ctx.fillEllipse(in: CGRect(x: c.x - 20, y: c.y - 20, width: 40, height: 40))
let out = URL(fileURLWithPath: CommandLine.arguments[1])
let dest = CGImageDestinationCreateWithURL(out as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, ctx.makeImage()!, nil); CGImageDestinationFinalize(dest)
print("wrote", out.lastPathComponent)
