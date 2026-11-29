#!/usr/bin/env python3
"""
Extractor for FIFA Mobile 19 (Season 3) - base cards and program cards.

Source: RenderZ's archived FM19 route. Every card is read from its devalue
payload, so stats, boost, rarity background and CDN image URLs all come from one
request instead of parsing HTML.

Card ids are the season prefix plus the FIFA id: 20801 -> 19020801.

Roster:
  RenderZ no longer publishes a list for legacy seasons (/19/players returns
  `{"players": [], "hasMore": false, "legacySeason": true}`), so ids have to come
  from one of these, in this order:
    --ids / --ids-file     explicit ids (fifa ids or 19xxxxxx card ids)
    --seed                 a small built-in set, enough to bootstrap
    --from-current N       crawl N players of the current game and read their
                           otherSeasonRelatedCards.fm19
  With --expand, every fetched card also contributes the other FM19 cards of the
  same player (relatedCards), so the set grows on its own.

Output:
  fifa_mobile_19_base.csv    base cards, one row per card, ';' delimited
  fifa_mobile_19_base.txt    readable table
  fifa_mobile_19_base.json   organized (metadata + schema + players)
  programs_excluded.csv      non-base cards (source set), kept out of the base DB
  missing_in_renderz.csv     requested ids that do not resolve
  data/cache_fm19.jsonl      append-only raw records, resumable
  data/roster_fm19.txt       every id known so far

Usage:
  python extract_fm19.py --test
  python extract_fm19.py --seed --expand
  python extract_fm19.py --ids 20801,158023 --expand
  python extract_fm19.py --from-current 500 --expand --workers 8
  python extract_fm19.py --export-only
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C
import renderz_fm19 as R

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

CACHE = DATA_DIR / "cache_fm19.jsonl"
ROSTER = DATA_DIR / "roster_fm19.txt"
PROGRESS = DATA_DIR / "progress_fm19.json"
OVERRIDES = DATA_DIR / "manual_overrides.json"

CSV_OUT = BASE_DIR / "fifa_mobile_19_base.csv"
TXT_OUT = BASE_DIR / "fifa_mobile_19_base.txt"
JSON_OUT = BASE_DIR / "fifa_mobile_19_base.json"
PROGRAMS_OUT = BASE_DIR / "programs_excluded.csv"
MISSING_OUT = BASE_DIR / "missing_in_renderz.csv"

# The six averages and the 32 attributes both contain "agility", so the flat
# table prefixes the averages. The JSON keeps them in separate objects.
PRIMARY_COLS = [f"p_{name}" for name in C.PRIMARY]

CSV_FIELDS = (
    ["card_id", "fifa_id", "name", "common_name", "first_name", "last_name",
     "rating", "position", "club", "nation", "background_code", "rarity",
     "skill_boost", "total_stats", "height", "weight", "foot", "weak_foot"]
    + PRIMARY_COLS
    + C.STAT_FIELDS
    + ["renderz_url"]
)

_SPECIAL = {
    "Ł": "L", "ł": "l", "Ø": "O", "ø": "o", "ß": "ss", "Æ": "AE", "æ": "ae",
    "Œ": "OE", "œ": "oe", "Ð": "D", "ð": "d", "Þ": "Th", "þ": "th",
    "Đ": "D", "đ": "d", "ı": "i",
}


def sanitize(value) -> str:
    if value is None:
        return ""
    s = str(value)
    for k, v in _SPECIAL.items():
        s = s.replace(k, v)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^A-Za-z0-9 .'\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------- roster

def normalise_id(value) -> str | None:
    s = str(value).strip()
    if not s:
        return None
    if not s.isdigit():
        return None
    if C.is_card_id(s):
        return s
    if len(s) <= 7:
        return C.card_id(s)
    return None


def read_id_file(path: Path) -> list:
    ids = []
    if not path.exists():
        return ids
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for token in re.split(r"[\s,;]+", line):
            cid = normalise_id(token)
            if cid:
                ids.append(cid)
    return ids


def write_roster(ids) -> None:
    ROSTER.write_text("\n".join(sorted(set(ids))) + "\n", encoding="utf-8")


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


def discover_from_current(limit: int, workers: int = 6) -> list:
    """Walk the current game's player list and harvest FM19 ids per player."""
    found = set()
    page = 1
    seen_players = 0
    while seen_players < limit:
        try:
            listing = R.current_season_page(page)
        except R.FetchError as exc:
            log(f"  current list page {page} failed: {exc}")
            break
        players = listing.get("players") or []
        if not players:
            break
        ids = [str(p.get("assetId")) for p in players if p.get("assetId") is not None]
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = {ex.submit(_fm19_ids_of, aid): aid for aid in ids}
            for fut in as_completed(futures):
                for cid in fut.result():
                    found.add(cid)
        seen_players += len(players)
        log(f"  current players scanned: {seen_players}, fm19 ids found: {len(found)}")
        if not listing.get("hasMore"):
            break
        page += 1
        time.sleep(0.2)
    return sorted(found)


