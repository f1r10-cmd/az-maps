import httpx
import pytest
from azmaps.cli import download, retry_delay

URL="https://upload.wikimedia.org/example.jpg"
CONTACT="test@example.org"

def test_allowed_download(tmp_path):
    def handler(req):
        assert req.url.host=="upload.wikimedia.org"
        assert CONTACT in req.headers["User-Agent"]
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=b"fixture")
    dest=tmp_path/"image.jpg"
    download(URL,CONTACT,dest,transport=httpx.MockTransport(handler))
    assert dest.read_bytes()==b"fixture"

def test_redirect_not_followed(tmp_path):
    calls=[]
    def handler(req):
        calls.append(req)
        return httpx.Response(302,headers={"Location":"https://example.org/elsewhere"})
    with pytest.raises(httpx.HTTPStatusError):
        download(URL,CONTACT,tmp_path/"image.jpg",transport=httpx.MockTransport(handler))
    assert len(calls)==1

def test_retry_after(monkeypatch,tmp_path):
    calls=[]
    delays=[]
    def handler(req):
        calls.append(req)
        if len(calls)==1:
            return httpx.Response(429,headers={"Retry-After":"5"})
        return httpx.Response(200,headers={"Content-Type":"image/jpeg"},content=b"fixture")
    monkeypatch.setattr("azmaps.cli.time.sleep",delays.append)
    download(URL,CONTACT,tmp_path/"image.jpg",transport=httpx.MockTransport(handler))
    assert delays==[5]
    assert len(calls)==2

def test_long_retry_after_stops(tmp_path):
    def handler(req):
        return httpx.Response(429,headers={"Retry-After":"120"})
    with pytest.raises(ValueError,match="backoff"):
        download(URL,CONTACT,tmp_path/"image.jpg",transport=httpx.MockTransport(handler))

def test_content_length(tmp_path):
    def handler(req):
        return httpx.Response(200,headers={"Content-Type":"image/jpeg","Content-Length":str(100*1024*1024)},content=b"x")
    with pytest.raises(ValueError,match="too large"):
        download(URL,CONTACT,tmp_path/"image.jpg",transport=httpx.MockTransport(handler))

def test_wrong_content(tmp_path):
    with pytest.raises(ValueError,match="Not an image"):
        download(URL,CONTACT,tmp_path/"image.jpg",transport=httpx.MockTransport(lambda req:httpx.Response(200,headers={"Content-Type":"text/html"},content=b"error")))

def test_reject_non_approved_host(tmp_path):
    with pytest.raises(ValueError,match="host not enabled"):
        download("https://example.org/photo.jpg",CONTACT,tmp_path/"image.jpg")

def test_http_date_backoff():
    assert retry_delay("Wed, 01 Jan 2020 00:00:00 GMT",0)==0
    assert retry_delay("invalid",1)==4
