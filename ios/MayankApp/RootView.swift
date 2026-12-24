import SwiftUI
import MayankKit

struct RootView: View {
    var body: some View {
        TabView {
            NavigationStack { NowView() }
                .tabItem { Label("Now", systemImage: "exclamationmark.bubble") }
            NavigationStack { MindView() }
                .tabItem { Label("Mind", systemImage: "brain") }
            NavigationStack { AuthorityView() }
                .tabItem { Label("Authority", systemImage: "lock.shield") }
            NavigationStack { CaptureView() }
                .tabItem { Label("Capture", systemImage: "square.and.pencil") }
        }
    }
}

struct NowView: View {
    @EnvironmentObject var model: AppModel
    var body: some View {
        Page {
            if model.inbox.isEmpty {
                VStack(spacing: 10) {
                    Image(systemName: "checkmark.seal").font(.largeTitle).foregroundStyle(Theme.cyan)
                        .accessibilityHidden(true)
                    Statement("Nothing open.")
                    Note("No objection is waiting for you.")
                }
                .frame(maxWidth: .infinity).padding(.vertical, 48)
            } else {
                Eyebrow(model.inbox.count == 1 ? "1 objection waiting for you" :
                        "\(model.inbox.count) objections waiting, strongest first")
                    .padding(.top, 2)
                ForEach(model.inbox) { item in
                    NavigationLink {
                        ObjectionDetailView(watchID: item.watchID, objectionID: item.objection.id)
                    } label: {
                        ObjectionCard(objection: item.objection, hypothesis: item.hypothesis)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .navigationTitle("Now").largeTitle()
        .chrome()
    }
}

/// One objection in a list: how strong, what it says, what it threatens.
struct ObjectionCard: View {
    let objection: Objection
    var hypothesis: String?
    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                StrengthMeter(strength: objection.strength)
                if objection.state != .open { Tag(text: objection.state.raw, color: Theme.state(objection.state)) }
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.ink3)
                    .accessibilityHidden(true)
            }
            Statement(objection.text)
            if let h = hypothesis {
                Label(h, systemImage: "arrow.turn.down.right").font(.subheadline).foregroundStyle(Theme.ink2)
            }
        }
        .card()
        .contentShape(Rectangle())
    }
}
