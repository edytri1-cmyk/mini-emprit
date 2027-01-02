#!/usr/bin/env python3
"""
Klasifikasi v2: antrean Supabase -> Gemini -> Supabase
Hanya data berstatus 'belum' yang dikirim.
Batas buatan: maks 100 request per jalan, jeda 5 detik.
Jalankan: python klasifikasi_v2.py
"""

import json
import os
import time
import requests
from dotenv import load_dotenv

load_dotenv(override=True)
GEMINI_KEY = os.environ["GEMINI_API_KEY"]
SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
SB_HEAD = {"apikey": SB_KEY, "Content-Type": "application/json",
           "Prefer": "resolution=merge-duplicates,return=representation"}
MODEL = "gemini-3.5-flash-lite"
UKURAN_BATCH = 20
MAKS_REQUEST = 100
JEDA_DETIK = 5

KATEGORI = ["banjir", "pemerintahan", "transportasi", "lingkungan",
            "infrastruktur", "keamanan", "layanan_publik",
            "kesejahteraan", "pendidikan", "kesehatan", "ekonomi", "lainnya"]
POLARITAS = ["keluhan", "apresiasi", "netral"]
AKTOR = ["Wali Kota", "Wakil Wali Kota", "Pemkot Bekasi",
         "DPRD Kota Bekasi", "BPBD", "Dinas Pemadam Kebakaran",
         "Dinas Lingkungan Hidup", "Dinas Perhubungan",
         "Dinas Bina Marga dan Sumber Daya Air", "Dinas Pendidikan",
         "Dinas Kesehatan", "Disdukcapil", "Satpol PP",
         "Camat", "Lurah", "RT/RW", "Gubernur Jawa Barat",
         "Pemerintah Provinsi", "PLN", "PDAM", "Polisi",
         "Pengembang Perumahan", "Warga", "Lainnya"]
URGENSI = ["rendah", "sedang", "tinggi"]
RESPON = ["janji", "tindakan", "selesai", "klarifikasi"]
NADA = ["membaik", "masih_bermasalah", "pasrah"]


KECAMATAN = ["Bekasi Barat", "Bekasi Timur", "Bekasi Selatan",
             "Bekasi Utara", "Bantargebang", "Jati Asih",
             "Jati Sampurna", "Medan Satria", "Mustika Jaya",
             "Pondok Gede", "Pondok Melati", "Rawalumbu"]

