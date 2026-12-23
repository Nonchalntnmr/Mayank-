import SwiftUI
import MayankKit

struct MindView: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        Page {
            CalibrationView(calibration: Calibration(model.records))
            Eyebrow("Hypotheses").padding(.top, 6)
            ForEach(model.records) { r in
                NavigationLink { RecordView(watchID: r.id) } label: { HypothesisCard(record: r) }
                    .buttonStyle(.plain)
            }
        }
        .navigationTitle("Mind").largeTitle()
        .chrome()
    }
}

struct HypothesisCard: View {
    let record: WatchRecord
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top) {
                Statement(record.hypothesis)
                Spacer(minLength: 8)
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.ink3)
                    .padding(.top, 4).accessibilityHidden(true)
            }
            CountTags(counts: record.counts, stopped: record.stopped)
        }
        .card()
        .contentShape(Rectangle())
    }
}

/// Open, reopened and resolved objections, as filled pills.
struct CountTags: View {
    let counts: MayankKit.Counts?
    var stopped = false
    var body: some View {
        HStack(spacing: 6) {
            Tag(text: "\(counts?.open ?? 0) open", color: Theme.copper)
            if (counts?.reopened ?? 0) > 0 { Tag(text: "\(counts?.reopened ?? 0) reopened", color: Theme.coral) }
            Tag(text: "\(counts?.resolved ?? 0) resolved", color: Theme.cyan)
            if stopped { Tag(text: "stopped") }
        }
    }
}

/// The person measured alone, across the loaded records: the same totals the server's watch report gives.
struct CalibrationView: View {
    let calibration: Calibration
    var body: some View {
        let c = calibration
        VStack(alignment: .leading, spacing: 14) {
            Eyebrow("You, measured")
            HStack(spacing: 10) {
                Stat(value: "\(c.predictions)", label: c.predictions == 1 ? "prediction" : "predictions")
                Stat(value: "\(c.outcomes)", label: c.outcomes == 1 ? "verdict" : "verdicts")
                Stat(value: c.brier.map { String(format: "%.3f", $0) } ?? "—", label: "Brier")
            }
            if c.expectedThreatGiven > 0 {
                Note("You named the threat you expected \(c.expectedThreatGiven) time\(c.expectedThreatGiven == 1 ? "" : "s"); MAYANK found it too \(c.expectedThreatFound) time\(c.expectedThreatFound == 1 ? "" : "s").")
            }
            if c.brier != nil {
                Note("Brier over \(c.scored) scored: 0 is perfect; always saying 50 scores 0.25.")
            } else {
                Note("Not scored yet: a score needs how sure you were and your verdict on the same hypothesis.")
            }
            if c.predictions > c.beforeResults {
                Note("\(c.predictions - c.beforeResults) given after results were shown, so they say less.")
            }
        }
        .card()
    }
}

