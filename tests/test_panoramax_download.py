import pytest
import httpx
from azmaps.cli import download

def test_panoramax_explicit_reviewed_host(tmp_path):
    p=tmp_path/"photo.jpg"
    def handler(req):
        assert req.url.host=="panoramax.openstreetmap.fr"
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=b"fixture")
    download("https://panoramax.openstreetmap.fr/photo.jpg","test@example.org",p,provider="panoramax",transport=httpx.MockTransport(handler))
    assert p.read_bytes()==b"fixture"

def test_provider_host_isolation(tmp_path):
    for provider,url in [("wikimedia","https://panoramax.openstreetmap.fr/photo.jpg"),("panoramax","https://upload.wikimedia.org/photo.jpg"),("panoramax","https://panoramax.openstreetmap.fr.example.org/photo.jpg"),("mapillary","https://panoramax.openstreetmap.fr/photo.jpg")]:
        with pytest.raises(ValueError,match="host not enabled|Unsupported Mapillary CDN host"):
            download(url,"test@example.org",tmp_path/"x",provider=provider)
