# Player renders — FIFA Mobile 19

Individual player images, one PNG per card, no card frame, crest or text.

## Layout

```
players_png/
  Bronze/      B0
  Silver/      B1   (not observed yet)
  Gold/        B2
  Gold_Rare/   B3
  Elite/       B4
  Master/      B5
  Program/     event and program cards
```

File name is the exact CDN name the card payload reports, so a base card is
`p20801_AS.png` and an event card can be `p20801_NLV3.png`. Do not build names
from the id alone — read `player_file` from `fifa_mobile_19_base.json` or from
`players_png_manifest.csv`.

## Source

```
https://cdn-p2.frzdb.net/fifamobile/images/players_19/{filename}?v=848rffjv3we
```

The payload already gives that URL, so no guessing is needed. Fallbacks
(`p{id}.png`, `_AS`, `_AS2`, `_AS3`) are tried only when the named file is gone.

## Manifests

`players_png_manifest.csv` / `.json` — one row per card: `card_id`, `fifa_id`,
`name`, `rating`, `position`, `rarity`, `filename`, `dest`, `size_bytes`,
`status`, `renderz_url`.

`status` is `ok` (downloaded), `cached` (already on disk and valid), `missing`
(not on the CDN) or `pending`.

## Notes

- A render can be shared by several cards of the same player; that is expected.
- Every file is checked for the PNG signature before being written, so a CDN
  error page never lands on disk as a `.png`.
- `data/cache_png_downloads_19.jsonl` makes the run resumable.

## Rights

Player images belong to EA and its licensors. See [`NOTICE.md`](NOTICE.md).
