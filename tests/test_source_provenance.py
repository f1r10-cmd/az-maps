import hashlib
from PIL import Image
from azmaps.archive import Archive

def test_source_provenance(tmp_path):
    p=tmp_path/"photo.png"
    Image.new("RGB",(16,16),"orange").save(p)
    a=Archive(tmp_path/"archive")
    try:
        a.enqueue({"provider":"fixture","id":"one"})
        a.ingest(a.pending(1)[0],p)
        r=list(a.records())[0]
        assert r["source_sha256"]==hashlib.sha256(p.read_bytes()).hexdigest()
        assert r["source_format"]=="PNG"
        assert r["source_file_bytes"]==p.stat().st_size
        assert r["sha256"]!=r["source_sha256"]
    finally:
        a.close()
