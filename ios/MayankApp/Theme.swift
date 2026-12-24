import SwiftUI
import MayankKit

/// The page's palette (src/pcim/dashboard/mayank.html): warm near-black, ivory ink at three strengths, hairlines,
/// copper and cyan. Text colours are chosen against `bg` and `surface` to clear the contrast audit
/// (MayankAppAccessibilityTests): ink and ink2 for words, ink3 only for large or decorative text.
enum Theme {
    static let bg = Color(red: 0.020, green: 0.016, blue: 0.012)          // #050403
    static let surface = Color(red: 0.937, green: 0.910, blue: 0.859).opacity(0.055)
    static let raised = Color(red: 0.937, green: 0.910, blue: 0.859).opacity(0.09)
    static let ink = Color(red: 0.937, green: 0.910, blue: 0.859)         // #efe8db
    static let ink2 = ink.opacity(0.80)
    static let ink3 = ink.opacity(0.62)
    static let line = ink.opacity(0.12)
    static let line2 = ink.opacity(0.26)
    static let copper = Color(red: 0.839, green: 0.576, blue: 0.373)      // #d6935f
    static let cyan = Color(red: 0.525, green: 0.788, blue: 0.812)        // #86c9cf
    static let gold = Color(red: 0.859, green: 0.659, blue: 0.341)        // #dba857
    static let coral = Color(red: 0.925, green: 0.541, blue: 0.455)       // #ec8a74
    static let mono = Font.system(.footnote, design: .monospaced)

    // Kept for the views that still name them.
    static let ivory = ink
    static let dim = ink2
    static let panel = surface

    static func strength(_ s: Strength) -> Color {
        switch s {
        case .strong: copper
        case .moderate: gold
        default: ink2
        }
    }

    static func state(_ s: ObjectionState) -> Color {
        switch s {
        case .open: copper
        case .reopened: coral
        case .resolved: cyan
        default: ink2
        }
    }

    static func assumption(_ s: AssumptionStatus) -> Color {
        switch s {
        case .confirmed: cyan
        case .corrected, .added: gold
        case .dropped: coral
        default: ink2
        }
    }
}

// MARK: - Screen chrome

/// Says where the data on the screen came from, on every screen: a slim pill under the title, not a bar.
struct SourceBanner: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        HStack(spacing: 6) {
            Circle().fill(model.connection == .sampleData ? Theme.copper : Theme.cyan).frame(width: 6, height: 6)
                .accessibilityHidden(true)
            Text(model.connection.banner).font(.caption.weight(.semibold)).foregroundStyle(Theme.ink)
            Circle().fill(Theme.ink2).frame(width: 3, height: 3).accessibilityHidden(true)   // a shape: no text to audit
            Text("read-only, nothing sent").font(.caption).foregroundStyle(Theme.ink2)
        }
        .padding(.horizontal, 12).padding(.vertical, 6)
        .background(Capsule().fill(Theme.bg.opacity(0.92)))
        .overlay(Capsule().stroke(Theme.line2, lineWidth: 0.5))
        .padding(.top, 4).padding(.bottom, 6)
        .frame(maxWidth: .infinity)
        .background(Theme.bg)   // nothing scrolls behind the pill
        .accessibilityElement(children: .combine)
    }
}

struct Chrome: ViewModifier {
    func body(content: Content) -> some View {
        content
            .scrollContentBackground(.hidden)
            .background(Theme.bg.ignoresSafeArea())
            .foregroundStyle(Theme.ink)
            .tint(Theme.copper)
            .safeAreaInset(edge: .top, spacing: 0) { SourceBanner() }
            #if os(iOS)
            .toolbarBackground(Theme.bg, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
            #endif
    }
}

extension View {
    func chrome() -> some View { modifier(Chrome()) }
    func inlineTitle() -> some View {
        #if os(iOS)
        navigationBarTitleDisplayMode(.inline)
        #else
        self
        #endif
    }
    func largeTitle() -> some View {
        #if os(iOS)
        navigationBarTitleDisplayMode(.large)
        #else
        self
        #endif
    }
    /// A Done key above the keyboard, and a swipe down that closes it. A multi-line field's return key adds a line,
    /// so without these the keyboard has no way out, and while it is open it covers the tab bar.
    func keyboardDone(_ done: @escaping () -> Void) -> some View {
        #if os(iOS)
        scrollDismissesKeyboard(.interactively)
            .toolbar { ToolbarItemGroup(placement: .keyboard) { Spacer(); Button("Done", action: done) } }
        #else
        self
        #endif
    }
    /// A card: the page's panel, a hairline, generous padding.
    func card(padding: CGFloat = 16) -> some View {
        self.padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 18, style: .continuous).fill(Theme.surface))
            .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(Theme.line, lineWidth: 0.5))
    }
}

/// A scrolling screen of cards.
struct Page<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) { content }
                .padding(.horizontal, 16).padding(.top, 4).padding(.bottom, 28)
        }
    }
}

// MARK: - Type

/// The page's small tracked capitals, used as section labels.
struct Eyebrow: View {
    let text: String
    init(_ t: String) { text = t }
    var body: some View {
        // The string itself is upper-cased (not .textCase), so it is measured as it is drawn and wraps instead of
        // clipping at large text sizes; VoiceOver reads the words as written.
        Text(text.uppercased()).font(.caption.weight(.semibold)).tracking(1.2)
            .foregroundStyle(Theme.ink2)
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityLabel(text)
            .accessibilityAddTraits(.isHeader)
    }
}

