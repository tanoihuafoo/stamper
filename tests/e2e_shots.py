"""Headless browser check + screenshots for v1.4.  Run with the app on PORT (default 8765):
    NO_BROWSER=1 python app.py &   python tests/e2e_shots.py
"""
import os, sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(HERE, "samples"); OUT = os.path.join(HERE, "shots"); V = "v1.4"
URL = f"http://127.0.0.1:{os.environ.get('PORT', '8765')}/"
os.makedirs(OUT, exist_ok=True)
errors = []


def wait_lines(pg):
    pg.wait_for_function("() => { const t = document.querySelector('#lineStatus').textContent; return t && !document.querySelector('#lineStatus .spin'); }", timeout=90000)
    st = pg.text_content("#lineStatus")
    assert "ไม่สำเร็จ" not in st, st
    return st


def upload(pg, f):
    pg.evaluate("document.querySelector('#lineStatus').textContent = ''")
    pg.set_input_files("#file", os.path.join(S, f))


def shot(pg, name):
    p = os.path.join(OUT, f"{V}_{name}.png"); pg.screenshot(path=p, full_page=True); print("shot", p)


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL); pg.wait_for_load_state("networkidle")

    # 1) erase / draw pen
    upload(pg, "photo_specks_gap.jpg"); wait_lines(pg)
    pg.click("[data-tab=edit]")
    box = pg.locator("#maskCanvas").bounding_box()
    MW, MH = 1856, 1456          # mask px of this sample
    X = lambda mx: box["x"] + box["width"] * mx / MW; Y = lambda my: box["y"] + box["height"] * my / MH
    shot(pg, "1a_pen_before")
    pg.fill("#brush", "8"); pg.dispatch_event("#brush", "input")
    pg.mouse.move(X(690), Y(1127)); pg.mouse.down()           # draw: reconnect the broken outline
    for i in range(12): pg.mouse.move(X(690 + 80 * i / 11), Y(1127))
    pg.mouse.up()
    pg.click("[data-name=pen] [data-v=erase]"); pg.fill("#brush", "18"); pg.dispatch_event("#brush", "input")
    for x, y in [(500, 520), (1450, 1000), (560, 480), (1350, 420), (1250, 1060)]:   # erase specks
        pg.mouse.click(X(x), Y(y))
    h = pg.evaluate("() => ({pos: __stamper.editor._hist.pos, undo: !document.querySelector('#undo').disabled})")
    assert h == {"pos": 6, "undo": True}, h
    pg.click("#undo"); assert pg.evaluate("__stamper.editor._hist.pos") == 5
    pg.click("#redo"); assert pg.evaluate("__stamper.editor._hist.pos") == 6
    pg.mouse.move(X(1250), Y(1060))
    shot(pg, "1b_pen_after_edit")
    pg.evaluate("document.querySelector('#lineStatus').textContent = ''"); pg.click("#applyEdits"); st = wait_lines(pg); assert "ใช้เส้นที่แก้" in st, st
    shot(pg, "2_pen_lines_used")
    pg.click("#go"); pg.wait_for_function("() => /เสร็จแล้ว|ไม่สำเร็จ/.test(document.querySelector('#status').textContent)", timeout=180000)
    assert pg.text_content("#status") == "เสร็จแล้ว", pg.text_content("#status")
    shot(pg, "3_pen_generated_clay")

    # 2) image types
    pg.click("[data-name=imgtype] [data-v=cartoon]"); upload(pg, "cartoon_hamster.png"); wait_lines(pg)
    assert pg.is_visible("#cartoon_colours") and not pg.is_visible("#ink_level")
    shot(pg, "4_type_cartoon")
    pg.click("[data-name=imgtype] [data-v=photo]"); upload(pg, "photo_of_drawing.jpg"); wait_lines(pg)
    assert pg.is_visible("#photo_sens")
    shot(pg, "5_type_photo")
    pg.evaluate("document.querySelector('#lineStatus').textContent = ''"); pg.click("[data-name=imgtype] [data-v=lineart]"); wait_lines(pg)
    shot(pg, "5b_type_lineart_same_photo")

    # 3) formats
    upload(pg, "iphone_bird.heic")
    pg.wait_for_function("() => /HEIC เป็น PNG|ไม่สำเร็จ/.test(document.querySelector('#srcStatus').textContent)", timeout=90000)
    assert "แปลง" in pg.text_content("#srcStatus"), pg.text_content("#srcStatus"); wait_lines(pg)
    shot(pg, "6_format_heic")
    upload(pg, "two_pages.pdf")
    pg.wait_for_function("() => /ใช้หน้า 1|ไม่สำเร็จ/.test(document.querySelector('#srcStatus').textContent)", timeout=60000)
    assert pg.text_content("#pdfCount") == "จาก 2"
    pg.evaluate("document.querySelector('#lineStatus').textContent = ''"); pg.click("#pdfNext")
    pg.wait_for_function("() => /ใช้หน้า 2|ไม่สำเร็จ/.test(document.querySelector('#srcStatus').textContent)", timeout=60000)
    wait_lines(pg)
    shot(pg, "7_format_pdf_page2")
    upload(pg, "flower.svg")   # vector path, unchanged behaviour
    assert pg.is_visible("#svgOpts")
    pg.evaluate("document.querySelector('#lineStatus').textContent = ''"); pg.check("#svgRaster")
    pg.wait_for_function("() => /SVG เป็นรูปภาพ|ไม่สำเร็จ/.test(document.querySelector('#srcStatus').textContent)", timeout=60000)
    wait_lines(pg)
    shot(pg, "8_format_svg_as_image")
    b.close()

if errors:
    print("page errors:", errors); sys.exit(1)
print("e2e ok")
