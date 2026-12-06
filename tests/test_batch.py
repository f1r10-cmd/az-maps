import hashlib
import json
import pytest
from PIL import Image
from azmaps.batch import combine
from azmaps.run_once import run

def test_multiple_approved_exports(tmp_path):
    source=tmp_path/"photo.png"
    Image.new("RGB",(24,16),"blue").save(source)
    sha=hashlib.sha256(source.read_bytes()).hexdigest()
    base={"id":"1","category":"public_landmark","license":"CC0-1.0","attribution":"Synthetic","source_url":"https://example.org/image","reviewed_by":"test","public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,"latitude":1,"longitude":1,"file":"photo.png","reviewed_sha256":sha}
    geo=tmp_path/"boundary.json"
    geo.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}))
    for name in ("own","wikimedia"):
        (tmp_path/(name+".jsonl")).write_text(json.dumps(base)+"\n")
    config=tmp_path/"config.json"
    config.write_text(json.dumps([{"provider":name,"source_root":".","input":name+".jsonl"} for name in ("own","wikimedia")]))
    root=tmp_path/"archive"
    manifest=root/"combined-reviewed.jsonl"
    assert combine(config,manifest,geo)=={"records":2,"providers":{"own":1,"wikimedia":1}}
    assert combine(config,manifest,geo)["records"]==2
    output=tmp_path/"delivery"
    assert run(root,manifest,geo,output,min_free_mib=0)==0
    result=json.loads((output/"package.json").read_text())
    assert result["records"]==2 and result["unique_images"]==1
    (tmp_path/"own.jsonl").write_text(json.dumps(base|{"privacy_reviewed":False})+"\n")
    with pytest.raises(ValueError):
        combine(config,tmp_path/"rejected.jsonl",geo)
    assert not (tmp_path/"rejected.jsonl").exists()


def test_country_subset(tmp_path):
    p=tmp_path/"photo.png"
    Image.new("RGB",(12,12),"black").save(p)
    sha=hashlib.sha256(p.read_bytes()).hexdigest()
    geo=tmp_path/"boundary.json"
    geo.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}))
    base={"id":"inside","category":"public_landmark","license":"CC0-1.0","attribution":"Synthetic","source_url":"https://example.org/image","reviewed_by":"test","public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,"latitude":1,"longitude":1,"file":"photo.png","reviewed_sha256":sha}
    data=tmp_path/"world.jsonl"
    def write(rows):
        data.write_text("".join(json.dumps(r)+"\n" for r in rows))
    write([base,base|{"id":"outside","latitude":3,"file":"not-downloaded.png"}])
    config=tmp_path/"config.json"
    config.write_text(json.dumps([{"provider":"own","source_root":".","input":"world.jsonl"}]))
    target=tmp_path/"subset.jsonl"
    assert combine(config,target,geo,country_subset=True)=={"records":1,"providers":{"own":1},"outside_boundary_skipped":1}
    assert json.loads(target.read_text())["id"]=="inside"
    write([base|{"privacy_reviewed":False}])
    with pytest.raises(ValueError):
        combine(config,tmp_path/"unreviewed.jsonl",geo,country_subset=True)
    write([base|{"latitude":"nan"}])
    with pytest.raises(ValueError,match="Invalid WGS84"):
        combine(config,tmp_path/"bad.jsonl",geo,country_subset=True)
