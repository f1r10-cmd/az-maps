import json
from types import SimpleNamespace
import pytest
from azmaps.cli import collector_lock, execute
from azmaps.archive import Archive

def test_exclusive_lock(tmp_path):
    with collector_lock(tmp_path):
        with pytest.raises(RuntimeError):
            with collector_lock(tmp_path):
                pass
    with collector_lock(tmp_path):
        pass

def test_disk_reserve(tmp_path, monkeypatch, capsys):
    a=Archive(tmp_path)
    a.enqueue({"provider":"test","id":"one","file":"missing"})
    a.close()
    monkeypatch.setattr("azmaps.cli.shutil.disk_usage",lambda p:SimpleNamespace(free=0))
    assert execute(SimpleNamespace(root=tmp_path,command="collect",limit=1,workers=1,min_free_mib=512))==1
    assert json.loads(capsys.readouterr().out)["disk_reserve_stop"]
    a=Archive(tmp_path)
    assert a.stats()["items"]=={"pending":1}
    a.close()
