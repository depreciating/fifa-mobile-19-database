"""FIFA Mobile 19 (Season 3) constants and helpers.

Every season-specific value lives here. Everything was read from live RenderZ
responses on 2026-11-29; the only inferred table is RARITY (see below).
"""

SEASON = 19
SEASON_NAME = "FIFA Mobile 19 (Season 3)"
SEASON_INTERNAL = "fm19"

BASE = "https://renderz.app"
PLAYER_PAGE = BASE + "/{season}/player/{card_id}"
PLAYER_DATA = BASE + "/{season}/player/{card_id}/__data.json"
CURRENT_PLAYER_DATA = BASE + "/player/{asset_id}/__data.json"
CURRENT_LIST = BASE + "/players/__data.json?season={season}&page={page}"

CDN = "https://cdn-p2.frzdb.net/fifamobile/images/{kind}/{filename}?v=848rffjv3we"

# FM19 card id = season prefix "19" + FIFA id zero padded to 6 digits.
# 20801 -> 19020801, 158023 -> 19158023, 235329 -> 19235329.
CARD_ID_PREFIX = "19"
CARD_ID_WIDTH = 6

ASSET_DIRS = {
    "player": "players_19",
    "background": "backgrounds_19",
    "club": "clubLogos_19",
    "league": "leagueLogos_19",
    "program": "programs_19",
}

PRIMARY = ["pace", "shooting", "passing", "agility", "defending", "physical"]

# FM19 ships 32 attributes. FM18 had 24: no balance, curve, jumping, penalties,
# vision, volleys or gk kicking, and it had one `tac` plus `com` that FM19 dropped.
STAT_MAP = {
    "acc": "acceleration",
    "agg": "aggression",
    "agi": "agility",
    "awr": "awareness",
    "bac": "ball_control",
    "bal": "balance",
    "cro": "crossing",
    "cur": "curve",
    "dri": "dribbling",
    "fin": "finishing",
    "frk": "free_kick",
    "gkd": "gk_diving",
    "gkk": "gk_kicking",
    "gkp": "gk_positioning",
    "han": "handling",
    "hea": "heading",
    "jmp": "jumping",
    "lpa": "long_passing",
    "lsa": "long_shot",
    "mrk": "marking",
    "pen": "penalties",
    "pos": "positioning",
    "rea": "reactions",
    "ref": "reflexes",
    "sho": "shot_power",
    "slt": "slide_tackle",
    "spa": "short_passing",
    "spd": "sprint_speed",
    "str": "strength",
    "stt": "standing_tackle",
    "vis": "vision",
    "vol": "volleys",
}
STAT_KEYS = list(STAT_MAP)
STAT_FIELDS = list(STAT_MAP.values())

GK_STATS = ["gk_diving", "gk_positioning", "handling", "reflexes", "gk_kicking"]

# FM19 reports boosts as one uppercase token. Observed live: AGILITY
# BALLCONTROL GKPOSITIONING HANDLING LONGSHOTS MARKING POSITIONING SHOOTING
# SPEED TACKLING VISION. The rest of the table is the FM18 boost vocabulary
# folded to the same shape; unknown tokens are kept verbatim by boost_name().
BOOST_MAP = {
    "AGILITY": "agility",
    "BALLCONTROL": "ball control",
    "COMPOSURE": "composed",
    "CROSSING": "crossing",
    "DRIBBLING": "dribbling",
    "FINISHING": "finishing",
    "GENERALIST": "generalist",
    "GKDIVING": "gk diving",
    "GKGENERALIST": "gk generalist",
    "GKPOSITIONING": "gk positioning",
    "HANDLING": "handling",
    "HEADING": "heading",
    "LONGPASSING": "long passing",
    "LONGSHOTS": "long shoots",
    "MARKING": "marking",
    "PACE": "pace",
    "PASSING": "passing",
    "PHYSICAL": "physical",
    "POSITIONING": "positioning",
    "REACTIONS": "reactions",
    "REFLEXES": "reflexes",
    "SETPIECES": "set pieces",
    "SHORTPASSING": "short passing",
    "SHOTPOWER": "shot power",
    "SHOOTING": "shooting",
    "SPEED": "speed",
    "STRENGTH": "strength",
    "TACKLING": "tackling",
    "VISION": "vision",
}

# All of B0..B4 were observed in base cards across the full crawl:
# B0 bronze (2,775), B1 silver (7,300), B2 gold (2,975), B3 gold rare (299),
# B4 elite (3). B5 appears only on 100 OVR program/ICON cards.
# A further 99 base cards carry program-style codes (TH1, THM1, C1..C3, SS1);
# those have no tier and are exported with an empty rarity.
RARITY = {
    "B0": "Bronze",
    "B1": "Silver",
    "B2": "Gold",
    "B3": "Gold Rare",
    "B4": "Elite",
    "B5": "Master",
}

# Seeds used by extract_fm19.py --seed. Well known FIFA ids, verified live.
SEED_FIFA_IDS = [
    20801, 158023, 167495, 190871, 212218, 235329,
    173731, 176580, 203376, 209331, 183277, 192985,
    201942, 200389, 189242, 211110,
]


def card_id(fifa_id) -> str:
    return f"{CARD_ID_PREFIX}{int(fifa_id):0{CARD_ID_WIDTH}d}"


def fifa_id(card_id) -> int:
    s = str(card_id)
    if s.startswith(CARD_ID_PREFIX) and len(s) == len(CARD_ID_PREFIX) + CARD_ID_WIDTH:
        return int(s[len(CARD_ID_PREFIX):])
    return int(s)


def is_card_id(value) -> bool:
    s = str(value)
    return (
        s.startswith(CARD_ID_PREFIX)
        and len(s) == len(CARD_ID_PREFIX) + CARD_ID_WIDTH
        and s.isdigit()
    )


def boost_name(code):
    """RenderZ boost token -> display name. Unknown tokens are returned lowercased."""
    if not code:
        return None
    key = "".join(ch for ch in str(code).upper() if ch.isalpha())
    return BOOST_MAP.get(key, str(code).lower())


def background_code(url) -> str:
    """backgrounds_19/backgrounds_B4.png?v=... -> B4"""
    if not url:
        return ""
    tail = url.rsplit("/", 1)[-1].split("?", 1)[0]
    if tail.startswith("backgrounds_"):
        tail = tail[len("backgrounds_"):]
    if tail.endswith(".png"):
        tail = tail[:-4]
    return tail


def asset_filename(url) -> str:
    """players_19/p20801_AS.png?v=... -> p20801_AS.png"""
    if not url:
        return ""
    return url.rsplit("/", 1)[-1].split("?", 1)[0]


def rarity_folder(rarity: str) -> str:
    return (rarity or "Unknown").replace(" ", "_")
