#!/usr/bin/env python3
"""Fills the Mac App Store listing of Dupe Sweep through the App Store Connect API (same key as asc_signing.py).

Sets: version string, copyright, categories, subtitle, privacy policy URL, description, keywords, promotional text,
support and marketing URLs, age rating (all "none"), screenshots (dist/appstore/screens), price ($4.99) and the
countries (all except the EU until the LLC registers as an EU trader). Text comes from docs/APP_STORE_LISTING.md.
Each step is safe to run again.
  python3 scripts/asc_listing.py            fill everything
  python3 scripts/asc_listing.py --attach   also attach the newest processed build to the version
"""
import hashlib, re, sys, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import asc_signing as a

ROOT = a.ROOT
# Any app: set ASC_BUNDLE_ID, ASC_VERSION, ASC_LISTING (a listing .md in the same format) and ASC_SCREENS (folder of PNGs).
import os
VERSION = os.environ.get("ASC_VERSION", "1.1")
LISTING = Path(os.environ.get("ASC_LISTING", ROOT / "docs" / "APP_STORE_LISTING.md")).read_text()
SCREENS = sorted(Path(os.environ.get("ASC_SCREENS", ROOT / "dist" / "appstore" / "screens")).glob("*.png"))
LEVELS = ["alcoholTobaccoOrDrugUseOrReferences", "contests", "gamblingSimulated", "gunsOrOtherWeapons",
          "medicalOrTreatmentInformation", "profanityOrCrudeHumor", "sexualContentGraphicAndNudity", "sexualContentOrNudity",
          "horrorOrFearThemes", "matureOrSuggestiveThemes", "violenceCartoonOrFantasy",
          "violenceRealisticProlongedGraphicOrSadistic", "violenceRealistic"]
YES_NO = ["advertising", "gambling", "lootBox", "messagingAndChat", "parentalControls", "ageAssurance", "sharedLocation",
          "socialMedia", "unrestrictedWebAccess", "userGeneratedContent", "healthOrWellnessTopics", "datingAndRelationships"]
EU = "CHN AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE".split()


def field(name):
    m = re.search(r"^\| " + re.escape(name) + r"[^|]*\| (.+?) \|$", LISTING, re.M)
    return m.group(1).strip()


def section(title):
    m = re.search(r"^## " + re.escape(title) + r"[^\n]*\n\n(.*?)(?=\n## |\Z)", LISTING, re.S | re.M)
    return m.group(1).strip()


def app_id():
    return a.call("GET", f"/apps?filter[bundleId]={a.BUNDLE_ID}")["data"][0]["id"]


def version(aid):
    v = [x for x in a.call("GET", f"/apps/{aid}/appStoreVersions")["data"] if x["attributes"]["platform"] == "MAC_OS"][0]
    if v["attributes"]["versionString"] != VERSION or not v["attributes"].get("copyright"):
        a.call("PATCH", f"/appStoreVersions/{v['id']}", {"data": {"type": "appStoreVersions", "id": v["id"], "attributes": {
            "versionString": VERSION, "copyright": field("Copyright")}}})
    return v["id"]


def app_info(aid):
    info = a.call("GET", f"/apps/{aid}/appInfos")["data"][0]["id"]
    a.call("PATCH", f"/appInfos/{info}", {"data": {"type": "appInfos", "id": info, "relationships": {
        "primaryCategory": {"data": {"type": "appCategories", "id": "UTILITIES"}},
        "secondaryCategory": {"data": {"type": "appCategories", "id": "PRODUCTIVITY"}}}}})
    loc = a.call("GET", f"/appInfos/{info}/appInfoLocalizations")["data"][0]["id"]
    a.call("PATCH", f"/appInfoLocalizations/{loc}", {"data": {"type": "appInfoLocalizations", "id": loc, "attributes": {
        "subtitle": field("Subtitle"), "privacyPolicyUrl": field("Privacy policy URL")}}})
    # Age rating: nothing objectionable. Level questions "NONE", yes/no questions false.
    decl = a.call("GET", f"/appInfos/{info}/ageRatingDeclaration")["data"]["id"]
    attrs = {k: "NONE" for k in LEVELS}
    attrs.update({k: False for k in YES_NO})
    a.call("PATCH", f"/ageRatingDeclarations/{decl}", {"data": {"type": "ageRatingDeclarations", "id": decl, "attributes": attrs}})
    print("app info, categories, age rating: set")


