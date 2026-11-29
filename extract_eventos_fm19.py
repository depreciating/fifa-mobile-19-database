#!/usr/bin/env python3
"""
Build the FIFA Mobile 19 event/program database from the cached card records.

Program cards are those whose RenderZ payload has a `source` (CHAMPLEAGUE, TOTW,
EUROPALEAGUE, ICONS, ...). They are already in data/cache_fm19.jsonl; this script
only groups and exports them, no network.

Output:
  fifa_mobile_19_eventos.csv    one row per program card, ';' delimited
  fifa_mobile_19_eventos.txt    readable table
  fifa_mobile_19_eventos.json   {"has_meta": {"metadata": {}, "players": []}}

Usage:
  python extract_eventos_fm19.py
  python extract_eventos_fm19.py --only-source TOTW
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C

BASE_DIR = Path(__file__).resolve().parent
CACHE = BASE_DIR / "data" / "cache_fm19.jsonl"
OUT_CSV = BASE_DIR / "fifa_mobile_19_eventos.csv"
OUT_TXT = BASE_DIR / "fifa_mobile_19_eventos.txt"
OUT_JSON = BASE_DIR / "fifa_mobile_19_eventos.json"

CSV_FIELDS = (
    ["card_id", "fifa_id", "name", "rating", "position", "club", "nation",
     "source", "event_name", "event_id", "background_code", "rarity",
     "skill_boost", "total_stats", "program_image", "player_file"]
    + [f"p_{k}" for k in C.PRIMARY]
    + C.STAT_FIELDS
    + ["renderz_url"]
)

_SPECIAL = {"Ł": "L", "ł": "l", "Ø": "O", "ø": "o", "ß": "ss", "Æ": "AE", "æ": "ae",
            "Œ": "OE", "œ": "oe", "Ð": "D", "ð": "d", "Þ": "Th", "þ": "th", "Đ": "D", "đ": "d"}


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


def load_program_cards() -> list:
    if not CACHE.exists():
        log(f"missing {CACHE}; run extract_fm19.py first")
        sys.exit(1)
    out = []
    for line in CACHE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("status") == "ok" and not rec.get("is_base"):
            out.append(rec)
    return out


def flatten(rec: dict) -> dict:
    row = {
        "card_id": rec["card_id"],
        "fifa_id": rec.get("fifa_id"),
        "name": rec.get("name"),
        "rating": rec.get("rating"),
        "position": rec.get("position"),
        "club": rec.get("club"),
        "nation": rec.get("nation"),
        "source": rec.get("source") or "",
        "event_name": rec.get("source") or "",
        "event_id": C.background_code(rec.get("background_image")) or rec.get("source") or "",
        "background_code": rec.get("background_code") or "",
        "rarity": "Program",
        "skill_boost": rec.get("skill_boost") or "",
        "total_stats": rec.get("total_stats") or "",
        "program_image": rec.get("program_image") or "",
        "player_file": rec.get("player_file") or "",
        "renderz_url": rec.get("renderz_url") or "",
    }
    for name in C.PRIMARY:
        row[f"p_{name}"] = (rec.get("primary") or {}).get(name, "")
    for name in C.STAT_FIELDS:
        row[name] = (rec.get("stats") or {}).get(name, "")
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description="FM19 event/program database")
    ap.add_argument("--only-source", type=str, default=None)
    args = ap.parse_args()

    records = load_program_cards()
    if args.only_source:
        wanted = {s.strip().upper() for s in args.only_source.split(",") if s.strip()}
        records = [r for r in records if str(r.get("source") or "").upper() in wanted]

    rows = [flatten(r) for r in records]
    rows.sort(key=lambda r: (str(r["source"]), -(r["rating"] or 0), r["card_id"]))

    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in CSV_FIELDS})

    with OUT_TXT.open("w", encoding="utf-8") as fh:
        fh.write("FIFA MOBILE 19 - PROGRAM / EVENT CARDS\n")
        fh.write(f"Total: {len(rows)} | Sources: {len({r['source'] for r in rows})}\n")
        fh.write(f"Generated: {datetime.now(timezone.utc).isoformat()}\n\n")
        for row in rows:
            fh.write(f"{row['card_id']} | {str(row['rating']):>3} {str(row['position']):<4} | "
                     f"{sanitize(row['name'])[:26]:<26} | {row['source']:<20} | "
                     f"{row['event_id']:<18} | {row['skill_boost']}\n")

    by_source = defaultdict(list)
    for row in rows:
        by_source[row["source"]].append(row)
    players = []
    for row in rows:
        players.append({
            "card_id": row["card_id"],
            "fifa_id": row["fifa_id"],
            "name": {"short": sanitize(row["name"]), "original": row["name"]},
            "card": {
                "ovr": row["rating"],
                "position": row["position"],
                "club": sanitize(row["club"]),
                "nation": sanitize(row["nation"]),
                "background_code": row["background_code"],
                "season": C.SEASON_NAME,
            },
            "event": {
                "source": row["source"],
                "name": row["event_name"],
                "id": row["event_id"],
                "program_image": row["program_image"],
            },
            "skill_boost": row["skill_boost"],
            "total_stats": row["total_stats"],
            "player_file": row["player_file"],
            "stats": {
                "primary": {k: row[f"p_{k}"] for k in C.PRIMARY},
                "detailed": {k: row[k] for k in C.STAT_FIELDS},
            },
            "links": {"renderz": row["renderz_url"]},
        })

    data = {
        "has_meta": {
            "metadata": {
                "title": "FIFA Mobile 19 (Season 3) - Program / Event cards",
                "source": C.PLAYER_DATA.format(season=C.SEASON, card_id="{card_id}"),
                "total_cards": len(players),
                "sources": dict(sorted(Counter(r["source"] for r in rows).items())),
                "counts_by_boost": dict(Counter(r["skill_boost"] for r in rows).most_common()),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "note": (
                    "Program cards are identified by the `source` field in the RenderZ "
                    "payload. Stats are the published engine values, unclamped. "
                    "`program_image` is the CDN logo for the program when published."
                ),
            },
            "players": players,
        }
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"exported {OUT_CSV.name} ({len(rows)} rows), {len(by_source)} sources, {OUT_JSON.name}")


if __name__ == "__main__":
    main()
