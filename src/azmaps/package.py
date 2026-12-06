"""Export a portable, verified archive of already approved image derivatives."""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def package(archive, output):
    output=Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    if output.is_relative_to(archive.root.resolve()):
        raise ValueError("Package destination must be outside archive root")
    output.parent.mkdir(parents=True,exist_ok=True)
    if archive.audit():
        raise ValueError("Archive audit failed; repair before packaging")
    work=Path(tempfile.mkdtemp(prefix=".azmaps-package-",dir=output.parent))
    seen=set()
    count=total=0
    try:
        manifest=work/"images.jsonl"
        with manifest.open("x",encoding="utf-8") as f:
            for record in archive.records():
                # Export only reviewed records; internal test or incomplete rows
                # must not silently become a distributable dataset.
                if not all(record.get(k) is True for k in ("public_place_reviewed","privacy_reviewed","rights_reviewed")):
                    raise ValueError("Unreviewed record in archive")
                sha=record["sha256"]
                rel=Path("images")/sha[:2]/(sha+".jpg")
                if sha not in seen:
                    source=archive.root/record["local_path"]
                    dest=work/rel
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(source,dest)
                    if digest(dest)!=sha:
                        raise ValueError("Copied object checksum mismatch")
                    seen.add(sha)
                    total+=dest.stat().st_size
                record["local_path"]=rel.as_posix()
                f.write(json.dumps(record,ensure_ascii=False)+"\n")
                count+=1
        result={"schema_version":1,"records":count,"unique_images":len(seen),"image_bytes":total,"manifest_sha256":digest(manifest)}
        (work/"package.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        os.rename(work,output)
        return result
    finally:
        if work.exists():
            shutil.rmtree(work)

def verify(output):
    output=Path(output)
    expected=json.loads((output/"package.json").read_text(encoding="utf-8"))
    manifest=output/"images.jsonl"
    if digest(manifest)!=expected["manifest_sha256"]:
        raise ValueError("Manifest checksum mismatch")
    seen=set()
    count=total=0
    with manifest.open(encoding="utf-8") as f:
        for line in f:
            row=json.loads(line)
            sha=row["sha256"]
            if len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
                raise ValueError("Invalid digest")
            rel=Path("images")/sha[:2]/(sha+".jpg")
            if row["local_path"]!=rel.as_posix():
                raise ValueError("Invalid image path")
            if sha not in seen:
                p=output/rel
                if not p.is_file() or digest(p)!=sha:
                    raise ValueError("Missing or corrupt image")
                seen.add(sha)
                total+=p.stat().st_size
            count+=1
    if (count,len(seen),total)!=(expected["records"],expected["unique_images"],expected["image_bytes"]):
        raise ValueError("Package counts mismatch")
    return expected
