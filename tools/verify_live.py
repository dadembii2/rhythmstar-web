"""Fail closed when public Pages files differ from the checked-out manifest."""
import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

PUBLIC_URL = "https://dadembii2.github.io/rhythmstar-web/"
REQUIRED = {"index.html", "index.js", "index.pck", "index.wasm",
            "index.png", "index.icon.png", "index.apple-touch-icon.png",
            "index.audio.worklet.js", "index.audio.position.worklet.js"}
MANIFEST = Path(__file__).resolve().parents[1] / "web-manifest.json"


def load_manifest(path=MANIFEST):
    raw = path.read_bytes()
    m = json.loads(raw)
    if m.get("source") != "dadembii2/rhythmstar" or not re.fullmatch(r"[0-9a-f]{40}", m.get("source_commit", "")):
        raise ValueError("invalid source identity")
    if not REQUIRED <= m["files"].keys():
        raise ValueError("missing required export files")
    for name, meta in m["files"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name) or name in (".", ".."):
            raise ValueError(f"invalid filename: {name}")
        if not isinstance(meta["bytes"], int) or meta["bytes"] <= 0 or not re.fullmatch(r"[0-9a-f]{64}", meta["sha256"]):
            raise ValueError(f"invalid metadata: {name}")
    return raw, m


def check_bytes(name, data, expected):
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != expected["bytes"] or digest != expected["sha256"]:
        raise ValueError(f"{name}: actual bytes={len(data)}, sha256={digest}; expected {expected}")
    return {"bytes": len(data), "sha256": digest}


def check_html(data, source):
    tags = re.findall(rb'<meta\s+name="rhythmstar-source"\s+content="([0-9a-f]{40})"\s*/?>', data)
    if tags != [source.encode()]:
        raise ValueError(f"HTML source mismatch: {tags!r}")


def fetch(url):
    # No insecure TLS flags, no redirect to another origin; explicit HTTP 200.
    result = subprocess.run(["curl", "--silent", "--show-error", "--fail",
                             "--connect-timeout", "15", "--max-time", "120",
                             "--header", "Cache-Control: no-cache",
                             "--header", "Accept-Encoding: identity",
                             "--write-out", "%{http_code}", url],
                            check=True, capture_output=True)
    if result.stdout[-3:] != b"200":
        raise ValueError(f"{url}: HTTP {result.stdout[-3:]!r}")
    return result.stdout[:-3]


def verify(raw, manifest, url=PUBLIC_URL, require_public_manifest=True):
    if require_public_manifest and fetch(urljoin(url, "web-manifest.json")) != raw:
        raise ValueError("live manifest differs from checked-out manifest")
    files = {}
    for name, meta in manifest["files"].items():
        data = fetch(urljoin(url, name))
        files[name] = check_bytes(name, data, meta)
        if name == "index.html":
            check_html(data, manifest["source_commit"])
    # Ensure the root URL serves the same HTML, not a different cached entry.
    root = fetch(url)
    check_bytes("root HTML", root, manifest["files"]["index.html"])
    check_html(root, manifest["source_commit"])
    return files


def assert_browser_files(page, responses, manifest, url):
    if page.url != url or page.locator('meta[name="rhythmstar-source"]').get_attribute("content") != manifest["source_commit"]:
        raise AssertionError("browser loaded wrong origin or source")
    for name in ("index.js", "index.pck", "index.wasm"):
        expected_url = urljoin(url, name)
        match = [r for r in responses if r.url == expected_url and r.status == 200]
        if not match:
            raise AssertionError(f"missing browser response: {expected_url}")
        check_bytes(name, match[-1].body(), manifest["files"][name])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--web-sha", required=True)
    p.add_argument("--attempts", type=int, default=1)
    a = p.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", a.web_sha) or not 1 <= a.attempts <= 6:
        p.error("invalid web SHA or attempts")
    raw, m = load_manifest()
    for attempt in range(a.attempts):
        try:
            files = verify(raw, m)
            break
        except (ValueError, subprocess.SubprocessError) as e:
            print(f"live attempt {attempt+1}: {e}", flush=True)
            if attempt + 1 == a.attempts:
                raise
            time.sleep(30)
    result = {"status": "pass", "url": PUBLIC_URL, "web_commit": a.web_sha,
              "source_commit": m["source_commit"],
              "manifest_sha256": hashlib.sha256(raw).hexdigest(), "files": files}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
