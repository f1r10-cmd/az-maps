import json
from PIL import Image
from azmaps.archive import Archive, validate
from azmaps.quality import write_report
from shapely.geometry import box

def test_quality_is_non_destructive(tmp_path):
    archive = Archive(tmp_path/"archive")
    try:
        # Deliberately low-resolution, dark, and low-contrast image.
        p = tmp_path/"dark.png"
        Image.new("RGB",(8,8),"black").save(p)
        record = {"provider":"fixture","id":"dark","category":"public_landmark","license":"CC-BY-4.0","attribution":"Synthetic fixture","source_url":"https://example.org/dark","reviewed_by":"test","public_place_reviewed":True,"rights_reviewed":True,"privacy_reviewed":True,"latitude":40.4,"longitude":49.8,"file":str(p)}
        archive.enqueue(validate(record,box(44,38,51,42)))
        archive.ingest(archive.pending(1)[0],p)
        before=archive.stats()
        out=tmp_path/"quality.jsonl"
        assert write_report(archive,out)==1
        r=json.loads(out.read_text())
        assert r["mean_luminance"]==0
        assert r["width"]==8
        assert r["status"]=="measured"
        assert archive.stats()==before
        assert before["items"]=={"done":1}
        assert not archive.audit()
    finally:
        archive.close()
