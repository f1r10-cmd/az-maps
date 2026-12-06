import json
import pytest
from PIL import Image
from shapely.geometry import box
from azmaps.archive import Archive, validate

def record(tmp, id="a"):
    return {"provider":"fixture", "id":id, "license":"CC-BY-4.0", "source_url":"https://example.org/public-photo", "attribution":"Fixture author", "category":"public_landmark", "reviewed_by":"test reviewer", "public_place_reviewed":True, "privacy_reviewed":True, "rights_reviewed":True, "latitude":40.4,"longitude":49.8,"file":str(tmp/"photo.png")}

def test_reject_unreviewed(tmp_path):
    r = record(tmp_path)
    r["privacy_reviewed"] = False
    with pytest.raises(ValueError):
        validate(r, box(44,38,51,42))

def test_reject_outside(tmp_path):
    with pytest.raises(ValueError):
        validate(record(tmp_path), box(0,0,1,1))

def test_reject_license(tmp_path):
    r = record(tmp_path)
    r["license"] = "unknown"
    with pytest.raises(ValueError):
        validate(r, box(44,38,51,42))

def test_roundtrip_resume_dedup_audit(tmp_path):
    Image.new("RGB",(32,32),"red").save(tmp_path/"photo.png")
    root = tmp_path/"data"
    a = Archive(root)
    for id in ["a","b"]:
        r = validate(record(tmp_path,id),box(44,38,51,42))
        a.enqueue(r)
        a.enqueue(r)
    a.close()
    a = Archive(root)
    for row in a.pending(10):
        a.ingest(row,tmp_path/"photo.png")
    assert a.stats()["objects"] == 1
    assert a.stats()["items"] == {"done":2}
    assert not a.pending(10)
    rows = list(a.records())
    assert len(rows) == 2 and "file" not in rows[0]
    assert not a.audit()
    (root/rows[0]["local_path"]).write_bytes(b"bad")
    assert a.audit() == [rows[0]["sha256"]]
    a.close()

def test_retry(tmp_path):
    a=Archive(tmp_path/"data")
    a.enqueue(record(tmp_path))
    row=a.pending(10)[0]
    a.fail(row,"temporary")
    assert a.pending(10)[0]["attempts"]==1
    a.close()
