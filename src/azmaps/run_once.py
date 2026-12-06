"""One-shot processing of an already reviewed and authorized manifest."""
import sys
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from .archive import Archive
from .cli import execute
from .package import verify

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def run(root, manifest, boundary, output, batch_size=1000, min_free_mib=512):
    root, manifest, boundary, output = map(lambda p: Path(p).resolve(), (root, manifest, boundary, output))
    if output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError("Output and archive must be separate directories")
    if not 1 <= batch_size <= 10000 or min_free_mib < 0:
        raise ValueError("Invalid batch size or disk reserve")
    missing = [(name,path) for name,path in (("Reviewed manifest",manifest),("Verified boundary",boundary)) if not path.is_file()]
    if missing:
        for name,path in missing:
            print(f"ERROR: {name} not found: {path}",file=sys.stderr)
        print("Supply both verified inputs. Candidate metadata is not a reviewed manifest. For a self-contained offline test: python -m azmaps.demo --output NEW_DIRECTORY",file=sys.stderr)
        return 2
    if manifest.stat().st_size == 0:
        print("ERROR: Reviewed manifest is empty",file=sys.stderr)
        return 2
    root.mkdir(parents=True, exist_ok=True)
    # Do not mix a prior archive with a different one-shot input.
    signature = {"manifest":str(manifest),"manifest_sha256":digest(manifest),
                 "boundary":str(boundary),"boundary_sha256":digest(boundary),"output":str(output)}
    import fcntl
    with (root/".run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = root/".run-input.json"
        if marker.exists():
            if json.loads(marker.read_text()) != signature:
                raise ValueError("Input changed; choose a new archive root")
        else:
            if (root/"catalog.sqlite3").exists() or output.exists():
                raise ValueError("Choose a dedicated new archive and output")
            marker.write_text(json.dumps(signature),encoding="utf-8")
        def command(name, **kw):
            return execute(SimpleNamespace(root=root,command=name,**kw))
        if command("import",manifest=manifest,boundary=boundary):
            return 1
        while True:
            archive=Archive(root)
            try:
                stats=archive.stats()
            finally:
                archive.close()
            pending=stats["items"].get("pending",0)+stats["items"].get("error",0)
            if not pending:
                break
            if command("collect",limit=min(pending,batch_size),workers=1,min_free_mib=min_free_mib):
                return 1
        if not stats["items"].get("done",0):
            raise ValueError("No approved images in manifest")
        if command("check-db") or command("audit"):
            return 1
        if not output.exists():
            if command("package",output=output):
                return 1
        result=verify(output)
        if result["records"]!=stats["items"]["done"] or result["unique_images"]!=stats["objects"]:
            raise ValueError("Package counts do not match archive")
        print(json.dumps({"status":"complete","output":str(output),"package":result}))
        return 0
