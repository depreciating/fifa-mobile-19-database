# FIFA Mobile 19 — Database, Cards & Assets (Season 3)

**Port of** [`fifa-mobile-18-database`](../fifa-mobile-18-database) to FIFA Mobile 19.
Same layout, same conventions, same output shapes. Everything season-specific was
re-derived from live RenderZ responses, not copied blindly.

> [!NOTE]
> Independent, unofficial community project. Not affiliated with or endorsed by
> Electronic Arts, EA SPORTS, FIFA or RenderZ. See [`NOTICE.md`](NOTICE.md).

## What changed from the FM18 version

| | FM18 | FM19 |
|---|---|---|
| Route | `/18/player/{id}` | `/19/player/{19XXXXXX}` |
| Card id | plain FIFA id (`20801`) | `19` + FIFA id padded to 6 (`19020801`) |
| Attributes | 24 | **32** |
| Dropped | — | `tac` (tackling), `com` (composure) |
| Added | — | balance, curve, jumping, penalties, vision, volleys, gk kicking, split slide/standing tackle |
| Skill boost | slug (`skill_boost_code`) | one uppercase token (`BALLCONTROL`, `GKPOSITIONING`) |
| Rarity | `BR0 SR1 GR2 ER3 MR4` | `B0..B5` for base cards; program-specific codes for events (`CL16R4`, `TOTSENG_S4`, `GEGG5`) |
| Asset folders | `players_18/`, `backgrounds_18/`, `clubLogos_18/` | `players_19/`, `backgrounds_19/`, `clubLogos_19/` |
| Player list | SoFIFA roster + `/18/players` | **not published** — see *Roster* below |

The FM19 port is simpler in one respect: the card payload
(`/19/player/{id}/__data.json`) carries stats, boost, rarity background and every
CDN image URL, so no HTML regex is needed anywhere.

## Roster

There is no FM19 list endpoint. RenderZ gates it:

```
GET /19/players/__data.json
{"players": [], "listPage": 1, "pageSize": 24, "hasMore": false, "legacySeason": true}
```

`?page=1`, `?page=2`, `?search=…`, `?season=fm19`, `?season=19`, `?seasonId=19`,
`?legacy=1` and `?legacy=true` all return that same empty page or the live game's
list (Essien, 124 OVR). Individual FM19 card pages still work, so the rows exist
in their database — only the index is switched off. `/19/programs` ignores the
season entirely and returns current-season 27 programs.

SoFIFA, which is where the FM18 repo got its ids, permits crawling
(`robots.txt` says `Allow: /`) but sits behind a Cloudflare managed challenge.
`urllib` and `curl` both get `403 Just a moment...`, and a text proxy gets the
same. That is a JS challenge, not a policy decision, so it is not something to
work around from a script.

Ids therefore come from lists that already exist, all mapping onto FM19 by
prefixing `19`:

| Input | Source | Ids |
|---|---|---|
| base CSV | `fifa-mobile-18-database/fifa_mobile_18_base.csv` | 13,885 |
| FIFA 19 roster | mirror: `ansegura7/DataScience_FIFA19Data` (18,207 rows) | 7,089 |
| cached SoFIFA list | FM18 repo `data/cache_sofifa_list.json` (17,933) | 4,048 |
| cached program ids | FM18 repo `data/cache_renderz.jsonl` | 6,571 |
| `data/seed_fm19_all.txt` | union of the above | **28,906** |

The four per-source seed lists were merged into `seed_fm19_all.txt` and removed
after the crawl; that union is the only seed kept. The mirror was checked against
known ids before use: 20801 (Ronaldo) and 158023 (Messi) are both present.

`--from-current N` remains the only way to find players who debuted after
FIFA 19 and never appeared in an earlier list: it walks the live game and reads
each player's `otherSeasonRelatedCards.fm19`.

`data/roster_fm19.txt` records every id seen so far and is read automatically on
the next run.

The archive is incomplete. Ids that 404 are recorded in `missing_in_renderz.csv`
instead of being silently dropped.


## Files

