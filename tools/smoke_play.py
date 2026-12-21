"""Black-box smoke test of the public Godot Web build (no source repository access)."""
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from smoke_effects import exercise_skills

OUTPUT = Path("smoke-results")
OUTPUT.mkdir(exist_ok=True)

def test(browser, name, width, height, touch):
    context = browser.new_context(viewport={"width": width, "height": height},
                                  is_mobile=touch, has_touch=touch, device_scale_factor=1)
    page = context.new_page()
    logs, errors, statuses = [], [], {}
    page.on("console", lambda m: (logs.append(m.text), errors.append(m.text) if m.type == "error" else None))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: statuses.update({r.url: r.status}))
    try:
        page.goto("http://127.0.0.1:8080/", wait_until="load", timeout=60000)
        page.wait_for_function("!document.getElementById('status')", timeout=60000)
        page.wait_for_timeout(500)
        box = page.locator("canvas").bounding_box()
        scale = min(box["width"]/1280, box["height"]/720)
        left = box["x"]+(box["width"]-1280*scale)/2
        top = box["y"]+(box["height"]-720*scale)/2
        def tap(x,y):
            (page.touchscreen.tap if touch else page.mouse.click)(left+x*scale,top+y*scale)
        def shot(label):
            data=page.screenshot(path=str(OUTPUT/f"{name}-{label}.png"))
            return Image.open(BytesIO(data)).convert("RGB")
        def wait(prefix, mark=0):
            for _ in range(150):
                if any(s.startswith(prefix) for s in logs[mark:]):
                    return
                page.wait_for_timeout(100)
            raise AssertionError((prefix, logs[-15:], errors))
        shot("menu")
        tap(1138,556)  # Practice, no records/rewards.
        wait("Practice started")
        exercise_skills(page, touch, tap, wait, shot, logs, scale, left, top)
        page.wait_for_timeout(3200)
        shot("play")
        tap(1222,56)
        page.wait_for_timeout(400)
        still = shot("paused")
        page.wait_for_timeout(800)
        assert not ImageChops.difference(still,shot("paused-later")).getbbox(), "Paused frame changed"
        tap(535,470)
        page.wait_for_timeout(750)
        assert ImageChops.difference(still,shot("resume")).getbbox(), "Resume failed"
        mark = len(logs)
        if touch:
            cdp=context.new_cdp_session(page)
            cdp.send("Input.dispatchTouchEvent", {"type":"touchStart","touchPoints":[{"x":left+700*scale,"y":top+540*scale}]})
            page.wait_for_timeout(500)
            cdp.send("Input.dispatchTouchEvent", {"type":"touchEnd","touchPoints":[]})
        else:
            page.keyboard.down("Space")
            page.wait_for_timeout(500)
            page.keyboard.up("Space")
        wait("Jump ",mark)
        tap(900,113)
        page.wait_for_timeout(250)
        shot("tune")
        mark=len(logs)
        tap(1090,660)
        wait("Practice started",mark)
        mark=len(logs)
        tap(1080,113)
        wait("Autoplay started ",mark)
        wait("Jump ",mark)
        shot("autoplay")
        for suffix in ["index.js","index.wasm","index.pck"]:
            assert any(k.endswith(suffix) and v==200 for k,v in statuses.items()), (suffix,statuses)
        assert not [pair for pair in statuses.items() if pair[1]>=400], statuses
        assert not errors, errors
        print("PASS",name,"boot, sprites, pause/resume, jump, practice tuning, autoplay and HTTP",flush=True)
    except Exception:
        page.screenshot(path=str(OUTPUT/f"{name}-failure.png"))
        print(name,"logs",logs[-30:],"errors",errors,flush=True)
        raise
    finally:
        context.close()

if __name__ == "__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        for case in [("desktop",1280,720,False),("mobile-landscape",844,390,True),("mobile-portrait",390,844,True)]:
            test(browser,*case)
        browser.close()
