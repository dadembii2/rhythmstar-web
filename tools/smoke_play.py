"""Black-box smoke test of the public Godot Web build (no source repository access)."""
import argparse
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from play_layout import play_points
from smoke_effects import exercise_skills
from verify_live import PUBLIC_URL, load_manifest, BrowserExportCapture

OUTPUT = Path("smoke-results")
OUTPUT.mkdir(exist_ok=True)

def test(browser, name, width, height, touch, url, manifest):
    context = browser.new_context(viewport={"width": width, "height": height},
                                  is_mobile=touch, has_touch=touch, device_scale_factor=1)
    page = context.new_page()
    logs, errors, statuses = [], [], {}
    page.on("console", lambda m: (logs.append(m.text), errors.append(m.text) if m.type == "error" else None))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: statuses.update({r.url: r.status}))
    capture = BrowserExportCapture(page, url) if manifest is not None else None
    try:
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_function("!document.getElementById('status')", timeout=60000)
        page.wait_for_timeout(2400)
        if manifest is not None:
            capture.verify(page, manifest)
        box = page.locator("canvas").bounding_box()
        scale = min(box["width"]/1280, box["height"]/720)
        left = box["x"]+(box["width"]-1280*scale)/2
        top = box["y"]+(box["height"]-720*scale)/2
        ui = play_points(box["width"], scale)
        def tap(x,y):
            (page.touchscreen.tap if touch else page.mouse.click)(left+x*scale,top+y*scale)
        def shot(label):
            data=page.screenshot(path=str(OUTPUT/f"{name}-{label}.png"))
            return Image.open(BytesIO(data)).convert("RGB")
        def wait(prefix, mark=0):
            # The practice song (Jingle Bells) runs about 77 s before its result.
            # The loading gate lasts ~5.5 s of game time; slow CI frames stretch it.
            for _ in range(2000 if prefix=="Result " else 450 if prefix in ("Practice started","Gate revealed") else 150):
                if any(s.startswith(prefix) for s in logs[mark:]):
                    return
                page.wait_for_timeout(100)
            raise AssertionError((prefix, logs[-15:], errors))
        shot("menu")
        def region(image, x, y, w, h):
            return image.crop((round(left+x*scale),round(top+y*scale),
                               round(left+(x+w)*scale),round(top+(y+h)*scale)))
        # Settings use the same scene from the main menu and the pause modal.
        tap(1233,49)
        page.wait_for_timeout(350)
        settings_on = shot("settings")
        tap(807,243)
        page.wait_for_timeout(180)
        settings_off = shot("settings-off")
        assert ImageChops.difference(region(settings_on,734,214,150,57),
                                     region(settings_off,734,214,150,57)).getbbox(), "Sound toggle unchanged"
        tap(807,243)
        tap(99,54)
        page.wait_for_timeout(250)
        # Check the previously approved shop with its actual new coordinates.
        tap(1123,52)
        page.wait_for_timeout(1600)
        shop = shot("shop")
        tap(945,408)
        page.wait_for_timeout(400)
        selected = shot("shop-character")
        assert ImageChops.difference(region(shop,460,194,360,378),
                                     region(selected,460,194,360,378)).getbbox(), "Shop preview unchanged"
        tap(640,520)
        tap(120,665)
        page.wait_for_timeout(1600)
        tap(1014,408)  # Preview the fox on its main-menu card.
        page.wait_for_timeout(250)
        fox_card = shot("menu-fox")
        tap(755,408)  # Equip the always-owned fairy before the skill scenarios.
        page.wait_for_timeout(250)
        fairy_card = shot("menu-fairy")
        assert ImageChops.difference(region(fox_card,1087,269,176,275),
                                     region(fairy_card,1087,269,176,275)).getbbox(), "Character profile unchanged"
        tap(1196,585)  # Practice, no records/rewards.
        wait("Practice started")
        # Opening consumes all pointer input. A second practice session
        # proves the overlay closed and the coach accepted the Skip control.
        page.wait_for_timeout(1900)
        shot("first-practice-coach")
        coach_mark = len(logs)
        for _ in range(60):
            tap(1140,54)
            page.wait_for_timeout(450)
            if any(s.startswith("Practice started") for s in logs[coach_mark:]):
                break
        else:
            raise AssertionError(("Tutorial Skip did not restart practice", logs[-15:], errors))
        exercise_skills(page, touch, tap, wait, shot, logs, scale, left, top, ui)
        page.wait_for_timeout(3200)
        shot("play")
        tap(*ui["pause"])
        page.wait_for_timeout(400)
        still = shot("paused")
        page.wait_for_timeout(800)
        assert not ImageChops.difference(still,shot("paused-later")).getbbox(), "Paused frame changed"
        tap(738,560)
        page.wait_for_timeout(330)
        from_pause = shot("paused-settings")
        assert ImageChops.difference(still,from_pause).getbbox(), "Pause settings did not open"
        tap(99,54)
        page.wait_for_timeout(400)
        assert not ImageChops.difference(still,shot("paused-return")).getbbox(), "Settings did not return to the frozen pause"
        tap(535,470)
        page.wait_for_timeout(750)
        assert ImageChops.difference(still,shot("resume")).getbbox(), "Resume failed"
        mark = len(logs)
        cdp = context.new_cdp_session(page) if touch else None
        # While the character walks a link the game takes a press as a tap, never
        # as a charge. The first link passes about now, so press until one jumps.
        for _ in range(4):
            if touch:
                cdp.send("Input.dispatchTouchEvent", {"type":"touchStart","touchPoints":[{"x":left+700*scale,"y":top+540*scale}]})
                page.wait_for_timeout(500)
                cdp.send("Input.dispatchTouchEvent", {"type":"touchEnd","touchPoints":[]})
            else:
                page.keyboard.down("Space")
                page.wait_for_timeout(500)
                page.keyboard.up("Space")
            page.wait_for_timeout(300)
            if any(s.startswith("Jump ") for s in logs[mark:]):
                break
        wait("Jump ",mark)
        tap(*ui["tune"])
        page.wait_for_timeout(250)
        tune = shot("tune")
        tap(728,514)
        tap(1045,575)
        page.wait_for_timeout(150)
        changed = shot("tune-edited")
        assert ImageChops.difference(region(tune,660,462,530,76),
                                     region(changed,660,462,530,76)).getbbox(), "Tune slider unchanged"
        tap(905,660)  # Cancel the temporary edits.
        page.wait_for_timeout(200)
        tap(*ui["tune"])
        page.wait_for_timeout(320)
        mark=len(logs)
        tap(1090,660)
        wait("Practice started",mark)
        mark=len(logs)
        tap(*ui["auto"])
        wait("Autoplay started ",mark)
        wait("Jump ",mark)
        shot("autoplay")
        wait("Result ",mark)
        assert any("reward 0 practice=true auto=true" in item for item in logs[mark:]), logs[-10:]
        page.wait_for_timeout(3200)
        summary = shot("result")
        tap(640,642)
        page.wait_for_timeout(400)
        details = shot("result-details")
        assert ImageChops.difference(region(summary,82,147,1110,363),
                                     region(details,82,147,1110,363)).getbbox(), "Result details did not open"
        tap(640,642)
        page.wait_for_timeout(250)
        shot("result-summary")
        mark=len(logs)
        tap(358,642)
        wait("Autoplay started ",mark)
        wait("Result ",mark)
        page.wait_for_timeout(3200)
        tap(922,642)
        page.wait_for_timeout(400)
        shot("song-list")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", choices=["http://127.0.0.1:8080/", PUBLIC_URL], default="http://127.0.0.1:8080/")
    args = parser.parse_args()
    manifest = load_manifest()[1] if args.url == PUBLIC_URL else None
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        for case in [("desktop",1280,720,False),("mobile-landscape",844,390,True),("mobile-portrait",390,844,True)]:
            test(browser,*case,args.url,manifest)
        browser.close()

