"""Network-free acceptance demo using generated, non-personal test images."""
import argparse
import json
import tempfile
from pathlib import Path
from PIL import Image
from .archive import Archive, boundary, validate
from .quality import write_report
from .coverage import report
from shapely.geometry import box

def run_demo(directory):
    root=Path(directory)
    root.mkdir(parents=True,exist_ok=False)
    archive=Archive(root/"archive")
    try:
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            polygon=d/"boundary.json"
            polygon.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}))
            geom=boundary(polygon)
            image=d/"fixture.png"
            Image.new("RGB",(64,32),"navy").save(image)
            base={"provider":"synthetic","category":"public_landmark","license":"CC0-1.0","attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"synthetic-test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":0.5,"longitude":0.5,"file":str(image)}
            for id in ("one","two"):
                archive.enqueue(validate(base|{"id":id},geom))
            for row in archive.pending(10):
                archive.ingest(row,image)
            records=list(archive.records())
            assert len(records)==2 and archive.stats()["objects"]==1
            assert not archive.audit()
            with (root/"export.jsonl").open("x",encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r)+"\n")
            write_report(archive,root/"quality.jsonl")
            coverage=report(records,[("synthetic_region",box(0,0,2,2))])
            (root/"coverage.json").write_text(json.dumps(coverage,indent=2))
            result={"status":"passed","synthetic_only":True,"network_required":False,"stats":archive.stats()}
            (root/"result.json").write_text(json.dumps(result,indent=2))
            return result
    finally:
        archive.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,help="New, nonexistent directory")
    a=p.parse_args()
    print(json.dumps(run_demo(a.output),indent=2))

if __name__=="__main__":
    main()
