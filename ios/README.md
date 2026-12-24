# MAYANK for iOS (prototype)

A SwiftUI prototype that reads one record per hypothesis, contract `mayank/1`
(see `../docs/MAYANK_API_V1.md`, `../docs/api/mayank-v1.schema.json`, `../docs/api/mayank-v1-sample.json`).
Foundation and SwiftUI only; no third-party dependencies. Synthetic data only.

## What exists

- `MayankKit/`: Swift package (iOS 17, macOS 14). Codable models for mayank/1 (unknown fields ignored, unknown enum
  values decode to `.unknown(raw)`), snapshot loader, `ConnectionState`, `APIClient` (https only, unused by the UI),
  `PendingStore` (local drafts in a JSON file), `InboxBuilder`, `Calibration`, and the `AppModel` view model.
  The models read every field the server writes today: the watch's `method`, the person's `prediction` and
  `outcome` (with the Brier score the server computes), a decision's `unless`, an objection's `argument` and
  `material`, `by_your_reasons` on answered threats, and `verified` on supporting notes. A record from before a
  field existed still decodes (`material` falls back to the server's rule: not slight and not doubted).
- `MayankApp/`: SwiftUI sources. Tabs: Now (inbox, strongest first), Mind ("You, measured" across the records;
  hypotheses; the record with what you expected and how it went, how new notes are checked, and the threats kept
  quiet only by your own earlier reasons; objection detail; provenance sheet; decide sheet with "what would change
  your mind"), Authority (connection, what leaves the phone, drafts, snapshot import),
  Capture (text note; voice and camera listed as not built yet).
- `MayankApp/Assets.xcassets`: the app icon and the copper accent colour.
- `MayankAppUITests/`: 8 UI tests that drive the app on an iPhone simulator, and Xcode's accessibility audit on
  every screen (below).
- `project.yml`: XcodeGen spec (bundle id placeholder `com.example.mayank`, iOS 17, iPhone only). The generated
  `MayankApp.xcodeproj` is not committed.
- `scripts/check-ios.sh`: builds and tests everything with Xcode, in one command.
- `scripts/make-icon.swift`: draws the app icon (it reproduces the committed PNG byte for byte).
- `scripts/typecheck-app.sh`: for a machine without Xcode only: a macOS type-check of the app sources, not a build.

## Design

The app uses the web page's visual language (`src/pcim/dashboard/mayank.html`), set in `MayankApp/Theme.swift`:
- **Colours:** a warm near-black (`#050403`), ivory ink at three strengths, hairlines, copper for what to act on,
  cyan for what is settled or checkable, gold and coral for corrected and reopened.
- **Type:** large titles, statements (hypotheses, objections) set large, small tracked capitals for section labels.
- **Components:** cards with a hairline, filled pills for states and counts, a three-bar strength meter, timelines for
  decisions and wording, number tiles, a copper button for the one thing to do on a screen, hairline capsules for
  everything else.
- **What the person reads:** dates as dates ("23 Dec, 4:29 AM"), never raw stamps. Identifiers and the passage's
  fingerprint sit in the provenance sheet, read out by what they are.
- **Where the data came from:** a slim "Sample data · read-only, nothing sent" pill under the title on every
  screen.
- **The icon:** a copper ring left open at the top right, a cyan dot arriving at the opening (a note coming in), and
  an ivory point at the centre (the hypothesis).

## Security model

- The MAYANK server listens on 127.0.0.1 only, with a bearer token. The phone does not connect to it.
- **Live connection is disabled in this version.** There is no secure pairing (per-device token over TLS) yet, and
  exposing the local API to the network is forbidden. `ConnectionState` has no live case, so the UI cannot reach one.
  The Authority tab says why.
- Two data sources: bundled sample data (a "Sample data" label on every screen), or a snapshot file you export on
  your Mac and send to the phone yourself (`{"contract":"mayank/1","records":[...]}` or a single record). Imports are
  read-only and labelled "Imported snapshot from <date>".
- Actions on the phone (confirm, correct, drop, add an assumption; decide an objection, with what would change your
  mind; say how sure you are and the threat you expect; stop with "it held" or "it failed"; open an objection
  again with a reason; capture a note) are local drafts in the app's documents folder, labelled "not sent: no
  secure connection yet". Nothing leaves the phone. Drafts kept by the earlier build still load.
- `APIClient` refuses any base URL that is not https and is not referenced from `MayankApp/`. For the later
  version with pairing, `request(for:)` turns each draft into the route and body the web page sends (tested; a
  note has no mayank/1 route and stays a draft), and each id is one encoded path segment, so an id can never add a
  segment, a query or a fragment to the route.

## Built and tested with Xcode

On 2026-12-23, with Xcode 27.3 and the iOS 27.3 simulator (iPhone 17), the app was built and run on iOS for the first
time. One command does all of it:

```
ios/scripts/check-ios.sh   # generate the project; kit tests, then the app and its UI tests, on a simulator;
                           # a device build; exit 0 only if every step passed
```

It needs `xcodegen` on PATH (`brew install xcodegen`). If `xcode-select` points at the Command Line Tools, the script
uses `/Applications/Xcode.app` for its own commands (DEVELOPER_DIR) and changes nothing system-wide; to switch for
good, run `sudo xcode-select -s /Applications/Xcode.app/Contents/Developer`. CI runs the same script on macOS
(`.github/workflows/tests.yml`, job `ios`, evidence and not yet required) and keeps the results, screenshots included.

- **MayankKit on iOS:** the 18 tests pass on the simulator, as on macOS.
- **The app** builds for the simulator and for iPhones (arm64, unsigned) with no compiler warnings, launches, and
  shows the sample on all four tabs.
- **8 UI tests** (`MayankAppUITests`) drive it. Each starts with no drafts: the tests launch the app with
  `-ui-testing`, which puts drafts in a new temporary file.
  - Every tab shows the sample-data label and says nothing is sent; the live connection is off; no drafts.
  - Now lists the open objection and not the resolved one.
  - Provenance opens with the passage's hash and the assumption attacked, and Done closes it.
  - One tap on Confirm keeps exactly one draft (Confirm, Correct and Drop share a row, and in a list one tap can
    fire every button in it). The same for "Stop: it held".
  - Decide refuses a decision with no reasons, then keeps one as a draft marked "not sent: no secure connection yet".
  - Capture refuses an empty note, keeps a real one and closes the keyboard; while typing, Done closes it.

The first run found two bugs, both fixed:
- After a note was kept, the keyboard stayed open over the tab bar, and the note field's return key only adds a
  line, so there was no way out of Capture. The keyboard now closes when the note is kept, has a Done key, and closes
  on a swipe down.
- The sample banner's colour spread under the navigation and status bars, leaving the title ivory on copper (about
  2.5:1, below the 3:1 even large text needs). The colour now stays in the banner.

Also changed: provenance rows use the panel colour like every other list (it was set where it reached no row), and
Capture no longer says voice and camera need a device build, since they are not built at all.

**Accessibility.** `MayankAppAccessibilityTests` runs Xcode's accessibility audit (contrast, Dynamic Type, clipped
text, hit regions, element descriptions, traits) on every screen: the four tabs, the record at four scroll positions,
the objection, provenance and the decision sheet. It found 80 issues on the first design and finds none on this one.
What it took:
- the page's palette, with text colours chosen against their backgrounds, and filled pills instead of outlined tags;
- text styles everywhere, so every word grows with the person's text size and wraps instead of clipping;
- dates as dates, and identifiers and fingerprints read out by what they are;
- non-interactive rows read as one element each.