PROMPT = """Kamu pengklasifikasi suara publik Kota Bekasi.
Untuk setiap item bernomor, tentukan:
- kategori: salah satu dari {kategori}
  banjir=genangan/banjir/drainase meluap; pemerintahan=wali kota/pemkot/
  kebijakan/pejabat; transportasi=macet/jalan raya/angkutan/parkir;
  lingkungan=sampah/kebersihan/sungai/pohon; infrastruktur=jalan rusak/
  jembatan/lampu jalan/gedung; keamanan=kriminalitas/kecelakaan/
  ketertiban; layanan_publik=administrasi/ktp/perizinan/pelayanan kantor;
  kesejahteraan=bantuan sosial/kemiskinan/lapangan kerja;
  pendidikan=sekolah/guru; kesehatan=rumah sakit/puskesmas/bpjs;
  ekonomi=pajak/retribusi/pasar/umkm/harga kebutuhan pokok/pedagang;
  lainnya=tidak masuk semua di atas.
  Aturan penentu: harga bahan/harga kebutuhan/pedagang/umkm/
  pasar/properti/pajak/retribusi selalu ekonomi, walaupun
  dampaknya ke kesejahteraan warga. Kesejahteraan hanya untuk
  bantuan sosial, kemiskinan, pengangguran, dan bantuan korban
  bencana. PBB dan pajak daerah adalah ekonomi, bukan
  layanan_publik, kecuali yang dikeluhkan pelayanan kantornya.
  Kesehatan juga mencakup antrean berobat, obat kosong, tenaga
  medis, stunting, DBD, dan vaksinasi.
- relevansi: jika item membahas daerah lain atau isu nasional
  tanpa kaitan jelas dengan Kota Bekasi, paksa kategori=lainnya
  dan polaritas=netral, apa pun isi keluhannya. Komentar yang
  hanya menyebut tokoh nasional atau isu nasional tanpa masalah
  spesifik Kota Bekasi tetap lainnya dan netral, walaupun konteks
  videonya soal Bekasi. Dana hibah guru dan madrasah adalah
  pendidikan, bukan pemerintahan, walaupun yang dikritik pejabat.
- polaritas: keluhan (mengeluh/mengkritik), apresiasi (memuji/
  berterima kasih), atau netral (informasi/pertanyaan/tidak jelas).
  Berita media yang melaporkan kesulitan atau dampak buruk bagi
  warga, misalnya harga naik sampai pedagang mengurangi porsi,
  stok kosong, antre panjang, atau layanan terganggu, adalah
  keluhan walaupun nadanya informatif. Netral hanya untuk agenda,
  data, dan informasi tanpa masalah yang dirasakan warga.
- kecamatan: salah satu dari {kecamatan}, atau null jika tidak disebut
  dan tidak bisa disimpulkan dari konteks. Isi hanya jika item
  membahas masalah atau peristiwa di kecamatan itu. Komentar umum,
  ucapan dukacita, doa, atau tanggapan politik yang tidak menyebut
  lokasi di teksnya sendiri isi null, walaupun konteks videonya
  berlokasi di kecamatan tertentu.
- aktor: pihak yang dipuji, disalahkan, atau dimintai tanggung
  jawab, salah satu dari {aktor}, atau null jika tidak ada.
  Pilih yang paling spesifik disebut.
- urgensi: hanya untuk keluhan, salah satu dari rendah, sedang,
  tinggi. Tinggi = mengancam keselamatan, kesehatan, atau rumah
  tidak bisa dihuni. Sedang = mengganggu aktivitas harian.
  Rendah = keluhan ringan. Untuk apresiasi dan netral isi null.
- tuntutan: permintaan konkret warga dalam frasa maksimal 8 kata,
  misalnya "normalisasi kali" atau "tambah pompa air", atau null
  jika tidak ada permintaan yang jelas.
- respon: hanya jika item berasal dari pemerintah atau
  memberitakan pemerintah, jenis responnya salah satu dari janji
  (berjanji/akan menangani), tindakan (turun ke lapangan/mengerjakan/
  menyalurkan bantuan), selesai (dinyatakan tuntas/surut/beres),
  klarifikasi (menjelaskan penyebab/membantah), atau null jika
  bukan respon pemerintah.
- nada_lanjutan: hanya untuk suara warga yang menanggapi keadaan
  sesudah masalah, salah satu dari membaik (sudah surut/sudah
  diperbaiki/terima kasih sudah ditangani), masih_bermasalah
  (masih banjir/belum ditangani/kambuh lagi), pasrah (capek/
  percuma/sudah biasa/tidak akan beres), atau null jika tidak
  termasuk ketiganya.
- alasan: satu kalimat singkat.

Jawab HANYA array JSON, satu objek per item, urut sesuai nomor:
[{{"nomor": 1, "kategori": "...", "polaritas": "...",
   "kecamatan": null, "aktor": null, "urgensi": null,
   "tuntutan": null, "respon": null,
   "nada_lanjutan": null, "alasan": "..."}}]

Item:
{item}"""

def sb_get(jalur, params):
    r = requests.get(f"{SB_URL}/rest/v1/{jalur}",
                     headers={"apikey": SB_KEY}, params=params, timeout=30)
    r.raise_for_status()
    return r.json()

def sb_patch_status(id_list, status):
    for i in range(0, len(id_list), 100):
        potong = ",".join(f'"{x}"' for x in id_list[i:i + 100])
        r = requests.patch(
            f"{SB_URL}/rest/v1/konten",
            headers={"apikey": SB_KEY, "Content-Type": "application/json"},
            params={"id": f"in.({potong})"},
            json={"status_klasifikasi": status}, timeout=30)
        r.raise_for_status()

