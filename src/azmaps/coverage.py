"""Aggregate counts by supplied administrative polygons, without address lookup."""
import argparse
from collections import Counter
import json
from pathlib import Path
from shapely.geometry import Point, shape
from .archive import Archive

def report(records, regions):
    counts=Counter()
    unique=Counter()
    seen=set()
    unassigned=0
    for r in records:
        point=Point(r["longitude"],r["latitude"])
        names=[name for name,geometry in regions if geometry.covers(point)]
        if len(names)!=1:
            unassigned += 1
            continue
        name=names[0]
        counts[name] += 1
        key=(name,r["sha256"])
        if key not in seen:
            unique[name] += 1
            seen.add(key)
    return {"regions":[{"region":name,"records":counts[name],"unique_images":unique[name]} for name,_ in regions],"unassigned_or_ambiguous":unassigned,
            "note":"Counts of reviewed archived records, not estimated total provider coverage or percent of roads."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="data")
    p.add_argument("--regions",required=True)
    p.add_argument("--name-field",default="name")
    p.add_argument("--output",required=True)
    a=p.parse_args()
    geo=json.loads(Path(a.regions).read_text(encoding="utf-8"))
    regions=[]
    for f in geo["features"]:
        name=f["properties"][a.name_field]
        g=shape(f["geometry"])
        if not isinstance(name,str) or not name.strip() or g.geom_type not in {"Polygon","MultiPolygon"} or not g.is_valid or g.is_empty:
            p.error("Invalid region feature")
        regions.append((name,g))
    if len({n for n,_ in regions})!=len(regions):
        p.error("Region names must be unique")
    archive=Archive(a.root)
    try:
        result=report(archive.records(),regions)
    finally:
        archive.close()
    out=Path(a.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")

if __name__=="__main__":
    main()