/// A statement the person made or answers to: a hypothesis, an objection.
struct Statement: View {
    let text: String
    var size: Font = .title3
    init(_ t: String, size: Font = .title3) { text = t; self.size = size }
    var body: some View {
        Text(text).font(size.weight(.semibold)).foregroundStyle(Theme.ink)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// Secondary words: why, against what, what changed.
struct Note: View {
    let text: String
    init(_ t: String) { text = t }
    var body: some View {
        Text(text).font(.subheadline).foregroundStyle(Theme.ink2).fixedSize(horizontal: false, vertical: true)
    }
}

/// An identifier or a fingerprint, for the person who wants to check it. It is read out by what it is, not
/// character by character.
struct Mono: View {
    let text: String
    let spoken: String?
    let selectable: Bool
    init(_ t: String, spoken: String? = nil, selectable: Bool = true) { text = t; self.spoken = spoken; self.selectable = selectable }
    var body: some View {
        let t = Text(text).font(Theme.mono).foregroundStyle(Theme.cyan).fixedSize(horizontal: false, vertical: true)
        if selectable {
            // Selectable text is something to touch, so it gets a full 44 pt target (the audit on iOS 26 flags less).
            t.textSelection(.enabled)
                .frame(minHeight: 44, alignment: .leading).contentShape(Rectangle())
                .accessibilityLabel(spoken ?? text)
        } else {
            t.accessibilityLabel(spoken ?? text)
        }
    }
}

/// When something happened, in the person's own words for dates ("23 Dec, 4:29 AM"), never the raw stamp.
struct Stamp: View {
    let iso: String?
    init(_ iso: String?) { self.iso = iso }
    var body: some View {
        if let s = Stamp.plain(iso) {
            Text(s).font(.caption).foregroundStyle(Theme.ink2)
        }
    }

    static func plain(_ iso: String?) -> String? {
        guard let iso, !iso.isEmpty else { return nil }
        guard let date = parse(iso) else { return iso }
        return date.formatted(.dateTime.day().month(.abbreviated).hour().minute())
    }

    static func parse(_ s: String) -> Date? {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: s) { return d }
        // Microseconds ("…30.574211+00:00") are more digits than the formatter reads: drop the fraction.
        let trimmed = s.replacingOccurrences(of: #"\.\d+"#, with: "", options: .regularExpression)
        f.formatOptions = [.withInternetDateTime]
        return f.date(from: trimmed)
    }
}

// MARK: - Marks

/// A state or a kind, as a small filled pill: readable at any size, unlike an outlined tag.
struct Tag: View {
    let text: String
    var color: Color = Theme.ink2
    var body: some View {
        Text(text.capitalized).font(.caption.weight(.semibold))
            .padding(.horizontal, 8).padding(.vertical, 3)
            .background(Capsule().fill(color.opacity(0.16)))
            .foregroundStyle(color)
    }
}

/// How strong an objection is, as three bars beside its word.
struct StrengthMeter: View {
    let strength: Strength
    var body: some View {
        HStack(spacing: 6) {
            HStack(spacing: 2) {
                ForEach(1...3, id: \.self) { i in
                    RoundedRectangle(cornerRadius: 1.5)
                        .fill(i <= max(strength.rank, 1) ? Theme.strength(strength) : Theme.line2)
                        .frame(width: 4, height: CGFloat(5 + i * 3))
                }
            }
            .accessibilityHidden(true)
            Text(strength.raw.capitalized).font(.caption.weight(.semibold)).foregroundStyle(Theme.strength(strength))
        }
        .accessibilityElement(children: .combine)
    }
}

struct DraftNote: View {
    var body: some View {
        Label(PendingAction.label, systemImage: "tray.and.arrow.up")
            .font(.caption).foregroundStyle(Theme.copper)
    }
}

/// A draft kept on this phone, shown where it belongs.
struct DraftRow: View {
    let summary: String
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("draft: \(summary)").font(.footnote).foregroundStyle(Theme.ink)
            DraftNote()
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Theme.copper.opacity(0.10)))
        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(Theme.copper.opacity(0.35), lineWidth: 0.5))
    }
}

// MARK: - Buttons

/// The one thing to do on a screen: copper, filled.
struct PrimaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body.weight(.semibold))
            .foregroundStyle(Theme.bg)
            .padding(.horizontal, 18).padding(.vertical, 12)
            .frame(maxWidth: .infinity)
            .background(Capsule().fill(Theme.copper.opacity(configuration.isPressed ? 0.75 : 1)))
            .contentShape(Capsule())
    }
}

/// Everything else: a hairline capsule.
struct SecondaryButtonStyle: ButtonStyle {
    var color: Color = Theme.ink
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(color)
            .padding(.horizontal, 14).padding(.vertical, 9)
            .background(Capsule().fill(Theme.raised.opacity(configuration.isPressed ? 1.6 : 1)))
            .overlay(Capsule().stroke(Theme.line2, lineWidth: 0.5))
            .contentShape(Capsule())
    }
}

/// A full-width row that opens something: a title, optional detail, a chevron.
struct LinkRow: View {
    let title: String
    var systemImage: String
    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: systemImage).foregroundStyle(Theme.copper).frame(width: 22).accessibilityHidden(true)
            Text(title).font(.body).foregroundStyle(Theme.ink)
            Spacer()
            Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.ink3)
                .accessibilityHidden(true)
        }
        .contentShape(Rectangle())
    }
}
