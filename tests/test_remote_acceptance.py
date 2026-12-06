import hashlib
import io
import json
from types import SimpleNamespace
from PIL import Image
import httpx
from shapely.geometry import box
from azmaps.archive import Archive,validate
from azmaps import cli
from azmaps.package import package,verify

def setup(tmp_path):
    image=io.BytesIO()
    Image.new("RGB",(32,32),"blue").save(image,format="JPEG")
    raw=image.getvalue()
    row={"provider":"wikimedia","id":"fixture","category":"public_landmark","license":"CC-BY-4.0",
         "attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"test",
         "public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,
         "latitude":0.5,"longitude":0.5,"reviewed_sha256":hashlib.sha256(raw).hexdigest(),
         "download_url":"https://upload.wikimedia.org/fixture.jpg"}
    root=tmp_path/"archive"
    a=Archive(root)
    a.enqueue(validate(row,box(0,0,1,1)))
    a.enqueue(validate(dict(row,id="fixture2"),box(0,0,1,1)))
    a.close()
    args=SimpleNamespace(root=root,command="collect",limit=10,workers=2,min_free_mib=0)
    return raw,root,args

def test_backoff_persists_and_resumes(tmp_path,monkeypatch,capsys):
    raw,root,args=setup(tmp_path)
    original=cli.download
    calls=[]
    def handler(req):
        calls.append(req)
        if len(calls)==1:
            return httpx.Response(429,headers={"Retry-After":"120"})
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=raw)
    transport=httpx.MockTransport(handler)
    monkeypatch.setenv("AZ_MAPS_CONTACT","test@example.org")
    monkeypatch.setattr(cli,"download",lambda url,contact,dest:original(url,contact,dest,transport=transport))
    assert cli.execute(args)==1
    assert json.loads(capsys.readouterr().out)["remote_backoff_stop"] is True
    assert len(calls)==1
    assert cli.execute(args)==1
    assert len(calls)==1
    capsys.readouterr()
    a=Archive(root)
    assert a.stats()["items"]=={"pending":2}
    a.close()
    (root/".remote-cooldown").write_text("0")
    assert cli.execute(args)==0
    assert len(calls)==3
    a=Archive(root)
    try:
        assert a.stats()["items"]=={"done":2}
        assert a.stats()["objects"]==1
        assert a.audit()==[]
        assert a.database_check()["sqlite_ok"]
        out=tmp_path/"delivery"
        result=package(a,out)
        assert verify(out)==result
    finally:
        a.close()

def test_mismatched_remote_bytes_not_archived(tmp_path,monkeypatch):
    raw,root,args=setup(tmp_path)
    original=cli.download
    transport=httpx.MockTransport(lambda req:httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=raw+b"modified"))
    monkeypatch.setenv("AZ_MAPS_CONTACT","test@example.org")
    monkeypatch.setattr(cli,"download",lambda url,contact,dest:original(url,contact,dest,transport=transport))
    assert cli.execute(args)==1
    a=Archive(root)
    try:
        assert a.stats()["items"]=={"error":2}
        assert a.stats()["objects"]==0
    finally:
        a.close()
