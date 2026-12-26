#!/usr/bin/env python3
"""
Verifikasi RSS dan sitemap media lokal Kota Bekasi.
Tanpa dependensi eksternal, cukup Python 3.8+.
Jalankan: python verifikasi_media.py
"""

import re
import ssl
import sys
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime

# Daftar media yang diverifikasi. Tambah/kurangi di sini.
MEDIA = [
    ("Radar Bekasi",   "https://radarbekasi.id"),
    ("Pojok Satu",     "https://bekasi.pojoksatu.id"),
    ("Bekasi Satu",    "https://bekasisatu.com"),
    ("Tribun Bekasi",  "https://bekasi.tribunnews.com"),
    ("Info Bekasi",    "https://infobekasi.co.id"),
    ("Bekasi Ekspres", "https://bekasiekspres.com"),
]

JALUR_RSS = ["/feed", "/rss", "/feed.xml", "/rss.xml",
             "/?feed=rss2", "/index.php/feed", "/rss/berita"]
JALUR_SITEMAP = ["/sitemap.xml", "/sitemap_index.xml",
                 "/sitemap-index.xml", "/news-sitemap.xml",
                 "/sitemap/news.xml"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DroneEmpritMini/0.1; verifikasi feed)",
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}
TIMEOUT = 15
CTX = ssl.create_default_context()

def ambil(url):
    """Ambil URL, kembalikan (status, content_type, isi_bytes) atau (None, None, pesan)."""
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=CTX) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read(2_000_000)
    except urllib.error.HTTPError as e:
        return e.code, "", b""
    except Exception as e:
        return None, "", str(e).encode()

def parse_feed(data):
    """Coba parse RSS/Atom. Kembalikan (jumlah_item, judul_terbaru) atau None."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    # RSS: channel/item ; Atom: entry (dengan namespace)
    items = root.findall(".//item")
    if not items:
        items = [e for e in root.iter() if e.tag.endswith("}entry")]
    if not items:
        return None
    judul = ""
    for anak in items[0]:
        if anak.tag.endswith("title") and anak.text:
            judul = anak.text.strip()
            break
    return len(items), judul

def parse_sitemap(data):
    """Coba parse sitemap. Kembalikan (jenis, jumlah_url) atau None."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    if root.tag.endswith("sitemapindex"):
        jumlah = len([e for e in root.iter() if e.tag.endswith("}sitemap")])
        return "index", jumlah
    if root.tag.endswith("urlset"):
        jumlah = len([e for e in root.iter() if e.tag.endswith("}url")])
        return "urlset", jumlah
    return None

def sitemap_dari_robots(base):
    """Baca robots.txt, ambil baris Sitemap: kalau ada."""
    status, _, data = ambil(base + "/robots.txt")
    if status != 200:
        return []
    teks = data.decode("utf-8", errors="ignore")
    return re.findall(r"(?im)^sitemap:\s*(\S+)", teks)

def verifikasi(nama, base):
    print(f"\n=== {nama}  ({base}) ===")
    hasil = {"rss": None, "sitemap": None}

    # --- RSS ---
    for jalur in JALUR_RSS:
        url = base + jalur
        status, ctype, data = ambil(url)
        if status == 200:
            parsed = parse_feed(data)
            if parsed:
                jumlah, judul = parsed
                print(f"  RSS HIDUP   {url}")
                print(f"              {jumlah} item, terbaru: {judul[:90]}")
                hasil["rss"] = url
                break
            else:
                print(f"  RSS ragu    {url} -> 200 tapi bukan feed ({ctype})")
        elif status is None:
            print(f"  RSS gagal   {url} -> {data.decode(errors='ignore')[:60]}")
            break  # domain tidak terjangkau, jalur lain percuma
    if not hasil["rss"]:
        print("  RSS tidak ditemukan di jalur umum")

    # --- Sitemap: dari robots.txt dulu, lalu jalur umum ---
    kandidat = sitemap_dari_robots(base)
    kandidat += [base + j for j in JALUR_SITEMAP if base + j not in kandidat]
    for url in kandidat:
        status, ctype, data = ambil(url)
        if status == 200:
            parsed = parse_sitemap(data)
            if parsed:
                jenis, jumlah = parsed
                print(f"  SITEMAP OK  {url}  ({jenis}, {jumlah} entri)")
                hasil["sitemap"] = url
                break
    if not hasil["sitemap"]:
        print("  Sitemap tidak ditemukan")

    # --- Kesimpulan jalur collector ---
    if hasil["rss"]:
        print(f"  -> Collector pakai RSS")
    elif hasil["sitemap"]:
        print(f"  -> Collector pakai SITEMAP (perlu ambil judul dari halaman)")
    else:
        print(f"  -> TIDAK ADA JALUR, media ini butuh pendekatan lain atau dibuang")
    return hasil

def main():
    print(f"Verifikasi media Kota Bekasi, {datetime.now():%Y-%m-%d %H:%M}")
    ringkasan = {}
    for nama, base in MEDIA:
        ringkasan[nama] = verifikasi(nama, base.rstrip("/"))

    print("\n\n===== RINGKASAN UNTUK KONFIGURASI =====")
    for nama, h in ringkasan.items():
        print(f"{nama:16} rss={h['rss'] or '-'}")
        print(f"{'':16} sitemap={h['sitemap'] or '-'}")

if __name__ == "__main__":
    sys.exit(main())