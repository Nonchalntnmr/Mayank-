import SwiftUI
import MayankKit

enum Theme {
    static let ink = Color(red: 0.055, green: 0.063, blue: 0.075)
    static let panel = Color(red: 0.098, green: 0.110, blue: 0.130)
    static let ivory = Color(red: 0.957, green: 0.937, blue: 0.890)
    static let dim = Color(red: 0.957, green: 0.937, blue: 0.890).opacity(0.62)
    static let copper = Color(red: 0.831, green: 0.529, blue: 0.318)
    static let cyan = Color(red: 0.376, green: 0.804, blue: 0.847)
    static let mono = Font.system(.footnote, design: .monospaced)

    static func strength(_ s: Strength) -> Color {
        switch s {
        case .strong: copper
        case .moderate: ivory
        default: dim
        }
    }
}

/// Persistent banner stating where the data came from. Shown on every screen.
struct SourceBanner: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "info.circle")
            Text(model.connection.banner).font(.footnote.weight(.semibold))
            Spacer()
            Text("read-only, nothing sent").font(.caption)
        }
        .foregroundStyle(Theme.ink)
        .padding(.horizontal, 12).padding(.vertical, 6)
        // The colour stays inside the banner. By default a background spreads into the safe area next to it, and
        // on iOS that painted the navigation bar and status bar copper too: the title in ivory on copper is about
        // 2.5:1, below the 3:1 even large text needs. Seen on the first simulator run.
        .background(model.connection == .sampleData ? Theme.copper : Theme.cyan, ignoresSafeAreaEdges: [])
        .accessibilityElement(children: .combine)
    }
}

struct Chrome: ViewModifier {
    func body(content: Content) -> some View {
        content
            .scrollContentBackground(.hidden)
            .background(Theme.ink)
            .foregroundStyle(Theme.ivory)
            .safeAreaInset(edge: .top, spacing: 0) { SourceBanner() }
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
}

struct Mono: View {
    let text: String
    init(_ t: String) { text = t }
    var body: some View {
        Text(text).font(Theme.mono).foregroundStyle(Theme.cyan).textSelection(.enabled)
    }
}

struct Tag: View {
    let text: String
    var color: Color = Theme.dim
    var body: some View {
        Text(text.uppercased()).font(.caption2.weight(.bold))
            .padding(.horizontal, 6).padding(.vertical, 2)
            .overlay(RoundedRectangle(cornerRadius: 4).stroke(color))
            .foregroundStyle(color)
    }
}

struct DraftNote: View {
    var body: some View {
        Label(PendingAction.label, systemImage: "tray.and.arrow.up")
            .font(.caption).foregroundStyle(Theme.copper)
    }
}
