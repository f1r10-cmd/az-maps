"""Candidate-only inventory; no automatic license/privacy approval."""
import argparse
import json
import math
import os
from pathlib import Path
import httpx

API = "https://commons.wikimedia.org/w/api.php"
# Explicitly public landmarks, not residential streets, private addresses or people.
CATEGORIES = {
    "maiden-tower": "Category:Maiden Tower, Baku",
    "gobustan": "Category:Gobustan Petroglyphs",
    "shirvanshahs": "Category:Palace of the Shirvanshahs",
    "sheki-khans": "Category:Khan's Palace of Şəki",
    "momine-khatun": "Category:Momine Khatun Mausoleum",
    "nakhchivan-khans": "Category:Palace of Nakhchivan Khans",
    "nizami-mausoleum": "Category:Nizami Mausoleum",
}
LICENSE_MAP = {"CC BY 2.0":"CC-BY-2.0", "CC BY 3.0":"CC-BY-3.0", "CC BY 4.0":"CC-BY-4.0", "CC BY-SA 2.0":"CC-BY-SA-2.0", "CC BY-SA 3.0":"CC-BY-SA-3.0", "CC BY-SA 4.0":"CC-BY-SA-4.0", "CC0":"CC0-1.0"}

def reported_camera_location(ext):
    """Commons Location-template coordinates, not an independent verification."""
    try:
        lat = float(ext["GPSLatitude"]["value"])
        lon = float(ext["GPSLongitude"]["value"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"latitude":lat,"longitude":lon,"source":"commons_extmetadata_location_template","verified":False}

def candidates(client, landmark, max_pages, progress=None):
    params = {"action":"query","format":"json","formatversion":2,
              "generator":"categorymembers","gcmtitle":CATEGORIES[landmark],
              "gcmnamespace":6,"gcmtype":"file","gcmlimit":25,
              "prop":"imageinfo|coordinates","iiprop":"url|mime|size|extmetadata",
              "maxlag":5}
    seen = set()
    for _ in range(max_pages):
        response = client.get(API, params=params)
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise RuntimeError("MediaWiki API error: " + data["error"].get("code","unknown"))
        for page in data.get("query",{}).get("pages",[]):
            pid = str(page["pageid"])
            if pid in seen or not page.get("imageinfo"):
                continue
            seen.add(pid)
            info = page["imageinfo"][0]
            if info.get("mime") not in {"image/jpeg","image/png","image/webp"}:
                continue
            ext = info.get("extmetadata",{})
            def value(k):
                return ext.get(k,{}).get("value","")
            yield {"provider":"wikimedia","id":pid,"title":page.get("title"),
                   "category":"public_landmark","landmark":landmark,
                   "license":LICENSE_MAP.get(value("LicenseShortName")),
                   "license_label":value("LicenseShortName"),"license_url":value("LicenseUrl"),
                   "attribution":value("Artist"),"source_url":info.get("descriptionurl"),
                   "download_url":info.get("url"),
                   "latitude":None,"longitude":None,
                   "reported_camera_location":reported_camera_location(ext),
                   "source_width":info.get("width"),"source_height":info.get("height"),"source_bytes":info.get("size"),
                   "reported_capture_date":value("DateTimeOriginal") or None,
                   "unverified_page_coordinates":page.get("coordinates",[]),
                   "public_place_reviewed":False,"rights_reviewed":False,"privacy_reviewed":False}
        continuation = data.get("continue")
        if not continuation:
            if progress is not None:
                progress["exhausted"] = True
            return
        params.update(continuation)
    if progress is not None:
        progress["exhausted"] = False

def inventory(client, landmarks, max_pages, output):
    """Finite, deduplicated candidate metadata inventory of explicit public monuments."""
    seen = set()
    summary = {}
    for landmark in landmarks:
        progress = {}
        count = added = 0
        for record in candidates(client, landmark, max_pages, progress):
            count += 1
            if record["id"] in seen:
                continue
            seen.add(record["id"])
            output.write(json.dumps(record, ensure_ascii=False)+"\n")
            added += 1
        summary[landmark] = {"candidates":count,"new":added,"direct_category_exhausted":progress.get("exhausted",False)}
    return {"candidates":len(seen),"categories":summary,"review_required":True,"countrywide_coverage":False}

def main():
    parser = argparse.ArgumentParser(description="Inventory public landmark candidate files")
    parser.add_argument("landmark", choices=["all", *sorted(CATEGORIES)])
    parser.add_argument("--max-pages", type=int, choices=range(1,11), default=2)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    contact = os.getenv("AZ_MAPS_CONTACT","")
    if "@" not in contact:
        parser.error("Set AZ_MAPS_CONTACT to a contact email")
    path = Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive creation: never overwrite prior reviews.
    with httpx.Client(timeout=30, headers={"User-Agent":"AZMaps/0.2 ("+contact+")"}) as client, path.open("x", encoding="utf-8") as f:
        result = inventory(client, sorted(CATEGORIES) if args.landmark=="all" else [args.landmark],args.max_pages,f)
    print(json.dumps(result,ensure_ascii=False))

if __name__ == "__main__":
    main()
