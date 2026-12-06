"""Normalize a reviewed local export into the archive manifest format.

This tool does not discover images, download a provider dataset or infer review.
The supplied CSV or JSONL must already contain individually verified public-place
records, reuse permissions, and privacy review decisions.
"""
import argparse
import csv
import json
from pathlib import Path
from .archive import boundary, validate

PROVIDERS = {"mapillary","panoramax","kartaview","osv5m","georeset","wikimedia","own"}

def prepare(row, provider, source_root, geom):
    row = dict(row)
    if row.get("provider", provider) != provider:
        raise ValueError("Provider mismatch")
    row["provider"] = provider
    if row.get("download_url") or not row.get("file"):
        raise ValueError("Local files only")
    for field in ("public_place_reviewed","privacy_reviewed","rights_reviewed"):
        # CSV booleans are explicit literals, not Python truthiness.
        if isinstance(row.get(field), str):
            row[field] = row[field].strip().lower() == "true"
    source_root = Path(source_root).resolve()
    p = (source_root / row["file"]).resolve(strict=True)
    if not p.is_relative_to(source_root) or not p.is_file():
        raise ValueError("File outside source root or not a regular file")
    row["file"] = str(p)
    return validate(row, geom)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--provider", choices=sorted(PROVIDERS), required=True)
    p.add_argument("--source-root", required=True)
    p.add_argument("--boundary", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    geom = boundary(a.boundary)
    source = Path(a.input)
    output = Path(a.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    count = errors = 0
    with source.open(encoding="utf-8-sig", newline="") as f, output.open("x", encoding="utf-8") as out:
        rows = csv.DictReader(f) if source.suffix.lower() == ".csv" else (line for line in f if line.strip())
        for n, raw in enumerate(rows, 1):
            try:
                row = json.loads(raw) if isinstance(raw, str) else raw
                record = prepare(row, a.provider, a.source_root, geom)
                out.write(json.dumps(record, ensure_ascii=False)+"\n")
                count += 1
            except (ValueError, KeyError, TypeError, OSError) as exc:
                errors += 1
                print(f"record {n}: rejected ({type(exc).__name__})")
    print(json.dumps({"prepared":count,"rejected":errors}))
    return int(errors > 0)

if __name__ == "__main__":
    raise SystemExit(main())
