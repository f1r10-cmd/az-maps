"""Import one approved, locally exported Panoramax STAC item and reviewed file.

No network discovery, remote asset fetching, or automatic approval.
"""
import argparse
import json
from pathlib import Path
from .local_import import prepare

def normalize(item, review, source_root, geom):
    if item.get("type")!="Feature" or not item.get("id"):
        raise ValueError("Not a STAC Item")
    if str(review.get("id"))!=str(item["id"]):
        raise ValueError("Review does not match STAC item")
    geo=item.get("geometry") or {}
    if geo.get("type")!="Point" or len(geo.get("coordinates",[]))<2:
        raise ValueError("Expected picture Point geometry")
    if not isinstance(review.get("coordinate_evidence"),str) or not review["coordinate_evidence"].strip():
        raise ValueError("Reviewed coordinate evidence required")
    if not review.get("reviewed_sha256"):
        raise ValueError("Reviewed file hash required")
    # Provider coordinates are evidence only; review supplies verified coordinates.
    if review.get("latitude") is None or review.get("longitude") is None:
        raise ValueError("Verified camera coordinates required")
    row=dict(review)
    row["id"]=str(item["id"])
    row["reported_camera_location"]={"longitude":geo["coordinates"][0],"latitude":geo["coordinates"][1],"source":"panoramax_stac_geometry","verified":False}
    props=item.get("properties") or {}
    row["reported_capture_date"]=props.get("datetime")
    row["stac_collection"]=item.get("collection")
    row["stac_version"]=item.get("stac_version")
    # License and attribution must be checked against the instance/source;
    # do not infer either from the provider name.
    return prepare(row,"panoramax",source_root,geom)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--item",required=True)
    p.add_argument("--review",required=True)
    p.add_argument("--source-root",required=True)
    p.add_argument("--boundary",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    from .archive import boundary
    def load(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))
    r=normalize(load(a.item),load(a.review),a.source_root,boundary(a.boundary))
    out=Path(a.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f:
        f.write(json.dumps(r,ensure_ascii=False)+"\n")
    print(json.dumps({"prepared":1}))

if __name__=="__main__":
    main()
