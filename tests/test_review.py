import pytest
from PIL import Image
from shapely.geometry import box
from azmaps.review import prepare

def test_review_requires_confirmation(tmp_path):
    p=tmp_path/"image.png"
    Image.new("RGB",(10,10),"red").save(p)
    c={"provider":"wikimedia","id":"x","category":"public_landmark","source_url":"https://commons.wikimedia.org/wiki/File:fixture.jpg","license":"CC-BY-4.0","attribution":"fixture","download_url":"https://upload.wikimedia.org/fixture.jpg"}
    args=(c,p,"reviewer",0.5,0.5,"synthetic coordinate evidence",box(0,0,1,1))
    with pytest.raises(ValueError,match="review"):
        prepare(*args,False)
    r=prepare(*args,True)
    assert r["privacy_reviewed"] is True
    assert len(r["reviewed_sha256"])==64
    assert "download_url" not in r
