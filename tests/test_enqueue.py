from azmaps.archive import Archive

def test_insert_count(tmp_path):
    a=Archive(tmp_path)
    try:
        r={"provider":"fixture","id":"a"}
        assert a.enqueue(r) is True
        assert a.enqueue(r) is False
        assert a.stats()["items"]=={"pending":1}
    finally:
        a.close()
