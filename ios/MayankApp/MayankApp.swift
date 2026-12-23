import SwiftUI
import MayankKit

@main
struct MayankApp: App {
    @StateObject private var model = AppModel()
    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                .preferredColorScheme(.dark)
                .tint(Theme.copper)
        }
    }
}
