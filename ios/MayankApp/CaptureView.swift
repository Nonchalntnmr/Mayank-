import SwiftUI
import MayankKit

struct CaptureView: View {
    @EnvironmentObject var model: AppModel
    @State private var text = ""
    @State private var saved = false

    var body: some View {
        Form {
            Section("Note") {
                TextField("What did you just notice?", text: $text, axis: .vertical).lineLimit(3...8)
                Button("Keep as draft") {
                    if model.draft(.note(text: text), watchID: nil) { text = ""; saved = true }
                }
                DraftNote()
                if saved { Text("Kept on this phone.").font(.footnote).foregroundStyle(Theme.cyan) }
                if let e = model.lastError { Text(e).foregroundStyle(Theme.copper) }
            }
            Section("Not available yet") {
                Label("Voice: needs a device build", systemImage: "mic.slash")
                Label("Camera: needs a device build", systemImage: "camera")
            }.foregroundStyle(Theme.dim)
        }
        .navigationTitle("Capture").inlineTitle()
        .chrome()
    }
}
