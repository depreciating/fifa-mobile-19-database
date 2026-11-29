#!/usr/bin/env python3
"""
Build the icon asset collections for FIFA Mobile 19.

  icons_logos/program_17_ICONS.png         the one logo the CDN publishes
  icons_png/{Icon,Prime_Icon,WC_Icon}/     player renders
  icons_cards/{...}/card_{fifa_id}.png     composed 256x256 cards
  icons_manifest.csv / .json

Renders are copied from players_png/Program/; backgrounds come from
assets_cards/backgrounds/. No network except the single logo when missing.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C
import renderz_fm19 as R
import generate_full_cards_19 as G
import generate_iconos_fm19 as I

BASE_DIR = Path(__file__).resolve().parent
CACHE = BASE_DIR / "data" / "cache_fm19.jsonl"
LOGO_OUT = BASE_DIR / "icons_logos"
PNG_OUT = BASE_DIR / "icons_png"
CARD_OUT = BASE_DIR / "icons_cards"
MANIFEST_CSV = BASE_DIR / "icons_manifest.csv"
MANIFEST_JSON = BASE_DIR / "icons_manifest.json"
LOGO_NAME = "program_17_ICONS.png"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_icons() -> list:
    out = []
    for line in CACHE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("status") == "ok" and str(rec.get("source") or "").upper() == "ICONS":
            out.append(rec)
    return out


def ensure_logo() -> bool:
    dest = LOGO_OUT / LOGO_NAME
    if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:8] == PNG_MAGIC:
        return True
    url = C.CDN.format(kind=C.ASSET_DIRS["program"], filename=LOGO_NAME)
    try:
        data = R.fetch_bytes(url)
    except R.FetchError as exc:
        log(f"logo download failed: {exc}")
        return False
    if data[:8] != PNG_MAGIC:
        return False
    LOGO_OUT.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


def render_icon(task):
    rec, overwrite = task
    card_id = rec["card_id"]
    fifa_id = rec.get("fifa_id")
    folder = I.TIER.get(rec.get("background_code"), "Other")
    png_dir = PNG_OUT / folder
    card_dir = CARD_OUT / folder
    png_dir.mkdir(parents=True, exist_ok=True)
    card_dir.mkdir(parents=True, exist_ok=True)

    name = rec.get("player_file") or f"p{fifa_id}.png"
    player = png_dir / name
    cached = G.PNG_DIR / "Program" / name
    png_ok = False
    if cached.exists() and cached.stat().st_size > 0 and cached.read_bytes()[:8] == PNG_MAGIC:
        shutil.copyfile(cached, player)
        png_ok = True
    elif rec.get("player_image"):
        try:
            data = R.fetch_bytes(rec["player_image"])
            if data[:8] == PNG_MAGIC:
                player.write_bytes(data)
                png_ok = True
        except R.FetchError:
            pass

    out = card_dir / f"card_{fifa_id}.png"
    if out.exists() and out.stat().st_size > 0 and not overwrite:
        status = "exists"
    elif not png_ok:
        status = "missing_player_png"
    else:
        bg = G.BG_DIR / f"backgrounds_{rec.get('background_code')}.png"
        if not bg.exists():
            status = "missing_background"
        else:
            try:
                fr, fn, fp = G.get_fonts()
                card = G.compose(rec, bg, G.club_png(rec), player, fr, fn, fp)
                card.save(out, "PNG")
                status = "ok"
            except Exception as exc:
                status = f"error: {exc}"

    return {
        "card_id": card_id,
        "fifa_id": fifa_id,
        "name": rec.get("name"),
        "rating": rec.get("rating"),
        "tier": folder,
        "background_code": rec.get("background_code"),
        "player_png": str(player.relative_to(BASE_DIR)) if png_ok else "",
        "card": str(out.relative_to(BASE_DIR)) if out.exists() else "",
        "status": status,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="FM19 icon assets")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    records = load_icons()
    if args.limit:
        records = records[: args.limit]
    log(f"icon cards: {len(records)}")
    G.prepare_assets(load_icons())
    log(f"logo: {'ok' if ensure_logo() else 'missing'}")

    rows = []
    tasks = [(rec, args.overwrite) for rec in records]
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for row in ex.map(render_icon, tasks, chunksize=8):
            rows.append(row)
    log(f"cards ok={sum(1 for r in rows if r['status'] in ('ok','exists'))} failed="
        f"{sum(1 for r in rows if r['status'] not in ('ok','exists'))}")

    with MANIFEST_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    MANIFEST_JSON.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(rows),
        "ok": sum(1 for r in rows if r["status"] in ("ok", "exists")),
        "cards": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"manifest: {MANIFEST_CSV.name} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
