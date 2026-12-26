#!/usr/bin/env python3
"""
Menempelkan kolom 'asal' (nama media / channel) ke klasifikasi_v1.csv
tanpa klasifikasi ulang. Urutan data harus sama dengan saat klasifikasi.
"""
import csv
from collections import Counter, defaultdict

# Baca asal dari file sumber, urutan sama seperti klasifikasi_v1.py
asal_list = []
teks_list = []
with open("komentar_v02.csv", encoding="utf-8-sig") as f:
    for b in csv.DictReader(f):
        if b["teks"].strip():
            asal_list.append(b["channel"])
            teks_list.append(b["teks"])
with open("hasil_v0.csv", encoding="utf-8-sig") as f:
    for b in csv.DictReader(f):
        if b["wilayah"] == "kota":
            asal_list.append(b["media"])
            teks_list.append(b["judul"])

with open("klasifikasi_v1.csv", encoding="utf-8-sig") as f:
    data = list(csv.DictReader(f))

assert len(data) == len(asal_list), \
    f"Jumlah tidak sama: klasifikasi {len(data)}, sumber {len(asal_list)}"

cocok = 0
for d, asal, teks in zip(data, asal_list, teks_list):
    if d["teks"] == teks:
        cocok += 1
    d["asal"] = asal
print(f"Teks cocok {cocok} dari {len(data)}")
if cocok < len(data):
    print("PERINGATAN: ada teks tidak cocok, urutan mungkin berubah. "
          "Jangan percaya kolom asal sebelum diperiksa.")

kolom = list(data[0].keys())
if "asal" not in kolom:
    kolom.append("asal")
with open("klasifikasi_v1.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=kolom)
    w.writeheader()
    w.writerows(data)
print("Kolom asal ditambahkan ke klasifikasi_v1.csv\n")

# Laporan per media
print("===== ARTIKEL PER MEDIA =====")
print(f"  {'media':28} {'total':>5} {'keluhan':>8} {'apresiasi':>10} {'netral':>7}")
per_media = defaultdict(Counter)
kategori_media = defaultdict(Counter)
for d in data:
    if d["sumber_data"] == "artikel":
        per_media[d["asal"]][d["polaritas"]] += 1
        per_media[d["asal"]]["total"] += 1
        kategori_media[d["asal"]][d["kategori"]] += 1
for media in sorted(per_media, key=lambda m: -per_media[m]["total"]):
    c = per_media[media]
    print(f"  {media[:28]:28} {c['total']:>5} {c['keluhan']:>8} "
          f"{c['apresiasi']:>10} {c['netral']:>7}")
    atas = ", ".join(f"{k} {v}" for k, v in kategori_media[media].most_common(3))
    print(f"      kategori terbanyak: {atas}")

print("\n===== KOMENTAR PER CHANNEL (10 teratas) =====")
per_channel = defaultdict(Counter)
for d in data:
    if d["sumber_data"] == "komentar":
        per_channel[d["asal"]][d["polaritas"]] += 1
        per_channel[d["asal"]]["total"] += 1
        per_channel[d["asal"]]["suara_" + d["suara"]] += 1
for ch in sorted(per_channel, key=lambda c: -per_channel[c]["total"])[:10]:
    c = per_channel[ch]
    jenis = "resmi" if c["suara_resmi"] else "publik"
    print(f"  {ch[:32]:32} [{jenis}] total {c['total']:4} | "
          f"keluhan {c['keluhan']:4} | apresiasi {c['apresiasi']:4}")