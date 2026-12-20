"""Reconstruct and verify the original Godot Web export for GitHub Pages."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def verify(path, metadata):
    if path.stat().st_size != metadata["bytes"]:
        raise ValueError(f"Unexpected file size: {path}")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != metadata["sha256"]:
        raise ValueError(f"Checksum mismatch: {path}")


def assemble(destination):
    manifest = json.loads((ROOT / "web-manifest.json").read_text(encoding="utf-8"))
    if destination.exists():
        raise FileExistsError(f"Destination must not already exist: {destination}")
    shutil.copytree(ROOT / "site", destination)
    with tempfile.TemporaryFile() as packed:
        for part in manifest["engine_parts"]:
            path = ROOT / "engine" / part["file"]
            verify(path, part)
            with path.open("rb") as source:
                shutil.copyfileobj(source, packed)
        packed.seek(0)
        with gzip.GzipFile(fileobj=packed, mode="rb") as source:
            with (destination / "index.wasm").open("wb") as output:
                shutil.copyfileobj(source, output)
    for name, metadata in manifest["files"].items():
        verify(destination / name, metadata)
    print(f"Verified all {len(manifest['files'])} Godot export files in {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    assemble(parser.parse_args().destination)
