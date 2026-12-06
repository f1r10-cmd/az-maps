import json
from azmaps.demo import run_demo
from azmaps.archive import Archive
from azmaps.package import verify

def test_demo_recovers_persistent_sources(tmp_path):
    root=tmp_path/"demo"
    result=run_demo(root,20)
    assert result["stats"]["items"]=={"done":20}
    assert all(result["checks"].values())
    assert (root/"fixtures"/"fixture.png").is_file()
    assert verify(root/"delivery")["records"]==20
    a=Archive(root/"archive")
    try:
        row=a.db.execute("SELECT metadata FROM items LIMIT 1").fetchone()
        from pathlib import Path
        assert Path(json.loads(row["metadata"])["file"]).is_file()
        assert a.audit()==[]
    finally:
        a.close()
