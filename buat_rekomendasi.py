import json
import os
import subprocess
import sys
import time
from datetime import date

import requests
from dotenv import load_dotenv

load_dotenv(override=True)
GEMINI_KEY = os.environ["GEMINI_API_KEY"]
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
MODEL = "gemini-3.5-flash-lite"
PERIODE = date.today().strftime("%Y-%m")

print("Menyegarkan ringkasan komisi...")
subprocess.run([sys.executable, "ringkasan_komisi.py"],
               check=True, capture_output=True, text=True,
               encoding="utf-8", errors="replace",
               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
ringkasan = open("ringkasan_komisi.txt", encoding="utf-8").read()
# Pangkas baris tuntutan yang sangat panjang agar prompt hemat
baris = []
for b in ringkasan.splitlines():
    baris.append(b[:1500] + ("..." if len(b) > 1500 else ""))
ringkasan = "\n".join(baris)

PROMPT = f"""Kamu analis kebijakan untuk DPRD Kota Bekasi.
Berdasarkan ringkasan data keluhan periode {PERIODE} di bawah ini,
susun tepat 5 rekomendasi prioritas untuk masing-masing Komisi I,
Komisi II, Komisi III, dan Komisi IV.

Aturan ketat:
- Hanya gunakan fakta dan angka dari ringkasan, jangan mengarang.
- Urutkan dari dampak terbesar: volume keluhan, urgensi tinggi,
  dan konsentrasi isu yang sama.
- Judul singkat berbentuk tindakan, isi 2-3 kalimat penjelasan.
- Bukti berisi angka pendukung dari ringkasan, misalnya
  "191 keluhan banjir, 157 urgensi tinggi".
- Jika memakai contoh keluhan Google Maps (GMAPS) sebagai bukti pendukung,
  cantumkan sumber ulasan Google Maps beserta nama instansi dan ratingnya
  (contoh: "GMAPS RSUD dr. Chasbullah Abdulmadjid, Rating 1/5").
- Jika data komisi tipis, tetap buat 5 rekomendasi dari isu yang ada
  dan sebutkan keterbatasan datanya di isi rekomendasi terakhir.

Keluarkan JSON array berisi 20 objek:
[{{"komisi": "Komisi I", "peringkat": 1, "judul": "...",
   "isi": "...", "bukti": "..."}}]

RINGKASAN DATA:
{ringkasan}"""

url = (f"https://generativelanguage.googleapis.com/v1beta/"
       f"models/{MODEL}:generateContent")
hasil = None
for percobaan in range(6):
    try:
        r = requests.post(url, headers={"x-goog-api-key": GEMINI_KEY},
                          json={"contents": [{"parts": [{"text": PROMPT}]}],
                                "generationConfig": {
                                    "temperature": 0,
                                    "responseMimeType": "application/json"}},
                          timeout=180)
    except requests.exceptions.ConnectionError:
        print("Koneksi putus, coba lagi...")
        time.sleep(15)
        continue
    if r.status_code in (429, 503) and percobaan < 5:
        tunggu = min(30 * (2 ** percobaan), 240)
        print(f"Gemini {r.status_code}, tunggu {tunggu} detik...")
        time.sleep(tunggu)
        continue
    if not r.ok:
        print("Gemini ERROR", r.status_code, r.text[:300])
        r.raise_for_status()
    teks = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    try:
        hasil = json.loads(teks)
        break
    except json.JSONDecodeError:
        print("JSON rusak, coba lagi...")
        time.sleep(10)
if hasil is None:
    raise RuntimeError("Gemini gagal menghasilkan JSON valid")

for komisi in ["Komisi I", "Komisi II", "Komisi III", "Komisi IV"]:
    n = sum(1 for h in hasil if h["komisi"] == komisi)
    assert n == 5, f"{komisi} hanya {n} rekomendasi, batal simpan"
print("Validasi lolos: 5 rekomendasi x 4 komisi.")

rows = [{"periode": PERIODE, "komisi": h["komisi"],
         "peringkat": h["peringkat"], "judul": h["judul"],
         "isi": h["isi"], "bukti": h.get("bukti")} for h in hasil]
r = requests.post(
    f"{SB_URL}/rest/v1/rekomendasi",
    headers={"apikey": SB_KEY, "Content-Type": "application/json",
             "Prefer": "resolution=merge-duplicates"},
    params={"on_conflict": "periode,komisi,peringkat"},
    json=rows)
if not r.ok:
    print("Supabase ERROR", r.status_code, r.text[:300])
    r.raise_for_status()
print(f"20 rekomendasi periode {PERIODE} tersimpan.")
for h in sorted(rows, key=lambda x: (x["komisi"], x["peringkat"])):
    print(f"{h['komisi']} #{h['peringkat']}: {h['judul']}")
