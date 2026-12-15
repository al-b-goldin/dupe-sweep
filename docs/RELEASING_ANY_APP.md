# Releasing any Mac app to the App Store with the API key

The App Store Connect API key on the Mac mini (`~/.appstoreconnect/`, key 4C4VXUA93G, App Manager, team Z88R6KGZYZ)
never expires and works for every app of the team. The two signing certificates (Apple Distribution, Mac Installer)
are team-wide and already in the mini's keychain. Nothing below needs a password or a browser, except step 2.

| Step | How | Needs AL? |
|---|---|---|
| 1. Bundle ID, provisioning profile | `ASC_BUNDLE_ID=… ASC_APP_NAME=… ASC_PROFILE_OUT=… python3 scripts/asc_signing.py` | No |
| 2. App record ("New App") | App Store Connect website. Apple's API refuses it: "The resource 'apps' does not allow 'CREATE'" (checked 2026-12-15). | One sign-in in Chrome, then Claude fills the form. Batch every app of a suite in one sign-in. |
| 3. Build, sign, upload | the app's own build, then `codesign` with "Apple Distribution", `productbuild` with "3rd Party Mac Developer Installer", `xcrun altool --upload-app --apiKey …` (see `scripts/build_mas.sh`) | No |
| 4. Listing, screenshots, price, countries, age rating | `ASC_BUNDLE_ID=… ASC_VERSION=… ASC_LISTING=<listing.md> ASC_SCREENS=<png folder> python3 scripts/asc_listing.py --attach` | No |
| 5. App Privacy ("Data Not Collected" or the real answers) | website only, same sign-in as step 2 | Same sign-in |
| 6. Review contact, submit | API (`appStoreReviewDetails`, `reviewSubmissions`), as done for Dupe Sweep on 2026-12-14 | No |
| 7. Status, go-live check | `ASC_APP_ID=… python3 scripts/asc_status.py` | No |

Paid apps: the Paid Apps Agreement, bank and tax are done once for the whole account (AL, 2026-12-15).
EU (DSA trader) and China mainland are left out until the LLC; add them per app later.

## The website sign-in (steps 2 and 5 only)

Claude may not type AL's Apple password or a verification code. That is a fixed safety rule, and AL's permission does not change it.
The fastest sign-in for AL: on the App Store Connect sign-in page, Claude clicks **Sign in with Passkey**, and AL approves
with Touch ID on the Mac in front of him or with Face ID on his iPhone. After the sign-in, click **Trust** if Apple asks,
so Apple stops asking for codes in that browser. Apple ends the web session after a while (both Chromes were signed out
again on 2026-12-15), so Claude asks for one passkey sign-in per batch of new apps and does all the web steps in it.
