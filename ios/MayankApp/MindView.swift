import SwiftUI
import MayankKit

struct MindView: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        List {
            Section("You, measured") { CalibrationView(calibration: Calibration(model.records)) }
                .listRowBackground(Theme.panel)
            Section("Hypotheses") { ForEach(model.records) { r in row(r) } }
        }
        .navigationTitle("Mind").inlineTitle()
        .chrome()
    }

    func row(_ r: WatchRecord) -> some View {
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
}

/// The person measured alone, across the loaded records: the same totals the server's watch report gives.
struct CalibrationView: View {
    let calibration: Calibration
    var body: some View {
        let c = calibration
        VStack(alignment: .leading, spacing: 4) {
            Text("\(c.predictions) prediction\(c.predictions == 1 ? "" : "s"), \(c.outcomes) verdict\(c.outcomes == 1 ? "" : "s")")
            if c.expectedThreatGiven > 0 {
                Text("You named the threat you expected \(c.expectedThreatGiven) time\(c.expectedThreatGiven == 1 ? "" : "s"); MAYANK found it too \(c.expectedThreatFound) time\(c.expectedThreatFound == 1 ? "" : "s").")
                    .font(.footnote)
            }
            if let b = c.brier {
                Text("Brier \(b, specifier: "%.3f") over \(c.scored) scored (0 is perfect; always saying 50 scores 0.25)")
                    .font(.footnote)
            } else {
                Text("Not scored yet: a score needs how sure you were and your verdict on the same hypothesis.")
                    .font(.footnote).foregroundStyle(Theme.dim)
            }
            if c.predictions > c.beforeResults {
                Text("\(c.predictions - c.beforeResults) given after results were shown, so they say less.")
                    .font(.footnote).foregroundStyle(Theme.dim)
            }
        }
    }
}

struct RecordView: View {
    @EnvironmentObject var model: AppModel
    let watchID: String
    @State private var correcting: Assumption?
    @State private var correctionText = ""
    @State private var adding = false
    @State private var newText = ""
    @State private var predicting = false
    @State private var sure = ""
    @State private var expected = ""
    @State private var reopenRef: String?
    @State private var reopenWhy = ""

    var body: some View {
        if let r = model.record(id: watchID) {
            List {
                if let e = model.lastError {      // a draft the phone refused says why, here, not nowhere
                    Section { Text(e).foregroundStyle(Theme.copper) }.listRowBackground(Theme.panel)
                }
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
                    if let m = r.method { Text("Checks each new note with \(m.plain).").font(.footnote).foregroundStyle(Theme.dim) }
                }.listRowBackground(Theme.panel)

                Section("What you expected") {
                    if let p = r.prediction {
                        Text(p.confidence.map { "\($0)% sure it holds" } ?? "no confidence given")
                        if let e = p.expected {
                            Text("the threat you expected: \(e)")
                            Text(p.matched.map { "MAYANK found it too (\($0))" } ?? "not among what MAYANK found")
                                .font(.footnote).foregroundStyle(p.matched == nil ? Theme.dim : Theme.cyan)
                        }
                        Text(p.beforeResults ? "given before any result" : "given after results")
                            .font(.footnote).foregroundStyle(Theme.dim)
                    } else if !r.stopped {
                        Button("Say how sure you are") { sure = ""; expected = ""; predicting = true }
                    } else {
                        Text("No prediction was recorded.").foregroundStyle(Theme.dim)
                    }
                    if let o = r.outcome {
                        Text("How it went: it \(o.value.raw)")
                        if let at = o.at { Mono(at) }
                    }
                    if let b = r.brier {
                        Text("Brier \(b, specifier: "%.3f") for this hypothesis (0 is perfect; always 50 scores 0.25)")
                            .font(.footnote)
                    }
                    ForEach(model.pending.filter { p in
                        guard p.watchID == r.id else { return false }
                        switch p.kind { case .predict, .stop, .method: return true; default: return false }
                    }) { d in
                        VStack(alignment: .leading) { Text("draft: \(d.kind.summary)").font(.caption); DraftNote() }
                    }
                    if !r.stopped {
                        HStack {
                            Button("Stop: it held") { model.draft(.stop(outcome: .held), watchID: r.id) }
                            Button("Stop: it failed") { model.draft(.stop(outcome: .failed), watchID: r.id) }
                        }.buttonStyle(.bordered).font(.footnote)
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

                if !r.quietByYourReasons.isEmpty {
                    Section("Kept quiet only by your own earlier reasons") {
                        Text("A reason is not evidence. If one of these should stand, open it again, saying why; nothing is deleted.")
                            .font(.footnote).foregroundStyle(Theme.dim)
                        ForEach(Array(r.quietByYourReasons.enumerated()), id: \.offset) { _, x in
                            VStack(alignment: .leading, spacing: 4) {
                                Text(x.text ?? "")
                                if let n = x.note {
                                    ForEach(model.pending.filter { p in
                                        if p.watchID == r.id, case .reopen(let ref, _) = p.kind { return ref == n }
                                        return false
                                    }) { d in
                                        VStack(alignment: .leading) { Text("draft: \(d.kind.summary)").font(.caption); DraftNote() }
                                    }
                                    Button("Open it again") { reopenWhy = ""; reopenRef = n }
                                        .buttonStyle(.bordered).font(.footnote)
                                }
                            }
                        }
                    }.listRowBackground(Theme.panel)
                }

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
            .alert("How sure are you it holds?", isPresented: $predicting) {
                TextField("0 to 100", text: $sure)
                TextField("The threat you expect most", text: $expected)
                Button("Keep draft") {
                    let n = sure.trimmingCharacters(in: .whitespaces)
                    let e = expected.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !n.isEmpty && Int(n) == nil {
                        model.lastError = PendingError.confidenceRange.localizedDescription
                    } else {
                        model.draft(.predict(confidence: Int(n), expected: e.isEmpty ? nil : e), watchID: r.id)
                    }
                }
                Button("Cancel", role: .cancel) {}
            } message: { Text("Kept on this phone as a draft, marked as after results.") }
            .alert("Open it again", isPresented: Binding(get: { reopenRef != nil }, set: { if !$0 { reopenRef = nil } })) {
                TextField("Why it should stand", text: $reopenWhy)
                Button("Keep draft") {
                    if let ref = reopenRef { model.draft(.reopen(ref: ref, why: reopenWhy), watchID: r.id) }
                    reopenRef = nil
                }
                Button("Cancel", role: .cancel) { reopenRef = nil }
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
