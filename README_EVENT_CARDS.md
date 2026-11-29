# Event card assets — FIFA Mobile 19

Composited 256×256 event cards and their source renders and logos.

## Layout

```
events_png/{SOURCE}/<cdn filename>            player render
events_logos/{SOURCE}.png                     program logo
events_cards/{SOURCE}/card_{fifa_id}.png      full card
events_manifest.csv / .json
```

`{SOURCE}` is the program code sanitised to a folder-safe name (`CHAMPLEAGUE`,
`TOTW`, `EUROPALEAGUE`, …). The render keeps its exact CDN filename so a card
with a `_NLV3` or `_TOTY` pose is not confused with the base pose.

## Composition

The layout is the same one used for base cards: background full 256, player full
256, club or flag 40×40 at (49,118), rating 42px Knul Medium at (49,38),
position 18px Knul Regular at (51,88), name 20px Knul Medium centred at 66.5%
with horizontal-only compression above 130px.

Backgrounds come from `assets_cards/backgrounds/` (129 files, all present), and
club/flag logos from `assets_cards/clubs/` (619 files, all present). Player
renders are copied from `players_png/Program/`, so there is no second download
for them. Program logos are downloaded once per source from `programs_19/`.

## Manifest

`card_id`, `fifa_id`, `name`, `rating`, `source`, `event_id`, `background_code`,
`player_png`, `logo_png`, `card`, `status`. `status` is `ok`, `exists`,
`missing_player_png`, `missing_background` or `error: ...`.

## Usage

```bash
python generate_events_assets_fm19.py --workers 8
python generate_events_assets_fm19.py --only-source TOTW
python generate_events_assets_fm19.py --overwrite
```

## Rights

Backgrounds, logos, crests, fonts and player images belong to EA and its
licensors. See [`NOTICE.md`](NOTICE.md).
