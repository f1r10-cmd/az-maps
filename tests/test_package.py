import json
import pytest
from PIL import Image
from azmaps.archive import Archive
from azmaps.package import package,verify

def test_portable_package(tmp_path):
    a=Archive(tmp_path/"archive")
    p=tmp_path/"photo.png"
    Image.new("RGB",(16,16),"red").save(p)
    try:
        for i in ("a","b"):
            a.enqueue({"provider":"fixture","id":i,"public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True})
        for r in a.pending(2):
            a.ingest(r,p)
        out=tmp_path/"package"
        result=package(a,out)
        assert result["records"]==2
        assert result["unique_images"]==1
        assert verify(out)==result
        with pytest.raises(FileExistsError):
            package(a,out)
        rec=json.loads((out/"images.jsonl").read_text().splitlines()[0])
        (out/rec["local_path"]).write_bytes(b"corrupt")
        with pytest.raises(ValueError):
            verify(out)
    finally:
        a.close()

def test_unreviewed_cannot_package(tmp_path):
    a=Archive(tmp_path/"archive")
    p=tmp_path/"photo.png"
    Image.new("RGB",(16,16),"red").save(p)
    try:
        a.enqueue({"provider":"fixture","id":"a"})
        a.ingest(a.pending(1)[0],p)
        out=tmp_path/"package"
        with pytest.raises(ValueError,match="Unreviewed"):
            package(a,out)
        assert not out.exists()
    finally:
        a.close()
