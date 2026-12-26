#!/usr/bin/env python3
"""Laporan irisan kategori x polaritas x sumber dari klasifikasi_v1.csv"""
import csv
from collections import Counter, defaultdict

with open("klasifikasi_v1.csv", encoding="utf-8-sig") as f:
    data = list(csv.DictReader(f))
print(f"{len(data)} data\n")

for polaritas in ["keluhan", "apresiasi"]:
    print(f"===== {polaritas.upper()} PER KATEGORI PER SUMBER =====")
    print(f"  {'kategori':16} {'warga':>6} {'resmi':>6} {'media':>6} {'total':>6}")
    tabel = defaultdict(Counter)
    for d in data:
        if d["polaritas"] == polaritas:
            tabel[d["kategori"]][d["suara"]] += 1
    for kat in sorted(tabel, key=lambda k: -sum(tabel[k].values())):
        t = tabel[kat]
        total = t["warga"] + t["resmi"] + t["media"]
        print(f"  {kat:16} {t['warga']:>6} {t['resmi']:>6} "
              f"{t['media']:>6} {total:>6}")
    print()

print("===== KOMPOSISI SUMBER DATA =====")
for sd in ["komentar", "artikel"]:
    subset = [d for d in data if d["sumber_data"] == sd]
    c = Counter(d["polaritas"] for d in subset)
    print(f"  {sd:9} total {len(subset):4} | keluhan {c['keluhan']:4} "
          f"| apresiasi {c['apresiasi']:4} | netral {c['netral']:4}")