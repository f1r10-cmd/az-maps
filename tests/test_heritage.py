import io
import json
import httpx
import pytest
from azmaps.heritage import inventory, file_title, QUERY

def test_country_heritage_inventory():
    calls=[]
    def handler(req):
        calls.append(req)
        if req.url.host=="query.wikidata.org":
            assert "wd:Q227" in req.url.params["query"]
            return httpx.Response(200,json={"results":{"bindings":[{"item":{"value":"http://www.wikidata.org/entity/Q123"},"image":{"value":"http://commons.wikimedia.org/wiki/Special:FilePath/Public_photo.jpg"}}]}})
        assert req.url.params["titles"]=="File:Public photo.jpg"
        return httpx.Response(200,json={"query":{"pages":[{"pageid":1,"title":"File:Public photo.jpg","imageinfo":[{"mime":"image/jpeg","url":"https://upload.wikimedia.org/photo.jpg","extmetadata":{"LicenseShortName":{"value":"CC BY 4.0"}}}]}]}})
    output=io.StringIO()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result=inventory(client,output)
    assert result["candidate_images"]==1
    assert result["media_downloaded"]==0
    row=json.loads(output.getvalue())
    assert row["wikidata_items"]==["Q123"]
    assert row["license"]=="CC-BY-4.0"
    assert row["privacy_reviewed"] is False and row["latitude"] is None
    assert len(calls)==2

def test_invalid_file_reference():
    with pytest.raises(ValueError):
        file_title("https://example.org/wiki/Special:FilePath/test.jpg")
    assert "wdt:P31/wdt:P279" not in QUERY