def _fm19_ids_of(asset_id: str) -> list:
    player = R.fetch_current_player(asset_id)
    if not player:
        return []
    return R.related_card_ids(player, only_fm19=True)


# ---------------------------------------------------------------- fetching

def fetch_one(card_id: str) -> dict:
    try:
        raw = R.fetch_player(card_id)
    except R.FetchError as exc:
        return {"card_id": card_id, "status": "error", "error": str(exc)}
    if raw is None:
        return {"card_id": card_id, "status": "not_found"}
    rec = R.normalise_player(raw, card_id)
    rec["status"] = "ok"
    rec["fetched_at"] = datetime.now(timezone.utc).isoformat()
    return rec


def collect(targets, workers: int, expand: bool, refresh: bool, max_rounds: int = 40) -> dict:
    cache = {} if refresh else load_cache()
    pending = [c for c in dict.fromkeys(targets) if c not in cache]
    log(f"targets={len(targets)} cached={len(cache)} pending={len(pending)}")
    rounds = 0
    with CACHE.open("a", encoding="utf-8") as fh:
        while pending and rounds < max_rounds:
            rounds += 1
            done = ok = missing = err = 0
            discovered = []
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futures = {ex.submit(fetch_one, cid): cid for cid in pending}
                for fut in as_completed(futures):
                    rec = fut.result()
                    cid = rec["card_id"]
                    cache[cid] = rec
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    if rec.get("status") == "ok":
                        ok += 1
                        if expand:
                            discovered.extend(rec.get("related_cards") or [])
                    elif rec.get("status") == "not_found":
                        missing += 1
                    else:
                        err += 1
                    if done % 100 == 0 or done == len(pending):
                        log(f"  round {rounds}: {done}/{len(pending)} ok={ok} 404={missing} err={err}")
            if not expand:
                break
            pending = [c for c in dict.fromkeys(discovered) if c not in cache]
            log(f"  round {rounds} discovered {len(discovered)} related ids, {len(pending)} new")
    save_progress({"rounds": rounds, "cached": len(cache)})
    return cache