def version_text(vid):
    loc = a.call("GET", f"/appStoreVersions/{vid}/appStoreVersionLocalizations")["data"][0]["id"]
    a.call("PATCH", f"/appStoreVersionLocalizations/{loc}", {"data": {"type": "appStoreVersionLocalizations", "id": loc,
        "attributes": {"description": section("Description"), "keywords": section("Keywords (100 max)"),
                       "promotionalText": section("Promotional text (170 max)"),
                       "supportUrl": field("Support URL"), "marketingUrl": field("Marketing URL")}}})
    print("description, keywords, URLs: set")
    return loc


def screenshots(loc):
    sets = a.call("GET", f"/appStoreVersionLocalizations/{loc}/appScreenshotSets")["data"]
    s = next((x for x in sets if x["attributes"]["screenshotDisplayType"] == "APP_DESKTOP"), None)
    if s is None:
        s = a.call("POST", "/appScreenshotSets", {"data": {"type": "appScreenshotSets",
            "attributes": {"screenshotDisplayType": "APP_DESKTOP"},
            "relationships": {"appStoreVersionLocalization": {"data": {"type": "appStoreVersionLocalizations", "id": loc}}}}})["data"]
    have = {x["attributes"]["fileName"] for x in a.call("GET", f"/appScreenshotSets/{s['id']}/appScreenshots")["data"]}
    for f in SCREENS:
        if f.name in have:
            continue
        body = f.read_bytes()
        r = a.call("POST", "/appScreenshots", {"data": {"type": "appScreenshots",
            "attributes": {"fileName": f.name, "fileSize": len(body)},
            "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": s["id"]}}}}})["data"]
        for op in r["attributes"]["uploadOperations"]:
            chunk = body[op["offset"]:op["offset"] + op["length"]]
            req = urllib.request.Request(op["url"], data=chunk, method=op["method"],
                                         headers={h["name"]: h["value"] for h in op["requestHeaders"]})
            urllib.request.urlopen(req, timeout=60).read()
        a.call("PATCH", f"/appScreenshots/{r['id']}", {"data": {"type": "appScreenshots", "id": r["id"], "attributes": {
            "uploaded": True, "sourceFileChecksum": hashlib.md5(body).hexdigest()}}})
        print("screenshot uploaded:", f.name)


def price(aid):
    points = a.call("GET", f"/apps/{aid}/appPricePoints?filter[territory]=USA&limit=200")
    while True:
        hit = [p for p in points["data"] if p["attributes"]["customerPrice"] == "4.99"]
        if hit or not points.get("links", {}).get("next"):
            break
        points = a.call("GET", points["links"]["next"])
    a.call("POST", "/appPriceSchedules", {"data": {"type": "appPriceSchedules", "relationships": {
        "app": {"data": {"type": "apps", "id": aid}},
        "baseTerritory": {"data": {"type": "territories", "id": "USA"}},
        "manualPrices": {"data": [{"type": "appPrices", "id": "${p1}"}]}}},
        "included": [{"type": "appPrices", "id": "${p1}", "attributes": {"startDate": None},
                      "relationships": {"appPricePoint": {"data": {"type": "appPricePoints", "id": hit[0]["id"]}}}}]})
    print("price: $4.99")


def countries(aid):
    terr = [t["id"] for t in a.call("GET", "/territories?limit=200")["data"]]
    inc = [{"type": "territoryAvailabilities", "id": f"${{t{i}}}", "attributes": {"available": t not in EU},
            "relationships": {"territory": {"data": {"type": "territories", "id": t}}}} for i, t in enumerate(terr)]
    url = "https://api.appstoreconnect.apple.com/v2/appAvailabilities"
    a.call("POST", url, {"data": {"type": "appAvailabilities", "attributes": {"availableInNewTerritories": False},
        "relationships": {"app": {"data": {"type": "apps", "id": aid}},
                          "territoryAvailabilities": {"data": [{"type": "territoryAvailabilities", "id": x["id"]} for x in inc]}}},
        "included": inc})
    print(f"countries: {len(terr) - len(EU)} of {len(terr)} (EU and China mainland left out)")


def attach_build(aid, vid):
    builds = a.call("GET", f"/builds?filter[app]={aid}&filter[processingState]=VALID&sort=-uploadedDate&limit=1")["data"]
    if not builds:
        sys.exit("no processed build yet")
    a.call("PATCH", f"/appStoreVersions/{vid}/relationships/build", {"data": {"type": "builds", "id": builds[0]["id"]}})
    print("build attached:", builds[0]["attributes"]["version"])


if __name__ == "__main__":
    aid = app_id(); vid = version(aid)
    app_info(aid)
    loc = version_text(vid)
    screenshots(loc)
    price(aid)
    countries(aid)
    if "--attach" in sys.argv:
        attach_build(aid, vid)
