"""Prepare one individually reviewed Wikimedia public-landmark local file.

No network access. The operator must actually inspect the exact local image and
verify reuse rights, public-place content, visible privacy and camera location.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .archive import boundary, validate, MAX_BYTES

def prepare(candidate, file, reviewer, latitude, longitude, coordinate_evidence, geom, confirmed):
    if confirmed is not True:
        raise ValueError("Explicit completed review required")
    if candidate.get("provider")!="wikimedia" or candidate.get("category")!="public_landmark":
        raise ValueError("Unsupported candidate")
    if not coordinate_evidence.strip():
        raise ValueError("Coordinate evidence required")
    p=Path(file).resolve(strict=True)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:
        raise ValueError("Invalid local image file")
    with p.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    r=dict(candidate)
    r.pop("download_url",None)
    r.update(file=str(p),reviewed_sha256=sha,reviewed_by=reviewer,latitude=latitude,longitude=longitude,
             coordinate_evidence=coordinate_evidence,public_place_reviewed=True,privacy_reviewed=True,rights_reviewed=True)
    return validate(r,geom)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--candidates",required=True)
    p.add_argument("--id",required=True)
    p.add_argument("--file",required=True)
    p.add_argument("--reviewer",required=True)
    p.add_argument("--latitude",type=float,required=True)
    p.add_argument("--longitude",type=float,required=True)
    p.add_argument("--coordinate-evidence",required=True)
    p.add_argument("--boundary",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--review-completed",action="store_true",help="Confirm actual individual rights, privacy and public-place review")
    a=p.parse_args()
    with Path(a.candidates).open(encoding="utf-8") as f:
        found=[r for line in f if line.strip() for r in [json.loads(line)] if str(r.get("id"))==a.id]
    if len(found)!=1:
        p.error("Expected exactly one matching candidate")
    result=prepare(found[0],a.file,a.reviewer,a.latitude,a.longitude,a.coordinate_evidence,boundary(a.boundary),a.review_completed)
    out=Path(a.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f:
        f.write(json.dumps(result,ensure_ascii=False)+"\n")
    print(json.dumps({"reviewed_records":1,"manifest":str(out)}))

if __name__=="__main__":
    main()
