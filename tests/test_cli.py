import json
import subprocess
import sys
from pathlib import Path
from PIL import Image
import pytest

def run(root,*args,ok=0):
    p=subprocess.run([sys.executable,"-m","azmaps.cli","--root",str(root),*map(str,args)],capture_output=True,text=True,timeout=45)
    assert p.returncode==ok, p.stdout+"\n"+p.stderr
    return p.stdout

def test_full_cli(tmp_path):
    root=tmp_path/"archive"
    geo=tmp_path/"boundary.json"
    geo.write_text(json.dumps({"type":"Polygon","coordinates":[[[44,38],[51,38],[51,42],[44,42],[44,38]]]}))
    Image.new("RGB",(24,24),"blue").save(tmp_path/"sample.png")
    manifest=tmp_path/"manifest.jsonl"
    row={"provider":"synthetic","id":"one","category":"public_landmark","license":"CC-BY-4.0","attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"test","public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,"latitude":40.4,"longitude":49.8,"file":"sample.png"}
    manifest.write_text(json.dumps(row)+"\n")
    run(root,"init","--boundary",geo)
    run(root,"import","--boundary",geo,manifest)
    assert json.loads(run(root,"collect"))["completed"]==1
    assert json.loads(run(root,"collect"))["completed"]==0
    assert json.loads(run(root,"stats"))["items"]=={"done":1}
    out=tmp_path/"out.jsonl"
    run(root,"export","--output",out)
    r=json.loads(out.read_text())
    assert (root/r["local_path"]).is_file()
    assert json.loads(run(root,"audit"))=={"corrupt_or_missing":[]}
    # A rejected manifest may never be collected.
    row["id"]="two"
    row["privacy_reviewed"]=False
    manifest.write_text(json.dumps(row)+"\n")
    run(root,"import","--boundary",geo,manifest,ok=1)
    assert json.loads(run(root,"collect"))["completed"]==0
    # Test the optional Parquet export when the extra is installed.
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return
    target=tmp_path/"out.parquet"
    run(root,"export","--format","parquet","--output",target)
    table=pq.read_table(target)
    assert table.num_rows==1
    assert table.column("sha256")[0].as_py()==r["sha256"]