def save_progress(extra: dict) -> None:
    data = {}
    if PROGRESS.exists():
        try:
            data = json.loads(PROGRESS.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data.update(extra)
    data["last_run"] = datetime.now(timezone.utc).isoformat()
    PROGRESS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_overrides() -> dict:
    if not OVERRIDES.exists():
        return {}
    try:
        return json.loads(OVERRIDES.read_text(encoding="utf-8"))
    except Exception:
        return {}


# ---------------------------------------------------------------- export

def flatten(rec: dict) -> dict:
    row = {}
    for key in ("card_id", "fifa_id", "name", "common_name", "first_name",
                "last_name", "rating", "position", "club", "nation",
                "background_code", "rarity", "skill_boost", "total_stats",
                "height", "weight", "foot", "weak_foot", "renderz_url"):
        row[key] = rec.get(key, "")
    for name in C.PRIMARY:
        row[f"p_{name}"] = (rec.get("primary") or {}).get(name, "")
    for name in C.STAT_FIELDS:
        row[name] = (rec.get("stats") or {}).get(name, "")
    return row


def build_rows(cache: dict):
    base, programs, missing = [], [], []
    overrides = load_overrides()
    for cid in sorted(cache):
        rec = cache[cid]
        if rec.get("status") == "not_found":
            missing.append({"card_id": cid, "fifa_id": C.fifa_id(cid), "status": "not_found",
                            "renderz_url": C.PLAYER_PAGE.format(season=C.SEASON, card_id=cid)})
            continue
        if rec.get("status") != "ok":
            missing.append({"card_id": cid, "fifa_id": C.fifa_id(cid), "status": rec.get("status", "error"),
                            "renderz_url": C.PLAYER_PAGE.format(season=C.SEASON, card_id=cid)})
            continue
        row = flatten(rec)
        if str(rec.get("fifa_id")) in overrides:
            row.update(overrides[str(rec["fifa_id"])])
        if rec.get("is_base"):
            base.append(row)
        else:
            programs.append({
                "card_id": rec["card_id"],
                "fifa_id": rec.get("fifa_id"),
                "name": sanitize(rec.get("name")),
                "rating": rec.get("rating"),
                "position": rec.get("position"),
                "source": rec.get("source"),
                "background_code": rec.get("background_code"),
                "renderz_url": rec.get("renderz_url"),
            })
    base.sort(key=lambda r: (-(r["rating"] if isinstance(r["rating"], int) else 0), r["card_id"]))
    programs.sort(key=lambda r: (str(r["source"]), -(r["rating"] if isinstance(r["rating"], int) else 0)))
    return base, programs, missing


def export_all(base, programs, missing) -> None:
    with CSV_OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        w.writeheader()
        for row in base:
            w.writerow({k: row.get(k, "") for k in CSV_FIELDS})

    width = min(max([len(str(r.get("name", ""))) for r in base], default=24), 28)
    with TXT_OUT.open("w", encoding="utf-8") as fh:
        fh.write("FIFA MOBILE 19 - SEASON 3 - BASE CARDS\n")
        fh.write("Source: https://renderz.app/19/player/{card_id} (__data.json)\n")
        fh.write(f"Total base cards: {len(base)}  |  Generated: {datetime.now(timezone.utc).isoformat()}\n")
        fh.write("Names are ASCII, see the JSON for the original spelling.\n\n")
        fh.write(f"{'CARD ID':<9} {'OVR':<4} {'POS':<4} {'NAME':<{width}} {'CLUB':<24} {'BG':<4} {'RARITY':<10} {'BOOST'}\n")
        fh.write("-" * (9 + 1 + 4 + 1 + 4 + 1 + width + 1 + 24 + 1 + 4 + 1 + 10 + 1 + 14) + "\n")
        for r in base:
            fh.write(f"{r['card_id']:<9} {str(r['rating']):<4} {str(r['position']):<4} "
                     f"{sanitize(r['name'])[:width]:<{width}} {sanitize(r['club'])[:24]:<24} "
                     f"{r['background_code']:<4} {r['rarity']:<10} {r['skill_boost']}\n")

    players = []
    for r in base:
        players.append({
            "card_id": r["card_id"],
            "fifa_id": r["fifa_id"],
            "name": {
                "short": sanitize(r["name"]),
                "full": sanitize(" ".join(x for x in (r["first_name"], r["last_name"]) if x)),
                "short_original": r["name"],
            },
            "card": {
                "ovr": r["rating"],
                "position": r["position"],
                "club": sanitize(r["club"]),
                "club_original": r["club"],
                "nation": sanitize(r["nation"]),
                "background_code": r["background_code"],
                "rarity": r["rarity"],
                "season": C.SEASON_NAME,
            },
            "skill_boost": r["skill_boost"],
            "total_stats": r["total_stats"],
            "physical": {"height": r["height"], "weight": r["weight"],
                         "foot": r["foot"], "weak_foot": r["weak_foot"]},
            "stats": {
                "primary": {k: r[f"p_{k}"] for k in C.PRIMARY},
                "detailed": {k: r[k] for k in C.STAT_FIELDS},
            },
            "links": {"renderz": r["renderz_url"]},
        })

    organized = {
        "_readme": (
            "FIFA Mobile 19 (Season 3) base cards. One entry per card. Stats are the "
            "engine values RenderZ publishes, unclamped: FM19 runs past 99. `primary` is "
            "avgStats.avg1..avg6 (pace, shooting, passing, agility, defending, physical); "
            "`detailed` is the 32 raw attributes."
        ),
        "metadata": {
            "title": "FIFA Mobile 19 (Season 3) - Base cards",
            "season": C.SEASON_NAME,
            "total_cards": len(players),
            "counts_by_rarity": _count(players, lambda p: p["card"]["rarity"]),
            "counts_by_position": _count(players, lambda p: p["card"]["position"]),
            "counts_by_boost": _count(players, lambda p: p["skill_boost"]),
            "source": C.PLAYER_DATA.format(season=C.SEASON, card_id="{card_id}"),
            "notes": [
                "Card id is '19' + the FIFA id zero padded to 6 digits.",
                "FM19 has 32 attributes; FM18 had 24. FM19 dropped `tac` and `com` and "
                "added balance, curve, jumping, penalties, vision, volleys and gk kicking.",
                "Skill boosts are published as one uppercase token and mapped to display names.",
                "Rarity comes from the background code. B0..B5 were all observed "
                "(B5 only on program cards). Program-style codes on base cards leave rarity empty.",
            ],
        },
        "schema": {
            "card_id": "string - 8 digit FM19 card id",
            "fifa_id": "int - FIFA player id",
            "name.short": "string ASCII",
            "name.short_original": "string UTF-8",
            "card.ovr": "int - FM19 rating (not capped at 99)",
            "card.background_code": "string - B0..B5, from the background asset name",
            "card.rarity": "string - mapped from background_code",
            "skill_boost": "string - display name of the engine boost token",
            "total_stats": "int - engine totalStats",
            "stats.primary": "object - 6 averages",
            "stats.detailed": "object - 32 raw attributes",
        },
        "players": players,
    }
    JSON_OUT.write_text(json.dumps(organized, ensure_ascii=False, indent=2), encoding="utf-8")

    with PROGRAMS_OUT.open("w", newline="", encoding="utf-8") as fh:
        fields = ["card_id", "fifa_id", "name", "rating", "position", "source", "background_code", "renderz_url"]
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=";")
        w.writeheader()
        w.writerows(programs)

    with MISSING_OUT.open("w", newline="", encoding="utf-8") as fh:
        fields = ["card_id", "fifa_id", "status", "renderz_url"]
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=";")
        w.writeheader()
        w.writerows(missing)

    save_progress({"export_base": len(base), "export_programs": len(programs), "export_missing": len(missing)})
    log(f"exported: {CSV_OUT.name} ({len(base)} base), {TXT_OUT.name}, {JSON_OUT.name}, "
        f"{PROGRAMS_OUT.name} ({len(programs)}), {MISSING_OUT.name} ({len(missing)})")


