import XCTest

/// Drives the real app on an iOS simulator, on the bundled synthetic sample: one record, "Street trees cool city
/// blocks", with assumptions a1 and a2, one open objection and one resolved. The app is launched with `-ui-testing`,
/// so every test starts with no drafts and none of a person's drafts are touched. The app has no live connection,
/// so nothing here can send anything.
final class MayankAppUITests: XCTestCase {
    private var app: XCUIApplication!
    private let openObjection = "The new thermistors drift 2 C in humid air."

    override func setUpWithError() throws {
        continueAfterFailure = false
        app = XCUIApplication()
        app.launchArguments = ["-ui-testing"]
        app.launch()
    }

    // MARK: - What the person sees

    func testEveryTabSaysSampleDataAndThatNothingIsSent() {
        for name in ["Now", "Mind", "Authority", "Capture"] {
            tab(name)
            see("Sample data", "\(name): no sample-data banner")
            // Only the banner says this, so it cannot pass on the Authority tab's own "Sample data" label.
            see("read-only, nothing sent", "\(name): the banner does not say nothing is sent")
            shot("tab \(name)")
        }
        tab("Authority")
        see("Live connection: off")
        see("makes no network requests")
        see("Pending drafts (0)")
    }

    func testNowListsTheOpenObjectionAndNotTheResolvedOne() {
        tab("Now")
        see(openObjection)
        XCTAssertFalse(element("Humidity sensors failed").exists, "a resolved objection is in the inbox")
    }

    func testProvenanceShowsWhereTheObjectionCameFromAndCloses() {
        openTheOpenObjection()
        shot("objection")
        reveal(app.buttons["Where this came from"]).tap()
        see("sha256 of the passage")
        see("Assumption attacked")
        shot("provenance")
        app.buttons["Done"].tap()
        XCTAssertTrue(app.navigationBars["Objection"].waitForExistence(timeout: 5), "Done did not close the sheet")
    }

    // MARK: - One tap, one draft

    /// Confirm, Correct and Drop share one row. In a list, one tap on a row can fire every button in it; this
    /// checks that a tap on Confirm keeps one draft, opens no Correct dialog and keeps no Drop draft.
    func testOneTapOnConfirmKeepsExactlyOneDraft() {
        openRecord()
        reveal(app.buttons["Confirm"].firstMatch).tap()
        XCTAssertFalse(app.alerts["Correct assumption"].waitForExistence(timeout: 1), "the tap also opened Correct")
        see("draft: confirm assumption a1")
        XCTAssertFalse(element("drop assumption").exists, "the tap also kept a Drop draft")
        shot("record after Confirm")
        tab("Authority")
        see("Pending drafts (1)")
        see("not sent: no secure connection yet")
    }

    /// The two Stop buttons share one row too: "it held" must not also keep "it failed".
    func testStopItHeldKeepsOnlyThatDraft() {
        openRecord()
        reveal(app.buttons["Stop: it held"]).tap()
        see("draft: stop watching: it held")
        // The "Stop: it failed" button stays on screen; only a draft would say "stop watching: it failed".
        XCTAssertFalse(element("draft: stop watching: it failed").exists, "the tap also kept \"it failed\"")
        tab("Authority")
        see("Pending drafts (1)")
    }

    // MARK: - Drafts are checked, kept on the phone, and say they were not sent

    func testDecideRefusesNoReasonsThenKeepsADraftThatWasNotSent() {
        openTheOpenObjection()
        reveal(app.buttons["Decide"]).tap()
        XCTAssertTrue(app.navigationBars["Decide"].waitForExistence(timeout: 5))
        app.buttons["Keep draft"].tap()
        see("Reasons are required.")
        XCTAssertTrue(app.navigationBars["Decide"].exists, "the sheet closed without a reason")
        shot("decide refused")

        type("Why", "Both loggers sat in shade; a 2 C drift is inside their spread.")
        app.buttons["Keep draft"].tap()
        XCTAssertTrue(app.navigationBars["Decide"].waitForNonExistence(timeout: 5), "the sheet stayed open")
        see("draft: retain")
        see("not sent: no secure connection yet")
        shot("objection with a draft decision")
        tab("Authority")
        see("Pending drafts (1)")
    }

