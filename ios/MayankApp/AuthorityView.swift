import SwiftUI
import MayankKit
import UniformTypeIdentifiers

struct AuthorityView: View {
    @EnvironmentObject var model: AppModel
    @State private var importing = false

    var body: some View {
        Page {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) {
                    Image(systemName: "lock.shield.fill").font(.title2).foregroundStyle(Theme.copper)
                        .accessibilityHidden(true)
                    Statement("Nothing leaves this phone.")
                }
                Note("This version makes no network requests. Drafts stay in this app's documents folder.")
            }
            .card(padding: 18)

            VStack(alignment: .leading, spacing: 10) {
                Eyebrow("Connection")
                Label(model.connection.banner, systemImage: "doc.text").font(.body)
                Label("Live connection: off", systemImage: "wifi.slash").font(.body)
                Note(ConnectionState.liveOffReason)
            }
            .card()

            VStack(alignment: .leading, spacing: 10) {
                Eyebrow("Data on this screen")
                VStack(alignment: .leading, spacing: 8) {
                    Button("Use sample data") { model.loadSample() }
                        .buttonStyle(SecondaryButtonStyle())
                    Button("Import a snapshot file") { importing = true }
                        .buttonStyle(SecondaryButtonStyle(color: Theme.copper))
                }
                Note("Export a snapshot on your Mac and send it to this phone yourself. Imports are read-only.")
                if let e = model.lastError { Text(e).font(.subheadline).foregroundStyle(Theme.coral) }
            }
            .card()

            VStack(alignment: .leading, spacing: 10) {
                Eyebrow("Pending drafts (\(model.pending.count))")
                if model.pending.isEmpty { Note("No drafts.") }
                ForEach(model.pending) { p in
                    VStack(alignment: .leading, spacing: 6) {
                        Text(p.kind.summary).font(.body).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                        HStack {
                            DraftNote()
                            Spacer()
                            Button("Discard", role: .destructive) { model.discard(p.id) }
                                .buttonStyle(SecondaryButtonStyle(color: Theme.coral))
                        }
                    }
                    .padding(12)
                    .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.raised))
                }
            }
            .card()
        }
        .navigationTitle("Authority").largeTitle()
        .chrome()
        .fileImporter(isPresented: $importing, allowedContentTypes: [.json]) { result in
            if case .success(let url) = result { model.importSnapshot(fileURL: url) }
        }
    }
}
