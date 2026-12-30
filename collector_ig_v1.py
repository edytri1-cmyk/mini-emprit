import hashlib
import json
import os
from pathlib import Path
import requests

# Muat .env lokal jika ada
env_path = Path(".env")
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if v and not os.environ.get(k):
            os.environ[k] = v

SB_URL = os.environ["SUPABASE_URL"].rstrip("/")
SB_KEY = os.environ["SUPABASE_SERVICE_KEY"]
APIFY_TOKEN = os.environ.get("APIFY_TOKEN", "").strip()

RAW_JSON = Path("ig_comments_raw.json")
TARGET_ACCOUNTS = ["tirtapatriot"]
MAX_POSTS = 5
MAX_COMMENTS_PER_POST = 25

HEADERS = {
    "apikey": SB_KEY,
    "Authorization": f"Bearer {SB_KEY}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates,return=representation",
}


def upsert(tabel: str, baris_list: list[dict], konflik: str) -> list[dict]:
    if not baris_list:
        return []
    out = []
    for i in range(0, len(baris_list), 200):
        chunk = baris_list[i : i + 200]
        r = requests.post(
            f"{SB_URL}/rest/v1/{tabel}",
            params={"on_conflict": konflik},
            headers=HEADERS,
            json=chunk,
            timeout=60,
        )
        if not r.ok:
            raise RuntimeError(f"Supabase {tabel} ERROR {r.status_code}: {r.text[:400]}")
        out.extend(r.json())
    return out


def run_actor_sync(actor_id: str, payload: dict) -> list[dict]:
    r = requests.post(
        f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items",
        params={"token": APIFY_TOKEN},
        json=payload,
        timeout=180,
    )
    r.raise_for_status()
    return r.json()


def fetch_fresh_ig_comments() -> list[dict]:
    if not APIFY_TOKEN:
        raise RuntimeError("APIFY_TOKEN tidak ada; pakai ig_comments_raw.json yang sudah ada.")
    post_items = run_actor_sync(
        "apify~instagram-post-scraper",
        {"username": TARGET_ACCOUNTS, "resultsLimit": MAX_POSTS},
    )
    urls = []
    for it in post_items:
        u = it.get("url") or it.get("shortCode")
        if u:
            if not str(u).startswith("http"):
                u = f"https://www.instagram.com/p/{u}/"
            if u not in urls:
                urls.append(u)
    urls = urls[:MAX_POSTS]
    if not urls:
        return []

    raw_comments = run_actor_sync(
        "apify~instagram-comment-scraper",
        {"directUrls": urls, "resultsLimit": MAX_COMMENTS_PER_POST},
    )
    normalized = []
    for rc in raw_comments:
        txt = (rc.get("text") or "").strip()
        if not txt:
            continue
        normalized.append({
            "source": "instagram",
            "channel": "@tirtapatriot",
            "author": rc.get("ownerUsername") or rc.get("username") or "anonim",
            "text": txt,
            "published_at": rc.get("timestamp") or "",
            "likes": int(rc.get("likesCount") or 0),
            "url": rc.get("postUrl") or "",
            "is_official": False,
        })
    RAW_JSON.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def make_kunci(item: dict) -> str:
    mentah = (
        f"{item.get('channel', '@tirtapatriot')}|"
        f"{item.get('author', '')}|"
        f"{item.get('published_at', '')}|"
        f"{item.get('text', '').strip()}"
    )
    return "ig:" + hashlib.sha256(mentah.encode("utf-8")).hexdigest()[:32]


def main():
    use_cache_only = os.environ.get("IG_USE_CACHE", "").strip() == "1"
    if use_cache_only and RAW_JSON.exists():
        items = json.loads(RAW_JSON.read_text(encoding="utf-8"))
        print(f"Memakai cache {RAW_JSON} ({len(items)} item)")
    else:
        try:
            items = fetch_fresh_ig_comments()
            print(f"Fetch Apify sukses: {len(items)} komentar")
        except Exception as e:
            if RAW_JSON.exists():
                print(f"Fallback ke {RAW_JSON} ({e})")
                items = json.loads(RAW_JSON.read_text(encoding="utf-8"))
            else:
                raise

    if not items:
        print("Tidak ada komentar IG untuk di-upsert.")
        return

    # 1. Upsert sumber
    nama_sumber = "Instagram @tirtapatriot"
    sumber_db = upsert(
        "sumber",
        [{"nama": nama_sumber, "suara": "warga", "platform": "instagram"}],
        "nama",
    )
    sumber_id = sumber_db[0]["id"]

    # 2. Deduplikasi & upsert konten
    unik = {}
    for it in items:
        teks = " ".join((it.get("text") or "").split())
        if not teks:
            continue
        k = make_kunci(it)
        suka = int(it.get("likes") or 0)
        tanggal = (it.get("published_at") or "").strip() or None
        if k not in unik or suka > unik[k]["suka"]:
            unik[k] = {
                "sumber_id": sumber_id,
                "jenis": "komentar",
                "kunci_alami": k,
                "teks": teks,
                "konteks": it.get("url") or None,
                "tanggal_asli": tanggal,
                "suka": suka,
                "status_klasifikasi": "belum",
            }

    baris_konten = list(unik.values())
    konten_db = upsert("konten", baris_konten, "kunci_alami")
    print(f"OK: {len(konten_db)} konten Instagram masuk/ter-update di Supabase (status_klasifikasi='belum').")


if __name__ == "__main__":
    main()
