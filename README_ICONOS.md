# Icons — FIFA Mobile 19

`fifa_mobile_19_iconos.csv/.txt/.json` holds the **34 cards** whose RenderZ
payload has `source == ICONS`.

## What is different from FM18

FM18 had a hand-built `iconos_list.json` of 69 cards plus a curated
`icon_player_info.py` table with birth years, clubs and honours. FM19 publishes
neither. The icons DB therefore contains only what the card payload actually
provides: identity, rating, position, club, nation, tier, background code,
skill boost, `total_stats`, the six averages and all 32 attributes. Careers and
honours are omitted rather than invented.

## Tiers

| Folder | Background | Cards |
|---|---|---|
| `Icon` | `B3` | 14 |
| `Prime_Icon` | `B4` | 19 |
| `WC_Icon` | `B5` | 1 |

The mapping is inferred from the `B3`/`B4`/`B5` ladder. FM19 does not publish a
tier field, and this should be treated as a working classification, not a
published fact.

## Outputs

```
icons_logos/program_17_ICONS.png        single logo the CDN publishes
icons_png/{tier}/<cdn filename>         player renders
icons_cards/{tier}/card_{fifa_id}.png   composed 256x256 cards
icons_manifest.csv / .json
```

`program_17_ICONS.png` is the only icon logo that exists on the FM19 CDN —
`program_17_WCICON.png` and `program_17_PRIMEICONS.png` both 404, so all tiers
share the one logo.

Cards use the same layout and the original Knul font as the base and event
cards. `validate_iconos_fm19.py` checks the CSV/JSON agreement, the 32-attribute
count, the tier values, PNG signatures and 256×256 dimensions.

## Rights

Player images, logos, backgrounds, crests and fonts belong to EA and its
licensors. See [`NOTICE.md`](NOTICE.md).
