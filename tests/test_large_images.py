import pytest
from PIL import Image
from azmaps.archive import Archive, MAX_PIXELS

def test_panorama_budget_covers_pilot():
    assert 16376 * 3628 <= MAX_PIXELS == 64_000_000

def test_reject_before_full_decode(tmp_path, monkeypatch):
    p = tmp_path / "large.png"
    Image.new("RGB", (32, 32)).save(p)
    a = Archive(tmp_path / "archive")
    try:
        a.enqueue({"provider":"fixture","id":"large"})
        monkeypatch.setattr("azmaps.archive.MAX_PIXELS", 1000)
        with pytest.raises(ValueError, match="Too many pixels"):
            a.ingest(a.pending(1)[0], p)
        assert a.stats()["objects"] == 0
    finally:
        a.close()

def test_wide_fixture_dimensions_preserved(tmp_path):
    p = tmp_path / "wide.jpg"
    Image.new("RGB", (1024, 228)).save(p)
    a = Archive(tmp_path / "archive")
    try:
        a.enqueue({"provider":"fixture","id":"wide"})
        a.ingest(a.pending(1)[0], p)
        r = next(a.records())
        assert (r["width"], r["height"]) == (1024, 228)
        assert (r["source_width"], r["source_height"]) == (1024, 228)
    finally:
        a.close()
