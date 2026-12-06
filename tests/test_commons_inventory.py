import io
import json
from azmaps.commons import inventory
import httpx

def test_inventory_deduplicates_and_reports_truncation():
    def handler(request):
        category=request.url.params["gcmtitle"]
        info={"mime":"image/jpeg","url":"https://upload.wikimedia.org/test.jpg"}
        response={"query":{"pages":[{"pageid":1,"imageinfo":[info]}]}}
        if "Maiden" in category:
            response["continue"]={"gcmcontinue":"next","continue":"gcmcontinue"}
        return httpx.Response(200,json=response)
    out=io.StringIO()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result=inventory(client,["maiden-tower","nizami-mausoleum"],1,out)
    assert result["candidates"]==1
    assert result["categories"]["maiden-tower"]["direct_category_exhausted"] is False
    assert result["categories"]["nizami-mausoleum"]["direct_category_exhausted"] is True
    assert result["countrywide_coverage"] is False
    record=json.loads(out.getvalue())
    assert record["privacy_reviewed"] is False
    assert record["latitude"] is None