| File | Purpose |
|---|---|
| `fm19_config.py` | Season constants: ids, 32-attribute map, boost table, rarity, asset folders |
| `devalue.py` | devalue payload unflattener (same as the FM18 repo) |
| `renderz_fm19.py` | Transport: HTTP, redirects, player fetch, normalisation |
| `extract_fm19.py` | Roster → fetch → `fifa_mobile_19_base.*`, `programs_excluded.csv` |
| `fetch_mobile_stats_19.py` | Re-read stats for cached cards, `--apply` to write back |
| `download_player_png_19.py` | Player renders → `players_png/{Rarity}/` |
| `generate_full_cards_19.py` | 256×256 composited cards → `cards_full/{Rarity}/` |
| `validate_fm19.py` | Consistency checks for the base DB and assets |
| `extract_eventos_fm19.py` | Program cards → `fifa_mobile_19_eventos.*` |
| `generate_events_assets_fm19.py` | `events_png/`, `events_logos/`, `events_cards/` |
| `generate_iconos_fm19.py` | ICONS cards → `fifa_mobile_19_iconos.*` |
| `generate_iconos_assets_fm19.py` | `icons_png/`, `icons_logos/`, `icons_cards/` |
| `validate_iconos_fm19.py` | Consistency checks for the events and icons sections |
| `data/` | `cache_fm19.jsonl`, `roster_fm19.txt`, `progress_fm19.json`, `seed_fm19_all.txt` |
| `players_png/` | Individual player renders, one folder per rarity |
| `cards_full/` | Composited cards, `card_{fifa_id}.png` |
| `events_png/`, `events_logos/`, `events_cards/` | Program renders, logos and cards by source |
| `icons_png/`, `icons_logos/`, `icons_cards/` | Icon renders, logo and cards by tier |
| `assets_cards/backgrounds/` | `backgrounds_{code}.png`, downloaded from the CDN |
| `assets_cards/clubs/` | Club and national-flag logos used in the cards |
| `fonts/` | Knul-Medium / Knul-Regular (the original card font) |

Docs: `README.md`, `README_JSON.md`, `README_PNG.md`, `README_CARDS_FULL.md`,
`README_EVENTOS.md`, `README_EVENT_CARDS.md`, `README_ICONOS.md`, `NOTICE.md`.

## Usage

```bash
python extract_fm19.py --test --expand          # 6 seeds, ~10 s
python extract_fm19.py --ids-file data/seed_fm19_all.txt --workers 24
python extract_fm19.py --from-current 500 --expand --workers 8
python extract_fm19.py --export-only            # rebuild the files from cache

python download_player_png_19.py                # renders for every cached card
python generate_full_cards_19.py                # compose the cards

python extract_eventos_fm19.py                  # program-card database
python generate_events_assets_fm19.py           # events_png / logos / cards
python generate_iconos_fm19.py                  # icon-card database
python generate_iconos_assets_fm19.py           # icons_png / logo / cards

python validate_iconos_fm19.py                  # events + icons
python validate_fm19.py                         # base DB + assets
```

## Outputs

- `fifa_mobile_19_base.csv` — 57 columns, `;` delimited. Base cards only.
- `fifa_mobile_19_base.txt` — readable table, pure ASCII.
- `fifa_mobile_19_base.json` — metadata + schema + players, nested stats.
- `programs_excluded.csv` — event/program cards, kept out of the base DB.
- `fifa_mobile_19_eventos.*` — the 2,788 program cards, grouped into 40 sources.
- `fifa_mobile_19_iconos.*` — the 34 ICONS cards.
- `missing_in_renderz.csv` — ids that do not resolve.
- `*_manifest.csv/.json` — player renders, full cards, events and icons.

## Rarity

`B0` bronze (2,775), `B1` silver (7,300), `B2` gold (2,975), `B3` gold rare (299)
and `B4` elite (3) were all observed in the full crawl. `B5` appears on 100 OVR
program/ICON cards. Rarity is always derived from the background asset name,
never from OVR. Event cards are labelled `Program` because their backgrounds
encode the program, not a tier. 99 base cards carry program-style codes
(`TH1`, `THM1`, `C1`..`C3`, `SS1`) and are exported with an empty rarity.

## Stat range

FM19 engine values are not capped at 99 and are stored exactly as published.
Nothing is clamped, scaled or generated — if a card has no value, the field is
empty rather than invented. This is the main difference from the FM18 repo,
which fills gaps with a positional template.

## Rights

Names, images, crests, backgrounds, fonts and the database itself belong to their
respective owners. Attribution is not a licence. Read [`NOTICE.md`](NOTICE.md)
before republishing anything.
