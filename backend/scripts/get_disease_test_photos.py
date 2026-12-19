"""Download a few free (Wikimedia Commons) photos for the edge cases of photo diagnosis: crops the app does not support,
and photos that are not plants. Saved in data/disease/test_sets/other/ with credits.csv (author, licence, link).
    .venv/bin/python -m backend.scripts.get_disease_test_photos
"""
import csv, io, os, sys, time
from pathlib import Path
import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "disease" / "test_sets" / "other"
UA = {"User-Agent": "FarmHelper-hackathon/1.0 (local test set; contact: none)"}
# (search words on Commons, expected outcome, how many)
QUERIES = [
    ("Mangifera indica leaves", "unsupported", 2), ("coconut palm leaf", "unsupported", 2), ("Rosa leaves", "unsupported", 2),
    ("bicycle", "not_plant", 2), ("Felis catus", "not_plant", 2), ("car street", "not_plant", 1), ("coffee cup", "not_plant", 1),
]
LICENCES = ("cc0", "cc by", "cc-by", "public domain", "pd")


def search(q, n):
    r = httpx.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:bitmap {q}", "gsrnamespace": 6, "gsrlimit": 15,
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 800})
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = (md.get("LicenseShortName") or {}).get("value", "")
        if not any(l in lic.lower() for l in LICENCES):
            continue
        out.append({"title": p["title"], "url": ii.get("thumburl") or ii.get("url"), "page": ii.get("descriptionurl"), "licence": lic,
                    "author": (md.get("Artist") or {}).get("value", "")[:120]})
        if len(out) >= n:
            break
    return out


def main():
    os.environ["HF_HUB_OFFLINE"] = "0"
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for q, expect, n in QUERIES:
        for i, it in enumerate(search(q, n)):
            name = f"{expect}_{q.replace(' ', '_')}_{i}.jpg"
            dst = OUT / name
            if not dst.exists():
                im = Image.open(io.BytesIO(httpx.get(it["url"], headers=UA, timeout=60, follow_redirects=True).content)).convert("RGB")
                im.thumbnail((1024, 1024)); im.save(dst, "JPEG", quality=88)
                time.sleep(0.5)
            rows.append({"image": name, "expected": expect, "title": it["title"], "licence": it["licence"], "author": it["author"], "link": it["page"]})
            print(expect, name, it["licence"])
    with open(OUT / "credits.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(len(rows), "photos")


if __name__ == "__main__":
    sys.exit(main())
