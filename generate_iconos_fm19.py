#!/usr/bin/env python3
"""
Build the FIFA Mobile 19 icons database from the 34 cards whose RenderZ payload
has source == ICONS.

Output:
  fifa_mobile_19_iconos.csv
  fifa_mobile_19_iconos.txt
  fifa_mobile_19_iconos.json   (metadata + schema + players)

FM19 does not publish an icon catalogue like FM18's `iconos_list.json`, and the
payload carries no career facts (birth year, clubs, honours). Those fields are
left out rather than invented. Stats are the real engine values from the card.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C

BASE_DIR = Path(__file__).resolve().parent
CACHE = BASE_DIR / "data" / "cache_fm19.jsonl"
OUT_CSV = BASE_DIR / "fifa_mobile_19_iconos.csv"
OUT_TXT = BASE_DIR / "fifa_mobile_19_iconos.txt"
OUT_JSON = BASE_DIR / "fifa_mobile_19_iconos.json"

# The tier is taken from the background code. This is an inference from the
# B3/B4/B5 ladder, not a published FM19 field.
TIER = {"B3": "Icon", "B4": "Prime Icon", "B5": "WC Icon"}

CSV_FIELDS = (
    ["card_id", "fifa_id", "name", "rating", "position", "club", "nation",
     "tier", "background_code", "skill_boost", "total_stats", "player_file"]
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


def load_icons() -> list:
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
        if (rec.get("status") == "ok"
                and str(rec.get("source") or "").upper() == "ICONS"):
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
        "tier": TIER.get(rec.get("background_code"), ""),
        "background_code": rec.get("background_code") or "",
        "skill_boost": rec.get("skill_boost") or "",
        "total_stats": rec.get("total_stats") or "",
        "player_file": rec.get("player_file") or "",
        "renderz_url": rec.get("renderz_url") or "",
    }
    for name in C.PRIMARY:
        row[f"p_{name}"] = (rec.get("primary") or {}).get(name, "")
    for name in C.STAT_FIELDS:
        row[name] = (rec.get("stats") or {}).get(name, "")
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description="FM19 icons database")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    records = load_icons()
    if args.limit:
        records = records[: args.limit]
    rows = [flatten(r) for r in records]
    rows.sort(key=lambda r: (r["tier"], -(r["rating"] or 0), r["card_id"]))
    log(f"icon cards: {len(rows)}")

    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in CSV_FIELDS})

    with OUT_TXT.open("w", encoding="utf-8") as fh:
        fh.write("FIFA MOBILE 19 - ICONS\n")
        fh.write(f"Total: {len(rows)} | Source: RenderZ /19/player/{{card_id}}\n\n")
        for row in rows:
            fh.write(f"{row['card_id']} | {row['tier']:<11} {row['rating']:>3} "
                     f"{row['position']:<4} | {sanitize(row['name'])[:24]:<24} | "
                     f"{row['skill_boost']:<14} | {row['nation']}\n")

    players = [{
        "card_id": row["card_id"],
        "fifa_id": row["fifa_id"],
        "name": {"short": sanitize(row["name"]), "original": row["name"]},
        "card": {
            "ovr": row["rating"],
            "position": row["position"],
            "club": sanitize(row["club"]),
            "nation": sanitize(row["nation"]),
            "tier": row["tier"],
            "background_code": row["background_code"],
            "season": C.SEASON_NAME,
        },
        "skill_boost": row["skill_boost"],
        "total_stats": row["total_stats"],
        "player_file": row["player_file"],
        "stats": {
            "primary": {k: row[f"p_{k}"] for k in C.PRIMARY},
            "detailed": {k: row[k] for k in C.STAT_FIELDS},
        },
        "links": {"renderz": row["renderz_url"]},
    } for row in rows]

    data = {
        "_readme": (
            "FIFA Mobile 19 icon cards (source == ICONS). FM19 publishes no icon "
            "catalogue and no career facts, so this database contains only what the "
            "card payload provides: identity, card, engine stats and the real boost. "
            "The tier is inferred from the background code (B3 Icon, B4 Prime Icon, "
            "B5 WC Icon) and is not a published field."
        ),
        "metadata": {
            "title": "FIFA Mobile 19 (Season 3) - Icons",
            "total_cards": len(players),
            "counts_by_tier": dict(Counter(p["card"]["tier"] for p in players)),
            "counts_by_boost": dict(Counter(p["skill_boost"] for p in players).most_common()),
            "source": C.PLAYER_DATA.format(season=C.SEASON, card_id="{card_id}"),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "schema": {
            "card_id": "string - 8 digit FM19 card id",
            "name.short": "string ASCII, original kept in name.original",
            "card.tier": "string - inferred from background_code",
            "card.ovr": "int - engine rating, not capped at 99",
            "stats.primary": "object - 6 averages",
            "stats.detailed": "object - 32 raw attributes",
        },
        "players": players,
    }
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"exported {OUT_CSV.name}, {OUT_TXT.name}, {OUT_JSON.name}")


if __name__ == "__main__":
    main()
