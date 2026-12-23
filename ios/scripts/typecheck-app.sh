#!/bin/sh
# NON-SHIPPING check: compiles ../MayankApp for macOS against MayankKit.
# Command Line Tools lack the SwiftUIMacros plugin that expands @State, so the check works on a
# temporary copy where @State is swapped for an equivalent wrapper (LS). Under Xcode, build the
# real app instead; this script is only for machines without it.
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/Sources/MayankApp"
cp "$HERE"/MayankApp/*.swift "$T/Sources/MayankApp/"
sed -i '' 's/@State /@LS /' "$T"/Sources/MayankApp/*.swift
cat > "$T/Sources/MayankApp/Shim.swift" <<'SWIFT'
import SwiftUI
@propertyWrapper struct LS<V>: DynamicProperty {
    private var s: State<V>
    init(wrappedValue: V) { s = State(wrappedValue: wrappedValue) }
    var wrappedValue: V { get { s.wrappedValue } nonmutating set { s.wrappedValue = newValue } }
    var projectedValue: Binding<V> { s.projectedValue }
}
SWIFT
cat > "$T/Package.swift" <<SWIFT
// swift-tools-version:5.9
import PackageDescription
let package = Package(name: "AppCheck", platforms: [.macOS(.v14)],
    dependencies: [.package(path: "$HERE/MayankKit")],
    targets: [.executableTarget(name: "MayankApp", dependencies: [.product(name: "MayankKit", package: "MayankKit")])])
SWIFT
cd "$T"
# The build's own exit code is the script's: a pipe into tail would report success for a build that failed.
rc=0
swift build > "$T/build.log" 2>&1 || rc=$?
tail -5 "$T/build.log"
[ "$rc" -eq 0 ] || echo "typecheck-app: the app sources did not compile (swift build exit $rc)" >&2
exit "$rc"
