"""Country-level aggregate count from an existing authorized Panoramax GeoParquet export."""
import argparse
import json
from collections import Counter
import shapely
from .archive import boundary

def summarize(path, polygon):
    import pyarrow.parquet as pq
    pf=pq.ParquetFile(path)
    meta=pf.schema_arrow.metadata or {}
    geo=json.loads(meta.get(b"geo",b"{}"))
    col=geo.get("columns",{}).get("geometry",{})
    if geo.get("primary_column")!="geometry" or col.get("encoding")!="WKB":
        raise ValueError("Expected GeoParquet WKB geometry")
    if "crs" in col:
        crs=col["crs"]
        ident=crs.get("id",{}) if isinstance(crs,dict) else {}
        if (ident.get("authority"),str(ident.get("code"))) not in {("OGC","CRS84"),("EPSG","4326")}:
            raise ValueError("Unsupported or unknown coordinate reference system")
    counts=Counter()
    inside=invalid=total=0
    for batch in pf.iter_batches(batch_size=65536,columns=["geometry","license"]):
        for row in batch.to_pylist():
            total+=1
            point=shapely.from_wkb(row["geometry"],on_invalid="ignore")
            if point is None or point.is_empty or point.geom_type!="Point" or not (-180<=point.x<=180 and -90<=point.y<=90):
                invalid+=1
                continue
            if polygon.covers(point):
                inside+=1
                label=row["license"]
                counts[label if isinstance(label,str) and label else "unknown"]+=1
    return {"rows_scanned":total,"rows_inside_boundary":inside,"invalid_geometry_rows":invalid,
            "license_labels":dict(sorted(counts.items())),"aggregate_only":True,
            "unique_images_verified":False,"media_downloaded":0}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True)
    p.add_argument("--boundary",required=True)
    a=p.parse_args()
    print(json.dumps(summarize(a.input,boundary(a.boundary)),indent=2))

if __name__=="__main__":
    main()
