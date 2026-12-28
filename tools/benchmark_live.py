"""Measure actual Pages readiness and frame intervals against identical local build.
Not a substitute for physical-device performance or human listening/visual review.
"""
import argparse
import json
import statistics
from pathlib import Path
from playwright.sync_api import sync_playwright
from benchmark_slice26 import serve, measure
from verify_live import PUBLIC_URL, load_manifest


def enforce(local, live):
    # Network timings are not compared to loopback. Both must finish in 60s.
    for metric in ("cold_ready_ms", "warm_ready_ms"):
        if any(run[metric] > 60000 for run in live):
            raise AssertionError(f"Pages {metric} > 60s")
    for phase in ("menu_raf", "play_raf"):
        for runs in (local, live):
            if any(run[phase]["samples"] < 10 for run in runs):
                raise AssertionError(f"insufficient frame samples: {phase}")
        base = statistics.median(r[phase]["p95_ms"] for r in local)
        actual = statistics.median(r[phase]["p95_ms"] for r in live)
        if actual > max(50, 2 * base) or actual > 250:
            raise AssertionError(f"{phase} p95 regression: live={actual}, local={base}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("local", type=Path)
    p.add_argument("--output", type=Path, default=Path("live-performance"))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    _, manifest = load_manifest()
    report = {"source_commit": manifest["source_commit"], "url": PUBLIC_URL,
              "note": "SwiftShader emulation, not physical device FPS", "runs": []}
    with serve(args.local) as local, sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for name, w, h, touch in [("desktop",1280,720,False),("mobile-landscape",844,390,True),("mobile-portrait",390,844,True)]:
            by_version = {"local": [], "live": []}
            for repeat in range(3):
                pairs = [("local", local), ("live", PUBLIC_URL)]
                if repeat % 2:
                    pairs.reverse()
                for version, url in pairs:
                    entry = measure(browser, url, {"width":w,"height":h}, touch,
                                    args.output / f"{name}-{version}-{repeat}.png",
                                    expected_source=manifest["source_commit"])
                    by_version[version].append(entry)
                    report["runs"].append(dict(entry, version=version, viewport=name, repeat=repeat))
                    (args.output/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")
                    print(json.dumps(report["runs"][-1]), flush=True)
            enforce(by_version["local"], by_version["live"])
        browser.close()
    report["status"] = "pass"
    (args.output/"metrics.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
