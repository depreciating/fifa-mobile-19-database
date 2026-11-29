#!/usr/bin/env python3
"""
Build the event asset collections for FIFA Mobile 19.

For every program card in the cache:
  events_png/{SOURCE}/<cdn filename>     player render
  events_logos/{SOURCE}.png              program logo (images.programImage)
  events_cards/{SOURCE}/card_{fifa_id}.png    composed 256x256 card
  events_manifest.csv / .json

Reuses the backgrounds already in assets_cards/ and the renders already in
players_png/Program/, so this is mostly copying and composing. Only missing
logos and renders are fetched.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import fm19_config as C
import renderz_fm19 as R
import generate_full_cards_19 as G

BASE_DIR = Path(__file__).resolve().parent
CACHE = BASE_DIR / "data" / "cache_fm19.jsonl"
PNG_OUT = BASE_DIR / "events_png"
LOGO_OUT = BASE_DIR / "events_logos"
CARD_OUT = BASE_DIR / "events_cards"
MANIFEST_CSV = BASE_DIR / "events_manifest.csv"
MANIFEST_JSON = BASE_DIR / "events_manifest.json"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_program_cards() -> list:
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


def safe_folder(source: str) -> str:
    name = re.sub(r"[^A-Za-z0-9]+", "_", str(source or "Unknown")).strip("_")
    return name or "Unknown"


def ensure_render(rec: dict, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:8] == PNG_MAGIC:
        return True
    cached = G.PNG_DIR / C.rarity_folder(rec.get("rarity")) / (rec.get("player_file") or "")
    if cached.exists() and cached.stat().st_size > 0 and cached.read_bytes()[:8] == PNG_MAGIC:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, dest)
        return True
    url = rec.get("player_image")
    if not url:
        return False
    try:
        data = R.fetch_bytes(url)
    except R.FetchError:
        return False
    if data[:8] != PNG_MAGIC:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return True


def download_logo(item):
    source, url = item
    dest = LOGO_OUT / f"{safe_folder(source)}.png"
    if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:8] == PNG_MAGIC:
        return source, True, "cached"
    if not url:
        return source, False, "no_url"
    try:
        data = R.fetch_bytes(url)
    except R.FetchError as exc:
        return source, False, str(exc)
    if data[:8] != PNG_MAGIC:
        return source, False, "not_png"
    LOGO_OUT.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return source, True, "downloaded"


def render_event(task):
    rec, overwrite = task
    card_id = rec["card_id"]
    fifa_id = rec.get("fifa_id")
    source = safe_folder(rec.get("source"))
    png_dir = PNG_OUT / source
    card_dir = CARD_OUT / source
    png_dir.mkdir(parents=True, exist_ok=True)
    card_dir.mkdir(parents=True, exist_ok=True)

    name = rec.get("player_file") or f"p{fifa_id}.png"
    player = png_dir / name
    png_ok = ensure_render(rec, player)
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

    logo = LOGO_OUT / f"{source}.png"
    return {
        "card_id": card_id,
        "fifa_id": fifa_id,
        "name": rec.get("name"),
        "rating": rec.get("rating"),
        "source": rec.get("source"),
        "event_id": C.background_code(rec.get("background_image")),
        "background_code": rec.get("background_code"),
        "player_png": str(player.relative_to(BASE_DIR)) if png_ok else "",
        "logo_png": str(logo.relative_to(BASE_DIR)) if logo.exists() else "",
        "card": str(out.relative_to(BASE_DIR)) if out.exists() else "",
        "status": status,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="FM19 event assets")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--only-source", type=str, default=None)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    records = load_program_cards()
    if args.only_source:
        wanted = {s.strip().upper() for s in args.only_source.split(",") if s.strip()}
        records = [r for r in records if str(r.get("source") or "").upper() in wanted]
    if args.limit:
        records = records[: args.limit]
    log(f"program cards: {len(records)}")

    G.prepare_assets(load_program_cards())
    LOGO_OUT.mkdir(parents=True, exist_ok=True)
    logos = {}
    for rec in records:
        source = rec.get("source")
        url = rec.get("program_image")
        if source and url:
            logos[source] = url
    log(f"program logos: {len(logos)}")
    with ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(download_logo, sorted(logos.items())))
    ok_logo = sum(1 for _, ok, _ in results if ok)
    log(f"logos ready: {ok_logo}/{len(logos)}")

    rows = []
    done = 0
    tasks = [(rec, args.overwrite) for rec in records]
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for row in ex.map(render_event, tasks, chunksize=32):
            rows.append(row)
            done += 1
            if done % 500 == 0 or done == len(tasks):
                log(f"  events {done}/{len(tasks)}")
    log(f"cards ok={sum(1 for r in rows if r['status'] in ('ok','exists'))} "
        f"failed={sum(1 for r in rows if r['status'] not in ('ok','exists'))}")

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
