import httpx
import pytest
from azmaps.commons import candidates
from azmaps.archive import validate
from shapely.geometry import box

def test_inventory():
    calls=[]
    def handler(req):
        calls.append(req)
        page={"pageid":1,"title":"File:example.jpg","coordinates":[{"lat":40,"lon":49}],"imageinfo":[{"mime":"image/jpeg","url":"https://upload.wikimedia.org/example.jpg","descriptionurl":"https://commons.wikimedia.org/wiki/File:example.jpg","extmetadata":{"LicenseShortName":{"value":"CC BY-SA 4.0"},"Artist":{"value":"Example"}}}]}
        return httpx.Response(200,json={"query":{"pages":[page]},"continue":{"gcmcontinue":"next","continue":"||"}} if len(calls)==1 else {"query":{"pages":[page]}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows=list(candidates(client,"maiden-tower",2))
    assert len(calls)==2
    assert len(rows)==1
    assert rows[0]["license"]=="CC-BY-SA-4.0"
    assert rows[0]["latitude"] is None
    assert rows[0]["privacy_reviewed"] is False
    with pytest.raises(ValueError):
        validate(rows[0],box(44,38,51,42))
