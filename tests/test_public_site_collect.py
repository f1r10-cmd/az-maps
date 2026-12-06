import io
import httpx
from PIL import Image
from shapely.geometry import box
from azmaps import public_site_collect as m

def test_live_workflow_mock(tmp_path,monkeypatch):
    monkeypatch.setattr(m,"download",lambda url,contact,dest,**kw: Image.new("RGB",(16,16)).save(dest,"JPEG"))
    def handler(req):
        if req.url.host=="query.wikidata.org":
            return httpx.Response(200,json={"results":{"bindings":[{"item":{"value":"http://www.wikidata.org/entity/Q123"},"loc":{"value":"Point(49 40)"}}]}})
        assert req.headers["Authorization"]=="OAuth fixture"
        assert req.url.params["radius"]=="30"
        return httpx.Response(200,json={"data":[{"id":"123","geometry":{"type":"Point","coordinates":[49,40]},"creator":{"username":"fixture"},"thumb_2048_url":"https://scontent.fbcdn.net/test.jpg"}]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        r=m.run(c,box(48,39,50,41),"fixture","test@example.org",tmp_path,pause=0)
        assert r["images_saved"]==1 and r["all_catalog_sites_processed"]
        r=m.run(c,box(48,39,50,41),"fixture","test@example.org",tmp_path,pause=0)
        assert r["images_saved"]==1
    assert (tmp_path/"images/123.jpg").is_file()


def test_catalog_denied():
    import pytest
    with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(403))) as client:
        with pytest.raises(ValueError,match="Wikidata catalog HTTP 403"):
            m.public_sites(client,box(48,39,50,41))


def test_repeated_network_failures_stop(tmp_path,monkeypatch,capsys):
    monkeypatch.setattr(m,"public_sites",lambda client,geom:{f"Q{i}":(49,40) for i in range(1,6)})
    def timeout(*args):
        raise httpx.ReadTimeout("fixture timeout")
    monkeypatch.setattr(m,"nearby",timeout)
    with httpx.Client() as client:
        r=m.run(client,box(48,39,50,41),"fixture","test@example.org",tmp_path,pause=0)
    assert r["stopped"] and r["sites_failed"]==3 and r["sites_completed"]==0
    assert not r["all_catalog_sites_processed"]
    assert "Repeated network failures" in capsys.readouterr().err
    assert not list((tmp_path/"sites").glob("*.json"))
