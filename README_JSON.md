# JSON structure — FIFA Mobile 19 base cards

`fifa_mobile_19_base.json` holds the metadata, a field dictionary and the player
array. The CSV is a flat projection of the same data.

## Top level

```json
{
  "_readme": "...",
  "metadata": { "total_cards": 8, "counts_by_rarity": {}, "counts_by_position": {}, "counts_by_boost": {} },
  "schema": { "card_id": "...", "stats.detailed": "..." },
  "players": [ ... ]
}
```

## One player

```json
{
  "card_id": "19020801",
  "fifa_id": 20801,
  "name": { "short": "C. Ronaldo", "full": "C. Ronaldo dos Santos Aveiro", "short_original": "C. Ronaldo" },
  "card": {
    "ovr": 92,
    "position": "ST",
    "club": "Juventus",
    "club_original": "Juventus",
    "nation": "Portugal",
    "background_code": "B4",
    "rarity": "Elite",
    "season": "FIFA Mobile 19 (Season 3)"
  },
  "skill_boost": "finishing",
  "total_stats": 2140,
  "physical": { "height": "6'2\" (187 cm)", "weight": "83 kg", "foot": "Right", "weak_foot": "(4) ★★★★" },
  "stats": {
    "primary": { "pace": 90, "shooting": 93, "passing": 80, "agility": 88, "defending": 36, "physical": 78 },
    "detailed": { "acceleration": 89, "aggression": 63, "...": "32 keys" }
  },
  "links": { "renderz": "https://renderz.app/19/player/19020801" }
}
```

## Fields

| Field | Meaning |
|---|---|
| `card_id` | 8 digits: `19` + FIFA id padded to 6 |
| `fifa_id` | FIFA player id, the join key across seasons |
| `name.short` | ASCII, safe for CSV/Excel |
| `name.short_original` | UTF-8 as published |
| `card.ovr` | FM19 rating, not capped at 99 |
| `card.background_code` | `B0`..`B5` for base cards, program code for events |
| `card.rarity` | mapped from the background code, or `Program` |
| `skill_boost` | display name of the engine token (`BALLCONTROL` → `ball control`) |
| `total_stats` | engine `totalStats` |
| `physical.height` / `weight` / `weak_foot` | RenderZ publishes these as display strings in FM19, kept verbatim |
| `stats.primary` | `avgStats.avg1..avg6`, in the game's order |
| `stats.detailed` | the 32 raw attributes |

## The 32 attributes

`acceleration aggression agility awareness ball_control balance crossing curve
dribbling finishing free_kick gk_diving gk_kicking gk_positioning handling
heading jumping long_passing long_shot marking penalties positioning reactions
reflexes shot_power slide_tackle short_passing sprint_speed strength
standing_tackle vision volleys`

FM18 had 24. It had no balance, curve, jumping, penalties, vision, volleys or gk
kicking, and it had a single `tackling` plus `composure` that FM19 removed. The
split tackles are `slide_tackle` and `standing_tackle`.

## Reading it

```python
import json
data = json.load(open("fifa_mobile_19_base.json", encoding="utf-8"))
print(data["metadata"]["total_cards"])
ronaldo = next(p for p in data["players"] if p["fifa_id"] == 20801)
print(ronaldo["stats"]["detailed"]["finishing"])
```

## CSV notes

- Delimiter is `;`. `weak_foot` and `height` contain quotes and commas, so parse
  with a real CSV reader, not `split(";")`.
- The six averages are prefixed `p_` (`p_pace` … `p_physical`) because the
  detailed block also contains `agility`. Without the prefix the two columns
  collide and the average is overwritten.
- Empty means "not published", never zero.
