"""Country-scoped inventory of named public cultural landmarks, not street/address imagery."""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, unquote
import httpx
from .commons import API, LICENSE_MAP, reported_camera_location

WDQS="https://query.wikidata.org/sparql"
# Direct public cultural classes only; no building/residence or person subclasses.
QUERY="""SELECT DISTINCT ?item ?image WHERE {
  VALUES ?kind { wd:Q4989906 wd:Q33506 wd:Q839954 }
  ?item wdt:P17 wd:Q227; wdt:P31 ?kind; wdt:P18 ?image.
}
ORDER BY ?item ?image
LIMIT 5001
"""

def file_title(uri):
    p=urlsplit(uri)
    prefix="/wiki/Special:FilePath/"
    if p.scheme not in {"https","http"} or p.hostname!="commons.wikimedia.org" or not p.path.startswith(prefix):
        raise ValueError("Unexpected Commons image reference")
    name=unquote(p.path[len(prefix):])
    if not name or "|" in name or any(ord(c)<32 for c in name):
        raise ValueError("Invalid Commons filename")
    return "File:"+name.replace("_"," ")

def discover(client):
    response=client.get(WDQS,params={"query":QUERY,"format":"json"},headers={"Accept":"application/sparql-results+json"})
    response.raise_for_status()
    bindings=response.json()["results"]["bindings"]
    truncated=len(bindings)>5000
    files={}
    for row in bindings[:5000]:
        item=row["item"]["value"].rsplit("/",1)[-1]
        if not re.fullmatch(r"Q[1-9][0-9]*",item):
            raise ValueError("Invalid Wikidata identifier")
        title=file_title(row["image"]["value"])
        files.setdefault(title,set()).add(item)
    return files,truncated

def inventory(client, output):
    files,truncated=discover(client)
    seen=set()
    count=0
    titles=sorted(files)
    for offset in range(0,len(titles),20):
        batch=titles[offset:offset+20]
        response=client.get(API,params={"action":"query","format":"json","formatversion":2,"titles":"|".join(batch),
            "prop":"imageinfo","iiprop":"url|mime|size|extmetadata","maxlag":5})
        response.raise_for_status()
        data=response.json()
        if "error" in data:
            raise RuntimeError("Commons API error: "+str(data["error"].get("code")))
        query=data.get("query",{})
        aliases={x["to"]:x["from"] for x in query.get("normalized",[])}
        for page in query.get("pages",[]):
            if not page.get("imageinfo") or "pageid" not in page:
                continue
            pid=str(page["pageid"])
            if pid in seen:
                continue
            title=page["title"]
            original=aliases.get(title,title)
            if original not in files:
                continue
            info=page["imageinfo"][0]
            if info.get("mime") not in {"image/jpeg","image/png","image/webp"}:
                continue
            ext=info.get("extmetadata",{})
            def val(key):
                return ext.get(key,{}).get("value","")
            record={"provider":"wikimedia","id":pid,"title":title,"category":"public_landmark",
                "wikidata_items":sorted(files[original]),"source_url":info.get("descriptionurl"),
                "download_url":info.get("url"),"license":LICENSE_MAP.get(val("LicenseShortName")),
                "license_url":val("LicenseUrl"),"attribution":val("Artist"),
                "source_width":info.get("width"),"source_height":info.get("height"),"source_bytes":info.get("size"),
                "reported_capture_date":val("DateTimeOriginal") or None,"reported_camera_location":reported_camera_location(ext),
                "latitude":None,"longitude":None,"public_place_reviewed":False,"rights_reviewed":False,"privacy_reviewed":False}
            output.write(json.dumps(record,ensure_ascii=False)+"\n")
            seen.add(pid)
            count+=1
    return {"candidate_images":count,"catalog_file_references":len(files),"unresolved_references":len(files)-count,
            "catalog_limit_reached":truncated,"review_required":True,"media_downloaded":0,"countrywide_coverage":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    contact=os.getenv("AZ_MAPS_CONTACT","")
    if "@" not in contact:
        p.error("Set AZ_MAPS_CONTACT to a contact email")
    target=Path(a.output)
    if target.exists():
        p.error("Output already exists")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False) as out:
        tmp=Path(out.name)
        try:
            with httpx.Client(timeout=60,headers={"User-Agent":"AZMaps/0.2 ("+contact+")"}) as client:
                result=inventory(client,out)
            out.flush()
            os.link(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    main()
