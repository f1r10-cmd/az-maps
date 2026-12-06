"""Coarse country coverage survey using Mapillary's public sequence tiles."""
import argparse
import json
import math
import os
from pathlib import Path
import httpx
import mapbox_vector_tile
from shapely.geometry import box, shape
from shapely import transform
from .archive import boundary

ZOOM=9
BASE="https://tiles.mapillary.com/maps/vtp/mly1_public/2"

def tile_xy(lon,lat):
    n=2**ZOOM
    return (math.floor((lon+180)/360*n),math.floor((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n))

def lonlat(x,y):
    n=2**ZOOM
    return x/n*360-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*y/n))))

def tiles(geom):
    west,south,east,north=geom.bounds
    if not (-180<=west<east<=180 and -85<=south<north<=85):
        raise ValueError("Unsupported boundary extent")
    x0,y0=tile_xy(west,north)
    x1,y1=tile_xy(east,south)
    if (x1-x0+1)*(y1-y0+1)>200:
        raise ValueError("Boundary exceeds country survey limit")
    for x in range(x0,x1+1):
        for y in range(y0,y1+1):
            w,n=lonlat(x,y)
            e,s=lonlat(x+1,y+1)
            if geom.intersection(box(w,s,e,n)).area>0:
                yield x,y

def sequence_count(payload,geom,x,y):
    # Decode in tile-local coordinates, y increasing downwards.
    layers=mapbox_vector_tile.decode(payload,default_options={"y_coord_down":True})
    layer=layers.get("sequence")
    if layer is None:
        return 0
    extent=layer["extent"]
    if extent<=0:
        raise ValueError("Invalid tile extent")
    def project(a,b,z=None):
        import numpy as np
        n=2**ZOOM
        return (x+a/extent)/n*360-180, np.degrees(np.arctan(np.sinh(np.pi*(1-2*(y+b/extent)/n))))
    count=0
    for feature in layer["features"]:
        g=shape(feature["geometry"])
        if not g.is_empty and g.geom_type in {"LineString","MultiLineString"}:
            if transform(g,project,interleaved=False).intersects(geom):
                count+=1
    return count

def survey(client,geom,token):
    cells=list(tiles(geom))
    results=[]
    for x,y in cells:
        try:
            r=client.get(f"{BASE}/{ZOOM}/{x}/{y}",params={"access_token":token})
        except httpx.HTTPError:
            results.append({"x":x,"y":y,"status":"network_error"})
            continue
        if r.status_code in {401,403,429,503}:
            results.append({"x":x,"y":y,"status":"stopped","http_status":r.status_code})
            break
        if r.status_code not in {200,204}:
            results.append({"x":x,"y":y,"status":"http_error","http_status":r.status_code})
            continue
        try:
            count=sequence_count(r.content,geom,x,y) if r.content else 0
        except Exception:
            results.append({"x":x,"y":y,"status":"decode_error"})
            continue
        results.append({"x":x,"y":y,"status":"ok","sequence_fragments":count})
    ok=[r for r in results if r["status"]=="ok"]
    return {"zoom":ZOOM,"tiles_planned":len(cells),"tiles_checked":len(results),
            "tiles_ok":len(ok),"tiles_with_coverage":sum(r["sequence_fragments"]>0 for r in ok),
            "sequence_fragments":sum(r["sequence_fragments"] for r in ok),
            "survey_complete":len(ok)==len(cells),"media_downloaded":0,
            "unique_images_verified":False,"tiles":results}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--boundary",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    token=os.getenv("MAPILLARY_TOKEN","").strip()
    if not token:
        p.error("Set MAPILLARY_TOKEN in .env")
    target=Path(a.output)
    if target.exists():
        p.error("Output already exists")
    geom=boundary(a.boundary)
    with httpx.Client(timeout=40,follow_redirects=False) as client:
        report=survey(client,geom,token)
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!="tiles"}))
    return int(not report["survey_complete"])

if __name__=="__main__":
    raise SystemExit(main())
