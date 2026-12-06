import hashlib
import pytest
from PIL import Image
from shapely.geometry import box
from azmaps.archive import Archive, validate

def record(p):
    return {"provider":"fixture","id":"a","category":"public_landmark","license":"CC-BY-4.0","attribution":"Fixture","source_url":"https://example.org/a","reviewed_by":"test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":40.4,"longitude":49.8,"file":str(p)}

def test_remote_review_hash(tmp_path):
    r=record(tmp_path/"photo.jpg")
    r.pop("file")
    r["download_url"]="https://upload.wikimedia.org/example.jpg"
    with pytest.raises(ValueError,match="SHA-256"):
        validate(r,box(44,38,51,42))
    r["reviewed_sha256"]="a"*64
    assert validate(r,box(44,38,51,42))["reviewed_sha256"]=="a"*64

def test_hash_and_repair(tmp_path):
    source=tmp_path/"photo.png"
    Image.new("RGB",(32,32),"red").save(source)
    r=record(source)
    r["reviewed_sha256"]=hashlib.sha256(source.read_bytes()).hexdigest()
    a=Archive(tmp_path/"archive")
    try:
        a.enqueue(validate(r,box(44,38,51,42)))
        a.ingest(a.pending(1)[0],source)
        obj=list(a.records())[0]
        (a.root/obj["local_path"]).unlink()
        assert a.requeue_corrupt()==[obj["sha256"]]
        assert a.stats()["items"]=={"pending":1}
        assert a.stats()["objects"]==0
        a.ingest(a.pending(1)[0],source)
        assert not a.audit()
    finally:
        a.close()

def test_changed_input(tmp_path):
    p=tmp_path/"photo.png"
    Image.new("RGB",(32,32),"red").save(p)
    r=record(p)
    r["reviewed_sha256"]="a"*64
    a=Archive(tmp_path/"archive")
    try:
        a.enqueue(validate(r,box(44,38,51,42)))
        with pytest.raises(ValueError,match="checksum mismatch"):
            a.ingest(a.pending(1)[0],p)
        assert a.stats()["objects"]==0
    finally:
        a.close()
