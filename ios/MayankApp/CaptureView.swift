import SwiftUI
import MayankKit

struct CaptureView: View {
    @EnvironmentObject var model: AppModel
    @State private var text = ""
    @State private var saved = false
    @FocusState private var writing: Bool

    var body: some View {
        Page {
            VStack(alignment: .leading, spacing: 12) {
                Eyebrow("Note")
                TextField("What did you just notice?", text: $text, axis: .vertical)
                    .lineLimit(4...10)
                    .font(.body)
                    .focused($writing)
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.raised))
                    .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .stroke(writing ? Theme.copper.opacity(0.6) : Theme.line, lineWidth: writing ? 1 : 0.5))
                Button("Keep as draft") {
                    // The keyboard closes once the note is kept: open, it covers the tab bar.
                    if model.draft(.note(text: text), watchID: nil) { text = ""; saved = true; writing = false }
                }
                .buttonStyle(PrimaryButtonStyle())
                DraftNote()
                if saved {
                    Label("Kept on this phone.", systemImage: "checkmark.circle").font(.subheadline).foregroundStyle(Theme.cyan)
                }
                if let e = model.lastError { Text(e).font(.subheadline).foregroundStyle(Theme.coral) }
            }
            .card()

            VStack(alignment: .leading, spacing: 10) {
                Eyebrow("Not available yet")
                // Not built at all, on any build: a device build alone would not add them.
                Label("Voice: not built yet", systemImage: "mic.slash").font(.body).foregroundStyle(Theme.ink2)
                Label("Camera: not built yet", systemImage: "camera").font(.body).foregroundStyle(Theme.ink2)
            }
            .card()
        }
        .keyboardDone { writing = false }
        .navigationTitle("Capture").largeTitle()
        .chrome()
    }
}
