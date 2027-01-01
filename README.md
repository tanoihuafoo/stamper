# Stamper

**เวอร์ชัน / Version 1.6.1**

วาดลายที่ชอบ แล้วเปลี่ยนเป็นแม่พิมพ์กดดินหรือตรายางของตัวเอง  
Turn your own drawings into clay stamps and rubber stamps.

Stamper เป็นเว็บแอปที่รันบนเครื่องตัวเอง ใส่รูปลายเส้นแล้วได้ไฟล์ STL สำหรับแม่พิมพ์กดดินและตรายาง ไปพิมพ์ 3D บน Bambu Lab A1 หรือได้ไฟล์ SVG สำหรับแกะแผ่นยางตรายางด้วยเลเซอร์บน xTool M2 รูปไม่ถูกส่งออกไปนอกเครื่อง

Stamper is a local web app. You give it line art and it builds an STL for clay cutters and stamps, meant to be printed on a Bambu Lab A1, or an SVG for rubber-stamp laser engraving on an xTool M2. Pictures stay on your computer.

## ตัวอย่างใน repo / Example images already in this repo

ลายชินชิลล่า / Chinchilla line art (`samples/chinchilla_pump80_v3.png`):

![ตัวอย่างลายชินชิลล่า / Chinchilla sample](samples/chinchilla_pump80_v3.png)

การ์ตูนสี / Colour cartoon (`samples/cartoon_hamster.png`):

![ตัวอย่างการ์ตูนหนูแฮมสเตอร์ / Cartoon hamster sample](samples/cartoon_hamster.png)

รูปถ่ายลายเส้น / Photo of a line drawing (`samples/photo_of_drawing.jpg`):

![ตัวอย่างรูปถ่ายลายนก / Photo of a bird drawing](samples/photo_of_drawing.jpg)

ไฟล์อื่นใน `samples/`: `flower.svg`, `iphone_bird.heic`, `photo_specks_gap.jpg`, `two_pages.pdf`

## สิ่งที่ต้องมี / Requirements