def klasifikasi_batch(batch):
    item_teks = "\n".join(
        f"{i + 1}. [Konteks: {b['konteks'] or '-'}] {b['teks'][:500]}"
        for i, b in enumerate(batch))
    prompt = PROMPT.format(kategori=", ".join(KATEGORI),
                           aktor=", ".join(AKTOR),
                           kecamatan=", ".join(KECAMATAN),
                           item=item_teks)
    url = (f"https://generativelanguage.googleapis.com/v1beta/"
           f"models/{MODEL}:generateContent")
    for percobaan in range(6):
        r = requests.post(url, headers={"x-goog-api-key": GEMINI_KEY},
                          json={
                              "contents": [{"parts": [{"text": prompt}]}],
                              "generationConfig": {
                                  "temperature": 0,
                                  "responseMimeType": "application/json",
                              },
                          }, timeout=120)
        if r.status_code in (429, 503) and percobaan < 5:
            tunggu = min(30 * (2 ** percobaan), 240)
            print(f"  Gemini {r.status_code}, tunggu {tunggu} detik...")
            time.sleep(tunggu)
            continue
        if not r.ok:
            print("Gemini ERROR", r.status_code, r.text[:300])
            r.raise_for_status()
        teks = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        try:
            return json.loads(teks)
        except json.JSONDecodeError:
            if percobaan < 5:
                print("  JSON rusak, coba lagi...")
                time.sleep(10)
                continue
            raise
    raise RuntimeError("Gemini gagal setelah 6 percobaan")

# ---------- AMBIL ANTREAN ----------
antrean = sb_get("konten", {
    "select": "id,teks,konteks,percobaan",
    "status_klasifikasi": "eq.belum",
    "order": "tanggal_asli.asc",
    "limit": str(UKURAN_BATCH * MAKS_REQUEST),
})
print(f"{len(antrean)} data dalam antrean")
if not antrean:
    print("Antrean kosong, tidak ada yang diklasifikasi.")
    raise SystemExit(0)

sukses = gagal = 0
for mulai in range(0, len(antrean), UKURAN_BATCH):
    batch = antrean[mulai:mulai + UKURAN_BATCH]
    nomor_batch = mulai // UKURAN_BATCH + 1
    try:
        hasil = klasifikasi_batch(batch)
    except Exception as e:
        print(f"Batch {nomor_batch} gagal: {e}")
        for b in batch:
            percobaan = b["percobaan"] + 1
            status = "gagal" if percobaan >= 3 else "belum"
            r = requests.patch(
                f"{SB_URL}/rest/v1/konten",
                headers={"apikey": SB_KEY,
                         "Content-Type": "application/json"},
                params={"id": f"eq.{b['id']}"},
                json={"percobaan": percobaan,
                      "status_klasifikasi": status}, timeout=30)
            r.raise_for_status()
        gagal += len(batch)
        continue

    per_nomor = {h["nomor"]: h for h in hasil}
    baris_klas, id_sukses = [], []
    for i, b in enumerate(batch):
        h = per_nomor.get(i + 1)
        if not h or h.get("kategori") not in KATEGORI \
                or h.get("polaritas") not in POLARITAS:
            print(f"  hasil tidak valid untuk item {i + 1}, dilewati")
            gagal += 1
            continue
        kec = h.get("kecamatan")
        baris_klas.append({
            "konten_id": b["id"],
            "kategori": h["kategori"],
            "polaritas": h["polaritas"],
            "kecamatan": kec if kec in KECAMATAN else None,
            "aktor": h.get("aktor") if h.get("aktor") in AKTOR else None,
            "urgensi": h.get("urgensi") if h["polaritas"] == "keluhan"
                       and h.get("urgensi") in URGENSI else None,
            "tuntutan": (h.get("tuntutan") or None) and
                        str(h["tuntutan"])[:120],
            "respon": h.get("respon") if h.get("respon") in RESPON else None,
            "nada_lanjutan": h.get("nada_lanjutan")
                             if h.get("nada_lanjutan") in NADA else None,
            "alasan": (h.get("alasan") or "")[:500],
            "model": MODEL,
        })
        id_sukses.append(b["id"])

    if baris_klas:
        r = requests.post(f"{SB_URL}/rest/v1/klasifikasi"
                          f"?on_conflict=konten_id",
                          headers=SB_HEAD, json=baris_klas, timeout=60)
        if not r.ok:
            print("Supabase ERROR", r.status_code, r.text[:300])
            r.raise_for_status()
        sb_patch_status(id_sukses, "sudah")
        sukses += len(id_sukses)
    print(f"Batch {nomor_batch}: {len(id_sukses)}/{len(batch)} terklasifikasi")
    time.sleep(JEDA_DETIK)

print(f"Selesai. {sukses} sukses, {gagal} gagal/dilewati.")