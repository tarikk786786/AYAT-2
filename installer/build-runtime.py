"""Materialize only the pinned Windows CPU runtime files from verified publishers.

Usage: python installer/build-runtime.py ASSET_DIRECTORY FRESH_RUNTIME_DIRECTORY
No network, installer execution, local application state, or text LLM.
"""
import hashlib, json, pathlib, sys, zipfile, shutil

ROOT = pathlib.Path(__file__).resolve().parent
PINS = json.loads((ROOT / "runtime-pins.json").read_text(encoding="utf-8"))

def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def build(source, destination):
    source, destination = pathlib.Path(source), pathlib.Path(destination)
    if destination.exists():
        raise ValueError("Destination must be a new directory")
    assets = {}
    for item in PINS["assets"]:
        p = source / item["file"]
        if p.is_symlink() or not p.is_file() or digest(p) != item["sha256"]:
            raise ValueError(f"Publisher checksum mismatch: {item['file']}")
        assets[item["file"]] = p
    destination.mkdir(parents=True)
    for item in PINS["files"]:
        output = destination / item["path"]
        output.parent.mkdir(parents=True, exist_ok=True)
        p = assets[item["asset"]]
        if "entry" in item:
            with zipfile.ZipFile(p) as archive:
                info = archive.getinfo(item["entry"])
                if info.file_size != item["bytes"]:
                    raise ValueError("Unexpected archive member length")
                with archive.open(info) as a, output.open("xb") as b:
                    shutil.copyfileobj(a, b)
        else:
            with p.open("rb") as a, output.open("xb") as b:
                shutil.copyfileobj(a, b)
        if output.stat().st_size != item["bytes"] or digest(output) != item["sha256"]:
            raise ValueError(f"Extracted runtime file invalid: {item['path']}")
    print(f"Pinned Windows CPU payload: {len(PINS['files'])} files, {sum(f['bytes'] for f in PINS['files']):,} bytes")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    build(*sys.argv[1:])
