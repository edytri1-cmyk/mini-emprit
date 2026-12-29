import hashlib
import os
from datetime import datetime, timezone
import requests
from dotenv import load_dotenv

load_dotenv(override=True)

SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
APIFY_TOKEN = os.environ["APIFY_TOKEN"]

SB_HEAD = {
    "apikey": SB_KEY,
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates,return=representation",
}

INSTANSI_BEKASI = [
    {"nama": "MPP Kota Bekasi", "kategori": "mpp", "kecamatan": "Bekasi Selatan", "query": "Mal Pelayanan Publik Kota Bekasi"},
    {"nama": "RSUD dr. Chasbullah Abdulmadjid", "kategori": "rsud", "kecamatan": "Bekasi Timur", "query": "RSUD dr Chasbullah Abdulmadjid Kota Bekasi"},
    {"nama": "Kecamatan Bekasi Barat", "kategori": "kecamatan", "kecamatan": "Bekasi Barat", "query": "Kantor Kecamatan Bekasi Barat"},
]

ACTOR_ID = "compass~crawler-google-places"


def sb_upsert(tabel, baris, konflik):
    hasil = []
    for i in range(0, len(baris), 200):
        r = requests.post(
            f"{SB_URL}/rest/v1/{tabel}?on_conflict={konflik}",
            headers=SB_HEAD,
            json=baris[i : i + 200],
            timeout=60,
        )
        if not r.ok:
            print("Supabase ERROR", r.status_code, r.text[:300])
            r.raise_for_status()
        if r.text:
            hasil.extend(r.json())
    return hasil


def ambil_ulasan_apify(queries, max_reviews=40):
    url = f"https://api.apify.com/v2/acts/{ACTOR_ID}/run-sync-get-dataset-items"
    payload = {
        "searchStringsArray": queries,
        "maxCrawledPlacesPerSearch": 1,
        "maxReviews": max_reviews,
        "language": "id",
        "reviewsSort": "newest",
    }
    r = requests.post(url, params={"token": APIFY_TOKEN}, json=payload, timeout=240)
    if not r.ok:
        print("Apify ERROR", r.status_code, r.text[:300])
        r.raise_for_status()
    return r.json()


def buat_kunci(place_id, author, published_at, teks):
    raw = f"{place_id}|{author}|{published_at}|{(teks or '')[:120]}"
    return "gmaps_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def main():
    r = requests.get(f"{SB_URL}/rest/v1/sumber?select=id,nama", headers=SB_HEAD, timeout=30)
    r.raise_for_status()
    sumber_map = {row["nama"]: row["id"] for row in r.json()}

    nama_sumber_default = "Google Maps Instansi"
    if nama_sumber_default not in sumber_map:
        created = sb_upsert("sumber", [{"nama": nama_sumber_default, "suara": "warga", "platform": "gmaps", "aktif": True}], "nama")
        if created:
            sumber_map[nama_sumber_default] = created[0]["id"]
    sumber_id_default = sumber_map.get(nama_sumber_default)

    sudah_ada = set()
    offset = 0
    while True:
        rg = requests.get(
            f"{SB_URL}/rest/v1/konten",
            headers=SB_HEAD,
            params={"select": "kunci_alami", "jenis": "eq.ulasan_gmaps", "limit": "1000", "offset": str(offset)},
            timeout=30,
        )
        rg.raise_for_status()
        potong = rg.json()
        sudah_ada.update(b["kunci_alami"] for b in potong if b.get("kunci_alami"))
        if len(potong) < 1000:
            break
        offset += 1000

    query_to_meta = {item["query"]: item for item in INSTANSI_BEKASI}
    items = ambil_ulasan_apify([item["query"] for item in INSTANSI_BEKASI], max_reviews=40)

    baris_baru = []
    for place in items:
        title = place.get("title") or ""
        place_id = place.get("placeId") or title
        search_str = place.get("searchString") or ""
        meta = query_to_meta.get(search_str) or {
            "nama": title,
            "kategori": "instansi",
            "kecamatan": None,
        }
        for rev in place.get("reviews") or []:
            teks = (rev.get("text") or "").strip()
            if not teks:
                continue
            stars = rev.get("stars")
            published = rev.get("publishedAtDate") or datetime.now(timezone.utc).isoformat()
            author = rev.get("name") or "anonim"
            kunci = buat_kunci(place_id, author, published, teks)
            if kunci in sudah_ada:
                continue
            konteks = (
                f"GMAPS | {meta['kategori'].upper()} | {meta['nama']} | "
                f"Kec: {meta.get('kecamatan') or '-'} | Rating: {stars}/5"
            )
            baris_baru.append({
                "sumber_id": sumber_id_default,
                "jenis": "ulasan_gmaps",
                "kunci_alami": kunci,
                "teks": teks,
                "konteks": konteks,
                "url": rev.get("reviewUrl") or place.get("url"),
                "tanggal_asli": published,
                "suka": rev.get("likesCount") or 0,
                "status_klasifikasi": "belum",
            })

    baris_baru = list({b["kunci_alami"]: b for b in baris_baru}.values())
    if baris_baru:
        sb_upsert("konten", baris_baru, "kunci_alami")
        print(f"{len(baris_baru)} ulasan Google Maps baru masuk antrean klasifikasi.")
    else:
        print("Tidak ada ulasan Google Maps baru.")


if __name__ == "__main__":
    main()
