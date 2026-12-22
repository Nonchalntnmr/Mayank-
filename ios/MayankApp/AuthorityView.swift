import SwiftUI
import MayankKit
import UniformTypeIdentifiers

struct AuthorityView: View {
    @EnvironmentObject var model: AppModel
    @State private var importing = false

    var body: some View {
        List {
            Section("Connection") {
                Label(model.connection.banner, systemImage: "doc.text")
                Label("Live connection: off", systemImage: "wifi.slash")
                Text(ConnectionState.liveOffReason).font(.footnote).foregroundStyle(Theme.dim)
            }.listRowBackground(Theme.panel)

            Section("Data on this screen") {
                Button("Use sample data") { model.loadSample() }
                Button("Import a snapshot file") { importing = true }
                Text("Export a snapshot on your Mac and send it to this phone yourself. Imports are read-only.")
                    .font(.footnote).foregroundStyle(Theme.dim)
                if let e = model.lastError { Text(e).foregroundStyle(Theme.copper) }
            }.listRowBackground(Theme.panel)

            Section("What leaves this phone") {
                Text("Nothing. This version makes no network requests. Drafts stay in this app's documents folder.")
            }.listRowBackground(Theme.panel)

            Section("Pending drafts (\(model.pending.count))") {
                if model.pending.isEmpty { Text("No drafts.").foregroundStyle(Theme.dim) }
                ForEach(model.pending) { p in
                    VStack(alignment: .leading, spacing: 2) {
                        Text(p.kind.summary)
                        if let w = p.watchID { Mono(w) }
                        DraftNote()
                    }
                    .swipeActions { Button("Discard", role: .destructive) { model.discard(p.id) } }
                }
            }.listRowBackground(Theme.panel)
        }
        .navigationTitle("Authority").inlineTitle()
        .chrome()
        .fileImporter(isPresented: $importing, allowedContentTypes: [.json]) { result in
            if case .success(let url) = result { model.importSnapshot(fileURL: url) }
        }
    }
}
