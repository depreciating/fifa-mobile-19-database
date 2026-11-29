#!/usr/bin/env python3
"""
Consistency checks for the FM19 database and the assets built from it.

Run after extract_fm19.py and after the asset scripts. Exits 1 on the first
category of failure so it can be wired into a build step.

  python validate_fm19.py
  python validate_fm19.py --skip-assets
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import fm19_config as C

BASE_DIR = Path(__file__).resolve().parent
CSV_OUT = BASE_DIR / "fifa_mobile_19_base.csv"
TXT_OUT = BASE_DIR / "fifa_mobile_19_base.txt"
JSON_OUT = BASE_DIR / "fifa_mobile_19_base.json"
PROGRAMS_OUT = BASE_DIR / "programs_excluded.csv"
MISSING_OUT = BASE_DIR / "missing_in_renderz.csv"
CACHE = BASE_DIR / "data" / "cache_fm19.jsonl"
PNG_MANIFEST = BASE_DIR / "players_png_manifest.json"
CARD_MANIFEST = BASE_DIR / "cards_full_manifest.json"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

fails = []


def check(condition, message):
    if not condition:
        fails.append(message)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-assets", action="store_true")
    args = ap.parse_args()

    for path in (CSV_OUT, TXT_OUT, JSON_OUT, PROGRAMS_OUT, MISSING_OUT):
        if not path.exists():
            print(f"missing {path.name}; run extract_fm19.py first")
            sys.exit(1)

    rows = list(csv.DictReader(open(CSV_OUT, encoding="utf-8"), delimiter=";"))
    columns = list(rows[0].keys()) if rows else []
    print(f"csv rows: {len(rows)}  columns: {len(columns)}")

    check(len(columns) == len(set(columns)), "csv has duplicate column names")
    check("p_agility" in columns and "agility" in columns, "primary/detailed agility split missing")

    ids = [r["card_id"] for r in rows]
    check(len(ids) == len(set(ids)), "duplicate card_id in csv")
    check(all(C.is_card_id(i) for i in ids), "card_id is not 19 + 6 digits")

    for row in rows:
        cid = row["card_id"]
        rating = row["rating"]
        check(str(rating).isdigit(), f"{cid} rating not numeric: {rating!r}")
        if str(rating).isdigit():
            check(1 <= int(rating) <= 130, f"{cid} rating out of range: {rating}")
        check(row["position"] != "", f"{cid} missing position")
        check(row["background_code"] != "", f"{cid} missing background_code")
        known_rarity = set(C.RARITY.values()) | {"Program"}
        b_codes = {f"B{i}" for i in range(6)}
        if row["rarity"] == "":
            # Cards with a program-style background (TH1, C1..C3, SS1, THM1)
            # have no tier; that is expected. A B-code must always get one.
            check(row["background_code"] not in b_codes,
                  f"{cid} empty rarity for tier background {row['background_code']!r}")
        else:
            check(row["rarity"] in known_rarity,
                  f"{cid} unknown rarity {row['rarity']!r}")
        check(row["skill_boost"] != "", f"{cid} missing skill_boost")
        for field in C.PRIMARY:
            value = row[f"p_{field}"]
            check(value == "" or (value.isdigit() and 0 <= int(value) <= 200),
                  f"{cid} bad primary {field}={value!r}")
        for field in C.STAT_FIELDS:
            value = row[field]
            check(value == "" or (value.isdigit() and 0 <= int(value) <= 200),
                  f"{cid} bad stat {field}={value!r}")
        if row["total_stats"]:
            check(row["total_stats"].isdigit(), f"{cid} total_stats not integer: {row['total_stats']!r}")

    data = json.loads(JSON_OUT.read_text(encoding="utf-8"))
    players = data.get("players") or []
    print(f"json players: {len(players)}")
    check(len(players) == len(rows), "json player count != csv row count")
    check(data.get("metadata", {}).get("total_cards") == len(players), "metadata.total_cards mismatch")
    for p in players:
        check(set(p) >= {"card_id", "fifa_id", "name", "card", "skill_boost", "stats"},
              f"json {p.get('card_id')} missing keys")
        detailed = p.get("stats", {}).get("detailed") or {}
        check(len(detailed) == len(C.STAT_FIELDS), f"json {p.get('card_id')} detailed stat count {len(detailed)}")
        primary = p.get("stats", {}).get("primary") or {}
        check(list(primary) == C.PRIMARY, f"json {p.get('card_id')} primary keys {list(primary)}")

    txt = TXT_OUT.read_text(encoding="utf-8", errors="replace")
    check(all(ord(ch) < 128 for ch in txt), "txt is not pure ASCII")

    programs = list(csv.DictReader(open(PROGRAMS_OUT, encoding="utf-8"), delimiter=";"))
    missing = list(csv.DictReader(open(MISSING_OUT, encoding="utf-8"), delimiter=";"))
    print(f"programs: {len(programs)}  missing: {len(missing)}")

    if CACHE.exists():
        cached = sum(1 for line in CACHE.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip())
        print(f"cache lines: {cached}")
        check(cached == len(rows) + len(programs) + len(missing),
              f"cache lines {cached} != base {len(rows)} + programs {len(programs)} + missing {len(missing)}")

    if not args.skip_assets:
        if PNG_MANIFEST.exists():
            manifest = json.loads(PNG_MANIFEST.read_text(encoding="utf-8"))
            ok = [p for p in manifest.get("players", []) if p.get("status") in ("ok", "cached")]
            print(f"player renders: {len(ok)}/{manifest.get('count')}")
            for entry in ok[:200]:
                path = BASE_DIR / entry["dest"]
                check(path.exists(), f"missing render {entry['dest']}")
                if path.exists():
                    check(path.read_bytes()[:8] == PNG_MAGIC, f"bad png magic {entry['dest']}")
        else:
            print("player renders: manifest absent, skipped")

        if CARD_MANIFEST.exists():
            manifest = json.loads(CARD_MANIFEST.read_text(encoding="utf-8"))
            ok = [c for c in manifest.get("cards", []) if c.get("status") in ("ok", "exists")]
            print(f"full cards: {len(ok)}/{manifest.get('count')}")
            from PIL import Image

            for entry in ok[:50]:
                path = BASE_DIR / entry["dest"]
                check(path.exists(), f"missing card {entry['dest']}")
                if path.exists():
                    check(path.read_bytes()[:8] == PNG_MAGIC, f"bad png magic {entry['dest']}")
                    with Image.open(path) as img:
                        check(img.size == (256, 256), f"{entry['dest']} is {img.size}, expected 256x256")
        else:
            print("full cards: manifest absent, skipped")

    if fails:
        print(f"\nFAILURES ({len(fails)}):")
        for f in fails[:40]:
            print(" -", f)
        sys.exit(1)
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
