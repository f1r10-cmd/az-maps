import pytest
from shapely.geometry import box
from azmaps.stac_import import normalize

def fixture(tmp_path):
    (tmp_path/"image.jpg").write_bytes(b"fixture")
    item={"type":"Feature","id":"fixture","stac_version":"1.0.0","geometry":{"type":"Point","coordinates":[49.8,40.4]},"properties":{"datetime":"2020-01-01T12:00:00Z"}}
    review={"id":"fixture","file":"image.jpg","category":"public_landmark","license":"CC-BY-4.0","attribution":"Fixture","source_url":"https://example.org/item","reviewed_by":"test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":40.4,"longitude":49.8,"coordinate_evidence":"synthetic fixture","reviewed_sha256":"a"*64}
    return item,review

def test_stac_review(tmp_path):
    item,r=fixture(tmp_path)
    out=normalize(item,r,tmp_path,box(44,38,51,42))
    assert out["provider"]=="panoramax"
    assert out["reported_camera_location"]["verified"] is False
    assert out["reported_capture_date"]=="2020-01-01T12:00:00Z"

def test_stac_unreviewed(tmp_path):
    item,r=fixture(tmp_path)
    r["privacy_reviewed"]=False
    with pytest.raises(ValueError):
        normalize(item,r,tmp_path,box(44,38,51,42))

def test_stac_mismatch(tmp_path):
    item,r=fixture(tmp_path)
    r["id"]="other"
    with pytest.raises(ValueError,match="match"):
        normalize(item,r,tmp_path,box(44,38,51,42))

def test_stac_requires_hash(tmp_path):
    item,r=fixture(tmp_path)
    r.pop("reviewed_sha256")
    with pytest.raises(ValueError,match="hash"):
        normalize(item,r,tmp_path,box(44,38,51,42))