/// A number and what it counts.
struct Stat: View {
    let value: String
    let label: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value).font(.title2.weight(.semibold)).monospacedDigit().foregroundStyle(Theme.ink)
            Text(label).font(.caption).foregroundStyle(Theme.ink2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(12)
        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.raised))
        .accessibilityElement(children: .combine)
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
            Page {
                if let e = model.lastError {      // a draft the phone refused says why, here, not nowhere
                    Label(e, systemImage: "exclamationmark.triangle").font(.subheadline).foregroundStyle(Theme.coral).card()
                }
                hero(r)
                expectations(r)
                assumptions(r)
                objections(r)
                if !r.quietByYourReasons.isEmpty { quiet(r) }
                if r.versions.count > 1 { wording(r) }
                history(r)
                support(r)
                lastTest(r)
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

    private func hero(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Eyebrow("Hypothesis")
            Statement(r.hypothesis, size: .title2)
            if let m = r.method { Note("Checks each new note with \(m.plain).") }
            CountTags(counts: r.counts, stopped: r.stopped)
            Stamp(r.versions.last?.at)
        }
        .card(padding: 18)
    }

    private func expectations(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Eyebrow("What you expected")
            if let p = r.prediction {
                Text(p.confidence.map { "\($0)% sure it holds" } ?? "no confidence given").font(.body.weight(.semibold))
                if let e = p.expected {
                    Note("The threat you expected: \(e)")
                    Text(p.matched.map { "MAYANK found it too (\($0))" } ?? "not among what MAYANK found")
                        .font(.footnote).foregroundStyle(p.matched == nil ? Theme.ink2 : Theme.cyan)
                }
                Note(p.beforeResults ? "Given before any result." : "Given after results.")
            } else if !r.stopped {
                Button("Say how sure you are") { sure = ""; expected = ""; predicting = true }
                    .buttonStyle(SecondaryButtonStyle(color: Theme.copper))
            } else {
                Note("No prediction was recorded.")
            }
            if let o = r.outcome {
                Text("How it went: it \(o.value.raw)").font(.body.weight(.semibold))
                Stamp(o.at)
            }
            if let b = r.brier {
                Note("Brier \(String(format: "%.3f", b)) for this hypothesis (0 is perfect; always 50 scores 0.25).")
            }
            ForEach(model.pending.filter { p in
                guard p.watchID == r.id else { return false }
                switch p.kind { case .predict, .stop, .method: return true; default: return false }
            }) { d in DraftRow(summary: d.kind.summary) }
            if !r.stopped {
                HStack(spacing: 8) {
                    Button("Stop: it held") { model.draft(.stop(outcome: .held), watchID: r.id) }
                        .buttonStyle(SecondaryButtonStyle(color: Theme.cyan))
                    Button("Stop: it failed") { model.draft(.stop(outcome: .failed), watchID: r.id) }
                        .buttonStyle(SecondaryButtonStyle(color: Theme.coral))
                }
            }
        }
        .card()
    }

    private func assumptions(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Eyebrow("Assumptions")
            if r.assumptionsUnknown {
                Label("The model's reply could not be read, so this list is not \"none\".", systemImage: "exclamationmark.triangle")
                    .font(.footnote).foregroundStyle(Theme.coral)
            }
            ForEach(Array(r.assumptions.enumerated()), id: \.element.id) { i, a in
                if i > 0 { Divider().overlay(Theme.line) }
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 8) {
                        Tag(text: a.status.raw, color: Theme.assumption(a.status))
                        Spacer()
                        Mono(a.id, spoken: "assumption \(a.id)", selectable: false)
                    }
                    Text(a.text).font(.body).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                    if let was = a.was { Note("was: \(was)") }
                    ForEach(model.drafts(forAssumption: a.id, watchID: r.id)) { d in DraftRow(summary: d.kind.summary) }
                    HStack(spacing: 8) {
                        Button("Confirm") { model.draft(.assumption(assumptionID: a.id, action: "confirm", text: nil), watchID: r.id) }
                            .buttonStyle(SecondaryButtonStyle(color: Theme.cyan))
                        Button("Correct") { correctionText = ""; correcting = a }
                            .buttonStyle(SecondaryButtonStyle(color: Theme.gold))
                        Button("Drop", role: .destructive) { model.draft(.assumption(assumptionID: a.id, action: "drop", text: nil), watchID: r.id) }
                            .buttonStyle(SecondaryButtonStyle(color: Theme.coral))
                    }
                }
            }
            Button("Add an assumption") { newText = ""; adding = true }
                .buttonStyle(SecondaryButtonStyle(color: Theme.copper))
        }
        .card()
    }

    private func objections(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Eyebrow("Objections")
            if r.objections.isEmpty { Note("None.") }
            ForEach(Array(r.objections.enumerated()), id: \.element.id) { i, o in
                if i > 0 { Divider().overlay(Theme.line) }
                NavigationLink {
                    ObjectionDetailView(watchID: r.id, objectionID: o.id)
                } label: {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 8) {
                            Tag(text: o.state.raw, color: Theme.state(o.state))
                            StrengthMeter(strength: o.strength)
                            Spacer()
                            Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.ink3)
                                .accessibilityHidden(true)
                        }
                        Text(o.text).font(.body).foregroundStyle(Theme.ink).multilineTextAlignment(.leading)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
        }
        .card()
    }

    private func quiet(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Eyebrow("Kept quiet only by your own earlier reasons")
            Note("A reason is not evidence. If one of these should stand, open it again, saying why; nothing is deleted.")
            ForEach(Array(r.quietByYourReasons.enumerated()), id: \.offset) { _, x in
                VStack(alignment: .leading, spacing: 6) {
                    Text(x.text ?? "").font(.body).foregroundStyle(Theme.ink)
                    if let n = x.note {
                        ForEach(model.pending.filter { p in
                            if p.watchID == r.id, case .reopen(let ref, _) = p.kind { return ref == n }
                            return false
                        }) { d in DraftRow(summary: d.kind.summary) }
                        Button("Open it again") { reopenWhy = ""; reopenRef = n }
                            .buttonStyle(SecondaryButtonStyle(color: Theme.copper))
                    }
                }
            }
        }
        .card()
    }

    private func wording(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Eyebrow("How the wording changed")
            ForEach(Array(r.versions.enumerated().reversed()), id: \.offset) { i, v in
                TimelineRow(isFirst: i == r.versions.count - 1) {
                    Text(i == r.versions.count - 1 ? "Now" : "Earlier").font(.caption.weight(.semibold)).foregroundStyle(Theme.ink2)
                    Text(v.wording).font(.body).foregroundStyle(Theme.ink)
                    if let why = v.why { Note("why: \(why)") }
                    Stamp(v.at)
                }
            }
        }
        .card()
    }

    private func history(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Eyebrow("Decision history")
            if r.history.isEmpty { Note("No decisions yet.") }
            ForEach(Array(r.history.enumerated()), id: \.offset) { i, h in
                TimelineRow(isFirst: i == 0) {
                    HStack(spacing: 8) { Tag(text: h.decision.raw, color: Theme.gold) }
                    Text(h.alertText ?? h.objection ?? "").font(.body).foregroundStyle(Theme.ink)
                    if let why = h.why { Note(why) }
                    if let to = h.to { Note("new wording: \(to)") }
                    Stamp(h.at)
                }
            }
        }
        .card()
    }

    private func support(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Eyebrow("Supporting notes")
            if r.support.isEmpty { Note("None read as supporting.") }
            ForEach(Array(r.support.enumerated()), id: \.offset) { i, s in
                if i > 0 { Divider().overlay(Theme.line) }
                VStack(alignment: .leading, spacing: 6) {
                    Text(s.text).font(.body).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                    if let w = s.why { Note("why: \(w)") }
                    if let o = s.origin {
                        Label(o, systemImage: "doc.text").font(.caption).foregroundStyle(Theme.cyan)
                            .accessibilityLabel("from \(o)")
                    }
                }
                .accessibilityElement(children: .combine)
            }
        }
        .card()
    }

    private func lastTest(_ r: WatchRecord) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Eyebrow("What the last test could not decide")
            if let t = r.test {
                HStack(spacing: 10) {
                    Stat(value: "\(t.considered ?? 0)/\(t.notes ?? 0)", label: "notes read")
                    Stat(value: "\(t.unjudged ?? 0)", label: "unjudged")
                    Stat(value: "\(t.unverified ?? 0)", label: "unverified")
                }
                Note("unread: \(t.unread.count), uncovered: \(t.uncovered.count)")
                Stamp(t.at)
            } else {
                Note("No test has run.")
            }
        }
        .card()
    }
}

/// One entry in a vertical timeline: a dot, a line down to the next, the content beside it.
struct TimelineRow<Content: View>: View {
    var isFirst: Bool
    @ViewBuilder var content: Content
    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            VStack(spacing: 0) {
                Circle().fill(isFirst ? Theme.copper : Theme.line2).frame(width: 9, height: 9).padding(.top, 5)
                Rectangle().fill(Theme.line).frame(width: 1).frame(maxHeight: .infinity)
            }
            .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) { content }
                .padding(.bottom, 8)
                .accessibilityElement(children: .combine)   // one entry, read as one
        }
    }
}
