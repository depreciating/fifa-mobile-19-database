# Event/program database — FIFA Mobile 19

`fifa_mobile_19_eventos.csv/.json/.txt` holds every card whose RenderZ payload
has a `source` value (CHAMPLEAGUE, TOTW, EUROPALEAGUE, ICONS, …).

## What is in it

- **2,788 program cards**, across **40 distinct sources**.
- Top sources: CHAMPLEAGUE 799, EUROPALEAGUE 579, TOTW 424, SCOUTING 253, FREEZE 125, STPATS 90, BOXINGDAY 53, TOTY_REGULAR 52, EASTER 50.
- Each row has the identity, rating, position, club, nation, source, event id,
  background code, real skill boost, `total_stats`, the six averages and all 32
  raw attributes.
- `program_image` is the CDN program logo when RenderZ publishes one.

## JSON shape

```
{"has_meta": {"metadata": {...}, "players": [...]}}
```

Metadata includes `total_cards`, `sources` (source → count), `counts_by_boost`
and the generated timestamp. This matches the FM18 event DB's top-level shape.

## Fields

| Field | Meaning |
|---|---|
| `source` | Program code from the card payload, e.g. `CHAMPLEAGUE` |
| `event_name` | Same as `source`; FM19 publishes no display name |
| `event_id` | Background code (`CL16R4`, `TOTSENG_S4`, …) |
| `background_code` | Raw background asset name, used to find the image |
| `rarity` | Always `Program` — these backgrounds encode a program, not a tier |
| `program_image` | `programs_19/program_17_<CODE>.png` when present |
| `player_file` | Exact CDN render filename, e.g. `p20801_NLV3.png` |

## Notes

- Program cards are not in `fifa_mobile_19_base.csv`; they are listed in
  `programs_excluded.csv` and here.
- 99 cards have `source is None` but carry a program-style background
  (`TH1`, `C1`–`C3`, `SS1`, `THM1`). They stay in the base DB and are not
  duplicated here.
- Stats are published engine values, unclamped. Nothing is generated or scaled.
- FM18's event DB generated 30 stats heuristically unless `--with-stats` was
  used. That layer is unnecessary here — the FM19 payload has the real numbers.
