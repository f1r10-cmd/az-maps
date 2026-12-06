"""Resolve a specific authorized Mapillary image ID through the official API."""
import argparse
import json
import os
import re
from urllib.parse import urlsplit
import httpx

API="https://graph.mapillary.com"
FIELDS="id,thumb_2048_url"

def image_endpoint(image_id):
    image_id=str(image_id)
    if not re.fullmatch(r"[0-9]{1,30}",image_id):
        raise ValueError("Invalid Mapillary image ID")
    return API+"/"+image_id

def validate_cdn(url):
    p=urlsplit(url)
    host=p.hostname or ""
    if p.scheme!="https" or not host.endswith(".fbcdn.net") or p.username or p.password or p.port not in (None,443):
        raise ValueError("Unsupported Mapillary CDN host")

def resolve(image_id, *, transport=None):
    from .cli import DownloadBackoff, retry_delay
    token=os.getenv("MAPILLARY_TOKEN","").strip()
    if not token:
        raise ValueError("Set MAPILLARY_TOKEN in .env and use uv run --env-file .env")
    endpoint=image_endpoint(image_id)
    with httpx.Client(timeout=40,follow_redirects=False,transport=transport) as client:
        response=client.get(endpoint,params={"fields":FIELDS},headers={"Authorization":"OAuth "+token})
        if response.status_code in {429,503}:
            raise DownloadBackoff(retry_delay(response.headers.get("Retry-After",""),0))
        if response.status_code!=200:
            raise ValueError("Mapillary API HTTP "+str(response.status_code))
        data=response.json()
        if "error" in data:
            if data["error"].get("code")==4:
                raise DownloadBackoff(60)
            raise ValueError("Mapillary API returned an error")
        if str(data.get("id"))!=str(image_id):
            raise ValueError("Mapillary returned a different image ID")
        url=data.get("thumb_2048_url")
        if not isinstance(url,str) or not url:
            raise ValueError("Mapillary thumbnail unavailable for this token or image")
        validate_cdn(url)
        return url

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-id",required=True,help="An image you are authorized to access")
    args=parser.parse_args()
    try:
        resolve(args.image_id)
    except (ValueError,httpx.HTTPError) as exc:
        parser.exit(2,"ERROR: "+(str(exc) if isinstance(exc,ValueError) else "Mapillary network request failed")+"\n")
    print(json.dumps({"provider":"mapillary","image_id":args.image_id,"thumbnail_available":True,"media_downloaded":0}))

if __name__=="__main__":
    main()
