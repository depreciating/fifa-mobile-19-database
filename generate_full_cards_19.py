#!/usr/bin/env python3
"""
Compose full FM19 cards (256x256) from the original CDN assets.

Layout is the FM18 one, which FM19 kept: RenderZ's .player-card-fm18 box is the
same 256x256 grid, so the constants below are unchanged and verified against
composed output.

  background  full 256, from assets_cards/backgrounds/backgrounds_{code}.png
  player      full 256, from players_png/{Rarity}/
  club/flag   40x40 at (49,118)
  rating      42px Knul Medium, white with a 1px black shadow, at (49,38)
  position    18px Knul Regular at (51,88)
  name        20px Knul Medium, uppercase, centred, top 66.5%, compressed
              horizontally (never vertically) when wider than 130px

Output:
  cards_full/{Rarity}/card_{fifa_id}.png
  cards_full_manifest.csv / .json

Usage:
  python generate_full_cards_19.py --test
  python generate_full_cards_19.py --limit 50
  python generate_full_cards_19.py --only-ids 19020801,19158023
  python generate_full_cards_19.py --overwrite
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import fm19_config as C
import renderz_fm19 as R

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CACHE = DATA_DIR / "cache_fm19.jsonl"
ASSETS = BASE_DIR / "assets_cards"
BG_DIR = ASSETS / "backgrounds"
CLUB_DIR = ASSETS / "clubs"
PNG_DIR = BASE_DIR / "players_png"
CARDS_DIR = BASE_DIR / "cards_full"
FONT_MED = BASE_DIR / "fonts" / "Knul-Medium.ttf"
FONT_REG = BASE_DIR / "fonts" / "Knul-Regular.ttf"
MANIFEST_CSV = BASE_DIR / "cards_full_manifest.csv"
MANIFEST_JSON = BASE_DIR / "cards_full_manifest.json"

SIZE = 256
CLUB_X, CLUB_Y, CLUB_S = 49, 118, 40
RATING_X, RATING_Y, RATING_SIZE = 49, 38, 42
POS_X, POS_Y, POS_SIZE = 51, 88, 18
NAME_Y, NAME_SIZE, NAME_MAX_W = 170, 20, 130
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_SPECIAL = {"Ł": "L", "ł": "l", "Ø": "O", "ø": "o", "ß": "ss", "Æ": "AE", "æ": "ae",
            "Œ": "OE", "œ": "oe", "Ð": "D", "ð": "d", "Þ": "Th", "þ": "th", "Đ": "D", "đ": "d"}


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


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


def ensure_file(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 0 and dest.read_bytes()[:8] == PNG_MAGIC:
        return True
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


def prepare_assets(records: list) -> None:
    BG_DIR.mkdir(parents=True, exist_ok=True)
    CLUB_DIR.mkdir(parents=True, exist_ok=True)
    codes = sorted({r.get("background_code") for r in records if r.get("background_code")})
    missing_bg = 0
    for code in codes:
        url = C.CDN.format(kind=C.ASSET_DIRS["background"], filename=f"backgrounds_{code}.png")
        if not ensure_file(url, BG_DIR / f"backgrounds_{code}.png"):
            missing_bg += 1
    log(f"backgrounds: {len(codes)} wanted, {missing_bg} missing")

    logos = {}
    for r in records:
        url = r.get("club_image") or r.get("flag_image") or ""
        if not url:
            continue
        name = C.asset_filename(url)
        if not name:
            continue
        logos[name] = url
    missing_club = 0
    for name, url in logos.items():
        if not ensure_file(url, CLUB_DIR / name):
            missing_club += 1
    log(f"club/flag logos: {len(logos)} wanted, {missing_club} missing")


def find_player_png(rec: dict):
    folder = PNG_DIR / C.rarity_folder(rec.get("rarity"))
    fifa_id = rec.get("fifa_id")
    named = rec.get("player_file")
    if named and (folder / named).exists():
        return folder / named
    if folder.exists():
        for cand in folder.glob(f"p{fifa_id}*.png"):
            return cand
    for cand in PNG_DIR.rglob(f"p{fifa_id}*.png"):
        return cand
    return None


def club_png(rec: dict):
    for url in (rec.get("club_image"), rec.get("flag_image")):
        if not url:
            continue
        path = CLUB_DIR / C.asset_filename(url)
        if path.exists():
            return path
    return None


def compose(rec: dict, bg_path: Path, club_path, player_path, font_rating, font_name, font_pos) -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    bg = Image.open(bg_path).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS)
    canvas.alpha_composite(bg, (0, 0))
    if player_path is not None:
        player = Image.open(player_path).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS)
        canvas.alpha_composite(player, (0, 0))
    if club_path is not None:
        club = Image.open(club_path).convert("RGBA").resize((CLUB_S, CLUB_S), Image.LANCZOS)
        canvas.alpha_composite(club, (CLUB_X, CLUB_Y))

    draw = ImageDraw.Draw(canvas)
    rating = str(rec.get("rating") or "")
    draw.text((RATING_X, RATING_Y + 1), rating, font=font_rating, fill=(0, 0, 0, 255))
    draw.text((RATING_X, RATING_Y), rating, font=font_rating, fill=(255, 255, 255, 255))

    position = sanitize(rec.get("position") or "").upper()
    draw.text((POS_X, POS_Y), position, font=font_pos, fill=(255, 255, 255, 255))

    name = sanitize(rec.get("name") or "").upper()
    bbox = draw.textbbox((0, 0), name, font=font_name)
    width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
    centre_y = NAME_Y + (NAME_SIZE * 1.2) / 2
    if width > NAME_MAX_W:
        pad = 4
        tmp = Image.new("RGBA", (width + pad * 2, height + pad * 2), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((pad - bbox[0], pad - bbox[1]), name, font=font_name, fill=(255, 255, 255, 255))
        tmp = tmp.resize((NAME_MAX_W, height + pad * 2), Image.LANCZOS)
        canvas.alpha_composite(tmp, ((SIZE - NAME_MAX_W) // 2, int(round(centre_y - (height + pad * 2) / 2))))
    else:
        x = (SIZE - width) / 2 - bbox[0]
        y = centre_y - height / 2 - bbox[1]
        draw.text((x, y), name, font=font_name, fill=(255, 255, 255, 255))
    return canvas


_FONTS = None


def get_fonts():
    global _FONTS
    if _FONTS is None:
        _FONTS = (
            ImageFont.truetype(str(FONT_MED), RATING_SIZE),
            ImageFont.truetype(str(FONT_MED), NAME_SIZE),
            ImageFont.truetype(str(FONT_REG), POS_SIZE),
        )
    return _FONTS


def render_one(task):
    """Build one card in a worker process. Returns a manifest row."""
    rec, overwrite = task
    card_id = rec["card_id"]
    fifa_id = rec.get("fifa_id")
    folder = CARDS_DIR / C.rarity_folder(rec.get("rarity"))
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"card_{fifa_id}.png"
    if out.exists() and out.stat().st_size > 0 and not overwrite:
        return {"card_id": card_id, "fifa_id": fifa_id, "status": "exists",
                "dest": str(out.relative_to(BASE_DIR))}
    bg_path = BG_DIR / f"backgrounds_{rec.get('background_code')}.png"
    if not bg_path.exists():
        return {"card_id": card_id, "fifa_id": fifa_id,
                "status": "missing_background", "dest": ""}
    player_path = find_player_png(rec)
    if player_path is None:
        return {"card_id": card_id, "fifa_id": fifa_id,
                "status": "missing_player_png", "dest": ""}
    try:
        font_rating, font_name, font_pos = get_fonts()
        card = compose(rec, bg_path, club_png(rec), player_path,
                       font_rating, font_name, font_pos)
        card.save(out, "PNG")
        return {"card_id": card_id, "fifa_id": fifa_id, "status": "ok",
                "dest": str(out.relative_to(BASE_DIR)), "size_bytes": out.stat().st_size}
    except Exception as exc:
        return {"card_id": card_id, "fifa_id": fifa_id,
                "status": f"error: {exc}", "dest": ""}


def main() -> None:
    ap = argparse.ArgumentParser(description="Compose full FM19 cards")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--only-ids", type=str, default=None)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--workers", type=int, default=8, help="processes used to compose cards")
    args = ap.parse_args()

    if not FONT_MED.exists() or not FONT_REG.exists():
        log(f"missing Knul fonts in {FONT_MED.parent}")
        sys.exit(1)
    get_fonts()  # fail early if a font is missing or unreadable
    records = load_records()
    if args.only_ids:
        wanted = {t.strip() for t in args.only_ids.split(",") if t.strip()}
        records = [r for r in records if r["card_id"] in wanted or str(r.get("fifa_id")) in wanted]
    if args.test:
        args.limit = 5
    if args.limit:
        records = records[: args.limit]

    prepare_assets(load_records())
    CARDS_DIR.mkdir(exist_ok=True)

    tasks = [(rec, args.overwrite) for rec in records]
    rows = []
    done = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for row in ex.map(render_one, tasks, chunksize=32):
            rows.append(row)
            done += 1
            if done % 1000 == 0 or done == len(tasks):
                log(f"  cards {done}/{len(tasks)}")

    ok = sum(1 for r in rows if r["status"] == "ok")
    skipped = sum(1 for r in rows if r["status"] == "exists")
    failed = len(rows) - ok - skipped
    log(f"composed={ok} skipped={skipped} failed={failed}")

    full = []
    by_id = {r["card_id"]: r for r in rows}
    for rec in sorted(load_records(), key=lambda r: (-(r.get("rating") or 0), r["card_id"])):
        entry = by_id.get(rec["card_id"], {})
        full.append({
            "card_id": rec["card_id"],
            "fifa_id": rec.get("fifa_id"),
            "name": rec.get("name"),
            "rating": rec.get("rating"),
            "position": rec.get("position"),
            "rarity": rec.get("rarity"),
            "background_code": rec.get("background_code"),
            "dest": entry.get("dest", ""),
            "status": entry.get("status", "pending"),
        })
    with MANIFEST_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(full[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(full)
    MANIFEST_JSON.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(full),
        "ok": sum(1 for r in full if r["status"] in ("ok", "exists")),
        "cards": full,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"manifest: {MANIFEST_CSV.name} ok={sum(1 for r in full if r['status'] in ('ok', 'exists'))}/{len(full)}")


if __name__ == "__main__":
    main()
