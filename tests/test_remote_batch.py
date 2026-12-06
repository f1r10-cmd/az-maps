import hashlib
import json
import io
import httpx
import pytest
from PIL import Image
from azmaps.batch import combine
from azmaps.run_once import run
from azmaps import cli

def test_reviewed_remote_batch_end_to_end(tmp_path,monkeypatch):
    buf=io.BytesIO()
    Image.new("RGB",(32,16),"navy").save(buf,"JPEG")
    payload=buf.getvalue()
    sha=hashlib.sha256(payload).hexdigest()
    geo=tmp_path/"boundary.json"
    geo.write_text(json.dumps({"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[0,2],[0,0]]]}))
    base={"id":"1","category":"public_landmark","license":"CC-BY-SA-4.0","attribution":"Synthetic","source_url":"https://example.org/item","reviewed_by":"test","public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,"latitude":1,"longitude":1,"reviewed_sha256":sha}
    manifests={"wikimedia":base|{"download_url":"https://upload.wikimedia.org/fixture.jpg"},"panoramax":base|{"download_url":"https://panoramax.mapcomplete.org/fixture.jpg"}}
    for provider,row in manifests.items():
        (tmp_path/(provider+".jsonl")).write_text(json.dumps(row)+"\n")
    cfg=tmp_path/"sources.json"
    cfg.write_text(json.dumps([{"provider":name,"input":name+".jsonl","format":"remote"} for name in manifests]))
    root=tmp_path/"archive"
    manifest=root/"combined-reviewed.jsonl"
    assert combine(cfg,manifest,geo,country_subset=True)["records"]==2
    calls=[]
    def handler(request):
        calls.append(request.url.host)
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=payload)
    download=cli.download
    def fake_download(url,contact,dest,**kwargs):
        return download(url,contact,dest,transport=httpx.MockTransport(handler),**kwargs)
    monkeypatch.setattr(cli,"download",fake_download)
    monkeypatch.setenv("AZ_MAPS_CONTACT","test@example.org")
    out=tmp_path/"delivery"
    assert run(root,manifest,geo,out,min_free_mib=0)==0
    assert set(calls)=={"upload.wikimedia.org","panoramax.mapcomplete.org"}
    report=json.loads((out/"package.json").read_text())
    assert report["records"]==2 and report["unique_images"]==1
    assert run(root,manifest,geo,out,min_free_mib=0)==0
    assert len(calls)==2
    path=tmp_path/"panoramax.jsonl"
    path.write_text(json.dumps(manifests["panoramax"]|{"privacy_reviewed":False})+"\n")
    with pytest.raises(ValueError,match="review required"):
        combine(cfg,tmp_path/"rejected.jsonl",geo)
    assert not (tmp_path/"rejected.jsonl").exists()
    path.write_text(json.dumps(manifests["panoramax"]|{"download_url":"https://example.org/photo.jpg"})+"\n")
    with pytest.raises(ValueError,match="host not enabled"):
        combine(cfg,tmp_path/"invalid-host.jsonl",geo)
