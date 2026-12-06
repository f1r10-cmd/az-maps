import json
import time
from azmaps.archive import Archive

def test_bulk_catalog(tmp_path):
    a=Archive(tmp_path/"archive")
    try:
        # Synthetic identifiers only; no geographical/person data.
        rows=[{"provider":"fixture","id":str(i)} for i in range(10000)]
        start=time.monotonic()
        assert a.enqueue_many(rows)==10000
        assert a.enqueue_many(rows)==0
        assert a.stats()["items"]=={"pending":10000}
        assert len(a.pending(250))==250
        assert a.database_check()=={"sqlite_ok":True,"inconsistent_records":0}
        print(f"Synthetic 10k insert and repeat: {time.monotonic()-start:.3f}s")
    finally:
        a.close()

def test_detect_dangling_done(tmp_path):
    a=Archive(tmp_path/"archive")
    try:
        a.enqueue({"provider":"fixture","id":"x"})
        with a.db:
            a.db.execute("UPDATE items SET status='done',sha256='missing'")
        assert a.database_check()["inconsistent_records"]==1
    finally:
        a.close()
