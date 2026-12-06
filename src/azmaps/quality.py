"""Non-destructive, offline image-quality inventory, separate from acquisition."""
import json
from pathlib import Path
from PIL import Image, ImageStat

def describe(path):
    with Image.open(path) as im:
        width, height = im.size
        gray = im.convert("L")
        gray.thumbnail((256, 256))
        stats = ImageStat.Stat(gray)
        return {"width": width, "height": height, "megapixels": width * height / 1_000_000,
                "aspect_ratio": width / height, "mean_luminance": round(stats.mean[0], 3),
                "luminance_stddev": round(stats.stddev[0], 3),
                "bytes": Path(path).stat().st_size}

def inventory(archive):
    # Inspect one copy per unique object. No score, threshold, rejection or deletion.
    for row in archive.db.execute("SELECT sha256,path FROM objects ORDER BY sha256"):
        record = {"sha256": row["sha256"], "local_path": row["path"]}
        try:
            record.update(describe(archive.root / row["path"]))
            record["status"] = "measured"
        except (OSError, ValueError) as exc:
            record.update(status="unreadable", error=type(exc).__name__)
        yield record

def write_report(archive, output):
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation avoids overwriting earlier reports.
    count = 0
    with path.open("x", encoding="utf-8") as f:
        for row in inventory(archive):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
    return count
