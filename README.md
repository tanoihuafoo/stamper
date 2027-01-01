# Stamper

**เวอร์ชัน / Version 1.6.1**

Stamper เป็นเว็บแอปที่รันบนเครื่องตัวเอง ใส่รูปลายเส้นแล้วได้ไฟล์ STL สำหรับแม่พิมพ์กดดินและตรายาง ไปปริ้นบน Bambu Lab A1 หรือได้ไฟล์ SVG สำหรับยิงยางแสตมป์ด้วยเลเซอร์บน xTool M2 รูปไม่ถูกส่งออกไปนอกเครื่อง

Stamper is a local web app. You give it line art and it builds an STL for clay cutters and stamps, meant to be printed on a Bambu Lab A1, or an SVG for rubber-stamp laser engraving on an xTool M2. Pictures stay on your computer.

## ตัวอย่างใน repo / Example images already in this repo

ลายชินชิล่า / Chinchilla line art (`samples/chinchilla_pump80_v3.png`):

![ตัวอย่างลายชินชิล่า / Chinchilla sample](samples/chinchilla_pump80_v3.png)

การ์ตูนสี / Colour cartoon (`samples/cartoon_hamster.png`):

![ตัวอย่างการ์ตูนหนูแฮมสเตอร์ / Cartoon hamster sample](samples/cartoon_hamster.png)

รูปถ่ายลายเส้น / Photo of a line drawing (`samples/photo_of_drawing.jpg`):

![ตัวอย่างรูปถ่ายลายนก / Photo of a bird drawing](samples/photo_of_drawing.jpg)

ไฟล์อื่นใน `samples/`: `flower.svg`, `iphone_bird.heic`, `photo_specks_gap.jpg`, `two_pages.pdf`

## สิ่งที่ต้องมี / Requirements

