import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import date, timedelta

import requests
from dotenv import load_dotenv

load_dotenv(override=True)
GEMINI_KEY = os.environ["GEMINI_API_KEY"]
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
MODEL = "gemini-3.5-flash-lite"
AMBANG = 70

semua = []
offset = 0
while True:
    r = requests.get(f"{SB_URL}/rest/v1/v_dashboard",
                     headers={"apikey": SB_KEY},
                     params={"select": "periode,tanggal_asli,kategori,jenis,"
                                       "polaritas,urgensi,suara,asal,"
                                       "kecamatan,teks,konteks,suka",
                             "limit": "1000", "offset": str(offset)})
    potong = r.json()
    semua += potong
    if len(potong) < 1000:
        break
    offset += 1000

terbaru = max(d["tanggal_asli"][:10] for d in semua)
batas = (date.fromisoformat(terbaru) - timedelta(days=7)).isoformat()
keluhan = [d for d in semua if d["polaritas"] == "keluhan"
           and d.get("jenis") != "ulasan_gmaps"
           and "gmaps" not in (d.get("konteks") or "").lower()
           and "gmaps" not in (d.get("asal") or "").lower()
           and d["tanggal_asli"][:10] >= batas]
print(f"Jendela {batas} s.d. {terbaru}: {len(keluhan)} keluhan")

klaster = defaultdict(list)
for d in keluhan:
    klaster[d["konteks"] or "(tanpa konteks)"].append(d)
teratas = sorted(klaster.items(), key=lambda x: -len(x[1]))[:15]

ringkas = []
for konteks, rows in teratas:
    ringkas.append(
        f"- Konteks: {str(konteks)[:120]}\n"
        f"  Jumlah keluhan: {len(rows)}, kategori: "
        f"{Counter(d['kategori'] for d in rows).most_common(2)}, "
        f"urgensi tinggi: {sum(1 for d in rows if d['urgensi']=='tinggi')}, "
        f"suara: {Counter(d['suara'] for d in rows)}, "
        f"sumber: {len(set(d['asal'] for d in rows))}, "
        f"total suka: {sum(d['suka'] or 0 for d in rows)}\n"
        f"  Contoh: {rows[0]['teks'][:140]}")
bahan = "\n".join(ringkas)
print(bahan)

PROMPT = f"""Kamu analis isu untuk DPRD Kota Bekasi. Berikut klaster
keluhan 7 hari terakhir. Identifikasi isu berdampak besar terhadap
pelayanan masyarakat: korban jiwa, layanan dasar terganggu, volume
keluhan melonjak, atau diberitakan banyak sumber sekaligus.

Beri skor dampak 0-100 untuk tiap isu yang layak. Hanya keluarkan
isu dengan skor {AMBANG} ke atas, maksimal 5 isu. Jika tidak ada,
keluarkan array kosong.

Pemetaan komisi: pemerintahan/keamanan/layanan_publik=Komisi I,
banjir/transportasi/lingkungan/infrastruktur=Komisi II,
ekonomi=Komisi III, pendidikan/kesehatan/kesejahteraan=Komisi IV.

Keluarkan JSON array:
[{{"judul": "...", "komisi": "Komisi II", "kategori": "banjir",
   "skor": 85, "ringkasan": "2 kalimat", "bukti": "angka pendukung"}}]

KLASTER KELUHAN:
{bahan}"""

url = (f"https://generativelanguage.googleapis.com/v1beta/"
       f"models/{MODEL}:generateContent")
isu = None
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
        time.sleep(min(30 * (2 ** percobaan), 240))
        continue
    if not r.ok:
        print("Gemini ERROR", r.status_code, r.text[:300])
        r.raise_for_status()
    teks = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    try:
        isu = json.loads(teks)
        break
    except json.JSONDecodeError:
        time.sleep(10)
if isu is None:
    raise RuntimeError("Gemini gagal menghasilkan JSON valid")

print(f"\nIsu menembus ambang {AMBANG}: {len(isu)}")
for i in isu:
    kunci = re.sub(r"[^a-z0-9]+", "-", i["judul"].lower()).strip("-")[:80]
    row = {"kunci": kunci, "judul": i["judul"], "komisi": i["komisi"],
           "kategori": i["kategori"], "skor": i["skor"],
           "ringkasan": i["ringkasan"], "bukti": i.get("bukti"),
           "status": "kandidat",
           "terakhir_terdeteksi": "now()"}
    r = requests.post(f"{SB_URL}/rest/v1/isu_berkembang",
                      headers={"apikey": SB_KEY,
                               "Content-Type": "application/json",
                               "Prefer": "resolution=merge-duplicates"},
                      params={"on_conflict": "kunci"}, json=row)
    if not r.ok:
        print("Supabase ERROR", r.status_code, r.text[:300])
        r.raise_for_status()
    print(f"- [{i['skor']}] {i['komisi']}: {i['judul']}")
print("Radar selesai.")
