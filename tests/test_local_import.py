import pytest
from shapely.geometry import box
from azmaps.local_import import prepare

def row():
    return {"id":"fixture","category":"public_landmark","license":"CC-BY-4.0","attribution":"Fixture","source_url":"https://example.org/fixture","reviewed_by":"test","public_place_reviewed":"true","privacy_reviewed":"true","rights_reviewed":"true","latitude":"40.4","longitude":"49.8","file":"photo.jpg"}

def test_local_export(tmp_path):
    (tmp_path/"photo.jpg").write_bytes(b"fixture")
    r=prepare(row(),"panoramax",tmp_path,box(44,38,51,42))
    assert r["provider"]=="panoramax"
    assert r["privacy_reviewed"] is True
    assert r["latitude"]==40.4

def test_local_review(tmp_path):
    (tmp_path/"photo.jpg").write_bytes(b"fixture")
    r=row()
    r["privacy_reviewed"]="false"
    with pytest.raises(ValueError):
        prepare(r,"mapillary",tmp_path,box(44,38,51,42))

def test_local_escape(tmp_path):
    inside=tmp_path/"inside"
    inside.mkdir()
    (tmp_path/"photo.jpg").write_bytes(b"fixture")
    r=row()
    r["file"]="../photo.jpg"
    with pytest.raises(ValueError):
        prepare(r,"osv5m",inside,box(44,38,51,42))
