import SwiftUI
import MayankKit

struct ObjectionDetailView: View {
    @EnvironmentObject var model: AppModel
    let watchID: String
    let objectionID: String
    @State private var showProvenance = false
    @State private var showDecide = false
    @State private var reopening = false
    @State private var reopenWhy = ""

    var body: some View {
        if let r = model.record(id: watchID), let o = r.objections.first(where: { $0.id == objectionID }) {
            Page {
                if let e = model.lastError {      // a draft the phone refused says why, here, not nowhere
                    Label(e, systemImage: "exclamationmark.triangle").font(.subheadline).foregroundStyle(Theme.coral).card()
                }
                VStack(alignment: .leading, spacing: 14) {
                    HStack(spacing: 8) {
                        Tag(text: o.state.raw, color: Theme.state(o.state))
                        StrengthMeter(strength: o.strength)
                        if let t = o.type { Tag(text: t) }
                        if !o.isMaterial { Tag(text: "not material") }
                    }
                    Statement(o.text, size: .title2)
                    if let why = o.why {
                        VStack(alignment: .leading, spacing: 4) {
                            Eyebrow("Why it threatens the hypothesis")
                            Text(why).font(.body).foregroundStyle(Theme.ink)
                        }
                        .padding(12)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.raised))
                    }
                    Label("Against: \(r.hypothesis)", systemImage: "arrow.turn.down.right")
                        .font(.subheadline).foregroundStyle(Theme.ink2)
                    if !o.isMaterial {
                        Note("Slight, or you doubted it: it would not change the conclusion on its own.")
                    }
                }
                .card(padding: 18)

                Button("Decide") { showDecide = true }      // a later decision is added to the first, never over it
                    .buttonStyle(PrimaryButtonStyle())
                Button { showProvenance = true } label: {
                    LinkRow(title: "Where this came from", systemImage: "doc.text.magnifyingglass").card(padding: 14)
                }
                .buttonStyle(.plain)
                if !o.state.isLive {
                    Button("Open it again") { reopenWhy = ""; reopening = true }
                        .buttonStyle(SecondaryButtonStyle(color: Theme.copper))
                }

                VStack(alignment: .leading, spacing: 10) {
                    Eyebrow("Decisions")
                    if o.decisions.isEmpty { Note("None yet.") }
                    ForEach(Array(o.decisions.enumerated()), id: \.offset) { i, d in
                        TimelineRow(isFirst: i == o.decisions.count - 1) {
                            Tag(text: d.decision.raw, color: Theme.gold)
                            if let w = d.why { Text(w).font(.body).foregroundStyle(Theme.ink) }
                            if let to = d.to { Note("new wording: \(to)") }
                            if let u = d.unless { Note("would change your mind: \(u)") }
                            Stamp(d.at)
                        }
                    }
                    ForEach(model.pending.filter { p in
                        if case .decide(let oid, _, _, _, _) = p.kind { return oid == o.id }
                        if case .reopen(let ref, _) = p.kind { return ref == o.id || ref == o.note }
                        return false
                    }) { p in DraftRow(summary: p.kind.summary) }
                }
                .card()
            }
            .navigationTitle("Objection").inlineTitle()
            .chrome()
            .sheet(isPresented: $showProvenance) { ProvenanceSheet(objection: o, record: r) }
            .sheet(isPresented: $showDecide) { DecideSheet(watchID: r.id, objection: o) }
            .alert("Open it again", isPresented: $reopening) {
                TextField("Why it is open again", text: $reopenWhy)
                Button("Keep draft") { model.draft(.reopen(ref: o.id, why: reopenWhy), watchID: r.id) }
                Button("Cancel", role: .cancel) {}
            } message: { Text("Earlier decisions stay. Saved as a draft on this phone only.") }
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
            Page {
                VStack(alignment: .leading, spacing: 10) {
                    Eyebrow("Passage read")
                    HStack(alignment: .top, spacing: 12) {
                        RoundedRectangle(cornerRadius: 1.5).fill(Theme.copper).frame(width: 3).accessibilityHidden(true)
                        Text(objection.text).font(.title3).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                    }
                }
                .card()
                VStack(alignment: .leading, spacing: 10) {
                    Eyebrow("File")
                    Label(objection.file ?? "no file", systemImage: "doc.text").font(.body).foregroundStyle(Theme.cyan)
                        .accessibilityLabel("file \(objection.file ?? "none")")
                    Eyebrow("Source").padding(.top, 4)
                    Text(objection.source ?? "unknown").font(.body).foregroundStyle(Theme.ink)
                }
                .card()
                VStack(alignment: .leading, spacing: 8) {
                    Eyebrow("sha256 of the passage")
                    Mono(objection.sha256 ?? "none recorded",
                         spoken: objection.sha256.map { "passage fingerprint, starting \($0.prefix(8))" } ?? "none recorded")
                    Note("The passage's fingerprint: if the file changes, this no longer matches.")
                }
                .card()
                VStack(alignment: .leading, spacing: 8) {
                    Eyebrow("Why it matters")
                    Text(objection.why ?? "not stated").font(.body).foregroundStyle(Theme.ink)
                }
                .card()
                VStack(alignment: .leading, spacing: 8) {
                    Eyebrow("Assumption attacked")
                    if let a = objection.assumption {
                        Text(a).font(.body).foregroundStyle(Theme.ink)
                        HStack(spacing: 8) {
                            if let s = objection.assumptionStatus { Tag(text: s.raw, color: Theme.assumption(s)) }
                            if let t = objection.target { Mono(t, spoken: "assumption \(t)", selectable: false) }
                        }
                    } else {
                        Note("none named")
                    }
                }
                .card()
                VStack(alignment: .leading, spacing: 8) {
                    Eyebrow("Identifiers")
                    Mono(objection.id, spoken: "objection identifier")
                    if let a = objection.argument { Mono("argument \(a)", spoken: "argument identifier") }
                }
                .card()
            }
            .navigationTitle("Provenance").inlineTitle()
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() }.tint(Theme.ink) } }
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
    @State private var unless = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text(objection.text).font(.headline).foregroundStyle(Theme.ink)
                    Picker("Decision", selection: $kind) {
                        Text("Retain").tag(DecisionKind.retain)
                        Text("Revise").tag(DecisionKind.revise)
                    }.pickerStyle(.segmented)
                }.listRowBackground(Theme.surface)
                Section { TextField("Why", text: $why, axis: .vertical) } header: { Eyebrow("Reasons (required)") }
                    .listRowBackground(Theme.surface)
                if kind == .revise {
                    Section { TextField("The hypothesis, reworded", text: $newWording, axis: .vertical) } header: { Eyebrow("New wording (required)") }
                        .listRowBackground(Theme.surface)
                }
                Section {
                    TextField("Later notes are checked against it", text: $unless, axis: .vertical)
                } header: { Eyebrow("What would change your mind (optional)") }
                .listRowBackground(Theme.surface)
                Section { DraftNote() }.listRowBackground(Theme.surface)
                if let e = model.lastError {
                    Section { Text(e).foregroundStyle(Theme.coral) }.listRowBackground(Theme.surface)
                }
            }
            .navigationTitle("Decide").inlineTitle()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() }.tint(Theme.ink) }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Keep draft") {
                        let to = kind == .revise ? newWording : nil
                        let u = unless.trimmingCharacters(in: .whitespacesAndNewlines)
                        if model.draft(.decide(objectionID: objection.id, decision: kind, why: why, to: to,
                                               unless: u.isEmpty ? nil : u), watchID: watchID) {
                            dismiss()
                        }
                    }
                    .tint(Theme.ink)   // the copper tint made this white on copper, about 2.6:1
                }
            }
            .chrome()
        }
    }
}
