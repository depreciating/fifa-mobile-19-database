#!/usr/bin/env python3
"""
Refresh stats for cards already in the roster, without rebuilding the roster.

FM19 publishes the whole card in one payload, so this is mainly useful when a
card has been re-rated or when the boost token changed: it re-reads
`/19/player/{card_id}/__data.json`, rewrites the matching records in
`data/cache_fm19.jsonl` in place, and can re-export the database.

Output:
  data/cache_mobile_stats_19.jsonl   one refreshed record per card
  data/cache_fm19.jsonl              updated in place (only with --apply)
  fifa_mobile_19_base.*              re-exported (only with --apply)

Usage:
  python fetch_mobile_stats_19.py                 # refresh everything cached
  python fetch_mobile_stats_19.py --limit 50
  python fetch_mobile_stats_19.py --apply         # write back and re-export
  python fetch_mobile_stats_19.py --only-ids 19020801,19158023 --apply
"""
from __future__ import annotations

import argparse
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
STATS_CACHE = DATA_DIR / "cache_mobile_stats_19.jsonl"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_cache() -> dict:
    cache = {}
    if not CACHE.exists():
        return cache
    for line in CACHE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            cache[str(obj["card_id"])] = obj
        except Exception:
            continue
    return cache


def rewrite_cache(cache: dict) -> None:
    with CACHE.open("w", encoding="utf-8") as fh:
        for cid in sorted(cache):
            fh.write(json.dumps(cache[cid], ensure_ascii=False) + "\n")


def refresh_one(card_id: str) -> dict:
    raw = R.fetch_player(card_id)
    if raw is None:
        return {"card_id": card_id, "status": "not_found"}
    rec = R.normalise_player(raw, card_id)
    rec["status"] = "ok"
    rec["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return rec


def main() -> None:
    ap = argparse.ArgumentParser(description="Refresh FM19 stats from RenderZ")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--only-ids", type=str, default=None)
    ap.add_argument("--ids-file", type=str, default=None)
    ap.add_argument("--apply", action="store_true", help="write back into the cache and re-export")
    ap.add_argument("--include-missing", action="store_true", help="also retry ids that 404'd before")
    args = ap.parse_args()

    cache = load_cache()
    if not cache:
        log("no cache; run extract_fm19.py first")
        sys.exit(1)

    # Only cards that resolved last time; dead ids are retried with --include-missing.
    targets = sorted(c for c, r in cache.items()
                     if r.get("status") == "ok" or args.include_missing)
    if args.ids_file:
        wanted = {t.strip() for t in Path(args.ids_file).read_text(encoding="utf-8").split() if t.strip()}
        targets = [c for c in targets if c in wanted]
    if not targets:
        log("nothing to refresh (use --include-missing to retry dead ids)")
        return
    if args.only_ids:
        wanted = {t.strip() for t in args.only_ids.split(",") if t.strip()}
        targets = [c for c in targets if c in wanted or str(cache[c].get("fifa_id")) in wanted]
    if args.limit:
        targets = targets[: args.limit]

    log(f"refreshing {len(targets)} cards")
    refreshed = {}
    ok = missing = 0
    with STATS_CACHE.open("a", encoding="utf-8") as fh:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futures = {ex.submit(refresh_one, cid): cid for cid in targets}
            for done, fut in enumerate(as_completed(futures), 1):
                rec = fut.result()
                refreshed[rec["card_id"]] = rec
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                if rec["status"] == "ok":
                    ok += 1
                else:
                    missing += 1
                if done % 100 == 0 or done == len(targets):
                    log(f"  {done}/{len(targets)} ok={ok} missing={missing}")

    if not args.apply:
        log("dry run: pass --apply to update the cache and re-export")
        return

    for cid, rec in refreshed.items():
        if rec.get("status") == "ok":
            cache[cid] = rec
    rewrite_cache(cache)
    log(f"cache updated: {len(cache)} records")

    import extract_fm19 as E

    base, programs, missing_rows = E.build_rows(cache)
    E.export_all(base, programs, missing_rows)
    log(f"re-exported: {len(base)} base, {len(programs)} programs, {len(missing_rows)} missing")


if __name__ == "__main__":
    main()
