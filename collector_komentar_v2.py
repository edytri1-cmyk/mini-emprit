#!/usr/bin/env python3
"""
Collector komentar v2: YouTube -> Supabase
Panen video Bekasi beberapa hari terakhir + komentarnya.
Komentar baru masuk status 'belum', lama hanya update suka.
Jalankan: python collector_komentar_v2.py
"""

import os
from datetime import datetime, timedelta, timezone
import requests
from dotenv import load_dotenv

load_dotenv(override=True)
YT_KEY = os.environ["YOUTUBE_API_KEY"]
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
SB_HEAD = {"apikey": SB_KEY, "Content-Type": "application/json",
           "Prefer": "resolution=merge-duplicates,return=representation"}

QUERY = [
    "banjir Bekasi", "Kota Bekasi", "Wali Kota Bekasi",
    "jalan rusak Bekasi", "sampah Bekasi", "macet Bekasi",
    "Pemkot Bekasi", "Bekasi hari ini",
    "Pasar Kranji Bekasi", "Pasar Baru Bekasi",
    "RSUD Kota Bekasi", "harga sembako Bekasi",
    "PBB Kota Bekasi",
]
HARI_KE_BELAKANG = 3
MAKS_VIDEO_PER_QUERY = 10
MAKS_KOMENTAR_PER_VIDEO = 100

# Channel yang dianggap kanal resmi
KATA_RESIMI = ["tri adhianto", "pemkot bekasi", "humas kota bekasi",
               "pemerintah kota bekasi", "diskominfo bekasi"]

def yt(jalur, params, bisu=False):
    params = {**params, "key": YT_KEY}
    r = requests.get(f"https://www.googleapis.com/youtube/v3/{jalur}",
                     params=params, timeout=30)
    if not r.ok:
        if not bisu:
            print("YouTube ERROR", r.status_code, r.text[:300])
        r.raise_for_status()
    return r.json()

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

# ---------- 1. CARI VIDEO ----------
sejak = (datetime.now(timezone.utc)
         - timedelta(days=HARI_KE_BELAKANG)).strftime("%Y-%m-%dT%H:%M:%SZ")
video = {}
for q in QUERY:
    hasil = yt("search", {
        "part": "snippet", "q": q, "type": "video",
        "order": "date", "publishedAfter": sejak,
        "maxResults": MAKS_VIDEO_PER_QUERY, "regionCode": "ID",
        "relevanceLanguage": "id",
    })
    for item in hasil.get("items", []):
        vid = item["id"]["videoId"]
        sn = item["snippet"]
        teks = (sn["title"] + " " + sn.get("description", "")).lower()
        if "bekasi" not in teks:
            continue
        # Buang wilayah Kabupaten, kita Kota Bekasi
        if ("bupati" in teks or "kabupaten" in teks) and "kota" not in teks:
            continue
        video[vid] = {
            "judul": sn["title"],
            "channel": sn["channelTitle"],
            "channel_id": sn["channelId"],
        }
print(f"{len(video)} video relevan ditemukan")

# ---------- 2. PANEN KOMENTAR ----------
komentar = []
nonaktif = 0
for vid, info in video.items():
    try:
        hasil = yt("commentThreads", {
            "part": "snippet", "videoId": vid,
            "maxResults": MAKS_KOMENTAR_PER_VIDEO, "order": "relevance",
            "textFormat": "plainText",
        }, bisu=True)
    except requests.HTTPError:
        nonaktif += 1
        continue
    for item in hasil.get("items", []):
        c = item["snippet"]["topLevelComment"]
        sn = c["snippet"]
        komentar.append({
            "kunci_alami": f"yt:{vid}:{c['id']}",
            "channel": info["channel"],
            "channel_id": info["channel_id"],
            "teks": sn["textDisplay"].strip(),
            "konteks": info["judul"],
            "url": f"https://www.youtube.com/watch?v={vid}&lc={c['id']}",
            "tanggal_asli": sn["publishedAt"],
            "suka": sn.get("likeCount", 0),
        })
komentar = [k for k in komentar if k["teks"]]
print(f"{len(komentar)} komentar terpanen "
      f"({nonaktif} video komentarnya nonaktif)")

if not komentar:
    raise SystemExit("Tidak ada komentar, selesai.")

# ---------- 3. SUMBER ----------
def tentukan_suara(channel):
    nama = channel.lower()
    return "resmi" if any(k in nama for k in KATA_RESIMI) else "warga"

sumber_unik = {k["channel"]: k["channel_id"] for k in komentar}
sumber_db = sb_upsert("sumber", [{
    "nama": nama, "suara": tentukan_suara(nama),
    "platform": "youtube", "ref_id": cid,
} for nama, cid in sumber_unik.items()], "nama")
id_sumber = {s["nama"]: s["id"] for s in sumber_db}
print(f"{len(sumber_db)} sumber terdaftar/diperbarui")

# ---------- 4. PISAH BARU VS LAMA ----------
kunci_list = [k["kunci_alami"] for k in komentar]
sudah_ada = set()
for i in range(0, len(kunci_list), 100):
    potong = ",".join(f'"{k}"' for k in kunci_list[i:i + 100])
    r = requests.get(f"{SB_URL}/rest/v1/konten",
                     headers={"apikey": SB_KEY},
                     params={"select": "kunci_alami",
                             "kunci_alami": f"in.({potong})"},
                     timeout=30)
    r.raise_for_status()
    sudah_ada.update(b["kunci_alami"] for b in r.json())

baru, lama = [], []
for k in komentar:
    baris = {
        "sumber_id": id_sumber[k["channel"]],
        "jenis": "komentar",
        "kunci_alami": k["kunci_alami"],
        "teks": k["teks"],
        "konteks": k["konteks"],
        "url": k["url"],
        "tanggal_asli": k["tanggal_asli"],
        "suka": k["suka"],
    }
    if k["kunci_alami"] in sudah_ada:
        lama.append({"kunci_alami": k["kunci_alami"],
                     "sumber_id": baris["sumber_id"],
                     "jenis": "komentar", "teks": k["teks"],
                     "suka": k["suka"]})
    else:
        baris["status_klasifikasi"] = "belum"
        baru.append(baris)

# Deduplikasi dalam satu panen
baru = list({b["kunci_alami"]: b for b in baru}.values())
lama = list({b["kunci_alami"]: b for b in lama}.values())

if baru:
    sb_upsert("konten", baru, "kunci_alami")
if lama:
    sb_upsert("konten", lama, "kunci_alami")
print(f"{len(baru)} komentar baru masuk antrean klasifikasi, "
      f"{len(lama)} komentar lama diperbarui sukanya")