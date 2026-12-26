#!/usr/bin/env python3
"""
Collector artikel v2: Google News RSS -> Supabase
Panen artikel media lokal Bekasi, masuk antrean klasifikasi.
Jalankan: python collector_artikel_v2.py
"""

import hashlib
import os
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
import requests
from dotenv import load_dotenv

load_dotenv(override=True)
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
SB_HEAD = {"apikey": SB_KEY, "Content-Type": "application/json",
           "Prefer": "resolution=merge-duplicates,return=representation"}

# Media lokal yang dipantau (sesuai sumber terdaftar)
MEDIA = ["Info Bekasi", "Pojok Satu", "Bekasi Satu",
         "Radar Bekasi", "Bekasi Ekspres"]
# Query tambahan lintas media untuk topik panas
QUERY_TOPIK = ["banjir Kota Bekasi", "Wali Kota Bekasi",
               "Pemkot Bekasi", "pasar Kota Bekasi",
               "puskesmas Kota Bekasi", "PBB Kota Bekasi",
               "harga bahan pokok Kota Bekasi",
               "RSUD Kota Bekasi", "BPJS Kota Bekasi",
               "UMKM Kota Bekasi"]
# Nama versi Google News -> nama sumber terdaftar kita
ALIAS = {
    "pojoksatu": "Pojok Satu",
    "pojok satu": "Pojok Satu",
    "radarbekasi.id": "Radar Bekasi",
    "radar bekasi": "Radar Bekasi",
    "info bekasi": "Info Bekasi",
    "bekasi satu": "Bekasi Satu",
    "bekasi ekspres": "Bekasi Ekspres",
}

def normalisasi_sumber(nama):
    return ALIAS.get(nama.strip().lower(), nama.strip())

def ambil_rss(query):
    url = ("https://news.google.com/rss/search?q="
           + quote_plus(query + " when:3d")
           + "&hl=id&gl=ID&ceid=ID:id")
    r = requests.get(url, timeout=30,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    akar = ET.fromstring(r.content)
    hasil = []
    for item in akar.iter("item"):
        judul = (item.findtext("title") or "").strip()
        tautan = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or tautan).strip()
        sumber = item.find("source")
        nama_sumber = sumber.text.strip() if sumber is not None \
            and sumber.text else "Google News"
        tgl_teks = item.findtext("pubDate")
        try:
            tanggal = parsedate_to_datetime(tgl_teks).isoformat()
        except Exception:
            continue
        # Judul Google News berbentuk "Judul - Nama Media"
        if judul.endswith(" - " + nama_sumber):
            judul = judul[: -len(" - " + nama_sumber)].strip()
        sidik = hashlib.sha256(guid.encode()).hexdigest()[:32]
        hasil.append({
            "kunci_alami": f"artikel:{sidik}",
            "sumber_nama": normalisasi_sumber(nama_sumber),
            "teks": judul,
            "url": tautan,
            "tanggal_asli": tanggal,
        })
    return hasil

def sb_upsert(tabel, baris, konflik):
    hasil = []
    for i in range(0, len(baris), 200):
        r = requests.post(f"{SB_URL}/rest/v1/{tabel}?on_conflict={konflik}",
                          headers=SB_HEAD, json=baris[i:i + 200], timeout=60)
        if not r.ok:
            print("Supabase ERROR", r.status_code, r.text[:300])
            r.raise_for_status()
        hasil.extend(r.json())
    return hasil

# ---------- 1. PANEN ----------
artikel = {}
for nama in MEDIA:
    for a in ambil_rss(f'"{nama}" Bekasi'):
        artikel[a["kunci_alami"]] = a
for q in QUERY_TOPIK:
    for a in ambil_rss(q):
        artikel[a["kunci_alami"]] = a

# Saring: harus soal Bekasi kota, bukan kabupaten
def relevan(a):
    teks = a["teks"].lower()
    if "bekasi" not in teks:
        return False
    if ("bupati" in teks or "kabupaten" in teks) and "kota" not in teks:
        return False
    return True

artikel = [a for a in artikel.values() if relevan(a) and a["teks"]]
print(f"{len(artikel)} artikel relevan terpanen")
if not artikel:
    raise SystemExit("Tidak ada artikel, selesai.")

# ---------- 2. SUMBER ----------
nama_sumber = sorted({a["sumber_nama"] for a in artikel})
sumber_db = sb_upsert("sumber", [{
    "nama": nama, "suara": "media", "platform": "web",
} for nama in nama_sumber], "nama")
id_sumber = {s["nama"]: s["id"] for s in sumber_db}
print(f"{len(sumber_db)} sumber media terdaftar/diperbarui")

# ---------- 3. PISAH BARU VS LAMA ----------
kunci_list = [a["kunci_alami"] for a in artikel]
sudah_ada = set()
for i in range(0, len(kunci_list), 50):
    potong = ",".join(f'"{k}"' for k in kunci_list[i:i + 50])
    r = requests.get(f"{SB_URL}/rest/v1/konten",
                     headers={"apikey": SB_KEY},
                     params={"select": "kunci_alami",
                             "kunci_alami": f"in.({potong})"},
                     timeout=30)
    r.raise_for_status()
    sudah_ada.update(b["kunci_alami"] for b in r.json())

# Saringan judul: guid Google News bisa beda untuk artikel yang
# sama, jadi judul yang sudah ada di konten tidak dipanen ulang.
judul_ada = set()
offset = 0
while True:
    r = requests.get(f"{SB_URL}/rest/v1/konten",
                     headers={"apikey": SB_KEY},
                     params={"select": "teks", "jenis": "eq.artikel",
                             "limit": "1000", "offset": str(offset)},
                     timeout=30)
    r.raise_for_status()
    potong = r.json()
    judul_ada.update(b["teks"].strip().lower() for b in potong)
    if len(potong) < 1000:
        break
    offset += 1000
print(f"{len(judul_ada)} judul artikel lama jadi saringan")

baru = []
for a in artikel:
    if a["kunci_alami"] in sudah_ada:
        continue
    if a["teks"].strip().lower() in judul_ada:
        continue
    baru.append({
        "sumber_id": id_sumber[a["sumber_nama"]],
        "jenis": "artikel",
        "kunci_alami": a["kunci_alami"],
        "teks": a["teks"],
        "konteks": a["sumber_nama"],
        "url": a["url"],
        "tanggal_asli": a["tanggal_asli"],
        "suka": 0,
        "status_klasifikasi": "belum",
    })

if baru:
    sb_upsert("konten", baru, "kunci_alami")
print(f"{len(baru)} artikel baru masuk antrean klasifikasi, "
      f"{len(artikel) - len(baru)} sudah pernah terpanen")