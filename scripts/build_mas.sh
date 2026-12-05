#!/bin/bash
# Builds the Mac App Store version of Dupe Sweep: sandboxed app, signed installer package, optional upload.
#   ./scripts/build_mas.sh                 sandboxed, ad-hoc signed app + --selftest inside the sandbox (no Apple account needed)
#   ./scripts/build_mas.sh --upload        also signs for the App Store, builds the .pkg and uploads it to App Store Connect
# The upload needs, in ~/.appstoreconnect/:
#   private_keys/AuthKey_<KEYID>.p8   an App Store Connect API key (Users and Access > Integrations, role App Manager or Admin)
#   dupesweep.env                     ASC_KEY_ID=..., ASC_ISSUER_ID=..., TEAM_ID=...
# Certificates and the provisioning profile come from scripts/asc_signing.py, which uses the same key.
set -euo pipefail
cd "$(dirname "$0")/.."
NAME="Dupe Sweep"; EXE="DupeSweep"; BUNDLE_ID="com.albgoldin.dupesweep"
VERSION="${VERSION:-1.1}"; BUILD="${BUILD:-$(date +%Y%m%d%H%M)}"
OUT="dist/mas"; APP="$OUT/$NAME.app"; PKG="$OUT/$EXE-$VERSION-$BUILD.pkg"
ENT="scripts/DupeSweep.entitlements"
UPLOAD=0; [[ "${1:-}" == "--upload" ]] && UPLOAD=1

# Reuse the normal build for the program, the icon and the Info.plist, then re-sign it here.
APPSTORE=1 VERSION="$VERSION" BUILD="$BUILD" BUNDLE_ID="$BUNDLE_ID" SKIP_DMG=1 ./scripts/build_app.sh >/dev/null
rm -rf "$OUT"; mkdir -p "$OUT"; cp -R "dist/$NAME.app" "$APP"
/usr/libexec/PlistBuddy -c "Add :ITSAppUsesNonExemptEncryption bool false" "$APP/Contents/Info.plist"

if [[ $UPLOAD == 0 ]]; then
  codesign --force --options runtime --entitlements "$ENT" --sign - "$APP"
  codesign -d --entitlements - "$APP" 2>/dev/null | grep -q app-sandbox || { echo "error: sandbox entitlement missing"; exit 1; }
  echo "== self-test inside the App Sandbox"
  "$APP/Contents/MacOS/$EXE" --selftest
  # Apple rejects outside tip links (guideline 3.1.1): the App Store build must not contain one.
  if strings "$APP/Contents/MacOS/$EXE" | grep -qi "buymeacoffee"; then echo "error: tip link in the App Store build"; exit 1; fi
  echo "== done: sandboxed app at $APP (ad-hoc signed, not for upload)"
  exit 0
fi

CONF="$HOME/.appstoreconnect/dupesweep.env"
[ -r "$CONF" ] || { echo "error: $CONF is missing (see the top of this script)"; exit 1; }
# shellcheck disable=SC1090
. "$CONF"
python3 scripts/asc_signing.py   # makes sure the certificates and the profile exist; writes $OUT/../mas-profile.provisionprofile
APP_ID_CERT=$(security find-identity -v -p codesigning | grep -o '"Apple Distribution: [^"]*"' | head -1 | tr -d '"')
INST_CERT=$(security find-identity -v | grep -o '"3rd Party Mac Developer Installer: [^"]*"\|"Mac Installer Distribution: [^"]*"' | head -1 | tr -d '"')
[ -n "$APP_ID_CERT" ] && [ -n "$INST_CERT" ] || { echo "error: signing certificates not in the keychain"; exit 1; }

cp "dist/mas-profile.provisionprofile" "$APP/Contents/embedded.provisionprofile"
# The App Store needs the team and app identifiers inside the signature.
SIGN_ENT="$OUT/sign.entitlements"; cp "$ENT" "$SIGN_ENT"
/usr/libexec/PlistBuddy -c "Add :com.apple.application-identifier string $TEAM_ID.$BUNDLE_ID" "$SIGN_ENT"
/usr/libexec/PlistBuddy -c "Add :com.apple.developer.team-identifier string $TEAM_ID" "$SIGN_ENT"
codesign --force --options runtime --timestamp --entitlements "$SIGN_ENT" --sign "$APP_ID_CERT" "$APP"
codesign --verify --strict "$APP"
if strings "$APP/Contents/MacOS/$EXE" | grep -qi "buymeacoffee"; then echo "error: tip link in the App Store build"; exit 1; fi
productbuild --component "$APP" /Applications --sign "$INST_CERT" "$PKG"
echo "== validating and uploading $PKG"
xcrun altool --validate-app -f "$PKG" -t macos --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
xcrun altool --upload-app -f "$PKG" -t macos --apiKey "$ASC_KEY_ID" --apiIssuer "$ASC_ISSUER_ID"
echo "== uploaded build $VERSION ($BUILD)"