    func testCaptureRefusesAnEmptyNoteThenKeepsOneOnThePhone() {
        tab("Capture")
        app.buttons["Keep as draft"].tap()
        see("Text is required.")
        type("What did you just notice?", "The logger by the vent read 3 C high at noon.")
        app.buttons["Keep as draft"].tap()
        see("Kept on this phone.")
        XCTAssertFalse(element("Text is required.").exists, "the earlier error is still shown")
        // Found on the first run: the keyboard stayed open over the tab bar, so the person could not leave.
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5), "the keyboard stayed open")
        shot("capture kept")
        tab("Authority")
        see("Pending drafts (1)")
        see("note: The logger by the vent read 3 C high at noon.")
    }

    /// The note field has several lines, so its return key adds a line: the Done key is the way out.
    func testDoneClosesTheKeyboardSoTheTabsCanBeReached() {
        tab("Capture")
        type("What did you just notice?", "Shade at noon")
        XCTAssertTrue(app.keyboards.firstMatch.exists)
        app.buttons["Done"].tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5), "Done did not close the keyboard")
        tab("Mind")
        XCTAssertTrue(app.navigationBars["Mind"].waitForExistence(timeout: 5), "the tab bar could not be reached")
    }

    // MARK: - Helpers

    private func tab(_ name: String) {
        app.tabBars.buttons[name].tap()
    }

    /// The first element of any kind whose label contains `text`, ignoring case (list headers may be upper case).
    private func element(_ text: String) -> XCUIElement {
        app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@", text)).firstMatch
    }

    private func see(_ text: String, _ message: String = "", file: StaticString = #filePath, line: UInt = #line) {
        let e = element(text)
        if !e.waitForExistence(timeout: 2) { _ = reveal(e) }
        XCTAssertTrue(e.waitForExistence(timeout: 3), message.isEmpty ? "not on screen: \(text)" : message,
                      file: file, line: line)
    }

    /// Swipes up until `e` can be tapped: a list builds its rows lazily, so a row below the fold does not exist yet.
    @discardableResult
    private func reveal(_ e: XCUIElement, maxSwipes: Int = 8) -> XCUIElement {
        var n = 0
        while !(e.exists && e.isHittable) && n < maxSwipes {
            app.swipeUp()
            n += 1
        }
        return e
    }

    /// Types into the text field (or multi-line text view) with this placeholder.
    private func type(_ placeholder: String, _ text: String, file: StaticString = #filePath, line: UInt = #line) {
        let p = NSPredicate(format: "placeholderValue == %@", placeholder)
        let field = app.textFields.matching(p).firstMatch
        let view = app.textViews.matching(p).firstMatch
        let e = field.waitForExistence(timeout: 3) ? field : view
        XCTAssertTrue(e.waitForExistence(timeout: 3), "no field for \"\(placeholder)\"", file: file, line: line)
        // A tap can land before the field takes focus: tap again until the keyboard is up.
        for _ in 0..<3 {
            e.tap()
            if app.keyboards.firstMatch.waitForExistence(timeout: 2) { break }
        }
        e.typeText(text)
    }

    private func openRecord() {
        tab("Mind")
        reveal(element("Street trees cool city blocks")).tap()
        XCTAssertTrue(app.navigationBars["Record"].waitForExistence(timeout: 5), "the record did not open")
    }

    private func openTheOpenObjection() {
        tab("Now")
        element(openObjection).tap()
        XCTAssertTrue(app.navigationBars["Objection"].waitForExistence(timeout: 5), "the objection did not open")
    }

    private func shot(_ name: String) {
        let a = XCTAttachment(screenshot: app.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        add(a)
    }
}
