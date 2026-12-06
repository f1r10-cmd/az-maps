import json
import pytest
from azmaps.demo import run_demo

def test_offline_demo(tmp_path):
    root=tmp_path/"demo"
    r=run_demo(root)
    assert r["status"]=="passed"
    assert r["stats"]["objects"]==1
    assert r["stats"]["items"]=={"done":2}
    assert json.loads((root/"result.json").read_text())==r
    assert len((root/"export.jsonl").read_text().splitlines())==2
    with pytest.raises(FileExistsError):
        run_demo(root)
