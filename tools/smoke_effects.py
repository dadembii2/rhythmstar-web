"""WebGL skill and popup smoke checks (PC and mobile), using only public UI."""
import argparse
import base64
import re
from pathlib import Path
from io import BytesIO
from PIL import Image
from playwright.sync_api import sync_playwright
from play_layout import play_points

def exercise_skills(page, touch, tap, wait, shot, logs, scale, left, top, ui):
    # Observe compositor frames before the skill press. Waiting for an
    # on-demand screenshot can miss a short animation on shared CI runners.
    cdp = page.context.new_cdp_session(page)
    capture = {"mark": -1, "expected": "", "best": 0}
    def on_frame(event):
        try:
            if capture["mark"] >= 0 and any(
                    item.startswith(capture["expected"]) for item in logs[capture["mark"]:]):
                frame = Image.open(BytesIO(base64.b64decode(event["data"]))).convert("RGB")
                vw, vh = page.viewport_size["width"], page.viewport_size["height"]
                sx, sy = frame.width/vw, frame.height/vh
                region = frame.crop((round((left+440*scale)*sx),round((top+138*scale)*sy),
                                     round((left+840*scale)*sx),round((top+204*scale)*sy)))
                gold = sum(r>185 and g>120 and b<180 and r-g>12 for r,g,b in region.getdata())
                capture["best"] = max(capture["best"], gold)
        finally:
            cdp.send("Page.screencastFrameAck", {"sessionId":event["sessionId"]})
    cdp.on("Page.screencastFrame", on_frame)
    def arm(name, mark):
        capture.update(mark=mark, expected="Skill used "+name, best=0)
        cdp.send("Page.startScreencast", {"format":"jpeg","quality":95,"everyNthFrame":1})
    def finish_capture():
        capture["mark"]=-1
        cdp.send("Page.stopScreencast")
    def press(slot):
        if touch:
            tap(*ui["skills"][slot])
        else:
            page.keyboard.press(str(slot + 1))
    def restart():
        tap(*ui["pause"])
        page.wait_for_timeout(200)
        mark = len(logs)
        tap(740, 470)
        wait("Practice started", mark)
    def gold_popup(label):
        # Capture the small popup area as soon as the skill usage is logged.
        # CI rendering and a full-screen screenshot can consume much of its
        # 0.9s lifetime; seek a visible frame without changing that lifetime.
        clip = {"x":round(left+440*scale), "y":round(top+138*scale),
                "width":max(1,round(400*scale)), "height":max(1,round(66*scale))}
        best = 0
        for _ in range(8):
            if capture["best"] >= max(3,int(8*scale*scale)):
                finish_capture()
                shot(label)
                return
            region = Image.open(BytesIO(page.screenshot(clip=clip))).convert("RGB")
            gold = sum(r>185 and g>120 and b<180 and r-g>12 for r,g,b in region.getdata())
            best = max(best, gold)
            if gold >= max(3, int(8*scale*scale)):
                finish_capture()
                shot(label)
                return
            page.wait_for_timeout(40)
        assert max(best,capture["best"]) >= max(3,int(8*scale*scale)), (label,best,capture["best"])
        finish_capture()
        shot(label)

    mark = len(logs)
    arm("TELEPORT",mark)
    press(1)
    wait("Skill used TELEPORT", mark)
    gold_popup("teleport-popup")
    # The new teleport uses the same rapid forward chain as the light path.
    # It emits forced-contact logs; exact note attacks (including actual voices
    # and key-offs) are independently checked in test_skill_rules and
    # test_skill_update on the identical source candidate.
    wait("Forced note 0 ", mark)
    wait("Forced note 1 ", mark)
    effects = logs[mark:]
    assert sum(x.startswith("Skill used TELEPORT") for x in effects)==1, effects
    forced = [x for x in effects if x.startswith("Forced note ")]
    assert len(forced)==2, forced
    p0 = re.fullmatch(r"Forced note (\d+) at (-?[\d.]+)", forced[0])
    p1 = re.fullmatch(r"Forced note (\d+) at (-?[\d.]+)", forced[1])
    assert p0 and p1 and (p0[1], p1[1])==("0","1"), forced
    # Jingle Bells at 100 BPM: consecutive forced contacts are 0.15 beats.
    assert abs(float(p1[2])-float(p0[2])-0.09)<0.001, forced

    mark=len(logs)
    arm("GAUGE X2",mark)
    press(2)
    wait("Skill used GAUGE X2",mark)
    gold_popup("gauge-boost-popup")
    press(2)
    wait("Skill unavailable GAUGE X2",mark)
    assert sum(x.startswith("Skill used GAUGE X2") for x in logs[mark:])==1, logs[mark:]
    mark=len(logs)
    arm("SLOW",mark)
    press(0)
    wait("Skill used SLOW",mark)
    press(1)
    wait("Skill unavailable TELEPORT",mark)
    press(2)
    wait("Skill unavailable GAUGE X2",mark)
    gold_popup("slow-popup")
    assert not any(x.startswith("Skill used TELEPORT") or x.startswith("Skill used GAUGE X2") for x in logs[mark:]), logs[mark:]
    restart()
    mark=len(logs)
    arm("GAUGE X2",mark)
    press(2)
    wait("Skill used GAUGE X2",mark)
    gold_popup("gauge-boost-restart-popup")
    assert sum(x.startswith("Skill used GAUGE X2") for x in logs[mark:])==1, logs[mark:]
    cdp.detach()
    restart()
    # Character ability (fairy by default): fourth button or key 4. SLICE-49: the gauge
    # starts at 50 % and one use costs 100 %, so a press at the start must do nothing.
    # (Spending a full gauge is covered by the Godot headless tests.)
    def ability():
        if touch: tap(*ui["ability"])
        else: page.keyboard.press("4")
    mark=len(logs)
    ability()
    page.wait_for_timeout(350)
    shot("ability")
    ability()
    page.wait_for_timeout(300)
    assert not any(x.startswith("Ability used ") for x in logs[mark:]), logs[mark:]
    restart()
    print("PASS skill effects: forward rapid two-note teleport, nine-second gauge boost activation and lock, slow lock, gold popups and the 50 % ability gauge",flush=True)