- Python 3.10 ขึ้นไป / Python 3.10 or newer ([python.org](https://www.python.org/downloads/))
- ใช้คำสั่ง `python3` (บางเครื่องอาจเป็น `python`) แอปเปิดให้ใช้เฉพาะบนเครื่องตัวเองเท่านั้น

Commands use `python3` (on some systems it is `python`). The app only listens on localhost.

## ติดตั้งและเปิดแอป / Install and run the Flask app

```bash
git clone https://github.com/tanoihuafoo/stamper.git
cd stamper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

บน Windows ใช้ `.venv\Scripts\activate` แทน `source .venv/bin/activate`

On Windows, activate with `.venv\Scripts\activate` instead of `source .venv/bin/activate`.

เริ่มแอปอย่างใดอย่างหนึ่ง / Start the app in either way:

- ดับเบิลคลิก `start.command` บน macOS (ครั้งแรกสคริปต์สร้าง `.venv` และรัน `pip install -r requirements.txt` ให้เอง)
- หรือหลังเปิด venv แล้ว: `python app.py`

แอปจะเปิดเบราว์เซอร์ไปที่ **http://127.0.0.1:8765** ให้เอง  
The app opens your browser at **http://127.0.0.1:8765**.

ตั้งค่าเพิ่มได้ / Optional environment variables:

- `PORT` เปลี่ยนพอร์ต / change the port
- `NO_BROWSER=1` ไม่เปิดเบราว์เซอร์อัตโนมัติ / do not open a browser

ถ้า macOS ไม่ยอมเปิด `start.command` ให้คลิกขวาแล้วเลือก Open หนึ่งครั้ง หรือรัน `chmod +x start.command`

ใช้ผ่านคอมมานด์ไลน์ / Command line: `python -m stamper INPUT -o out.stl`

## วิธีใช้ / Usage

- **Pump**: กดลงเป็นลาย ดินไม่ขาด ได้แผ่นแม่พิมพ์ และถ้าเปิดตัวเลือกด้ามจับ จะได้ไฟล์ด้ามจับทรงเห็ดแยกมาอีกไฟล์  
  **Pump**: presses a pattern; the clay is not cut through. You get a stamp plate, plus a separate mushroom handle STL when the handle is on.
- **Cut**: กดแล้วดินขาดเป็นรูปตามเส้นรอบนอก พร้อมลายข้างใน  
  **Cut**: cuts the clay along the outline and keeps the inner pattern.
- เลือกชนิดดินและขนาด 40, 60, 80 มม. หรือพิมพ์เอง เลขนี้คือความกว้างของลาย ไม่รวมขอบ ชิ้นจริงจะใหญ่กว่า เช่นตั้ง 80 ได้ Pump ราว 85×87 มม. และ Cut ราว 90×93 มม. แนะนำ 80 มม. เพราะเก็บรายละเอียดเล็กๆ ได้ชัดกว่า  
  Presets are 40, 60 and 80 mm, or type your own. The finished piece is larger because of the rim, e.g. 80 mm gives about 85×87 mm for Pump and 90×93 mm for Cut. 80 mm is recommended; the defaults were tuned at this size.
- แท็บ **รอยบนดิน** คือภาพจำลองรอย ทิศเดียวกับรูปวาด  
  The clay tab shows the impression in the same direction as the drawing.
- ค่าดินเริ่มต้น 3.5 มม. ทั้ง air clay และ polymer  
  Both clay presets start at 3.5 mm thickness.

### อ่านเส้นจากรูป / Reading lines

ใต้ช่องขนาดมีแถบเลื่อนสองอัน ค่าเริ่มต้น 50 ทั้งคู่ **ความเข้มของเส้น** ยิ่งเลื่อนขึ้นยิ่งเก็บเส้นจาง **เก็บรายละเอียด** ยิ่งเลื่อนขึ้นยิ่งเก็บเส้นสั้นและจุดเล็ก ปรับจนแท็บ **เส้นที่ใช้** พอใจ แล้วค่อยกด **สร้างไฟล์**

ชนิดรูป: **ลายเส้นดำ** (ค่าเริ่มต้น), **การ์ตูนสี**, **รูปถ่าย**  
ไฟล์ที่รับ: PNG, JPG, WebP, BMP, SVG, HEIC/HEIF, PDF  
HEIC ถูกแปลงเป็น PNG ในเบราว์เซอร์ด้วย heic2any PDF เลือกหน้าได้ด้วย pdf.js

โหมดรูปถ่ายเหมาะกับรูปถ่ายภาพวาดบนพื้นเรียบ รูปคนจะได้เส้นเยอะมาก

Two sliders sit under the size field, both starting at 50. **Ink level** keeps fainter lines as you raise it. **Detail** keeps shorter strokes and small dots as you raise it. Adjust until the **lines used** tab looks right, then click **Generate**. Image types are black line art (default), colour cartoon, and photo. Accepted files are PNG, JPG, WebP, BMP, SVG, HEIC/HEIF, and PDF. The browser converts HEIC with heic2any and can page through a PDF with pdf.js. Photo mode is meant for a picture of a drawing on a plain background; a photo of a person produces too many lines.

### ปากกาแก้เส้น / Line pen

หลังเลือกรูป เปิดแท็บ **แก้เส้น** เพื่อลบจุดเกินหรือวาดต่อเส้น มีขนาดแปรง ย้อน/ทำซ้ำ และล้างที่แก้ เส้นที่แก้ถูกใช้ตอนสร้างไฟล์

After you choose a picture, open the **edit lines** tab to erase stray marks or draw missing strokes. You can change the brush size, undo or redo, and clear the edits. The edited lines are used when you generate the files.

### ลดรายละเอียดตามขนาดสแตมป์ / Simplify for stamp size

ติ๊ก **ลดรายละเอียดตามขนาดสแตมป์** เมื่อต้องการให้เส้นบางกดลึกขึ้น ค่าเป็นมิลลิเมตรที่ขนาดจริง ค่าเริ่มต้นตั้งไว้สำหรับสแตมป์ Pump ขนาด 80 มม.

Tick **Simplify for stamp size** when thin lines should press deeper. The values are millimetres at the finished stamp size. The defaults are set for an 80 mm Pump stamp.

## เคล็ดลับ Bambu Lab A1 / Bambu Lab A1 tips

- ส่งออกเป็น STL สำหรับพิมพ์ 3D บน Bambu A1 ใช้ PLA ตามที่คอมมานด์ไลน์ระบุ (`Bambu A1, PLA, 0.4 mm nozzle`)
- ความกว้างเส้นขั้นต่ำในโมเดลคือ 0.8 มม. ซึ่งเท่ากับ 2 เส้นของหัวฉีด 0.4 มม. จุดที่เล็กกว่า 0.8 มม. จะถูกตัดทิ้งเพราะพิมพ์ไม่ได้
- ถ้าโมเดลใหญ่เกินฐานพิมพ์ โค้ดจะเตือนว่าใหญ่เกิน Bambu A1 bed **256×256×256 มม.**
- น้ำหนักโดยประมาณคิดจากความหนาแน่น PLA 1.24 g/cm³
- ชิ้นแม่พิมพ์ถูกกลับซ้าย–ขวาจากรูปวาด เพื่อให้รอยบนดินออกมาตรงกับรูป
- ช่องระหว่างเส้นที่แคบกว่า 1.5 มม. จะมีคำเตือน เพราะดินอาจติดค้าง

English:

- Export STL and print on the Bambu Lab A1. The command line documents PLA and a 0.4 mm nozzle.
- Minimum modelled line width is 0.8 mm (two perimeters at 0.4 mm). Dots smaller than 0.8 mm are dropped because they will not print.
- The generator warns when the model is larger than the A1 bed (256×256×256 mm).
- Estimated PLA mass uses 1.24 g/cm³.
- The printed tool is mirrored left–right from the drawing so the clay impression matches the drawing.
- Gaps narrower than 1.5 mm raise a warning because clay can stick in the groove.

## เคล็ดลับ xTool M2 / xTool M2 tips

ปุ่ม **ดาวน์โหลด SVG เลเซอร์** สร้างไฟล์ SVG สำหรับแกะแผ่นยางบน xTool M2 อย่างเดียว ไม่สร้าง STL  
**Download laser SVG** writes only an SVG for engraving rubber on an xTool M2. It does not build an STL.

- SVG กลับซ้าย–ขวาให้อยู่แล้ว อย่ากลับซ้ำในโปรแกรมเลเซอร์
- ขนาดจริงเป็นมิลลิเมตร
- สีดำ = ส่วนที่ยกไว้ติดหมึก เป็น closed filled paths
- ตัวเลือก **สลับขาวดำ**: พื้นหลังดำถูกยิงออก ลายขาวคือส่วนที่ยก เหมาะกับ fill engrave
- ตัวเลือก **ใส่กรอบสี่เหลี่ยม** รอบลาย
- เส้นหรือช่องที่แคบกว่าประมาณ 0.4 มม. จะถูกเตือนหรือขยายเฉพาะในไฟล์ SVG ไฟล์ STL ไม่เปลี่ยน
- เส้นเปิดจากรูปจะถูกทำให้เป็นแถบทึบราว 0.5 มม.

English:

- **Download laser SVG** writes a mirrored millimetre SVG and does not build an STL.
- Black filled paths are the raised, ink-bearing areas.
- Invert makes the background black for fill-engrave workflows.
- Laser export warns or thickens features narrower than about 0.4 mm. STL geometry stays the same.

ค่าเริ่มต้นสำหรับทดลองบน xTool M2 หัว diode 10W เป็นจุดเริ่มทดลอง ไม่ใช่ค่าที่รับประกันกับยางทุกยี่ห้อ  
Starting points for an xTool M2 10W diode, not guaranteed settings for every rubber sheet:

| หัวข้อ / Item | จุดเริ่ม / Start here | ที่มา / Source |
|---|---|---|
| วัสดุ / Material | แผ่นยางที่ระบุว่า laser-engraving / laser-safe เท่านั้น ห้าม PVC / laser-safe engraving rubber only; no PVC | [xTool M2 material cheat sheet](https://support.xtool.com/article/3538), [Beginner's guide to rubber](https://support.xtool.com/article/2446) |
| โหมด / Mode | Process on flat surface · diode (ไม่ใช้ IR สำหรับยางสแตมป์ / not IR for stamp rubber) | xTool docs above |
| กำลัง / ความเร็ว 10W | เริ่ม 100% power · 60 mm/s แล้วทำตารางทดสอบบนเศษแผ่น / start at 100% power and 60 mm/s, then test on scrap | [makerluis: M1 Ultra 10W rubber stamp](https://www.makerluis.com/diy-custom-packaging-laser-engraving-rubber-stamps-on-the-xtool-m1-ultra/) (ทดสอบบน M1 Ultra 10W / tested on an M1 Ultra 10W) |
| ความลึก / Depth | อาจต้องยิงหลายรอบ และเป่าเศษระหว่างรอบ / several passes may be needed; clear debris between passes | same makerluis note (ทดสอบบน M1 Ultra 10W / tested on an M1 Ultra 10W) |
| ทิศทางลาย / Orientation | SVG จาก Stamper กลับด้านให้อยู่แล้ว / Stamper already mirrors the SVG | Stamper laser export |
| ควัน / Fumes | ระบายอากาศออกนอกห้อง / vent fumes outside | xTool docs and general rubber-laser practice |

ใช้แผ่นยางที่ผู้ผลิตบอกว่า laser-safe ห้ามยิงวัสดุที่มีคลอรีนหรือ PVC

## Known issues / ปัญหาที่รู้แล้ว

ใน v1.6.1 ไฟล์ SVG สำหรับเลเซอร์อาจทำเส้นรอบนอก (outline) ของลายหายไป ให้เปิดไฟล์ SVG ในโปรแกรมเลเซอร์แล้วตรวจก่อนแกะ  
In v1.6.1 the laser SVG output can lose the outer contour (outline) of the design, so check the SVG in your laser software before engraving.

## Fork ไปใช้ / Fork it

กด **Fork** บน GitHub เพื่อคัดลอก repo ไปไว้ในบัญชีของคุณ แล้ว clone fork นั้น แก้ และเปิด pull request กลับมาได้ตามต้องการ  
Use GitHub **Fork** to copy this repository to your account, then clone your fork, make changes, and open a pull request if you want to propose them.

```bash
git clone https://github.com/<your-account>/stamper.git
cd stamper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

## สำหรับนักพัฒนา / Developers

- `app.py` binds `127.0.0.1` and uses default port `8765`
- ทดสอบทั้งหมด: `./check.sh` (คอมไพล์ Python, ตรวจ JS, pytest และ `node --test`) ต้องติดตั้ง pytest แยก เพราะไม่อยู่ใน `requirements.txt`
- ภาพหน้าจอ: `NO_BROWSER=1 python app.py` แล้วรัน `python tests/e2e_shots.py` (ต้องมี playwright)
- ไลบรารีเบราว์เซอร์อยู่ใน `static/vendor/` ใช้งานออฟไลน์ได้ ไม่ต้อง npm
- รายการไลเซนส์ของไลบรารี: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- เวอร์ชันที่ปักหมุดอยู่ใน `requirements.txt` และชุดที่ติดตั้งครบอยู่ใน `requirements.lock`

## Licence

MIT. Copyright 2027 tanoihuafoo. See [`LICENSE`](LICENSE).
