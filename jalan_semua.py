#!/usr/bin/env python3
"""Jalankan seluruh pipeline Mini Emprit berurutan + catat log."""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

FOLDER = Path(__file__).parent
LANGKAH = ["collector_komentar_v2.py",
           "collector_artikel_v2.py",
           "klasifikasi_v2.py"]

def catat(teks):
    baris = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {teks}"
    print(baris)
    with open(FOLDER / "log.txt", "a", encoding="utf-8") as f:
        f.write(baris + "\n")

catat("=== Pipeline mulai ===")
for script in LANGKAH:
    catat(f"Menjalankan {script}")
    hasil = subprocess.run([sys.executable, str(FOLDER / script)],
                           capture_output=True, text=True,
                           cwd=FOLDER)
    for baris in hasil.stdout.strip().splitlines():
        catat("  " + baris)
    if hasil.returncode != 0:
        catat(f"  GAGAL (kode {hasil.returncode}): "
              + hasil.stderr.strip().splitlines()[-1]
              if hasil.stderr.strip() else "  GAGAL tanpa pesan")
catat("=== Pipeline selesai ===")