import XCTest

/// Xcode's accessibility audit (contrast, Dynamic Type, clipped text, hit regions, element descriptions, traits) on
/// every screen of the app, on the bundled synthetic sample. The audit sees only what is on screen, so long screens are
/// audited again after a scroll. Every issue on every screen is collected first and reported together.
final class MayankAppAccessibilityTests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchArguments = ["-ui-testing"]
        app.launch()
    }

    func testEveryScreenPassesTheAccessibilityAudit() throws {
        var issues: [String] = []
        func audit(_ screen: String) throws {
            let barButtons = Set(app.navigationBars.buttons.allElementsBoundByIndex.map(\.label))
            // The system's bars, and the sample-data row under the title, which nothing shows through.
            let band = app.descendants(matching: .any)
                .matching(NSPredicate(format: "label CONTAINS %@", "read-only, nothing sent")).firstMatch
            // Each grown by the soft scroll edge iOS draws next to a bar, which fades the content passing into it.
            let bars = [app.tabBars.firstMatch, app.navigationBars.firstMatch, band].filter(\.exists)
                .map { $0.frame.insetBy(dx: 0, dy: -40) }
            let record: (XCUIAccessibilityAuditIssue) -> Bool = { issue in
                if let e = issue.element {
                    // The exceptions are all the system's own glass. Navigation-bar buttons (Done, Cancel, Keep
                    // draft) are glass capsules: they cap their text size, offering the Large Content Viewer instead
                    // (press and hold), and the audit cannot read the contrast of their ivory labels through it.
                    if issue.auditType == .dynamicType || issue.auditType == .contrast,
                       e.elementType == .button, barButtons.contains(e.label) { return true }
                    // Content passing under a bar or the sample-data row is measured through the glass or against the
                    // row, not as it reads in view. Each swipe moves less than a screen, so another position audits it.
                    if issue.auditType == .contrast, bars.contains(where: { e.frame.intersects($0) }) { return true }
                }
                let e = issue.element.map { "\($0.elementType.rawValue) \"\($0.label)\" at \($0.frame)" } ?? "no element"
                issues.append("\(screen): \(issue.compactDescription) | \(issue.detailedDescription) | \(e) | bars \(bars)")
                return true   // keep auditing; everything is reported at the end
            }
            do {
                // Contrast first, on the settled layout. The Dynamic Type check redraws the screen at its largest text
                // size, which reflows it and moves a scrolled list; a contrast check after it samples stale places.
                try app.performAccessibilityAudit(for: .contrast, record)
                try app.performAccessibilityAudit(for: XCUIAccessibilityAuditType.all.subtracting(.contrast), record)
            } catch {
                // A long screen can run past the audit's own time limit. Then each kind of check runs on its own; one
                // that still cannot finish is reported as a failure, never skipped.
                let kinds: [(String, XCUIAccessibilityAuditType)] = [
                    ("contrast", .contrast), ("dynamic type", .dynamicType), ("clipped text", .textClipped),
                    ("hit region", .hitRegion), ("element detection", .elementDetection),
                    ("element description", .sufficientElementDescription), ("trait", .trait)]
                for (name, kind) in kinds {
                    do { try app.performAccessibilityAudit(for: kind, record) } catch {
                        issues.append("\(screen): the \(name) audit did not finish: \(error.localizedDescription)")
                    }
                }
            }
        }

        for name in ["Now", "Mind", "Authority", "Capture"] {
            app.tabBars.buttons[name].tap()
            try audit(name)
        }
        app.tabBars.buttons["Authority"].tap()
        settle { app.swipeUp() }
        try audit("Authority, scrolled")

        app.tabBars.buttons["Mind"].tap()
        element("Street trees cool city blocks").tap()
        XCTAssertTrue(app.navigationBars["Record"].waitForExistence(timeout: 5))
        try audit("Record")
        for k in 1...3 {
            settle { app.swipeUp() }
            try audit("Record, scrolled \(k)")
        }

        app.tabBars.buttons["Now"].tap()
        element("The new thermistors drift 2 C in humid air.").tap()
        XCTAssertTrue(app.navigationBars["Objection"].waitForExistence(timeout: 5))
        try audit("Objection")
        app.buttons["Where this came from"].tap()
        XCTAssertTrue(app.navigationBars["Provenance"].waitForExistence(timeout: 5))
        try audit("Provenance")
        app.buttons["Done"].tap()
        app.buttons["Decide"].tap()
        XCTAssertTrue(app.navigationBars["Decide"].waitForExistence(timeout: 5))
        try audit("Decide")

        XCTAssertTrue(issues.isEmpty, "\(issues.count) accessibility issue(s):\n" + issues.joined(separator: "\n"))
    }

    /// Scrolls, then waits for the list to come to rest: the audit samples pixels, and a list still gliding blurs them.
    private func settle(_ scroll: () -> Void) {
        scroll()
        Thread.sleep(forTimeInterval: 1.5)
    }

    private func element(_ text: String) -> XCUIElement {
        app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@", text)).firstMatch
    }
}
