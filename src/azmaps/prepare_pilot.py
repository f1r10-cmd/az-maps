"""Prepare an Azerbaijan ADM0 source boundary and one reviewed local pilot image."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from shapely.geometry import Point
from .archive import boundary
from .review import prepare

API="https://www.geoboundaries.org/api/current/gbOpen/AZE/ADM0/"

def get_boundary(output):
    output=Path(output)
    if output.exists():
        raise FileExistsError(output)
    with httpx.Client(timeout=60,follow_redirects=True) as client:
        response=client.get(API)
        response.raise_for_status()
        metadata=response.json()
        if metadata.get("boundaryISO")!="AZE" or metadata.get("boundaryType")!="ADM0" or not metadata.get("boundaryLicense"):
            raise ValueError("Unexpected boundary metadata")
        url=metadata["gjDownloadURL"]
        if urlsplit(url).scheme!="https":
            raise ValueError("Expected HTTPS boundary URL")
        response=client.get(url)
        response.raise_for_status()
        geometry=response.json()
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_name(output.name+".tmp")
    try:
        tmp.write_text(json.dumps(geometry,ensure_ascii=False),encoding="utf-8")
        geom=boundary(tmp)
        # Sanity checks only; not an independent political boundary certification.
        for lon,lat in [(49.84,40.37),(45.41,39.21),(46.36,40.68)]:
            if not geom.covers(Point(lon,lat)):
                raise ValueError("Boundary failed representative city sanity checks")
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    output.with_name(output.name+".source.json").write_text(json.dumps(metadata,indent=2,ensure_ascii=False),encoding="utf-8")
    return metadata

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--boundary",default="boundary.geojson")
    p.add_argument("--boundary-only",action="store_true")
    p.add_argument("--candidate",default="data/live-pilot/candidate.json")
    p.add_argument("--file",default="data/live-pilot/source-image")
    p.add_argument("--output",default="reviewed.jsonl")
    a=p.parse_args()
    b=Path(a.boundary)
    if not b.exists():
        metadata=get_boundary(b)
        print("Boundary source:",metadata["boundaryID"],metadata["boundaryLicense"])
    geom=boundary(b)
    print("Boundary:",b.resolve())
    if a.boundary_only:
        return 0
    candidate=json.loads(Path(a.candidate).read_text(encoding="utf-8"))
    file=Path(a.file).resolve(strict=True)
    output=Path(a.output)
    if output.exists():
        p.error("Output already exists; choose another path")
    print("Inspect the exact local image:",file)
    print("Source page:",candidate["source_url"])
    print("Reported location (not independently verified):",candidate.get("reported_camera_location"))
    print("Check public-place scope, reuse permission, privacy and actual camera position before proceeding.")
    if input("Completed all these checks? Type REVIEWED to confirm: ").strip()!="REVIEWED":
        print("No reviewed manifest created.")
        return 2
    reviewer=input("Reviewer identifier: ").strip()
    lat=float(input("Verified camera latitude: "))
    lon=float(input("Verified camera longitude: "))
    evidence=input("Coordinate evidence: ").strip()
    record=prepare(candidate,file,reviewer,lat,lon,evidence,geom,True)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("x",encoding="utf-8") as f:
        f.write(json.dumps(record,ensure_ascii=False)+"\n")
    print("Reviewed manifest:",output.resolve())
    return 0

if __name__=="__main__":
    raise SystemExit(main())
