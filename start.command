#!/bin/bash
# ดับเบิลคลิกไฟล์นี้บน Mac เพื่อเปิด Stamper
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "ยังไม่มี Python 3 บนเครื่อง ติดตั้งจาก https://www.python.org/downloads/ ก่อนนะครับ"
  read -n 1 -s -r -p "กดปุ่มใดก็ได้เพื่อปิด"; exit 1
fi
if [ ! -d .venv ]; then
  echo "ครั้งแรก: กำลังเตรียมเครื่อง (ใช้เวลาสักครู่)..."
  python3 -m venv .venv || exit 1
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt || { echo "ติดตั้งไม่สำเร็จ"; read -n 1 -s -r; exit 1; }
fi
echo "เปิด Stamper ที่ http://127.0.0.1:8765  (ปิดหน้าต่างนี้เพื่อหยุด)"
exec .venv/bin/python app.py
