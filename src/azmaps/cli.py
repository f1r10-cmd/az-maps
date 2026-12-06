import argparse
import concurrent.futures
import json
import os
import tempfile
import shutil
import fcntl
from contextlib import contextmanager
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from .archive import Archive, boundary, validate, MAX_BYTES

# Direct media from explicit approved providers only, no redirects or access bypass.
REMOTE_HOSTS = {
    "wikimedia": {"upload.wikimedia.org"},
    "panoramax": {"panoramax.openstreetmap.fr", "panoramax.mapcomplete.org"},
}
def retry_delay(value, attempt):
    if value.isdigit():
        return int(value)
    if value:
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is not None:
                return max(0, (when - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return 2 ** (attempt + 1)

class DownloadBackoff(ValueError):
    def __init__(self, seconds):
        self.seconds=max(1,seconds)
        super().__init__("Server requested backoff; resume later")

def cooldown_remaining(root):
    path=Path(root)/".remote-cooldown"
    if not path.exists():
        return 0
    return max(0,float(path.read_text())-time.time())

def set_cooldown(root, seconds):
    path=Path(root)/".remote-cooldown"
    tmp=path.with_suffix(".tmp")
    until=time.time()+max(seconds,cooldown_remaining(root))
    tmp.write_text(str(until),encoding="utf-8")
    os.replace(tmp,path)

def validate_remote_url(url, provider):
    if provider == "mapillary":
        from .mapillary_api import validate_cdn
        return validate_cdn(url)
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in REMOTE_HOSTS.get(provider, set()) or p.username or p.password or p.port not in (None, 443):
        raise ValueError("Remote download host not enabled")

def download(url, contact, dest, *, transport=None, provider="wikimedia", timeout=40):
    validate_remote_url(url, provider)
    if not contact or "@" not in contact:
        raise ValueError("Provide contact email via AZ_MAPS_CONTACT for remote media")
    with httpx.Client(timeout=timeout, follow_redirects=False, transport=transport, headers={"User-Agent": "AZMaps/0.2 (" + contact + ")"}) as c:
        for attempt in range(3):
            with c.stream("GET", url) as r:
                if r.status_code in {429, 500, 502, 503, 504}:
                    wait = r.headers.get("Retry-After", "")
                    if attempt == 2:
                        if r.status_code in {429,503} or wait:
                            raise DownloadBackoff(retry_delay(wait,attempt))
                        r.raise_for_status()
                else:
                    r.raise_for_status()
                    if r.status_code != 200:
                        raise ValueError("Unexpected media response")
                    content_length = r.headers.get("Content-Length","")
                    if content_length.isdigit() and int(content_length) > MAX_BYTES:
                        raise ValueError("Download too large")
                    if not r.headers.get("Content-Type","").lower().startswith("image/"):
                        raise ValueError("Not an image response")
                    size = 0
                    with dest.open("wb") as f:
                        for chunk in r.iter_bytes():
                            size += len(chunk)
                            if size > MAX_BYTES:
                                raise ValueError("Download too large")
                            f.write(chunk)
                    return
            delay = retry_delay(wait, attempt)
            if delay > 60:
                raise DownloadBackoff(delay)
            time.sleep(delay)
    raise ValueError("Download retries exhausted")

def stage(row, folder, contact):
    r = json.loads(row["metadata"])
    if r.get("file"):
        return Path(r["file"]), False
    p = folder / (str(row["slot"]) + ".download")
    if r["provider"] == "panoramax":
        if r.get("license") != "CC-BY-SA-4.0":
            raise ValueError("Unsupported license for enabled Panoramax instances")
        download(r["download_url"], contact, p, provider="panoramax")
    elif r["provider"] == "mapillary":
        from .mapillary_api import resolve, image_endpoint
        if r["download_url"] != image_endpoint(r["id"]):
            raise ValueError("Expected exact reviewed Mapillary image endpoint")
        if r["license"] != "CC-BY-SA-4.0" or not r.get("reviewed_sha256"):
            raise ValueError("Mapillary source license and exact reviewed bytes required")
        download(resolve(r["id"]), contact, p, provider="mapillary")
    elif r["provider"] == "wikimedia":
        download(r["download_url"], contact, p)
    else:
        raise ValueError("Remote provider not enabled")
    return p, True

@contextmanager
def collector_lock(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".collector.lock").open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another collector is running")
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)

def execute(a):
    store = Archive(a.root)
    try:
        if a.command == "init":
            boundary(a.boundary)
            print("Initialized")
        elif a.command == "import":
            geom = boundary(a.boundary)
            count = rejected = duplicates = 0
            batch = []
            manifest = Path(a.manifest).resolve()
            with manifest.open(encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    try:
                        r = validate(json.loads(line), geom)
                        if r.get("file"):
                            r["file"] = str((manifest.parent / r["file"]).resolve())
                        batch.append(r)
                    except (ValueError, KeyError, TypeError) as e:
                        rejected += 1
                        print(f"line {n}: rejected ({type(e).__name__})")
                    if len(batch)>=1000:
                        inserted=store.enqueue_many(batch)
                        count+=inserted
                        duplicates+=len(batch)-inserted
                        batch.clear()
            if batch:
                inserted=store.enqueue_many(batch)
                count+=inserted
                duplicates+=len(batch)-inserted
            print(json.dumps({"accepted": count, "duplicates": duplicates, "rejected": rejected}))
            return int(rejected > 0)
        elif a.command == "collect":
            errors = done = deferred = 0
            remote_stop = False
            reserve = a.min_free_mib * 1024 * 1024
            stopped = False
            with collector_lock(store.root):
                rows = store.pending(a.limit)
                # Use a single worker whenever a reviewed remote URL is queued:
                # a server backoff must stop subsequent requests, not just one item.
                has_remote=any(json.loads(r["metadata"]).get("download_url") for r in rows)
                workers=1 if has_remote else a.workers
                if has_remote and cooldown_remaining(store.root)>0:
                    print(json.dumps({"completed":0,"failed":0,"disk_reserve_stop":False,"remote_backoff_stop":True,"deferred":len(rows),"retry_after_seconds":int(cooldown_remaining(store.root))+1}))
                    return 1
                with tempfile.TemporaryDirectory(dir=store.root) as d, concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    # Bound staged files to one small batch, not the entire queue.
                    for offset in range(0, len(rows), workers):
                        if shutil.disk_usage(store.root).free < reserve + workers * MAX_BYTES + 2 * MAX_BYTES:
                            stopped = True
                            break
                        batch = rows[offset:offset+workers]
                        tasks = {pool.submit(stage, dict(row, slot=i), Path(d), os.getenv("AZ_MAPS_CONTACT")): row for i, row in enumerate(batch)}
                        for task in concurrent.futures.as_completed(tasks):
                            row = tasks[task]
                            try:
                                p, temp = task.result()
                                try:
                                    store.ingest(row, p, reserve_bytes=reserve)
                                    done += 1
                                finally:
                                    if temp:
                                        p.unlink(missing_ok=True)
                            except DownloadBackoff as e:
                                set_cooldown(store.root,e.seconds)
                                remote_stop=True
                                deferred=len(rows)-offset
                            except Exception as e:
                                store.fail(row, type(e).__name__)
                                errors += 1
                                (Path(d) / (str(batch.index(row)) + ".download")).unlink(missing_ok=True)
                        if remote_stop:
                            break
            print(json.dumps({"completed":done,"failed":errors,"disk_reserve_stop":stopped,"remote_backoff_stop":remote_stop,"deferred":deferred}))
            return int(errors > 0 or stopped or remote_stop)
        elif a.command == "package":
            from .package import package
            with collector_lock(store.root):
                result=package(store,a.output)
            print(json.dumps(result,indent=2))
        elif a.command == "quality":
            from .quality import write_report
            print(json.dumps({"objects_reported": write_report(store, a.output)}))
        elif a.command == "check-db":
            result=store.database_check()
            print(json.dumps(result))
            return int(not result["sqlite_ok"] or result["inconsistent_records"]>0)
        elif a.command == "stats":
            print(json.dumps(store.stats(), indent=2))
        elif a.command == "audit":
            bad = store.audit()
            print(json.dumps({"corrupt_or_missing": bad}))
            return int(bool(bad))
        elif a.command == "repair":
            with collector_lock(store.root):
                bad = store.requeue_corrupt()
            print(json.dumps({"requeued_objects": bad}))
        elif a.command == "export":
            path = Path(a.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            try:
                if a.format == "jsonl":
                    with tmp.open("w", encoding="utf-8") as f:
                        for r in store.records():
                            f.write(json.dumps(r, ensure_ascii=False) + "\n")
                else:
                    import pyarrow as pa
                    import pyarrow.parquet as pq
                    # Stable interchange schema: typed coordinates and serialized full provenance.
                    schema = pa.schema([("provider", pa.string()), ("id", pa.string()), ("latitude", pa.float64()), ("longitude", pa.float64()), ("sha256", pa.string()), ("local_path", pa.string()), ("metadata_json", pa.string())])
                    with pq.ParquetWriter(tmp, schema) as w:
                        batch = []
                        for r in store.records():
                            batch.append({k: r[k] for k in ("provider","id","latitude","longitude","sha256","local_path")} | {"metadata_json": json.dumps(r, ensure_ascii=False)})
                            if len(batch) == 1000:
                                w.write_table(pa.Table.from_pylist(batch, schema=schema))
                                batch.clear()
                        if batch:
                            w.write_table(pa.Table.from_pylist(batch, schema=schema))
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        return 0
    finally:
        store.close()

def main():
    p = argparse.ArgumentParser(prog="az-maps")
    p.add_argument("--root", default="data")
    sub = p.add_subparsers(dest="command", required=True)
    for command in ("init", "import"):
        q = sub.add_parser(command)
        q.add_argument("--boundary", required=True)
        if command == "import":
            q.add_argument("manifest")
    q = sub.add_parser("run")
    q.add_argument("--manifest", required=True)
    q.add_argument("--boundary", required=True)
    q.add_argument("--output", required=True)
    q.add_argument("--batch-size", type=int, default=1000)
    q.add_argument("--min-free-mib", type=int, default=512)
    q = sub.add_parser("collect")
    q.add_argument("--limit", type=int, default=100)
    q.add_argument("--workers", type=int, choices=[1,2], default=1)
    q.add_argument("--min-free-mib", type=int, default=512)
    q = sub.add_parser("package")
    q.add_argument("--output", required=True)
    q = sub.add_parser("verify-package")
    q.add_argument("directory")
    q = sub.add_parser("quality")
    q.add_argument("--output", required=True)
    sub.add_parser("stats")
    sub.add_parser("check-db")
    sub.add_parser("audit")
    sub.add_parser("repair")
    q = sub.add_parser("export")
    q.add_argument("--format", choices=["jsonl","parquet"], default="jsonl")
    q.add_argument("--output", required=True)
    a = p.parse_args()
    if getattr(a, "limit", 1) not in range(1, 10001):
        p.error("--limit must be 1..10000")
    if getattr(a, "min_free_mib", 0) < 0:
        p.error("--min-free-mib must be nonnegative")
    if a.command == "run":
        from .run_once import run
        return run(a.root,a.manifest,a.boundary,a.output,a.batch_size,a.min_free_mib)
    if a.command == "verify-package":
        from .package import verify
        print(json.dumps(verify(a.directory),indent=2))
        return 0
    return execute(a)

if __name__ == "__main__":
    raise SystemExit(main())