def _count(items, key) -> dict:
    out = {}
    for item in items:
        k = key(item) or ""
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="FIFA Mobile 19 (Season 3) extractor")
    ap.add_argument("--test", action="store_true", help="6 seeds only")
    ap.add_argument("--seed", action="store_true", help="use the built-in seed ids")
    ap.add_argument("--ids", type=str, default=None, help='e.g. "20801,158023" or "19020801"')
    ap.add_argument("--ids-file", type=str, default=None, help="one id per line")
    ap.add_argument("--from-current", type=int, default=0, metavar="N",
                    help="scan N current-game players for their FM19 cards")
    ap.add_argument("--expand", action="store_true", help="follow relatedCards to other FM19 cards")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--export-only", action="store_true")
    args = ap.parse_args()

    if args.export_only:
        cache = load_cache()
        if not cache:
            log("cache is empty, run without --export-only first")
            sys.exit(1)
        base, programs, missing = build_rows(cache)
        export_all(base, programs, missing)
        return

    targets = []
    if args.ids_file:
        targets += read_id_file(Path(args.ids_file))
    if args.ids:
        for token in re.split(r"[\s,;]+", args.ids):
            cid = normalise_id(token)
            if cid:
                targets.append(cid)
    if args.seed or args.test:
        targets += [C.card_id(f) for f in C.SEED_FIFA_IDS]
    if args.test:
        targets = targets[:6]
    if args.from_current:
        log(f"scanning {args.from_current} current players for FM19 ids")
        targets += discover_from_current(args.from_current)
    targets += read_id_file(ROSTER)
    targets = list(dict.fromkeys(targets))

    if not targets:
        log("no ids to fetch: pass --seed, --ids, --ids-file or --from-current")
        sys.exit(1)

    log(f"roster: {len(targets)} ids")
    cache = collect(targets, workers=args.workers, expand=args.expand, refresh=args.refresh)
    write_roster(list(cache))
    base, programs, missing = build_rows(cache)
    export_all(base, programs, missing)


if __name__ == "__main__":
    main()
