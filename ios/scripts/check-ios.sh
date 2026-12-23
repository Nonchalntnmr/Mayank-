#!/bin/sh
# Build and test the iOS prototype with Xcode, in four steps:
#   1. generate MayankApp.xcodeproj from project.yml (XcodeGen; the project is not committed);
#   2. run MayankKit's tests on an iPhone simulator;
#   3. build the app for that simulator and drive it there with its UI tests (MayankAppUITests);
#   4. build the app for iPhones (arm64), without signing.
# Exit 0 only if every step passed. Synthetic sample data only: nothing is signed, uploaded or sent.
#
#   ios/scripts/check-ios.sh                  logs and results in a new temporary folder, printed at the end
#   ios/scripts/check-ios.sh --results DIR    in DIR; the .xcresult bundles hold the UI tests' screenshots
#                                             (open one in Xcode, or: xcrun xcresulttool export attachments)
#
# Needs Xcode with an iOS simulator runtime, and xcodegen on PATH (brew install xcodegen). When the active
# developer folder is the Command Line Tools, this uses /Applications/Xcode.app for its own commands only
# (DEVELOPER_DIR); nothing is switched system-wide. On a machine without Xcode, scripts/typecheck-app.sh is the
# fallback: a macOS type-check of the app's sources, not a build.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --results) [ $# -ge 2 ] || { echo "usage: $0 [--results DIR]" >&2; exit 2; }; OUT=$2; shift 2 ;;
    *) echo "usage: $0 [--results DIR]" >&2; exit 2 ;;
  esac
done
[ -n "$OUT" ] || OUT=$(mktemp -d "${TMPDIR:-/tmp}/mayank-ios.XXXXXX")
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)

if [ -z "${DEVELOPER_DIR:-}" ] && ! xcodebuild -version >/dev/null 2>&1 \
   && [ -d /Applications/Xcode.app/Contents/Developer ]; then
  DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
  export DEVELOPER_DIR
fi
xcodebuild -version >/dev/null 2>&1 || { echo "check-ios: needs Xcode (xcodebuild does not run)" >&2; exit 2; }
command -v xcodegen >/dev/null 2>&1 || { echo "check-ios: needs xcodegen (brew install xcodegen)" >&2; exit 2; }

# The first available iPhone on the newest iOS runtime.
SIM=$(xcrun simctl list devices available -j | python3 -c '
import json, sys
devices = json.load(sys.stdin)["devices"]
def version(key):
    return [int(x) for x in key.rsplit("iOS-", 1)[1].split("-")]
for key in sorted((k for k in devices if ".SimRuntime.iOS-" in k), key=version, reverse=True):
    for d in devices[key]:
        if d["name"].startswith("iPhone"):
            print(d["udid"], d["name"], key.rsplit(".", 1)[1], sep="\t")
            sys.exit(0)
sys.exit(1)') || { echo "check-ios: no iPhone simulator is available (Xcode > Settings > Components)" >&2; exit 2; }
UDID=$(printf '%s' "$SIM" | cut -f1)
echo "check-ios: $(xcodebuild -version | head -1), simulator $(printf '%s' "$SIM" | cut -f2-3 | tr '\t' ' ')"
echo "check-ios: results in $OUT"

FAILED=0
step() {
  name=$1
  shift
  printf 'check-ios: %-16s ' "$name"
  if "$@" > "$OUT/$name.log" 2>&1; then
    echo "ok"
  else
    echo "FAILED (log: $OUT/$name.log)"
    tail -30 "$OUT/$name.log" >&2
    FAILED=1
  fi
}

cd "$HERE"
# xcodebuild will not write a result bundle over an old one.
rm -rf "$OUT/kit.xcresult" "$OUT/app.xcresult"
step generate xcodegen generate --quiet
step kit-tests sh -c 'cd MayankKit && exec xcodebuild test -scheme MayankKit -destination "platform=iOS Simulator,id=$1" \
  -derivedDataPath "$2/dd-kit" -resultBundlePath "$2/kit.xcresult"' sh "$UDID" "$OUT"
step app-ui-tests xcodebuild test -project MayankApp.xcodeproj -scheme MayankApp \
  -destination "platform=iOS Simulator,id=$UDID" -derivedDataPath "$OUT/dd" -resultBundlePath "$OUT/app.xcresult"
step device-build xcodebuild build -project MayankApp.xcodeproj -scheme MayankApp -destination 'generic/platform=iOS' \
  -derivedDataPath "$OUT/dd-device" CODE_SIGNING_ALLOWED=NO

# Compiler warnings in this folder's own sources: reported, not fatal (a new SDK can add deprecations).
W=$(cat "$OUT"/*.log | grep -F "$HERE/" | grep -c ': warning:' || true)
echo "check-ios: $W compiler warning(s) in ios/ sources"
[ "$FAILED" -eq 0 ] && echo "check-ios: all steps passed" || echo "check-ios: a step FAILED" >&2
exit "$FAILED"