- Python 3.10 ขึ้นไป / Python 3.10 or newer ([python.org](https://www.python.org/downloads/))
- โค้ดใช้ `python3 -m venv` และติดตั้งจาก `requirements.txt`

The start script and README use `python3`. The Flask app listens on localhost only.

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

เบราว์เซอร์จะเปิด **http://127.0.0.1:8765**  
The app serves **http://127.0.0.1:8765** (`app.py` binds `127.0.0.1`, default port `8765`).

ตัวแปรที่ใช้ได้ / Optional environment variables from the code:

- `PORT` เปลี่ยนพอร์ต / change the port
- `NO_BROWSER=1` ไม่เปิดเบราว์เซอร์อัตโนมัติ / do not open a browser

ถ้า macOS ไม่ยอมเปิด `start.command` ให้คลิกขวาแล้วเลือก Open หนึ่งครั้ง หรือรัน `chmod +x start.command`

คำสั่งบรรทัดคำสั่ง / CLI: `python -m stamper INPUT -o out.stl`

## วิธีใช้ / Usage

- **Pump**: กดลงเป็นลาย ดินไม่ขาด ได้แผ่นแม่พิมพ์ และด้ามจับเห็ดแยกอีกไฟล์เมื่อเปิดไว้  
  **Pump**: presses a pattern; the clay is not cut through. You get a stamp plate, plus a separate mushroom handle STL when the handle is on.
- **Cut**: กดแล้วดินขาดเป็นรูปตามเส้นรอบนอก พร้อมลายข้างใน  
  **Cut**: cuts the clay along the outline and keeps the inner pattern.
- เลือกชนิดดินและขนาด 40, 60, 80 มม. หรือพิมพ์เอง เลขนี้คือความกว้างของลาย ไม่รวมขอบ ชิ้นจริงจะใหญ่กว่า เช่นตั้ง 80 ได้ Pump ราว 85×87 มม. และ Cut ราว 90×93 มม. แนะนำ 80 มม. เพราะรายละเอียดหน้าชัดกว่า  
  Size is the pattern width, not including the rim. 80 mm is the size the current defaults were tuned on.
- แท็บ **รอยบนดิน** คือภาพจำลองรอย ทิศเดียวกับรูปวาด  
  The clay tab shows the impression in the same direction as the drawing.
- ค่าดินเริ่มต้น 3.5 มม. ทั้ง air clay และ polymer  
  Both clay presets start at 3.5 mm thickness.

### อ่านเส้นจากรูป / Reading lines

ใต้ช่องขนาดมีแถบเลื่อนสองอัน ค่าเริ่มต้น 50 ทั้งคู่ **ความเข้มของเส้น** ยิ่งเลื่อนขึ้นยิ่งเก็บเส้นจาง **เก็บรายละเอียด** ยิ่งเลื่อนขึ้นยิ่งเก็บเส้นสั้นและจุดเล็ก ปรับจนแท็บ **เส้นที่ใช้** พอใจ แล้วค่อยกด **สร้างไฟล์**

ชนิดรูป: **ลายเส้นดำ** (ค่าเริ่มต้น), **การ์ตูนสี**, **รูปถ่าย**  
ไฟล์ที่รับ: PNG, JPG, WebP, BMP, SVG, HEIC/HEIF, PDF  
HEIC ถูกแปลงเป็น PNG ในเบราว์เซอร์ด้วย heic2any PDF เลือกหน้าได้ด้วย pdf.js

โหมดรูปถ่ายเหมาะกับรูปถ่ายภาพวาดบนพื้นเรียบ รูปคนจะได้เส้นเยอะมาก ตามที่ README เดิมระบุไว้

### ปากกาแก้เส้น / Line pen

หลังเลือกรูป เปิดแท็บ **แก้เส้น** เพื่อลบจุดเกินหรือวาดต่อเส้น มีขนาดแปรง ย้อน/ทำซ้ำ และล้างที่แก้ เส้นที่แก้ถูกใช้ตอนสร้างไฟล์

### ลดรายละเอียดตามขนาดแสตมป์ / Simplify for stamp size

ติ๊ก **ลดรายละเอียดตามขนาดแสตมป์** เมื่อต้องการให้เส้นบางกดลึกขึ้น ค่าเป็นมิลลิเมตรที่ขนาดจริง ค่าเริ่มต้นมาจากไฟล์ Pump 80 มม. ของลายชินชิล่า

## เคล็ดลับ Bambu Lab A1 / Bambu Lab A1 tips

จากโค้ดและเอกสารใน repo เท่านั้น / Only from this repo’s code and docs:

- ส่งออกเป็น STL สำหรับปริ้นบน Bambu A1 ใช้ PLA ตามที่ CLI ระบุ (`Bambu A1, PLA, 0.4 mm nozzle`)
- ความกว้างเส้นขั้นต่ำในโมเดลคือ 0.8 มม. ซึ่งเท่ากับ 2 เส้นของหัวฉีด 0.4 มม. จุดที่เล็กกว่า 0.8 มม. จะถูกตัดทิ้งเพราะปริ้นไม่ได้
- ถ้าโมเดลใหญ่เกินฐานพิมพ์ โค้ดจะเตือนว่าใหญ่เกิน Bambu A1 bed **256×256×256 มม.**
- น้ำหนักโดยประมาณคิดจากความหนาแน่น PLA 1.24 g/cm³
- ตัวพิมพ์ถูกกลับด้านจากรูปวาด เพื่อให้รอยบนดินออกมาตรงกับรูป
- ช่องระหว่างเส้นที่แคบกว่า 1.5 มม. จะมีคำเตือน เพราะดินอาจติดค้าง

English:

- Export STL and print on the Bambu Lab A1. The CLI documents PLA and a 0.4 mm nozzle.
- Minimum modelled line width is 0.8 mm (two perimeters at 0.4 mm). Dots smaller than 0.8 mm are dropped because they will not print.
- The generator warns when the model is larger than the A1 bed (256×256×256 mm).
- Estimated PLA mass uses 1.24 g/cm³.
- The printed tool is mirrored so the clay impression matches the drawing.
- Gaps narrower than 1.5 mm raise a warning because clay can stick in the groove.

## เคล็ดลับ xTool M2 / xTool M2 tips

ปุ่ม **ดาวน์โหลด SVG เลเซอร์** สร้าง SVG อย่างเดียว ไม่สร้าง STL สำหรับยิงแผ่นยางบน xTool M2

จากโค้ด `stamper/lasersvg.py` และหน้าเว็บ:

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

ค่าเริ่มต้นสำหรับทดลองบน xTool M2 หัว diode 10W จาก README เดิมของโปรเจกต์ เป็นจุดเริ่มทดลอง ไม่ใช่ค่าที่รับประกันกับยางทุกยี่ห้อ:

The previous project README listed these as starting points for an xTool M2 10W diode, not guaranteed settings for every rubber sheet:

| หัวข้อ / Item | จุดเริ่ม / Start here | ที่มา / Source in the previous README |
|---|---|---|
| วัสดุ / Material | แผ่นยางที่ระบุว่า laser-engraving / laser-safe เท่านั้น ห้าม PVC / laser-safe engraving rubber only; no PVC | [xTool M2 material cheat sheet](https://support.xtool.com/article/3538), [Beginner's guide to rubber](https://support.xtool.com/article/2446) |
| โหมด / Mode | Process on flat surface · diode (ไม่ใช้ IR สำหรับยางแสตมป์ / not IR for stamp rubber) | xTool docs above |
| กำลัง / ความเร็ว 10W | เริ่ม 100% power · 60 mm/s แล้วทำตารางทดสอบบนเศษแผ่น / start at 100% power and 60 mm/s, then test on scrap | [makerluis: M1 Ultra 10W rubber stamp](https://www.makerluis.com/diy-custom-packaging-laser-engraving-rubber-stamps-on-the-xtool-m1-ultra/) |
| ความลึก / Depth | อาจต้องยิงหลายรอบ และเป่าเศษระหว่างรอบ / several passes may be needed; clear debris between passes | same makerluis note |
| ทิศทางลาย / Orientation | SVG จาก Stamper กลับด้านให้อยู่แล้ว / Stamper already mirrors the SVG | Stamper laser export |
| ควัน / Fumes | ระบายอากาศออกนอกห้อง / vent fumes outside | xTool docs and general rubber-laser practice |

ใช้แผ่นยางที่ผู้ผลิตบอกว่า laser-safe ห้ามยิงวัสดุที่มีคลอรีนหรือ PVC

## Fork it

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

- ทดสอบทั้งหมด: `./check.sh` (คอมไพล์ Python, ตรวจ JS, pytest และ `node --test`) ต้องติดตั้ง pytest แยก เพราะไม่อยู่ใน `requirements.txt`
- ภาพหน้าจอ: `NO_BROWSER=1 python app.py` แล้วรัน `python tests/e2e_shots.py` (ต้องมี playwright)
- ไลบรารีเบราว์เซอร์อยู่ใน `static/vendor/` ใช้งานออฟไลน์ได้ ไม่ต้อง npm
- รายการไลเซนส์ของไลบรารี: [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)
- เวอร์ชันที่ปักหมุดอยู่ใน `requirements.txt` และชุดที่ติดตั้งครบอยู่ใน `requirements.lock`

## Licence

MIT. Copyright 2027 tanoihuafoo. See [`LICENSE`](LICENSE).
