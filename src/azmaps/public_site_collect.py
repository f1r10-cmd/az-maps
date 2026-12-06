"""Finite public cultural-site Mapillary imagery acquisition (provider-published thumbnails)."""
import argparse
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode
import httpx
from PIL import Image
from shapely.geometry import Point
from .archive import boundary
from .cli import download, DownloadBackoff
from .mapillary_api import image_endpoint, validate_cdn
from .heritage import WDQS

QUERY="""SELECT DISTINCT ?item ?loc WHERE {
 VALUES ?kind { wd:Q4989906 wd:Q33506 wd:Q839954 }
 ?item wdt:P17 wd:Q227; wdt:P31 ?kind; wdt:P625 ?loc.
} ORDER BY ?item ?loc LIMIT 5001"""
SEARCH="https://graph.mapillary.com/images"
FIELDS="id,geometry,captured_at,camera_type,compass_angle,creator,thumb_2048_url"

def public_sites(client,geom):
    r=client.get(WDQS,params={"query":QUERY,"format":"json"},headers={"Accept":"application/sparql-results+json"})
    if r.status_code!=200:
        raise ValueError("Wikidata catalog HTTP "+str(r.status_code)+"; check contact configuration and provider access")
    rows=r.json()["results"]["bindings"]
    if len(rows)>5000:
        raise ValueError("Public catalog limit reached; cannot claim completeness")
    result={}
    for row in rows:
        item=row["item"]["value"].rsplit("/",1)[-1]
        loc=row["loc"]["value"]
        if not (item.startswith("Q") and item[1:].isdigit() and loc.startswith("Point(") and loc.endswith(")")):
            continue
        lon,lat=map(float,loc[6:-1].split())
        if math.isfinite(lon) and math.isfinite(lat) and geom.covers(Point(lon,lat)):
            result.setdefault(item,(lon,lat))
    return result

def nearby(client,token,lon,lat):
    # Small provider-supported geographic search centered on a catalogued public site.
    # No arbitrary address or geographic grid enumeration.
    r=client.get(SEARCH,params={"lat":lat,"lng":lon,"radius":30,"limit":20,"fields":FIELDS},
                 headers={"Authorization":"OAuth "+token})
    if r.status_code in (401,403,429,503):
        raise DownloadBackoff(60)
    if r.status_code!=200:
        raise ValueError("Mapillary search HTTP "+str(r.status_code))
    data=r.json()
    if "error" in data:
        if data["error"].get("code")==4:
            raise DownloadBackoff(60)
        raise ValueError("Mapillary search returned an error")
    if not isinstance(data.get("data"),list):
        raise ValueError("Unexpected Mapillary search response")
    return data["data"]

def distance_m(lon,lat,a,b):
    t=math.sin(math.radians(b-lat)/2)**2+math.cos(math.radians(lat))*math.cos(math.radians(b))*math.sin(math.radians(a-lon)/2)**2
    return 12742000*math.asin(math.sqrt(min(1,max(0,t))))

def save_one(row,site,center,geom,root,contact):
    ident=str(row.get("id",""))
    image_endpoint(ident)
    g=row.get("geometry") or {}
    if g.get("type")!="Point":
        return False
    lon,lat=map(float,g["coordinates"][:2])
    if not (math.isfinite(lon) and math.isfinite(lat) and geom.covers(Point(lon,lat)) and distance_m(*center,lon,lat)<=30):
        return False
    url=row.get("thumb_2048_url")
    if not url:
        raise ValueError("Missing Mapillary thumbnail")
    validate_cdn(url)
    creator=row.get("creator") or {}
    author=creator.get("username")
    if not isinstance(author,str) or not author:
        raise ValueError("Missing required attribution")
    target=root/"images"/(ident+".jpg")
    meta=root/"metadata"/(ident+".json")
    if meta.exists() and target.is_file():
        previous=json.loads(meta.read_text())
        if hashlib.sha256(target.read_bytes()).hexdigest()==previous.get("sha256"):
            return True
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged=Path(tmp)/"image"
        download(url,contact,staged,provider="mapillary",timeout=httpx.Timeout(12.0,connect=5.0))
        with Image.open(staged) as im:
            if im.format!="JPEG":
                raise ValueError("Expected JPEG rendition")
            if im.width*im.height>64_000_000:
                raise ValueError("Image too large")
            im.verify()
        record={"provider":"mapillary","id":ident,"public_site":site,"reported_camera_location":{"longitude":lon,"latitude":lat},
                "source_url":"https://www.mapillary.com/app/?"+urlencode({"pKey":ident}),
                "attribution":author,"license":"CC-BY-SA-4.0","captured_at":row.get("captured_at"),
                "camera_type":row.get("camera_type"),"compass_angle":row.get("compass_angle"),
                "file":"images/"+target.name,"sha256":hashlib.sha256(staged.read_bytes()).hexdigest(),
                "privacy_reviewed":False,"rights_reviewed":False,"public_place_reviewed":False}
        staged_meta=Path(tmp)/"metadata"
        staged_meta.write_text(json.dumps(record,ensure_ascii=False),encoding="utf-8")
        os.replace(staged,target)
        os.replace(staged_meta,meta)
    return True

