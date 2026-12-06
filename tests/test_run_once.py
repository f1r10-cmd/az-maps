import json
import hashlib
from PIL import Image
from azmaps.run_once import run

def test_one_shot(tmp_path):
    source=tmp_path/"image.png"
    Image.new("RGB",(32,16),"blue").save(source)
    geo=tmp_path/"boundary.json"
    geo.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}))
    manifest=tmp_path/"reviewed.jsonl"
    base={"provider":"fixture","category":"public_landmark","license":"CC0-1.0","attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":1,"longitude":1,"file":str(source),"reviewed_sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
    manifest.write_text("".join(json.dumps(base|{"id":str(i)})+"\n" for i in range(3)))
    root=tmp_path/"archive"
    output=tmp_path/"delivery"
    assert run(root,manifest,geo,output,batch_size=1,min_free_mib=0)==0
    assert run(root,manifest,geo,output,batch_size=1,min_free_mib=0)==0
    report=json.loads((output/"package.json").read_text())
    assert report["records"]==3
    assert report["unique_images"]==1


def test_missing_inputs(tmp_path,capsys):
    root=tmp_path/"archive"
    assert run(root,tmp_path/"missing.jsonl",tmp_path/"missing.geojson",tmp_path/"delivery")==2
    err=capsys.readouterr().err
    assert "Reviewed manifest not found" in err
    assert "Verified boundary not found" in err
    assert not root.exists()
