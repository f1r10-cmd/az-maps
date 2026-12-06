"""Combine authorized, reviewed provider exports and run a finite archive job."""
import argparse
import csv
import json
import math
import os
import tempfile
from pathlib import Path
from shapely.geometry import Point
from .archive import boundary, validate
from .cli import validate_remote_url
from .local_import import prepare, PROVIDERS
from .mapillary_import import normalize as mapillary
from .stac_import import normalize as panoramax
from .kartaview_import import normalize as kartaview
from .run_once import run, digest

def records(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        if path.suffix.lower()==".csv":
            yield from csv.DictReader(f)
        else:
            for line in f:
                if line.strip():
                    yield json.loads(line)

def in_boundary(row, geom):
    """Use reviewed WGS84 camera coordinates, not unverified source geometry."""
    try:
        if isinstance(row["latitude"],bool) or isinstance(row["longitude"],bool):
            raise ValueError("Boolean coordinates")
        lat,lon=float(row["latitude"]),float(row["longitude"])
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError("Missing or invalid reviewed coordinates") from exc
    if not (math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):
        raise ValueError("Invalid WGS84 coordinates")
    return geom.covers(Point(lon,lat))

def combine(config, target, boundary_path, *, country_subset=False):
    config=Path(config).resolve()
    target=Path(target).resolve()
    geom=boundary(boundary_path)
    spec=json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(spec,list) or not spec:
        raise ValueError("Expected nonempty list of approved exports")
    target.parent.mkdir(parents=True,exist_ok=True)
    seen={}
    counts={}
    outside=0
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=target.parent,delete=False) as out:
        temp=Path(out.name)
        try:
            for entry in spec:
                provider=entry["provider"]
                mode=entry.get("format","normalized")
                if provider not in PROVIDERS:
                    raise ValueError("Unsupported provider")
                if mode not in {"normalized","mapillary","panoramax","kartaview","remote"} or (mode not in {"normalized","remote"} and provider!=mode):
                    raise ValueError("Invalid provider format")
                if mode=="remote":
                    if provider not in {"wikimedia","panoramax","mapillary"}:
                        raise ValueError("Remote provider not enabled")
                    source=None
                else:
                    source=(config.parent/entry["source_root"]).resolve(strict=True)
                    if not source.is_dir():
                        raise ValueError("Source root must be a directory")
                data=(config.parent/entry["input"]).resolve(strict=True)
                for n,row in enumerate(records(data),1):
                    try:
                        if country_subset and not in_boundary(row if mode in {"normalized","remote"} else row["review"],geom):
                            outside+=1
                            continue
                        if mode=="remote":
                            if row.get("provider",provider)!=provider or row.get("file") or not row.get("download_url"):
                                raise ValueError("Expected reviewed remote media for configured provider")
                            record=validate(dict(row,provider=provider),geom)
                            if provider=="mapillary":
                                from .mapillary_api import image_endpoint
                                if record["download_url"]!=image_endpoint(record["id"]):
                                    raise ValueError("Expected exact reviewed Mapillary image endpoint")
                            else:
                                validate_remote_url(record["download_url"],provider)
                            if provider in {"panoramax","mapillary"} and record["license"]!="CC-BY-SA-4.0":
                                raise ValueError("Unsupported license for enabled provider")
                        elif mode=="normalized":
                            record=prepare(row,provider,source,geom)
                        else:
                            adapter={"mapillary":mapillary,"panoramax":panoramax,"kartaview":kartaview}[mode]
                            record=adapter(row["item"],row["review"],source,geom)
                        if not record.get("reviewed_sha256"):
                            raise ValueError("Reviewed source hash required")
                        key=(record["provider"],record["id"])
                        encoded=json.dumps(record,sort_keys=True,ensure_ascii=False)
                        if key in seen:
                            if seen[key]!=encoded:
                                raise ValueError("Conflicting duplicate provider ID")
                            continue
                        seen[key]=encoded
                        out.write(encoded+"\n")
                        counts[provider]=counts.get(provider,0)+1
                    except (ValueError,TypeError,KeyError,OSError) as exc:
                        raise ValueError(f"{provider} record {n}: {exc}") from exc
            if not seen:
                raise ValueError("No reviewed records")
            out.flush()
            if target.exists():
                if digest(target)!=digest(temp):
                    raise ValueError("Combined manifest differs from previous run; use a new archive")
            else:
                os.link(temp,target)
        finally:
            temp.unlink(missing_ok=True)
    result={"records":len(seen),"providers":counts}
    if country_subset:
        result["outside_boundary_skipped"]=outside
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",required=True)
    p.add_argument("--boundary",required=True)
    p.add_argument("--root",required=True)
    p.add_argument("--output",required=True)
    p.add_argument("--min-free-mib",type=int,default=512)
    p.add_argument("--country-subset",action="store_true",help="Extract in-country records from an approved international export")
    a=p.parse_args()
    root=Path(a.root).resolve()
    manifest=root/"combined-reviewed.jsonl"
    try:
        result=combine(a.config,manifest,a.boundary,country_subset=a.country_subset)
        print(json.dumps(result))
        return run(root,manifest,a.boundary,a.output,min_free_mib=a.min_free_mib)
    except (ValueError,KeyError,TypeError,OSError) as exc:
        p.exit(2,f"ERROR: {exc}\n")

if __name__=="__main__":
    raise SystemExit(main())