The audit allows two exceptions, both the system's own glass: navigation-bar buttons (they cap their text size and
offer the Large Content Viewer instead, and the audit cannot read contrast through glass), and content while it passes
under a bar or the sample-data row (another scroll position audits it in view). The test waits for a scroll to settle
and checks contrast before Dynamic Type: the Dynamic Type check redraws the screen at its largest size, which moves a
scrolled list, and a contrast check after it samples the wrong places.

Known: an error from a refused draft is shared by every screen until the next draft is kept, so it can show on a tab
other than the one where it happened. The two keyboard tests log "Invalid frame dimension (negative or non-finite)"
from the keyboard's toolbar; they pass.

## Without Xcode

With only the Command Line Tools (Swift 6.4), the package builds and tests and the app's sources type-check:

```
cd ios/MayankKit
swift build        # Build complete
swift test         # 18 tests in 1 suite passed
```

Known quirk: on this toolchain a repeated incremental `swift test` fails intermittently (roughly every other run, even from a clean build) with "plugin for module
'TestingMacros' not found" (a Command Line Tools issue, not the code). Just run it again; the next run passes.

XCTest is not available with the Command Line Tools, so the tests use swift-testing (`import Testing`).
Tests cover: decoding the sample (counts, states, and the fields added since the first build), unknown enum value
and unknown field, a record from before the new fields, nulls and a confidence written as 70.0, the calibration
totals the server reports, snapshot formats, inbox order, drafts round-trip and validation (old and new kinds, and
drafts written by the earlier build), each draft's route and body, ids that cannot change the route, no live
connection state, `APIClient` rejecting http://.

The app bundles the contract's sample twice (`Sources/.../Resources` and `Tests/.../Resources`).
`tests/test_one_record.py` fails if either copy differs from `docs/api/mayank-v1-sample.json`;
`PCIM_WRITE_SAMPLE=1` writes all three.

```
ios/scripts/typecheck-app.sh   # Build complete: SwiftUI sources compile for macOS (exit 1 if they do not)
```

The CLT lack the `SwiftUIMacros` plugin that expands `@State`, so the script type-checks a temporary copy with
`@State` swapped for an equivalent property wrapper. It is a type-check only, for a machine without Xcode.

## Signing, a phone and TestFlight

These need the owner's Apple developer account. None of them has happened.

1. In `project.yml`, set `DEVELOPMENT_TEAM` and a real bundle id (replace `com.example.mayank` in both targets), then
   `cd ios && xcodegen generate && open MayankApp.xcodeproj`.
2. Run on a connected iPhone. The UI tests run there too (Product > Test).
3. TestFlight: Product > Archive, then Distribute App > App Store Connect. This needs an Apple Developer Program
   enrolment and an App Store Connect record for the bundle id.

## Not built

- Live connection and secure pairing (per-device token over TLS), so no sending of drafts.
- Voice and camera capture. Push notifications. Any reasoning on the phone.
- Launch screen assets, and an iPad layout.
- A signed build, so it has not run on a phone (above).
