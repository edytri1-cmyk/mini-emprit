import json
import re
import urllib.request

data = []
offset = 0
while True:
    url = ("https://fgeugcaechxmmzixlqzy.supabase.co"
           "/rest/v1/v_dashboard?select=*&limit=1000"
           f"&offset={offset}")
    req = urllib.request.Request(url, headers={
        "apikey": "sb_publishable_NNAVo26kuETB6mmO5VhV5g_WUyZGZ0o"})
    potong = json.loads(urllib.request.urlopen(req).read())
    data += potong
    if len(potong) < 1000:
        break
    offset += 1000
data = [d for d in data if d["periode"] == "2026-12"]

html = open("index.html", encoding="utf-8").read()
blok = re.search(r"KOMISI\s*=\s*\{(.*?)\}", html, re.S).group(1)
KOMISI = dict(re.findall(r'["\']?(\w+)["\']?\s*:\s*"(Komisi [IV]+)"', blok))

for komisi in ["Komisi I", "Komisi III", "Komisi IV"]:
    rows = [d for d in data if KOMISI.get(d["kategori"]) == komisi
            and d["polaritas"] == "keluhan"]
    print(f"\n=== {komisi}: {len(rows)} keluhan ===")
    for d in rows:
        teks = (d["teks"] or "").replace("\n", " ")[:110]
        print(f"- [{d['kategori']}/{d['suara']}/{d['urgensi']}] "
              f"tuntutan={d['tuntutan']} | {teks}")
