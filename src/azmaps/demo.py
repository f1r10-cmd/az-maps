"""Offline acceptance with persistent synthetic sources; no network or real locations."""
import argparse
import hashlib
import json
import time
from pathlib import Path
from PIL import Image
from shapely.geometry import box
from .archive import Archive, boundary, validate
from .quality import write_report
from .coverage import report
from .package import package, verify

def run_demo(directory, count=2):
    if not 2<=count<=1000:
        raise ValueError("Synthetic record count must be 2..1000")
    start=time.monotonic()
    root=Path(directory).resolve()
    root.mkdir(parents=True,exist_ok=False)
    sources=root/"fixtures"
    sources.mkdir()
    polygon=sources/"boundary.json"
    polygon.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}),encoding="utf-8")
    geom=boundary(polygon)
    image=sources/"fixture.png"
    Image.new("RGB",(64,32),"navy").save(image)
    sha=hashlib.sha256(image.read_bytes()).hexdigest()
    base={"provider":"synthetic","category":"public_landmark","license":"CC0-1.0","attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"synthetic-test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":0.5,"longitude":0.5,"file":str(image),"reviewed_sha256":sha}
    archive=Archive(root/"archive")
    checks={}
    try:
        rows=[validate(base|{"id":str(i)},geom) for i in range(count)]
        if archive.enqueue_many(rows)!=count or archive.enqueue_many(rows)!=0:
            raise RuntimeError("Manifest deduplication failed")
        checks["manifest_deduplication"]=True
        for row in archive.pending(count):
            archive.ingest(row,image)
        if archive.stats()["items"]!={"done":count} or archive.stats()["objects"]!=1:
            raise RuntimeError("Image deduplication failed")
        checks["image_deduplication"]=True
        record=next(archive.records())
        (archive.root/record["local_path"]).write_bytes(b"synthetic corruption")
        if archive.audit()!=[record["sha256"]]:
            raise RuntimeError("Audit did not detect corrupted object")
        checks["corruption_detection"]=True
        if archive.requeue_corrupt()!=[record["sha256"]]:
            raise RuntimeError("Repair failed to requeue")
        if archive.stats()["items"]!={"pending":count}:
            raise RuntimeError("Repair queue is incomplete")
    finally:
        archive.close()
    # Reopen after requeue to verify recovery across database connections.
    archive=Archive(root/"archive")
    try:
        for row in archive.pending(count):
            archive.ingest(row,image)
        if archive.audit() or archive.stats()["items"]!={"done":count}:
            raise RuntimeError("Reopened archive did not recover")
        checks["reopen_and_repair"]=True
        if archive.database_check()!={"sqlite_ok":True,"inconsistent_records":0}:
            raise RuntimeError("Database check failed")
        checks["database_integrity"]=True
        with (root/"export.jsonl").open("x",encoding="utf-8") as f:
            for r in archive.records():
                f.write(json.dumps(r,ensure_ascii=False)+"\n")
        write_report(archive,root/"quality.jsonl")
        coverage=report(archive.records(),[("synthetic_region",box(0,0,2,2))])
        (root/"coverage.json").write_text(json.dumps(coverage,indent=2),encoding="utf-8")
        delivered=package(archive,root/"delivery")
        if verify(root/"delivery")!=delivered or delivered["records"]!=count or delivered["unique_images"]!=1:
            raise RuntimeError("Package verification failed")
        checks["portable_delivery"]=True
        result={"status":"passed","synthetic_only":True,"network_required":False,"checks":checks,"stats":archive.stats(),"elapsed_seconds":round(time.monotonic()-start,3)}
        (root/"result.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        return result
    finally:
        archive.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,help="New, nonexistent directory")
    p.add_argument("--count",type=int,default=2,choices=range(2,1001),metavar="2..1000")
    a=p.parse_args()
    print(json.dumps(run_demo(a.output,a.count),indent=2))

if __name__=="__main__":
    main()
