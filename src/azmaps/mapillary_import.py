"""Normalize one authorized, individually reviewed local Mapillary image export.

No API requests, tokens, remote asset retrieval or automatic approval.
"""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from .archive import boundary
from .local_import import prepare

def reported_point(value, field):
    if not isinstance(value,dict) or value.get("type")!="Point":
        return None
    coords=value.get("coordinates")
    if not isinstance(coords,list) or len(coords)<2:
        return None
    try:
        lon,lat=map(float,coords[:2])
    except (TypeError,ValueError):
        return None
    if not (math.isfinite(lon) and math.isfinite(lat) and -180<=lon<=180 and -90<=lat<=90):
        return None
    return {"longitude":lon,"latitude":lat,"source":"mapillary_"+field,"verified":False}

def normalize(item,review,source_root,geom):
    if not item.get("id") or str(item["id"])!=str(review.get("id")):
        raise ValueError("Review does not match image ID")
    if not review.get("reviewed_sha256"):
        raise ValueError("Reviewed file hash required")
    if not isinstance(review.get("coordinate_evidence"),str) or not review["coordinate_evidence"].strip():
        raise ValueError("Coordinate evidence required")
    if review.get("latitude") is None or review.get("longitude") is None:
        raise ValueError("Verified camera coordinates required")
    row=dict(review)
    row["id"]=str(item["id"])
    row["reported_original_location"]=reported_point(item.get("geometry"),"geometry")
    row["reported_computed_location"]=reported_point(item.get("computed_geometry"),"computed_geometry")
    # Provider coordinates are evidence, not reviewed coordinates.
    row["reported_camera_location"]=row["reported_computed_location"] or row["reported_original_location"]
    if not row["reported_camera_location"]:
        raise ValueError("No valid source geometry")
    row["reported_camera_type"]=item.get("camera_type")
    row["reported_is_pano"]=item.get("is_pano") if isinstance(item.get("is_pano"),bool) else None
    captured=item.get("captured_at")
    try:
        row["reported_capture_date"]=datetime.fromtimestamp(float(captured)/1000,tz=timezone.utc).isoformat() if captured is not None and not isinstance(captured,bool) else None
    except (ValueError,TypeError,OverflowError,OSError):
        row["reported_capture_date"]=None
    # Only selected technical fields; no access tokens, URLs with credentials,
    # contributor profile fields or raw provider payload.
    return prepare(row,"mapillary",source_root,geom)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("item","review","source-root","boundary","output"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    def load(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))
    record=normalize(load(a.item),load(a.review),a.source_root,boundary(a.boundary))
    out=Path(a.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f:
        f.write(json.dumps(record,ensure_ascii=False)+"\n")
    print(json.dumps({"prepared":1}))

if __name__=="__main__":
    main()
