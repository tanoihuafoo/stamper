"""v1.6 screenshots: laser SVG export UI + preview.
NO_BROWSER=1 python app.py &   python tests/e2e_shots_v16.py"""
import os, shutil, urllib.request
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(HERE, "samples"); OUT = os.path.join(HERE, "shots"); V = "v1.6"
URL = f"http://127.0.0.1:{os.environ.get('PORT', '8765')}/"
errors = []


def shot(pg, name):
    p = os.path.join(OUT, f"{V}_{name}.png"); pg.screenshot(path=p, full_page=True); print("shot", p)


with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1400, "height": 1100})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(URL); pg.wait_for_load_state("networkidle")
    assert "v1.6" in pg.text_content("h1"), pg.text_content("h1")
    assert pg.is_visible("#laserGo")
    pg.set_input_files("#file", os.path.join(S, "chinchilla_pump80_v3.png"))
    pg.wait_for_function("() => !document.querySelector('#laserGo').disabled", timeout=60000)
    # open laser panel options
    pg.check("#laser_invert"); pg.check("#laser_border")
    shot(pg, "1_laser_export_ui")
    pg.click("#laserGo")
    pg.wait_for_function(
        "() => /SVG พร้อม|ไม่สำเร็จ/.test(document.querySelector('#laserStatus').textContent || '')",
        timeout=120000)
    st = pg.text_content("#laserStatus"); assert "SVG พร้อม" in st, st
    pg.wait_for_selector("#laserPreview", timeout=30000)
    # save the preview PNG into shots as well
    src = pg.get_attribute("#laserPreview", "src")
    assert src
    dest = os.path.join(OUT, f"{V}_2_exported_svg_preview.png")
    urllib.request.urlretrieve(URL.rstrip("/") + src.split("?")[0] if src.startswith("/") else src, dest)
    # rewrite: use page evaluate to fetch blob if needed
    if not os.path.isfile(dest) or os.path.getsize(dest) < 100:
        # fallback: download via browser context
        with pg.expect_download() as dl:
            pg.click("a.laser")
        download = dl.value
        svg_path = os.path.join(OUT, f"{V}_export.svg")
        download.save_as(svg_path)
        print("svg", svg_path)
    else:
        print("preview", dest)
    shot(pg, "3_after_laser_export")
    assert not errors, errors
    print("e2e v1.6 ok")