def scenario(browser, url, name, width, height, touch, out):
    context=browser.new_context(viewport={"width":width,"height":height},
                                is_mobile=touch,has_touch=touch,device_scale_factor=1)
    page=context.new_page()
    logs,errors=[],[]
    page.on("console",lambda m:(logs.append(m.text),errors.append(m.text) if m.type=="error" else None))
    page.on("pageerror",lambda error:errors.append(str(error)))
    try:
        page.goto(url,wait_until="load",timeout=60000)
        page.wait_for_function("!document.getElementById('status')",timeout=60000)
        page.wait_for_timeout(500)
        box=page.locator("canvas").bounding_box()
        scale=min(box["width"]/1280,box["height"]/720)
        left=box["x"]+(box["width"]-1280*scale)/2
        top=box["y"]+(box["height"]-720*scale)/2
        def tap(x,y):
            (page.touchscreen.tap if touch else page.mouse.click)(left+x*scale,top+y*scale)
        def wait(prefix,mark=0):
            for _ in range(150):
                if any(s.startswith(prefix) for s in logs[mark:]): return
                page.wait_for_timeout(100)
            raise AssertionError((prefix,logs[-20:],errors))
        def shot(label):
            data=page.screenshot()
            if out: (out/f"{name}-{label}.png").write_bytes(data)
            return Image.open(BytesIO(data)).convert("RGB")
        tap(1196,585)
        wait("Practice started")
        exercise_skills(page,touch,tap,wait,shot,logs,scale,left,top,play_points(box["width"],scale))
        assert not errors, errors
    finally:
        context.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://127.0.0.1:8080/")
    p.add_argument("--chromium")
    p.add_argument("--screenshots",type=Path)
    args=p.parse_args()
    if args.screenshots: args.screenshots.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,args=["--no-sandbox","--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        for case in [("desktop",1280,720,False),("mobile-landscape",844,390,True),("mobile-portrait",390,844,True)]:
            scenario(browser,args.url,*case,args.screenshots)
        browser.close()
if __name__=="__main__": main()
