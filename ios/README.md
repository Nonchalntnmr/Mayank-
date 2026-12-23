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
  Capture (text note; voice and camera listed as "needs a device build").
- `project.yml`: XcodeGen spec (bundle id placeholder `com.example.mayank`, iOS 17).
- `scripts/typecheck-app.sh`: non-shipping macOS type-check of the app sources.

## Security model

- The MAYANK server listens on 127.0.0.1 only, with a bearer token. The phone does not connect to it.
- **Live connection is disabled in this version.** There is no secure pairing (per-device token over TLS) yet, and
  exposing the local API to the network is forbidden. `ConnectionState` has no live case, so the UI cannot reach one.
  The Authority tab says why.
- Two data sources: bundled sample data (a "Sample data" banner on every screen), or a snapshot file you export on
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

## What was built and tested here (no Xcode)

Only Command Line Tools with Swift 6.4 are installed: no iOS SDK, simulator or xcodebuild. **No iOS build, simulator
run or TestFlight upload has happened.**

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
`@State` swapped for an equivalent property wrapper. This is a type-check only; the app was never launched, and layout
and behaviour on iOS are unverified.

## Once Xcode is installed

```
brew install xcodegen
cd ios && xcodegen generate
open MayankApp.xcodeproj
```

1. Select the MayankApp target, Signing & Capabilities: set your team and a real bundle id (replace `com.example.mayank`).
2. Choose an iPhone simulator and Run. Check the banner on all four tabs.
3. TestFlight: Product > Archive, then Distribute App > App Store Connect. This needs an Apple Developer Program
   enrolment and an App Store Connect record for the bundle id.

## Not built

- Live connection and secure pairing (per-device token over TLS), so no sending of drafts.
- Voice and camera capture. Push notifications. Any reasoning on the phone.
- App icon, launch screen assets, accessibility audit, iPad layout, UI tests.
- Any iOS build verification.
