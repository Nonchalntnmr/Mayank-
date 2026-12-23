import SwiftUI
import MayankKit

struct ObjectionDetailView: View {
    @EnvironmentObject var model: AppModel
    let watchID: String
    let objectionID: String
    @State private var showProvenance = false
    @State private var showDecide = false

    var body: some View {
        if let r = model.record(id: watchID), let o = r.objections.first(where: { $0.id == objectionID }) {
            List {
                Section {
                    HStack {
                        Tag(text: o.state.raw, color: o.state.isLive ? Theme.copper : Theme.dim)
                        Tag(text: o.strength.raw, color: Theme.strength(o.strength))
                        if let t = o.type { Tag(text: t) }
                    }
                    Text(o.text).font(.title3)
                    if let why = o.why { Text("Why it threatens the hypothesis: \(why)").foregroundStyle(Theme.dim) }
                    Text("Against: \(r.hypothesis)").font(.footnote)
                    Mono(o.id)
                }.listRowBackground(Theme.panel)

                Section("Decisions") {
                    if o.decisions.isEmpty { Text("None yet.").foregroundStyle(Theme.dim) }
                    ForEach(Array(o.decisions.enumerated()), id: \.offset) { _, d in
                        VStack(alignment: .leading) {
                            Text(d.decision.raw).bold()
                            if let w = d.why { Text(w) }
                            if let to = d.to { Text("new wording: \(to)") }
                            if let at = d.at { Mono(at) }
                        }
                    }
                    ForEach(model.pending.filter { p in
                        if case .decide(let oid, _, _, _) = p.kind { return oid == o.id }
                        return false
                    }) { p in
                        VStack(alignment: .leading) { Text("draft: \(p.kind.summary)").font(.caption); DraftNote() }
                    }
                }.listRowBackground(Theme.panel)

                Section {
                    Button("Where this came from") { showProvenance = true }
                    Button("Decide") { showDecide = true }
                }.listRowBackground(Theme.panel)
            }
            .navigationTitle("Objection").inlineTitle()
            .chrome()
            .sheet(isPresented: $showProvenance) { ProvenanceSheet(objection: o, record: r) }
            .sheet(isPresented: $showDecide) { DecideSheet(watchID: r.id, objection: o) }
        } else {
            Text("This objection is no longer loaded.").chrome()
        }
    }
}

struct ProvenanceSheet: View {
    @Environment(\.dismiss) private var dismiss
    let objection: Objection
    let record: WatchRecord

    var body: some View {
        NavigationStack {
            List {
                Section("Passage read") { Text(objection.text) }
                Section("File") { Mono(objection.file ?? "no file") }
                Section("Source") { Mono(objection.source ?? "unknown") }
                Section("sha256 of the passage") { Mono(objection.sha256 ?? "none recorded") }
                Section("Why it matters") { Text(objection.why ?? "not stated") }
                Section("Assumption attacked") {
                    if let a = objection.assumption {
                        Text(a)
                        if let t = objection.target { Mono(t) }
                        if let s = objection.assumptionStatus { Tag(text: s.raw, color: Theme.cyan) }
                    } else {
                        Text("none named").foregroundStyle(Theme.dim)
                    }
                }
            }
            .listRowBackground(Theme.panel)
            .navigationTitle("Provenance").inlineTitle()
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .chrome()
        }
    }
}

struct DecideSheet: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let watchID: String
    let objection: Objection
    @State private var kind: DecisionKind = .retain
    @State private var why = ""
    @State private var newWording = ""

    var body: some View {
        NavigationStack {
            Form {
                Picker("Decision", selection: $kind) {
                    Text("Retain").tag(DecisionKind.retain)
                    Text("Revise").tag(DecisionKind.revise)
                }.pickerStyle(.segmented)
                Section("Reasons (required)") { TextField("Why", text: $why, axis: .vertical) }
                if kind == .revise {
                    Section("New wording (required)") { TextField("The hypothesis, reworded", text: $newWording, axis: .vertical) }
                }
                Section { DraftNote() }
                if let e = model.lastError { Text(e).foregroundStyle(Theme.copper) }
            }
            .navigationTitle("Decide").inlineTitle()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Keep draft") {
                        let to = kind == .revise ? newWording : nil
                        if model.draft(.decide(objectionID: objection.id, decision: kind, why: why, to: to), watchID: watchID) {
                            dismiss()
                        }
                    }
                }
            }
            .chrome()
        }
    }
}
