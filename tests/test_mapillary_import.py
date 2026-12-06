import hashlib
import pytest
from PIL import Image
from shapely.geometry import box
from azmaps.mapillary_import import normalize,reported_point
from azmaps.archive import Archive
from azmaps.package import package,verify

def fixture(tmp_path):
    p=tmp_path/"image.png"
    Image.new("RGB",(64,32),"blue").save(p)
    item={"id":"fixture","geometry":{"type":"Point","coordinates":[0.5,0.5]},
          "computed_geometry":{"type":"Point","coordinates":[0.6,0.6]},
          "captured_at":1577880000000,"camera_type":"spherical","is_pano":True}
    review={"id":"fixture","file":"image.png","category":"public_landmark","license":"CC-BY-SA-4.0",
            "attribution":"Synthetic fixture","source_url":"https://example.org/fixture","reviewed_by":"test",
            "public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,
            "latitude":0.5,"longitude":0.5,"coordinate_evidence":"synthetic fixture",
            "reviewed_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    return item,review,p

def test_import_to_delivery(tmp_path):
    item,r,p=fixture(tmp_path)
    record=normalize(item,r,tmp_path,box(0,0,1,1))
    assert record["provider"]=="mapillary"
    assert record["reported_camera_location"]["latitude"]==0.6
    assert record["latitude"]==0.5
    assert record["reported_camera_location"]["verified"] is False
    assert record["reported_is_pano"] is True
    assert record["reported_capture_date"]=="2020-01-01T12:00:00+00:00"
    a=Archive(tmp_path/"archive")
    try:
        a.enqueue(record)
        a.ingest(a.pending(1)[0],p)
        delivery=tmp_path/"delivery"
        result=package(a,delivery)
        assert verify(delivery)==result
        assert result["records"]==1
    finally:
        a.close()

@pytest.mark.parametrize("field,value",[("privacy_reviewed",False),("rights_reviewed",False),("public_place_reviewed",False),("reviewed_sha256",None),("coordinate_evidence",""),("id","different")])
def test_review_required(tmp_path,field,value):
    item,r,_=fixture(tmp_path)
    r[field]=value
    with pytest.raises(ValueError):
        normalize(item,r,tmp_path,box(0,0,1,1))

def test_invalid_point():
    assert reported_point({"type":"Point","coordinates":[181,0]},"geometry") is None
    assert reported_point({"type":"Point","coordinates":[0,float("nan")]},"geometry") is None