def run(client,geom,token,contact,root,*,pause=0.5):
    root=Path(root)
    for folder in ("images","metadata","sites"):
        (root/folder).mkdir(parents=True,exist_ok=True)
    print("Loading public-site catalog...",file=sys.stderr,flush=True)
    sites=public_sites(client,geom)
    if not sites:
        raise ValueError("Public-site catalog returned no sites inside boundary")
    print(f"Catalog: {len(sites)} public sites",file=sys.stderr,flush=True)
    failed=0
    consecutive_network_errors=0
    complete=0
    stopped=False
    for index,(site,center) in enumerate(sites.items(),1):
        checkpoint=root/"sites"/(site+".json")
        if checkpoint.exists():
            complete+=1
            continue
        if shutil.disk_usage(root).free<512*1024*1024:
            stopped=True
            break
        try:
            print(f"[{index}/{len(sites)}] {site}: querying Mapillary",file=sys.stderr,flush=True)
            rows=nearby(client,token,*center)
            print(f"  {len(rows)} candidate images",file=sys.stderr,flush=True)
            accepted=0
            for number,row in enumerate(rows,1):
                print(f"  [{number}/{len(rows)}] checking image",file=sys.stderr,flush=True)
                saved=save_one(row,site,center,geom,root,contact)
                accepted+=int(saved)
                print("    saved or already present" if saved else "    outside public-site scope",file=sys.stderr,flush=True)
                consecutive_network_errors=0
                time.sleep(pause)
            checkpoint.write_text(json.dumps({"site":site,"returned":len(rows),"saved_or_present":accepted,"search_limit_reached":len(rows)>=20}))
            complete+=1
            consecutive_network_errors=0
        except DownloadBackoff as exc:
            print(f"Provider requested backoff: {exc.seconds} seconds; stopping.",file=sys.stderr,flush=True)
            stopped=True
            break
        except httpx.RequestError as exc:
            failed+=1
            consecutive_network_errors+=1
            print(f"{site}: {type(exc).__name__} ({consecutive_network_errors}/3 consecutive network failures)",file=sys.stderr,flush=True)
            if consecutive_network_errors>=3:
                print("Repeated network failures; stopping without marking sites complete.",file=sys.stderr,flush=True)
                stopped=True
                break
        except (ValueError,TypeError,KeyError,OSError,httpx.HTTPError) as exc:
            failed+=1
            consecutive_network_errors=0
            print(f"{site}: {type(exc).__name__}: "+(str(exc) if isinstance(exc,ValueError) else "request or file operation failed"),file=sys.stderr,flush=True)
        time.sleep(pause)
    return {"sites_catalogued":len(sites),"sites_completed":complete,"sites_failed":failed,"stopped":stopped,
            "images_saved":sum(1 for _ in (root/"metadata").glob("*.json")),
            "all_catalog_sites_processed":complete==len(sites),"countrywide_street_coverage":False,
            "review_required_before_reuse":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--boundary",required=True)
    p.add_argument("--root",required=True)
    p.add_argument("--confirm-terms",action="store_true",help="Confirm that your use and download volume are permitted by current Mapillary terms")
    a=p.parse_args()
    if not a.confirm_terms:
        p.error("Review https://www.mapillary.com/terms before enabling downloads")
    token=os.getenv("MAPILLARY_TOKEN","").strip()
    contact=os.getenv("AZ_MAPS_CONTACT","").strip()
    if not token or "@" not in contact:
        p.error("Set MAPILLARY_TOKEN and AZ_MAPS_CONTACT in .env")
    root=Path(a.root)
    root.mkdir(parents=True,exist_ok=True)
    import fcntl
    with (root/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            with httpx.Client(timeout=httpx.Timeout(30.0,connect=5.0),follow_redirects=False,headers={"User-Agent":"AZMaps/0.2 ("+contact+")"}) as client:
                result=run(client,boundary(a.boundary),token,contact,root)
        except KeyboardInterrupt:
            saved=sum(1 for meta in (root/"metadata").glob("*.json") if (root/"images"/(meta.stem+".jpg")).is_file())
            print(json.dumps({"status":"interrupted","images_saved":saved,"resume":True}),flush=True)
            return 130
        except (ValueError,httpx.HTTPError) as exc:
            p.exit(2,"ERROR: "+(str(exc) if isinstance(exc,ValueError) else "Provider network request failed")+"\n")
        (root/"summary.json").write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    return int(not result["all_catalog_sites_processed"])

if __name__=="__main__":
    raise SystemExit(main())
