import SwiftUI
import MayankKit

struct MindView: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        List(model.records) { r in
            NavigationLink {
                RecordView(watchID: r.id)
            } label: {
                VStack(alignment: .leading, spacing: 4) {
                    Text(r.hypothesis).font(.headline)
                    HStack {
                        Mono(r.id)
                        if r.stopped { Tag(text: "stopped") }
                    }
                    Text("\(r.counts?.open ?? 0) open, \(r.counts?.reopened ?? 0) reopened, \(r.counts?.resolved ?? 0) resolved")
                        .font(.footnote).foregroundStyle(Theme.dim)
                }
            }
            .listRowBackground(Theme.panel)
        }
        .navigationTitle("Mind").inlineTitle()
        .chrome()
    }
}

struct RecordView: View {
    @EnvironmentObject var model: AppModel
    let watchID: String
    @State private var correcting: Assumption?
    @State private var correctionText = ""
    @State private var adding = false
    @State private var newText = ""

    var body: some View {
        if let r = model.record(id: watchID) {
            List {
                Section("Wording") {
                    Text(r.hypothesis).font(.title3)
                    ForEach(Array(r.versions.enumerated().reversed()), id: \.offset) { i, v in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(i == r.versions.count - 1 ? "Now" : "Earlier").font(.caption).foregroundStyle(Theme.dim)
                            Text(v.wording)
                            if let why = v.why { Text("why: \(why)").font(.footnote).foregroundStyle(Theme.dim) }
                            if let at = v.at { Mono(at) }
                        }
                    }
                }.listRowBackground(Theme.panel)

                Section("Assumptions") {
                    if r.assumptionsUnknown {
                        Text("The model's reply could not be read, so this list is not \"none\".")
                            .font(.footnote).foregroundStyle(Theme.copper)
                    }
                    ForEach(r.assumptions) { a in
                        VStack(alignment: .leading, spacing: 6) {
                            HStack { Mono(a.id); Tag(text: a.status.raw, color: Theme.cyan) }
                            Text(a.text)
                            if let was = a.was { Text("was: \(was)").font(.footnote).foregroundStyle(Theme.dim) }
                            ForEach(model.drafts(forAssumption: a.id, watchID: r.id)) { d in
                                VStack(alignment: .leading) { Text("draft: \(d.kind.summary)").font(.caption); DraftNote() }
                            }
                            HStack {
                                Button("Confirm") { model.draft(.assumption(assumptionID: a.id, action: "confirm", text: nil), watchID: r.id) }
                                Button("Correct") { correctionText = ""; correcting = a }
                                Button("Drop", role: .destructive) { model.draft(.assumption(assumptionID: a.id, action: "drop", text: nil), watchID: r.id) }
                            }.buttonStyle(.bordered).font(.footnote)
                        }
                    }
                    Button("Add an assumption") { newText = ""; adding = true }
                }.listRowBackground(Theme.panel)

                Section("Objections") {
                    if r.objections.isEmpty { Text("None.").foregroundStyle(Theme.dim) }
                    ForEach(r.objections) { o in
                        NavigationLink {
                            ObjectionDetailView(watchID: r.id, objectionID: o.id)
                        } label: {
                            VStack(alignment: .leading, spacing: 4) {
                                HStack {
                                    Tag(text: o.state.raw, color: o.state.isLive ? Theme.copper : Theme.dim)
                                    Tag(text: o.strength.raw, color: Theme.strength(o.strength))
                                }
                                Text(o.text)
                            }
                        }
                    }
                }.listRowBackground(Theme.panel)

                Section("Decision history") {
                    if r.history.isEmpty { Text("No decisions yet.").foregroundStyle(Theme.dim) }
                    ForEach(Array(r.history.enumerated()), id: \.offset) { _, h in
                        VStack(alignment: .leading, spacing: 2) {
                            Text("\(h.decision.raw): \(h.alertText ?? h.objection ?? "")")
                            if let why = h.why { Text(why).font(.footnote).foregroundStyle(Theme.dim) }
                            if let to = h.to { Text("new wording: \(to)").font(.footnote) }
                            if let at = h.at { Mono(at) }
                        }
                    }
                }.listRowBackground(Theme.panel)

                Section("Supporting notes") {
                    if r.support.isEmpty { Text("None read as supporting.").foregroundStyle(Theme.dim) }
                    ForEach(Array(r.support.enumerated()), id: \.offset) { _, s in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(s.text)
                            if let w = s.why { Text("why: \(w)").font(.footnote).foregroundStyle(Theme.dim) }
                            if let o = s.origin { Mono(o) }
                            if let h = s.sha256 { Mono(h) }
                        }
                    }
                }.listRowBackground(Theme.panel)

                Section("What the last test could not decide") {
                    if let t = r.test {
                        Text("read \(t.considered ?? 0) of \(t.notes ?? 0) notes")
                        Text("unjudged: \(t.unjudged ?? 0), unverified: \(t.unverified ?? 0)")
                        Text("unread: \(t.unread.count), uncovered: \(t.uncovered.count)")
                        if let at = t.at { Mono(at) }
                    } else {
                        Text("No test has run.").foregroundStyle(Theme.dim)
                    }
                }.listRowBackground(Theme.panel)
            }
            .navigationTitle("Record").inlineTitle()
            .chrome()
            .alert("Correct assumption", isPresented: Binding(get: { correcting != nil }, set: { if !$0 { correcting = nil } })) {
                TextField("Corrected words", text: $correctionText)
                Button("Keep draft") {
                    if let a = correcting {
                        model.draft(.assumption(assumptionID: a.id, action: "correct", text: correctionText), watchID: r.id)
                    }
                    correcting = nil
                }
                Button("Cancel", role: .cancel) { correcting = nil }
            } message: { Text("Saved as a draft on this phone only.") }
            .alert("Add an assumption", isPresented: $adding) {
                TextField("Assumption", text: $newText)
                Button("Keep draft") { model.draft(.addAssumption(text: newText), watchID: r.id) }
                Button("Cancel", role: .cancel) {}
            } message: { Text("Saved as a draft on this phone only.") }
        } else {
            Text("This record is no longer loaded.").chrome()
        }
    }
}
