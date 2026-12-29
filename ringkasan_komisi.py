import json
import re
import urllib.request
from collections import Counter, defaultdict

data = []
offset = 0
while True:
    URL = ("https://fgeugcaechxmmzixlqzy.supabase.co"
           "/rest/v1/v_dashboard?select=*&order=tanggal_asli.desc"
           f"&limit=1000&offset={offset}")
    req = urllib.request.Request(URL, headers={
        "apikey": "sb_publishable_NNAVo26kuETB6mmO5VhV5g_WUyZGZ0o"})
    potong = json.loads(urllib.request.urlopen(req).read())
    data += potong
    if len(potong) < 1000:
        break
    offset += 1000

periode = Counter(d["periode"] for d in data).most_common(1)[0][0]
data = [d for d in data if d["periode"] == periode]

html = open("index.html", encoding="utf-8").read()
blok = re.search(r"KOMISI\s*=\s*\{(.*?)\}", html, re.S).group(1)
KOMISI = dict(re.findall(r'["\']?(\w+)["\']?\s*:\s*"(Komisi [IV]+)"', blok))
print("Pemetaan kategori ke komisi:", KOMISI)
print("Periode:", periode, "| total data:", len(data))

per_komisi = defaultdict(list)
tanpa_komisi = []
for d in data:
    k = KOMISI.get(d["kategori"])
    if k:
        per_komisi[k].append(d)
    elif d["polaritas"] == "keluhan":
        tanpa_komisi.append(d)

baris = []
for komisi in sorted(per_komisi):
    rows = per_komisi[komisi]
    keluhan = [d for d in rows if d["polaritas"] == "keluhan"]
    baris.append(f"\n=== {komisi} ===")
    baris.append(f"Total data {len(rows)}, keluhan {len(keluhan)}, "
                 f"apresiasi {sum(1 for d in rows if d['polaritas']=='apresiasi')}")
    baris.append("Keluhan per kategori: " +
                 str(Counter(d["kategori"] for d in keluhan).most_common()))
    baris.append("Urgensi keluhan: " +
                 str(Counter(d["urgensi"] for d in keluhan if d["urgensi"])))
    baris.append("Tuntutan: " +
                 str(Counter(d["tuntutan"] for d in keluhan if d["tuntutan"])))
    baris.append("Respon tercatat: " +
                 str(Counter(d["respon"] for d in rows if d["respon"])))
    baris.append("Nada lanjutan warga: " +
                 str(Counter(d["nada_lanjutan"] for d in rows if d["nada_lanjutan"])))
    baris.append("Kecamatan terbanyak: " +
                 str(Counter(d["kecamatan"] for d in keluhan
                             if d["kecamatan"]).most_common(5)))
    baris.append("Pihak yang dikeluhkan: " +
                 str(Counter(d["aktor"] for d in keluhan if d["aktor"]).most_common(5)))
    baris.append("Contoh keluhan paling disukai:")
    for d in sorted(keluhan, key=lambda x: x["suka"] or 0, reverse=True)[:5]:
        teks = (d["teks"] or "").replace("\n", " ")[:160]
        baris.append(f"- [{d['kategori']}, suka {d['suka']}, "
                     f"{d['kecamatan']}] {teks}")
    gmaps_kel = [d for d in keluhan if d.get("jenis") == "ulasan_gmaps" or "gmaps" in (d.get("konteks") or "").lower()]
    if gmaps_kel:
        baris.append("Contoh keluhan GMAPS:")
        for d in gmaps_kel[:2]:
            teks = (d["teks"] or "").replace("\n", " ")[:140]
            k = (d.get("konteks") or "").replace("\n", " ")[:90]
            baris.append(f"- [GMAPS, {d['kategori']}, {d['kecamatan']}] {teks} ({k})")

baris.append(f"\n=== Keluhan tanpa komisi: {len(tanpa_komisi)} ===")
baris.append(str(Counter(d["kategori"] for d in tanpa_komisi).most_common()))

hasil = "\n".join(baris)
open("ringkasan_komisi.txt", "w", encoding="utf-8").write(hasil)
print(hasil)
print("\nTersimpan di ringkasan_komisi.txt")
