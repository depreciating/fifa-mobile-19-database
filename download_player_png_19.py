#!/usr/bin/env python3
"""
Download the player render of each FM19 card.

The card payload already names the exact file
(`players_19/p20801_AS.png`), so this is a straight CDN fetch instead of the
FM18 guess-the-suffix dance. Fallbacks are kept for cards whose named file is
gone from the CDN.

Output:
  players_png/{Rarity}/<cdn filename>     e.g. players_png/Elite/p20801_AS.png
  players_png_manifest.csv / .json
  data/cache_png_downloads_19.jsonl       resumable

Usage:
  python download_player_png_19.py --test
  python download_player_png_19.py --limit 100
  python download_player_png_19.py --only-ids 19020801
  python download_player_png_19.py --export-only
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C
import renderz_fm19 as R

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CACHE = DATA_DIR / "cache_fm19.jsonl"
PNG_CACHE = DATA_DIR / "cache_png_downloads_19.jsonl"
PNG_DIR = BASE_DIR / "players_png"
MANIFEST_CSV = BASE_DIR / "players_png_manifest.csv"
MANIFEST_JSON = BASE_DIR / "players_png_manifest.json"

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_records() -> list:
    if not CACHE.exists():
        log(f"missing {CACHE}; run extract_fm19.py first")
        sys.exit(1)
    out = []
    for line in CACHE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if obj.get("status") == "ok":
            out.append(obj)
    return out


def load_png_cache() -> dict:
    cache = {}
    if PNG_CACHE.exists():
        for line in PNG_CACHE.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                obj = json.loads(line)
                cache[str(obj["card_id"])] = obj
            except Exception:
                continue
    return cache


def candidates(rec: dict) -> list:
    fifa_id = rec.get("fifa_id")
    named = rec.get("player_file") or ""
    out = [named] if named else []
    out += [f"p{fifa_id}.png", f"p{fifa_id}_AS.png", f"p{fifa_id}_AS2.png", f"p{fifa_id}_AS3.png"]
    seen, uniq = set(), []
    for name in out:
        if name and name not in seen:
            seen.add(name)
            uniq.append(name)
    return uniq


def download_one(rec: dict) -> dict:
    card_id = rec["card_id"]
    folder = PNG_DIR / C.rarity_folder(rec.get("rarity"))
    folder.mkdir(parents=True, exist_ok=True)
    last_status = None
    for name in candidates(rec):
        dest = folder / name
        if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:8] == PNG_MAGIC:
            return {"card_id": card_id, "fifa_id": rec.get("fifa_id"), "status": "cached",
                    "filename": name, "dest": str(dest.relative_to(BASE_DIR)),
                    "size_bytes": dest.stat().st_size}
        url = C.CDN.format(kind=C.ASSET_DIRS["player"], filename=name)
        try:
            data = R.fetch_bytes(url)
        except R.FetchError as exc:
            last_status = str(exc)
            continue
        last_status = "ok"
        if data[:8] == PNG_MAGIC:
            dest.write_bytes(data)
            return {"card_id": card_id, "fifa_id": rec.get("fifa_id"), "status": "ok",
                    "filename": name, "dest": str(dest.relative_to(BASE_DIR)),
                    "size_bytes": len(data), "cdn_url": url}
    return {"card_id": card_id, "fifa_id": rec.get("fifa_id"), "status": "missing",
            "filename": "", "dest": "", "size_bytes": 0, "last": last_status}


def export_manifest(records: list, cache: dict) -> None:
    rows = []
    for rec in sorted(records, key=lambda r: (-(r.get("rating") or 0), r["card_id"])):
        c = cache.get(rec["card_id"], {})
        rows.append({
            "card_id": rec["card_id"],
            "fifa_id": rec.get("fifa_id"),
            "name": rec.get("name"),
            "rating": rec.get("rating"),
            "position": rec.get("position"),
            "rarity": rec.get("rarity"),
            "filename": c.get("filename", ""),
            "dest": c.get("dest", ""),
            "size_bytes": c.get("size_bytes", ""),
            "status": c.get("status", "pending"),
            "renderz_url": rec.get("renderz_url"),
        })
    with MANIFEST_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    ok = sum(1 for r in rows if r["status"] in ("ok", "cached"))
    MANIFEST_JSON.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(rows),
        "ok": ok,
        "players": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"manifest: {MANIFEST_CSV.name} ok={ok}/{len(rows)}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Download FM19 player renders")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--only-ids", type=str, default=None)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--export-only", action="store_true")
    args = ap.parse_args()

    records = load_records()
    if args.only_ids:
        wanted = {t.strip() for t in args.only_ids.split(",") if t.strip()}
        records = [r for r in records if r["card_id"] in wanted or str(r.get("fifa_id")) in wanted]
    if args.test:
        args.limit = 5
    if args.limit:
        records = records[: args.limit]

    cache = {} if args.refresh else load_png_cache()
    if args.export_only:
        export_manifest(load_records(), cache)
        return

    todo = [r for r in records if r["card_id"] not in cache]
    log(f"cards={len(records)} cached={len(cache)} pending={len(todo)}")
    done = ok = 0
    if todo:
        with PNG_CACHE.open("a", encoding="utf-8") as fh:
            with ThreadPoolExecutor(max_workers=args.workers) as ex:
                futures = {ex.submit(download_one, rec): rec for rec in todo}
                for fut in as_completed(futures):
                    res = fut.result()
                    cache[res["card_id"]] = res
                    fh.write(json.dumps(res, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    if res["status"] in ("ok", "cached"):
                        ok += 1
                    if done % 50 == 0 or done == len(todo):
                        log(f"  png {done}/{len(todo)} ok={ok}")

    export_manifest(load_records(), cache)


if __name__ == "__main__":
    main()
