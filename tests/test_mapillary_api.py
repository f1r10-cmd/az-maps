import httpx
import pytest
from azmaps.mapillary_api import resolve,image_endpoint
from azmaps.cli import download,DownloadBackoff

def test_resolve_and_download(tmp_path,monkeypatch):
    monkeypatch.setenv("MAPILLARY_TOKEN","test-token")
    url="https://scontent.example.fbcdn.net/fixture.jpg"
    def graph(req):
        assert req.url.host=="graph.mapillary.com"
        assert req.url.path=="/123"
        assert req.headers["Authorization"]=="OAuth test-token"
        assert "test-token" not in str(req.url)
        return httpx.Response(200,json={"id":"123","thumb_2048_url":url})
    assert resolve("123",transport=httpx.MockTransport(graph))==url
    def cdn(req):
        assert "Authorization" not in req.headers
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=b"fixture")
    p=tmp_path/"image.jpg"
    download(url,"test@example.org",p,provider="mapillary",transport=httpx.MockTransport(cdn))
    assert p.read_bytes()==b"fixture"

def test_missing_thumbnail(monkeypatch):
    monkeypatch.setenv("MAPILLARY_TOKEN","test-token")
    with pytest.raises(ValueError,match="thumbnail unavailable"):
        resolve("123",transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"id":"123"})))

def test_unsafe_url(monkeypatch):
    monkeypatch.setenv("MAPILLARY_TOKEN","test-token")
    with pytest.raises(ValueError,match="CDN host"):
        resolve("123",transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"id":"123","thumb_2048_url":"https://fbcdn.net.example.org/photo.jpg"})))
    with pytest.raises(ValueError):
        image_endpoint("../images")

def test_rate_limit(monkeypatch):
    monkeypatch.setenv("MAPILLARY_TOKEN","test-token")
    with pytest.raises(DownloadBackoff):
        resolve("123",transport=httpx.MockTransport(lambda r:httpx.Response(429,headers={"Retry-After":"120"})))

def test_missing_token(monkeypatch):
    monkeypatch.delenv("MAPILLARY_TOKEN",raising=False)
    with pytest.raises(ValueError,match="MAPILLARY_TOKEN"):
        resolve("123")
