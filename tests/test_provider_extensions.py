import json
import hashlib
import pytest
from PIL import Image
from shapely.geometry import box, Point
from azmaps.kartaview_import import normalize

def test_kartaview_local(tmp_path):
    p=tmp_path/"photo.png"
    Image.new("RGB",(16,16)).save(p)
    review={"id":"1","category":"public_landmark","license":"CC-BY-SA-4.0","attribution":"Fixture","source_url":"https://example.org/image","reviewed_by":"test","public_place_reviewed":True,"privacy_reviewed":True,"rights_reviewed":True,"latitude":1,"longitude":1,"coordinate_evidence":"Synthetic","file":"photo.png","reviewed_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
    item={"id":1,"lat":"1.1","lng":"1.2"}
    r=normalize(item,review,tmp_path,box(0,0,2,2))
    assert r["latitude"]==1
    assert r["reported_camera_location"]["latitude"]==1.1
    assert r["reported_camera_location"]["verified"] is False
    with pytest.raises(ValueError):
        normalize(item,review|{"privacy_reviewed":False},tmp_path,box(0,0,2,2))

def test_aggregate(tmp_path):
    pa=pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq
    from azmaps.panoramax_counts import summarize
    p=tmp_path/"fixture.parquet"
    schema=pa.schema([("geometry",pa.binary()),("license",pa.string())],metadata={b"geo":json.dumps({"primary_column":"geometry","columns":{"geometry":{"encoding":"WKB"}}}).encode()})
    pq.write_table(pa.Table.from_pylist([{"geometry":Point(1,1).wkb,"license":"CC-BY-4.0"},{"geometry":Point(3,3).wkb,"license":"CC-BY-4.0"},{"geometry":None,"license":None}],schema=schema),p)
    r=summarize(p,box(0,0,2,2))
    assert r["rows_inside_boundary"]==1
    assert r["invalid_geometry_rows"]==1
    assert r["license_labels"]=={"CC-BY-4.0":1}
    assert r["media_downloaded"]==0
