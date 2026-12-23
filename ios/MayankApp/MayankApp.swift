import SwiftUI
import MayankKit

@main
struct MayankApp: App {
    @StateObject private var model = AppModel(store: MayankApp.draftStore())
    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                .preferredColorScheme(.dark)
                .tint(Theme.copper)
        }
    }

    /// The drafts file. The UI tests launch the app with `-ui-testing`: drafts then go to a new, empty file in the
    /// temporary folder, so every test starts with none and no test touches the drafts a person kept. A person
    /// cannot pass launch arguments to an iOS app, so outside the tests this is always the documents folder.
    static func draftStore() -> PendingStore {
        guard ProcessInfo.processInfo.arguments.contains("-ui-testing") else {
            return PendingStore(fileURL: PendingStore.defaultURL())
        }
        return PendingStore(fileURL: FileManager.default.temporaryDirectory
            .appendingPathComponent("mayank-pending-ui-test-\(UUID().uuidString).json"))
    }
}
