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
        List {
            if model.inbox.isEmpty {
                Text("Nothing open. No objection is waiting for you.").foregroundStyle(Theme.dim)
            }
            ForEach(model.inbox) { item in
                NavigationLink {
                    ObjectionDetailView(watchID: item.watchID, objectionID: item.objection.id)
                } label: {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            Tag(text: item.objection.strength.raw, color: Theme.strength(item.objection.strength))
                            if item.objection.state == .reopened { Tag(text: "reopened", color: Theme.cyan) }
                        }
                        Text(item.objection.text)
                        Text(item.hypothesis).font(.footnote).foregroundStyle(Theme.dim)
                    }
                }
                .listRowBackground(Theme.panel)
            }
        }
        .navigationTitle("Now").inlineTitle()
        .chrome()
    }
}
