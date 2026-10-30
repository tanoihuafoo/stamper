"""v1.5 headless check + screenshots: simplify-for-stamp-size on the Pump 80 v3 chinchilla.
    NO_BROWSER=1 python app.py &   python tests/e2e_shots_v15.py"""
import os, sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(HERE, "samples"); OUT = os.path.join(HERE, "shots"); V = "v1.5"
URL = f"http://127.0.0.1:{os.environ.get('PORT', '8765')}/"
errors = []


def clear(pg): pg.evaluate("document.querySelector('#lineStatus').textContent = ''")


def wait_lines(pg):
    pg.wait_for_function("() => { const t = document.querySelector('#lineStatus').textContent; return t && !document.querySelector('#lineStatus .spin'); }", timeout=90000)
    st = pg.text_content("#lineStatus"); assert "ไม่สำเร็จ" not in st, st; return st


def wait_go(pg):
    pg.wait_for_function("() => /เสร็จแล้ว|ไม่สำเร็จ/.test(document.querySelector('#status').textContent)", timeout=240000)
    assert pg.text_content("#status") == "เสร็จแล้ว", pg.text_content("#status")


def shot(pg, name):
    p = os.path.join(OUT, f"{V}_{name}.png"); pg.screenshot(path=p, full_page=True); print("shot", p)


with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL); pg.wait_for_load_state("networkidle")
    assert "v1.5" in pg.text_content("h1")
    clear(pg); pg.set_input_files("#file", os.path.join(S, "chinchilla_pump80_v3.png")); st = wait_lines(pg)
    assert "(สีแดง" not in st and not pg.is_visible("#simplifyOpts")
    shot(pg, "1_v3_before_lines_simplify_off")
    pg.evaluate("document.querySelector('#status').textContent = ''"); pg.click("#go"); wait_go(pg)
    pg.click("[data-tab=lines]"); shot(pg, "2_v3_before_generated")

    clear(pg); pg.check("#simplify"); st = wait_lines(pg)
    assert pg.is_visible("#thin_width") and "กดลึกขึ้น" in st and "(สีแดง" in st, st
    assert pg.text_content("#thin_width_v") == "1.6 มม."
    n0 = int(pg.evaluate("() => document.querySelector('#lineStatus').textContent.match(/มม\\. (\\d+) จุด \\(สีแดง/)[1]"))
    shot(pg, "3_v3_after_simplify_on_lines")

    pg.click("[data-tab=edit]")
    assert pg.is_visible("#gapNote")
    shot(pg, "4_pen_shows_narrow_gaps_red")
    # fix the toe area: erase the toe dots that sit too close to the foot outline
    box = pg.locator("#maskCanvas").bounding_box()
    X = lambda mx: box["x"] + box["width"] * mx / 512; Y = lambda my: box["y"] + box["height"] * my / 512
    pg.click("[data-name=pen] [data-v=erase]"); pg.fill("#brush", "16"); pg.dispatch_event("#brush", "input")
    assert "มม." in pg.text_content("#brush_v")
    for x, y in [(178, 374), (190, 377), (258, 378), (271, 380)]:
        pg.mouse.click(X(x), Y(y))
    pg.mouse.move(X(260), Y(330))
    shot(pg, "5_pen_erasing_toe_ticks")
    clear(pg); pg.click("#applyEdits"); st = wait_lines(pg)
    import re
    m = re.search(r"มม\. (\d+) จุด \(สีแดง", st); n1 = int(m.group(1)) if m else 0
    print("narrow gaps before/after pen:", n0, n1)
    assert n1 < n0, (n0, n1)
    pg.click("[data-tab=edit]"); shot(pg, "6_pen_after_fix_fewer_red")
    pg.evaluate("document.querySelector('#status').textContent = ''"); pg.click("#go"); wait_go(pg)
    print("WARNS:", pg.text_content("#warns")); assert "กดลึก" in pg.text_content("#warns")
    shot(pg, "7_v3_after_generated_report")
    pg.click("[data-tab=model]"); pg.wait_for_timeout(4000); shot(pg, "8_v3_after_3d_model")
    b.close()
if errors:
    print("page errors:", errors); sys.exit(1)
print("e2e ok")
