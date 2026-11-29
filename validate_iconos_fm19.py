#!/usr/bin/env python3
"""Checks for the FM19 events and icons sections."""
import csv, json, sys
from pathlib import Path
from PIL import Image

import fm19_config as C

BASE = Path(__file__).resolve().parent
fails = []

def check(cond, msg):
    if not cond:
        fails.append(msg)

def check_assets(manifest_path, label, sample=20):
    if not manifest_path.exists():
        fails.append(f"{manifest_path.name} missing")
        return
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    ok = [r for r in data.get("cards", []) if r.get("status") in ("ok", "exists")]
    print(f"{label}: {len(ok)}/{data.get('count')}")
    for row in ok[:sample]:
        for key in ("card", "player_png"):
            path = row.get(key)
            if not path:
                continue
            full = BASE / path
            check(full.exists(), f"missing {label} file {path}")
            if full.exists():
                check(full.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"bad png {path}")
        card = row.get("card")
        if card and (BASE / card).exists():
            with Image.open(BASE / card) as img:
                check(img.size == (256, 256), f"{card} is {img.size}")

def main():
    ev_csv = BASE / "fifa_mobile_19_eventos.csv"
    ev_json = BASE / "fifa_mobile_19_eventos.json"
    ic_csv = BASE / "fifa_mobile_19_iconos.csv"
    ic_json = BASE / "fifa_mobile_19_iconos.json"

    for p in (ev_csv, ev_json, ic_csv, ic_json):
        if not p.exists():
            print(f"missing {p.name}; run extract_eventos_fm19.py and generate_iconos_fm19.py")
            sys.exit(1)

    ev = list(csv.DictReader(open(ev_csv, encoding="utf-8"), delimiter=";"))
    ev_meta = json.loads(ev_json.read_text(encoding="utf-8"))["has_meta"]
    ic = list(csv.DictReader(open(ic_csv, encoding="utf-8"), delimiter=";"))
    ic_data = json.loads(ic_json.read_text(encoding="utf-8"))

    print(f"events: {len(ev)} rows, {len(ev_meta['metadata']['sources'])} sources")
    print(f"icons:  {len(ic)} rows")
    check(len(ev) == len(ev_meta["players"]), "events csv != json player count")
    check(len(ic) == len(ic_data["players"]), "icons csv != json player count")
    check(len(ev_meta["metadata"]["sources"]) > 10, "fewer than 11 event sources")
    check(8 <= len(ic) <= 100, f"unexpected icon count {len(ic)}")

    for row in ev:
        check(C.is_card_id(row["card_id"]), f"bad event card id {row['card_id']}")
        check(row["source"] != "", f"{row['card_id']} has no source")
        check(row["skill_boost"] != "", f"{row['card_id']} has no boost")
        for name in C.STAT_FIELDS:
            v = row[name]
            check(v == "" or (v.isdigit() and 0 <= int(v) <= 200),
                  f"{row['card_id']} bad stat {name}={v!r}")
    for row in ic:
        check(C.is_card_id(row["card_id"]), f"bad icon card id {row['card_id']}")
        check(row["tier"] in ("Icon", "Prime Icon", "WC Icon"), f"bad icon tier {row['tier']!r}")
        check(len([k for k in row if k in C.STAT_FIELDS]) == len(C.STAT_FIELDS),
              f"{row['card_id']} stat count mismatch")

    check_assets(BASE / "events_manifest.json", "event assets", sample=25)
    check_assets(BASE / "icons_manifest.json", "icon assets", sample=20)
    logo = BASE / "icons_logos" / "program_17_ICONS.png"
    check(logo.exists(), "icons program logo missing")

    if fails:
        print(f"\nFAILURES ({len(fails)}):")
        for f in fails[:30]:
            print(" -", f)
        sys.exit(1)
    print("\nALL CHECKS PASSED")

if __name__ == "__main__":
    main()
