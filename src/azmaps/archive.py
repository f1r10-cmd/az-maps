"""Transactional catalog and content-addressed, reviewed imagery archive."""
import hashlib
import json
import math
import os
import sqlite3
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image, ImageOps
from shapely.geometry import shape, Point
from shapely.ops import unary_union

LICENSES = {"CC0-1.0", "CC-BY-2.0", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-2.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0", "PDM-1.0"}
CATEGORIES = {"public_landmark", "public_park", "public_square", "public_road", "public_building", "landscape"}
MAX_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 64_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

def boundary(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    g = unary_union([shape(f["geometry"]) for f in data["features"]]) if data["type"] == "FeatureCollection" else shape(data.get("geometry", data))
    if g.is_empty or not g.is_valid or g.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Invalid country boundary")
    return g

def validate(record, geom):
    r = dict(record)
    for k in ("provider", "id", "license", "source_url", "attribution", "category", "reviewed_by"):
        if not isinstance(r.get(k), str) or not r[k].strip():
            raise ValueError("Missing " + k)
    if r["license"] not in LICENSES:
        raise ValueError("Unsupported or unverified license")
    if r["category"] not in CATEGORIES or r.get("public_place_reviewed") is not True:
        raise ValueError("Public-place review required")
    if r.get("privacy_reviewed") is not True or r.get("rights_reviewed") is not True:
        raise ValueError("Privacy and reuse permission review required")
    provenance = urlsplit(r["source_url"])
    if provenance.scheme != "https" or not provenance.hostname or provenance.username or provenance.password:
        raise ValueError("HTTPS provenance required")
    for k in ("latitude", "longitude"):
        if isinstance(r.get(k), bool):
            raise ValueError("Invalid coordinates")
        r[k] = float(r[k])
        if not math.isfinite(r[k]):
            raise ValueError("Invalid coordinates")
    if not (-90 <= r["latitude"] <= 90 and -180 <= r["longitude"] <= 180):
        raise ValueError("Invalid WGS84 coordinates")
    if not geom.covers(Point(r["longitude"], r["latitude"])):
        raise ValueError("Outside supplied boundary")
    if bool(r.get("file")) == bool(r.get("download_url")):
        raise ValueError("Specify exactly one local file or approved download URL")
    digest = r.get("reviewed_sha256")
    if digest is not None and (not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("Invalid reviewed_sha256")
    if r.get("download_url") and not digest:
        raise ValueError("Remote file requires reviewed SHA-256")
    return r

class Archive:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "catalog.sqlite3", timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS items(
            provider TEXT NOT NULL, id TEXT NOT NULL, metadata TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
            sha256 TEXT, path TEXT, error TEXT,
            PRIMARY KEY(provider,id));
        CREATE TABLE IF NOT EXISTS objects(
            sha256 TEXT PRIMARY KEY, path TEXT NOT NULL, bytes INTEGER NOT NULL,
            width INTEGER NOT NULL, height INTEGER NOT NULL);
        """)
        self.db.execute("CREATE INDEX IF NOT EXISTS items_queue ON items(status,attempts,provider,id)")
        self.db.commit()
    def close(self):
        self.db.close()
    def enqueue(self, r):
        with self.db:
            cursor = self.db.execute("INSERT INTO items(provider,id,metadata) VALUES(?,?,?) ON CONFLICT(provider,id) DO NOTHING",
                            (r["provider"], r["id"], json.dumps(r, ensure_ascii=False)))
            return cursor.rowcount == 1
    def pending(self, limit):
        return list(self.db.execute("SELECT * FROM items WHERE status IN ('pending','error') ORDER BY attempts, provider,id LIMIT ?", (limit,)))

    def enqueue_many(self, records):
        """Commit a bounded batch of already validated records atomically."""
        with self.db:
            before = self.db.total_changes
            self.db.executemany("INSERT INTO items(provider,id,metadata) VALUES(?,?,?) ON CONFLICT(provider,id) DO NOTHING",
                ((r["provider"],r["id"],json.dumps(r,ensure_ascii=False)) for r in records))
            return self.db.total_changes - before

    def database_check(self):
        """Check SQLite pages and catalog references without modifying data."""
        sqlite_result = [r[0] for r in self.db.execute("PRAGMA integrity_check")]
        missing = self.db.execute("SELECT count(*) FROM items i LEFT JOIN objects o ON i.sha256=o.sha256 WHERE i.status='done' AND (o.sha256 IS NULL OR i.path IS NULL OR i.path!=o.path)").fetchone()[0]
        return {"sqlite_ok":sqlite_result==["ok"],"inconsistent_records":missing}
    def fail(self, row, error):
        with self.db:
            self.db.execute("UPDATE items SET status='error',attempts=attempts+1,error=? WHERE provider=? AND id=?",
                            (str(error)[:200], row["provider"], row["id"]))
    def ingest(self, row, source, reserve_bytes=0):
        # Reviewed input only. Decode/re-encode to strip EXIF and other embedded metadata.
        source = Path(source)
        if source.stat().st_size > MAX_BYTES:
            raise ValueError("Image too large")
        reviewed = json.loads(row["metadata"]).get("reviewed_sha256")
        # Read a bounded snapshot: verify and decode the very same bytes.
        import io
        with source.open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Image too large")
        source_digest = hashlib.sha256(raw).hexdigest()
        if reviewed and source_digest != reviewed:
            raise ValueError("Reviewed file checksum mismatch")
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {"JPEG", "PNG", "WEBP"} or getattr(im, "n_frames", 1) != 1:
                raise ValueError("Unsupported image format")
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("Too many pixels")
            im.load()
            pixels = ImageOps.exif_transpose(im).convert("RGB")
            width, height = pixels.size
            with tempfile.NamedTemporaryFile(dir=self.root, suffix=".jpg", delete=False) as tmp:
                name = Path(tmp.name)
            try:
                pixels.save(name, "JPEG", quality=92)
                metadata = json.loads(row["metadata"])
                metadata["source_sha256"] = source_digest
                metadata["source_width"], metadata["source_height"] = im.size
                metadata["source_format"] = im.format
                metadata["source_file_bytes"] = len(raw)
                with name.open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
                if shutil.disk_usage(self.root).free < reserve_bytes:
                    raise OSError("Disk reserve reached")
                rel = Path("images") / digest[:2] / (digest + ".jpg")
                dest = self.root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(name, dest)
                with self.db:
                    self.db.execute("INSERT OR IGNORE INTO objects VALUES(?,?,?,?,?)", (digest, str(rel), dest.stat().st_size, width, height))
                    self.db.execute("UPDATE items SET status='done',attempts=attempts+1,sha256=?,path=?,metadata=?,error=NULL WHERE provider=? AND id=?",
                                    (digest, str(rel), json.dumps(metadata, ensure_ascii=False), row["provider"], row["id"]))
            finally:
                name.unlink(missing_ok=True)
    def stats(self):
        return {"items": {r["status"]: r["n"] for r in self.db.execute("SELECT status,count(*) n FROM items GROUP BY status")},
                "providers": [dict(r) for r in self.db.execute("SELECT provider,status,count(*) n FROM items GROUP BY provider,status")],
                "objects": self.db.execute("SELECT count(*) FROM objects").fetchone()[0],
                "bytes": self.db.execute("SELECT coalesce(sum(bytes),0) FROM objects").fetchone()[0]}
    def records(self):
        for row in self.db.execute("SELECT i.*,o.width,o.height,o.bytes FROM items i JOIN objects o USING(sha256) WHERE i.status='done' ORDER BY i.provider,i.id"):
            r = json.loads(row["metadata"])
            for key in ("file", "download_url"):
                r.pop(key, None)
            r.update(sha256=row["sha256"], local_path=row["path"], width=row["width"], height=row["height"], bytes=row["bytes"], transformation="JPEG re-encode; EXIF removed")
            yield r
    def requeue_corrupt(self):
        """Keep provenance; remove bad object references and retry approved items."""
        bad = self.audit()
        with self.db:
            for digest in bad:
                self.db.execute("UPDATE items SET status='pending',sha256=NULL,path=NULL,error='audit: corrupt or missing' WHERE sha256=?", (digest,))
                self.db.execute("DELETE FROM objects WHERE sha256=?", (digest,))
        return bad

    def audit(self):
        bad = []
        for r in self.db.execute("SELECT * FROM objects"):
            p = self.root / r["path"]
            if not p.is_file():
                bad.append(r["sha256"])
                continue
            with p.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != r["sha256"]:
                    bad.append(r["sha256"])
        return bad
