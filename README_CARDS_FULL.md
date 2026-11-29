# Full cards — FIFA Mobile 19

Composited 256×256 cards, built from the original CDN assets with the original
card font. Nothing is a screenshot and nothing is upscaled from a smaller source.

## Layout

```
cards_full/
  Bronze/card_{fifa_id}.png
  Gold/card_{fifa_id}.png
  Gold_Rare/card_{fifa_id}.png
  Elite/card_{fifa_id}.png
  Master/card_{fifa_id}.png
  Program/card_{fifa_id}.png
```

The file is named after the FIFA id, not the card id, to match the FM18 repo and
to keep one file per player for the base set.

## Composition

| Layer | Source | Placement |
|---|---|---|
| background | `assets_cards/backgrounds/backgrounds_{code}.png` | full 256 |
| player | `players_png/{Rarity}/` | full 256, transparent |
| club / flag | `assets_cards/clubs/` | 40×40 at (49,118) |
| rating | Knul Medium 42px | (49,38), white with 1px black shadow |
| position | Knul Regular 18px | (51,88), uppercase |
| name | Knul Medium 20px | centred, top 66.5%, uppercase |

The name is compressed **horizontally only** when it is wider than 130px, which
is what RenderZ does with `transform: scaleX()`. Squeezing the height as well
makes the text look small and high, so the glyph height is preserved.

These constants are the FM18 ones. FM19 kept the same 256×256 card grid, and the
output was checked against a real card.

## Fonts

`fonts/Knul-Medium.ttf` and `fonts/Knul-Regular.ttf` are the originals, converted
from the WOFF that `fonts.frzdb.net` serves. The compositor refuses to run
without them rather than falling back to a system font.

## Manifest

`cards_full_manifest.csv` / `.json` — `card_id`, `fifa_id`, `name`, `rating`,
`position`, `rarity`, `background_code`, `dest`, `status`.

`status` is `ok`, `exists` (already built), `missing_background`,
`missing_player_png` or `error: ...`.

## Usage

```bash
python generate_full_cards_19.py --test          # 5 cards
python generate_full_cards_19.py --limit 50
python generate_full_cards_19.py --overwrite     # rebuild existing files
```

Backgrounds and club logos are downloaded on demand into `assets_cards/`, so the
first run needs the network and later runs do not.

## Rights

Backgrounds, crests, fonts and player images belong to EA and its licensors. See
[`NOTICE.md`](NOTICE.md).
