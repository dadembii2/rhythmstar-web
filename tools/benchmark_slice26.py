"""Compare two assembled Godot Web builds in the same Chromium runner.
Software-rendered CI numbers are diagnostic, not real-device FPS or Pages network timings.
"""
import argparse
import functools
import http.server
import json
import statistics
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import sync_playwright

class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "public, max-age=3600")
        super().end_headers()
    def log_message(self, *_):
        pass

@contextmanager
def serve(path):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

def ready(page, url, reload=False):
    start = time.perf_counter()
    if reload:
        page.reload(wait_until="load", timeout=60000)
    else:
        page.goto(url, wait_until="load", timeout=60000)
    page.wait_for_function("!document.getElementById('status')", timeout=60000)
    return round((time.perf_counter()-start)*1000, 1)

def frames(page):
    values = page.evaluate("""() => new Promise(resolve => {
      const values = []; let first, last;
      function tick(t) {
        if (first === undefined) first = t;
        if (last !== undefined) values.push(t-last);
        last = t;
        if (t-first >= 3000) resolve(values);
        else requestAnimationFrame(tick);
      }
      requestAnimationFrame(tick);
    })""")
    ordered = sorted(values)
    def pct(q):
        import math
        return round(ordered[min(len(ordered)-1,math.ceil(len(ordered)*q)-1)], 2)
    return {"samples":len(values),"median_ms":round(statistics.median(values),2),
            "p95_ms":pct(.95),"p99_ms":pct(.99),
            "over_33_3ms":sum(v>33.3 for v in values),"over_50ms":sum(v>50 for v in values)}

def measure(browser, url, viewport, touch, capture, expected_source=None, practice_point=(1196,585)):
    context = browser.new_context(viewport=viewport, is_mobile=touch, has_touch=touch, device_scale_factor=1)
    page = context.new_page()
    logs, errors = [], []
    page.on("console",lambda m: logs.append(m.text))
    page.on("pageerror",lambda e: errors.append(str(e)))
    if expected_source is not None:
        page.on("console",lambda m: errors.append(m.text) if m.type=="error" else None)
        page.on("response",lambda r: errors.append(f"HTTP {r.status}: {r.url}") if r.status >= 400 else None)
    try:
        cold = ready(page,url)
        if expected_source is not None:
            assert page.url == url and page.locator('meta[name="rhythmstar-source"]').get_attribute("content") == expected_source
        warm = ready(page,url,reload=True)
        if expected_source is not None:
            assert page.url == url and page.locator('meta[name="rhythmstar-source"]').get_attribute("content") == expected_source
        page.wait_for_timeout(500)
        menu = frames(page)
        box=page.locator("canvas").bounding_box()
        scale=min(box["width"]/1280, box["height"]/720)
        left=box["x"]+(box["width"]-1280*scale)/2
        top=box["y"]+(box["height"]-720*scale)/2
        (page.touchscreen.tap if touch else page.mouse.click)(left+practice_point[0]*scale, top+practice_point[1]*scale)
        deadline=time.monotonic()+60  # candidates with a loading transition start the session later
        while not any(s.startswith("Practice started") for s in logs):
            if time.monotonic()>deadline: raise RuntimeError("Practice did not start")
            page.wait_for_timeout(100)
        # Baselines without the loading gate never print this; wait briefly for it, then measure play.
        gate_deadline=time.monotonic()+(5 if practice_point==(1138,556) else 45)
        while not any(s.startswith("Gate revealed") for s in logs) and time.monotonic()<gate_deadline:
            page.wait_for_timeout(100)
        if practice_point != (1138,556):  # SLICE-25 predates guided practice.
            if not any(s.startswith("Gate revealed") for s in logs):
                raise RuntimeError("Practice gate did not reveal the tutorial")
            page.wait_for_timeout(300)
            mark = len(logs)
            (page.touchscreen.tap if touch else page.mouse.click)(left+1140*scale, top+54*scale)
            deadline = time.monotonic()+15
            while not any(s.startswith("Practice started") for s in logs[mark:]):
                if time.monotonic()>deadline: raise RuntimeError("Tutorial Skip did not restart practice")
                page.wait_for_timeout(100)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(capture))
        play = frames(page)
        if errors: raise RuntimeError(errors)
        return {"cold_ready_ms":cold,"warm_ready_ms":warm,"menu_raf":menu,"play_raf":play}
    finally:
        context.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline",type=Path)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--output",type=Path,default=Path("performance-results"))
    args=parser.parse_args()
    args.output.mkdir(exist_ok=True)
    results={"note":"Chromium SwiftShader / loopback cache; rAF intervals, not actual GPU or physical mobile measurements","runs":[]}
    with serve(args.baseline) as baseline, serve(args.candidate) as candidate, sync_playwright() as p:
        browser=p.chromium.launch(args=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        for name,w,h,touch in [("desktop",1280,720,False),("mobile-landscape",844,390,True),("mobile-portrait",390,844,True)]:
            for repeat in range(3):
                pair=[("base",baseline),("candidate",candidate)]
                if repeat%2: pair.reverse()
                for version,url in pair:
                    record={"viewport":name,"repeat":repeat,"version":version}
                    record.update(measure(browser,url,{"width":w,"height":h},touch,args.output/f"{name}-{version}-{repeat}.png", practice_point=(1138,556) if version=="base" else (1196,585)))
                    results["runs"].append(record)
                    print(json.dumps(record),flush=True)
                    (args.output/"metrics.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
        browser.close()
if __name__=="__main__":
    main()

