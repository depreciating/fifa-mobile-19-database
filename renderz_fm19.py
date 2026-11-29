"""RenderZ transport for the FM19 archive.

The legacy season routes are SvelteKit pages, so every card is also served as a
devalue payload at `/{season}/player/{card_id}/__data.json`. That payload carries
the 32 raw attributes, avgStats, the boost token, totalStats and the CDN image
URLs, which is both more complete and more stable than scraping the HTML.

Used by every other script here.
"""
from __future__ import annotations

import gzip
import json
import random
import ssl
import time
import urllib.error
import urllib.request

import fm19_config as C
from devalue import unflatten

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0",
]

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE


class FetchError(RuntimeError):
    pass


def http_get(url: str, timeout: int = 30, retries: int = 3, backoff: float = 0.6) -> str:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": random.choice(UA_POOL),
                    "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body.decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise FetchError(f"HTTP {exc.code} {url}") from None
            last = exc
            if exc.code in (429, 503):
                time.sleep(backoff * (attempt + 1) * 3)
                continue
        except Exception as exc:  # network, timeout, TLS
            last = exc
        time.sleep(backoff * (attempt + 1) + random.random() * 0.3)
    raise FetchError(f"failed {url}: {last}")


def fetch_bytes(url: str, timeout: int = 30, retries: int = 3) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": random.choice(UA_POOL)})
            with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise FetchError(f"HTTP {exc.code} {url}") from None
            last = exc
        except Exception as exc:
            last = exc
        time.sleep(0.6 * (attempt + 1) + random.random() * 0.3)
    raise FetchError(f"failed {url}: {last}")


def _data_objects(payload: dict):
    for node in payload.get("nodes") or []:
        if isinstance(node, dict) and node.get("type") == "data" and isinstance(node.get("data"), list):
            obj = unflatten(node["data"])
            if isinstance(obj, dict):
                yield obj


def fetch_json(url: str) -> dict:
    text = http_get(url)
    if not text.lstrip().startswith("{"):
        raise FetchError(f"not json: {url}")
    return json.loads(text)


def fetch_data(url: str):
    """GET a __data.json route and follow SvelteKit's redirect, if any."""
    payload = fetch_json(url)
    if payload.get("type") == "redirect":
        target = payload.get("location") or ""
        if not target:
            return None
        payload = fetch_json(C.BASE + target + "/__data.json")
    return payload


def player_from(payload):
    for obj in _data_objects(payload or {}):
        player = obj.get("player")
        if isinstance(player, dict):
            return player
    return None


def fetch_player(card_id: str):
    """Return the raw `player` object, or None when the card does not exist."""
    url = C.PLAYER_DATA.format(season=C.SEASON, card_id=card_id)
    try:
        return player_from(fetch_data(url))
    except FetchError:
        return None


def fetch_current_player(asset_id):
    """Same, for the live game (no season prefix). Used to harvest FM19 ids."""
    try:
        return player_from(fetch_data(C.CURRENT_PLAYER_DATA.format(asset_id=asset_id)))
    except FetchError:
        return None


def fetch_season_meta() -> dict:
    payload = fetch_json(C.BASE + f"/{C.SEASON}/players/__data.json")
    for obj in _data_objects(payload):
        if "season" in obj:
            return obj
    return {}


def related_card_ids(player: dict, only_fm19: bool = True) -> list:
    """Other cards of the same player.

    `relatedCards` holds same-season cards. `otherSeasonRelatedCards` is keyed by
    season slug, so a card from any season exposes that player's FM19 ids.
    """
    ids = []

    def take(entry):
        if isinstance(entry, dict) and entry.get("assetId") is not None:
            ids.append(str(entry["assetId"]))

    for entry in player.get("relatedCards") or []:
        take(entry)

    buckets = player.get("otherSeasonRelatedCards") or {}
    if only_fm19:
        for entry in buckets.get(C.SEASON_INTERNAL) or []:
            take(entry)
        return [i for i in ids if C.is_card_id(i)]

    for bucket in buckets.values():
        for entry in bucket or []:
            take(entry)
    return ids


def current_season_page(page: int) -> dict:
    """Current-game player list page (24 per page). Used to discover FM19 ids."""
    url = C.CURRENT_LIST.format(season=C.SEASON, page=page)
    payload = fetch_json(url)
    for obj in _data_objects(payload):
        if "players" in obj:
            return obj
    return {}


def normalise_player(raw: dict, card_id: str) -> dict:
    """Flatten a RenderZ player object into a stable record."""
    images = raw.get("images") or {}
    bg_url = images.get("playerCardBackground") or ""
    code = C.background_code(bg_url)
    stats_raw = raw.get("stats") or {}
    stats = {}
    for key, name in C.STAT_MAP.items():
        value = stats_raw.get(key)
        stats[name] = int(value) if isinstance(value, (int, float)) else None
    avg = raw.get("avgStats") or {}
    primary = {}
    for idx, name in enumerate(C.PRIMARY, start=1):
        value = avg.get(f"avg{idx}")
        primary[name] = int(value) if isinstance(value, (int, float)) else None
    return {
        "card_id": str(card_id),
        "fifa_id": C.fifa_id(card_id),
        "rating": raw.get("rating"),
        "position": raw.get("position"),
        "name": raw.get("cardName"),
        "common_name": raw.get("commonName"),
        "first_name": raw.get("firstName"),
        "last_name": raw.get("lastName"),
        "club": raw.get("clubName"),
        "nation": raw.get("nationName"),
        "height": raw.get("height"),
        "weight": raw.get("weight"),
        "foot": raw.get("foot"),
        "weak_foot": raw.get("weakFootRating"),
        "work_rates": raw.get("workRates"),
        "traits": raw.get("traits"),
        "source": raw.get("source"),
        "is_base": raw.get("source") in (None, "", "BASE"),
        "skill_boost_code": raw.get("skillBoost"),
        "skill_boost": C.boost_name(raw.get("skillBoost")),
        "total_stats": raw.get("totalStats"),
        "background_code": code,
        # Base cards use the B0..B5 ladder. Event cards use program-specific
        # backgrounds (CL16R4, TOTSENG_S4, GEGG5...), so they get "Program".
        "rarity": C.RARITY.get(code, "") if raw.get("source") in (None, "", "BASE") else "Program",
        "primary": primary,
        "stats": stats,
        "player_image": images.get("playerCardImage") or "",
        "background_image": bg_url,
        "club_image": images.get("clubImage") or "",
        "flag_image": images.get("flagImage") or "",
        "league_image": images.get("leagueImage") or "",
        "program_image": images.get("programImage") or "",
        "chemistry_program_image": images.get("chemistryProgramImage") or "",
        "player_file": C.asset_filename(images.get("playerCardImage")),
        "related_cards": related_card_ids(raw),
        "renderz_url": C.PLAYER_PAGE.format(season=C.SEASON, card_id=card_id),
    }
