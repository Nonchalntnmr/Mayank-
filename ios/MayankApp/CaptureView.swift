import SwiftUI
import MayankKit

struct CaptureView: View {
    @EnvironmentObject var model: AppModel
    @State private var text = ""
    @State private var saved = false
    @FocusState private var writing: Bool

    var body: some View {
        Form {
            Section("Note") {
                TextField("What did you just notice?", text: $text, axis: .vertical).lineLimit(3...8)
                    .focused($writing)
                Button("Keep as draft") {
                    // The keyboard closes once the note is kept: open, it covers the tab bar.
                    if model.draft(.note(text: text), watchID: nil) { text = ""; saved = true; writing = false }
                }
                DraftNote()
                if saved { Text("Kept on this phone.").font(.footnote).foregroundStyle(Theme.cyan) }
                if let e = model.lastError { Text(e).foregroundStyle(Theme.copper) }
            }
            Section("Not available yet") {
                // Not built at all, on any build: a device build alone would not add them.
                Label("Voice: not built yet", systemImage: "mic.slash")
                Label("Camera: not built yet", systemImage: "camera")
            }.foregroundStyle(Theme.dim)
        }
        .keyboardDone { writing = false }
        .navigationTitle("Capture").inlineTitle()
        .chrome()
    }
}
