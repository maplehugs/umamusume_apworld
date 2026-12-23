"""Team Trials: authoritative, persisted five-race matches.

Capture-backed protocol and known approximation boundaries are documented in
 docs/TEAM_TRIALS_IMPLEMENTATION.md and TEAM_TRIALS_RESEARCH_2026-10-04.md.
"""

from __future__ import annotations

import copy
import math
from fractions import Fraction
import secrets
import functools
import logging
import random
from datetime import datetime, timedelta, timezone
from datetime import time as _dt_time

log = logging.getLogger("uma-server")

from .. import archipelago, config, region
from .. import master_data
from .. import patch
from .. import rating_formula
from .. import state as state_store
from ..simulation import race_simulator
from . import (bond, practice_race, presents, registry, single_mode_team, stamina,
               trained_chara)
from ..result_codes import ResultCode, refuse

TEAM_STADIUM_STATE_KEY = "team_stadium_state"
_VALID_DISTANCE_TYPES = range(1, 6)
_VALID_MEMBER_IDS = range(1, 4)
_VALID_RUNNING_STYLES = range(1, 6)
_STATS = ("speed", "stamina", "power", "guts", "wiz")


def _ok(data: dict) -> dict:
    return {"response_code": 1,
            "data_headers": {"result_code": 1, "notifications": {}}, "data": data}


def _refuse(code: int = ResultCode.PARAM_ERROR) -> dict:
    return refuse(code)


def _team_stadium_state(full_state: dict) -> dict:
    old = full_state.get(TEAM_STADIUM_STATE_KEY)
    st = {
        "team_data_array": [],
        "team_class": 1, "best_team_class": 1,
        "best_point": 0,
        "team_evaluation_point": 0,
        "evaluation_peak": 0,
        "rank": 0,
        "granted_rank": 0,   # highest team_stadium_rank.id already rewarded --
                             # id 0 exists below every real row (min id is 1),
                             # so nothing reads as pre-granted on a fresh account
        "consecutive_win_count": 0,
        "current_match": None,   # in-progress match: opponent + frame orders +
                                  # round results, cleared by all_race_end
    }
    if isinstance(old, dict):
        # tutorial/team_edit creates this block with the line-up alone, and
        # team_stadium/index then raised KeyError 'team_class' (reproduced).
        for key, value in st.items():
            old.setdefault(key, value)
        return old
    full_state[TEAM_STADIUM_STATE_KEY] = st
    return st


def _rank_for(evaluation_point: int):
    """Highest team_stadium_rank row this evaluation point reaches, or None
    below every tier's team_min_value (real rows start at 1). This is the
    roster-strength tier (team_evaluation_point / evaluation_peak) -- NOT
    the weekly TT score (best_point), a completely different number on the
    real client (user-corrected 2026-08-25)."""
    return master_data.query_one(
        "SELECT * FROM team_stadium_rank WHERE team_min_value <= ? "
        "ORDER BY team_min_value DESC LIMIT 1", (evaluation_point,))


@functools.lru_cache(maxsize=1)
def _rank_table_ceiling() -> int:
    """Largest evaluation point the team_stadium_rank table has a band for
    (the top row's team_max_value -- 99,999,999 on the shipped master.mdb)."""
    row = master_data.query_one("SELECT MAX(team_max_value) AS m FROM team_stadium_rank")
    return int(row["m"]) if row and row["m"] else 0


def rank_display_point(st: dict) -> int:
    """The number load/index must put in user_info.best_team_evaluation_point.

    Two things this gets right that feeding it best_point straight did not:

    1. It is the ROSTER-STRENGTH peak (evaluation_peak), not the weekly Team
       Trial score (best_point) -- see _team_stadium_state for why those are
       two unrelated numbers. Only the former has a team_stadium_rank band.

    2. It is CLAMPED to the rank table's top band. TeamStadiumUtil.GetTeamRank
       (dump.cs 565066) resolves a point to a rank by scanning
       team_stadium_rank for a row with team_min_value <= point <=
       team_max_value -- a point ABOVE the last row's team_max_value matches
       nothing and comes back as TeamRank 0, i.e. BELOW rank 1. That is what
       relocked "Daily Program" (need_team_rank_play_daily_race = 2 = Team
       Rank E, PartsHomeDailyProgramButton.IsLockContentDailyProgram) on an
       account whose roster is strong enough to sit at the top of the ladder:
       225,193,828 > 99,999,999, so the client read it as no rank at all.
       _rank_for's own server-side lookup never hit this because it filters on
       team_min_value alone."""
    ceiling = _rank_table_ceiling()
    peak = int(st.get("evaluation_peak") or 0)
    return min(peak, ceiling) if ceiling else peak


def _grant_rank_rewards(full_state: dict, st: dict) -> list:
    """MAIL every team_stadium_rank tier newly reached by evaluation_peak (the
    roster-strength peak, NOT the weekly best_point score) to the present box.

    CHANGED 2026-09-03 (user request). This REVERSES the 2026-08-19 correction
    that credited these directly -- that note was about the Team Trials WIN
    boxes, which still pay out directly; only this roster-strength tier payout
    moves to mail.

    Returns the crossed tiers as `reward_info_array` entries anyway: that
    array is what drives the client's rank-up reward (carrot) animation, and
    the real game both animates them AND delivers them to the present box
    (user-confirmed 2026-09-26). Returning [] here silently killed the
    animation.

    NB presents.send (not admin_send): the callers own full_state and save it."""
    granted = st.get("granted_rank") or 0
    best_row = _rank_for(st.get("evaluation_peak") or 0)
    target = best_row["id"] if best_row else 0
    if target <= granted:
        return []
    rewards = []
    for row in master_data.query(
            "SELECT * FROM team_stadium_rank WHERE id > ? AND id <= ? ORDER BY id",
            (granted, target)):
        cat, iid, num = row["item_category"] or 0, row["item_id"] or 0, row["item_num"] or 0
        if not num:
            continue
        # "Reward for your Team Trials Class." -- param-less, as captured
        presents.send(full_state, cat, iid, num, message_id=44)
        rewards.append({"item_type": cat, "item_id": iid, "item_num": num})
    st["granted_rank"] = target
    return rewards


_BOX_GOLD, _BOX_RED = 1, 2

_WIN_BOX_GOLD_CHANCE = 0.15
_WIN_BOX_CONTENTS = {
    _BOX_RED: [(30, 110, 300)],
    _BOX_GOLD: [(30, 110, 500)],
}


def _credit(full_state: dict, category: int, item_id: int, num: int) -> None:
    """Carats go to the wallet, everything else to the item list."""
    if not num:
        return
    if category == 90:
        wallet = full_state.get("coin_info_state")
        if not isinstance(wallet, dict):
            wallet = {"fcoin": 0, "coin": 0}
            full_state["coin_info_state"] = wallet
        wallet["fcoin"] = (wallet.get("fcoin") or 0) + num
        return
    items = full_state.setdefault("item_list_state", [])
    entry = next((i for i in items if i.get("item_id") == item_id), None)
    if entry:
        entry["number"] = (entry.get("number") or 0) + num
    else:
        items.append({"item_id": item_id, "number": num})


def _roll_win_boxes(rounds: list, rng: random.Random, guaranteed=False) -> list:
    """Persist probabilistic boxes at start; guarantees apply only to wins."""
    boxes = []
    for r in rounds:
        if r.get("win_type") != 1:
            continue
        if not guaranteed and rng.random() >= float(config.get("team_trials_win_box_chance", 0.35)):
            continue
        color = _BOX_GOLD if rng.random() < _WIN_BOX_GOLD_CHANCE else _BOX_RED
        boxes.append({"round": r["round"], "box_color_type": color})
    return boxes


def _open_win_boxes(full_state: dict, boxes: list, team_class: int) -> list:
    """Credit each box and return its TeamStadiumWinningRewardContent rows."""
    contents = []
    scale = max(1, team_class)
    for box in boxes:
        for category, item_id, base in _WIN_BOX_CONTENTS[box["box_color_type"]]:
            num = base
            _credit(full_state, category, item_id, num)
            contents.append({"round": box["round"], "item_category": category,
                             "item_id": item_id, "item_num": num,
                             "box_color_type": box["box_color_type"]})
    return contents


def _class_change_rewards(full_state: dict, new_class: int, class_reward_type: int) -> list:
    """Master class rewards, credited once during weekly settlement."""
    row = master_data.query_one(
        "SELECT * FROM team_stadium_class_reward WHERE team_class=? AND class_reward_type=? LIMIT 1",
        (new_class, class_reward_type))
    if row is None:
        return []
    out = []
    for n in range(1, 6):
        category = row[f"item_category_{n}"]
        item_id = row[f"item_id_{n}"]
        num = row[f"item_num_{n}"]
        if not num:
            continue
        _credit(full_state, category, item_id, num)
        # box_color_type stays a real RewardBoxColorType -- Gold for a
        # promotion, Red for a relegation consolation.
        out.append({"round": 0, "item_category": category, "item_id": item_id,
                    "item_num": num,
                    "box_color_type": _BOX_GOLD if class_reward_type != 4 else _BOX_RED})
    return out


def _parse_hms(value: str) -> _dt_time:
    h, m, s = (int(x) for x in value.split(":"))
    return _dt_time(h, m, s)


def _schedule_now():
    # Fixed offsets, not ZoneInfo: Windows Python has no time zone database
    # without the tzdata package. Global schedule values are UTC, JP values JST.
    tz = timezone(timedelta(hours=9)) if region.PROCESS_REGION == "jp" else timezone.utc
    return datetime.fromtimestamp(patch._servertime(), tz)


def _current_term_state() -> int:
    """Always open (1): Archipelago saves race any time, so the weekly interval
    and ranking-calc windows (2, 3) never lock Team Trials. Weeks still roll over
    by _term_id."""
    return 1


def _term_id() -> int:
    now = _schedule_now()
    row = master_data.query_one("SELECT * FROM team_stadium LIMIT 1")
    weekday = (int(row["race_start_date"]) + 5) % 7 if row else 0
    t = _parse_hms(row["race_start_time"]) if row else _dt_time(0)
    start = (now - timedelta(days=(now.weekday() - weekday) % 7)).replace(
        hour=t.hour, minute=t.minute, second=t.second, microsecond=0)
    if now < start:
        start -= timedelta(days=7)
    return int(start.strftime("%Y%m%d"))


def _leaderboard(viewer_id, st, *, all_classes=False, term=None):
    term = st.get("term_id", _term_id()) if term is None else term
    states = state_store.all_states_for_key(TEAM_STADIUM_STATE_KEY)
    states[str(viewer_id)] = st
    entries = []
    for oid, other in states.items():
        if not isinstance(other, dict):
            continue
        snapshot = other if other.get("term_id", _term_id()) == term else other.get("weekly_history", {}).get(str(term))
        if not snapshot or not snapshot.get("best_point"):
            continue
        if not all_classes and snapshot.get("team_class", 1) != st.get("team_class", 1):
            continue
        entries.append({"term_id": term, "viewer_id": int(oid),
                        "team_class": snapshot.get("team_class", 1), "best_point": snapshot["best_point"]})
    entries.sort(key=lambda e: (-e["best_point"], e["viewer_id"]))
    previous, rank = None, 0
    for i, entry in enumerate(entries, 1):
        if entry["best_point"] != previous:
            rank, previous = i, entry["best_point"]
        entry["rank"] = rank
    return entries


def _ranking_entry(viewer_id, st):
    return next((e for e in _leaderboard(viewer_id, st) if str(e["viewer_id"]) == str(viewer_id)),
                {"term_id": st.get("term_id", _term_id()), "viewer_id": int(viewer_id),
                 "team_class": st.get("team_class", 1), "best_point": st.get("best_point", 0), "rank": 0})


def _border_line(viewer_id, st):
    entries = _leaderboard(viewer_id, st)
    row = _team_class_row(st.get("team_class", 1))
    n = len(entries)
    # Local settlement policy: ceil promotion count, floor demotion count,
    # equal scores share rank. Live tie/minimum-population rules are unknown.
    up = math.ceil(n * row["class_up_range"] / 100) if row else 0
    down = math.floor(n * row["class_down_range"] / 100) if row else 0
    keep = n - down
    def point(rank):
        return entries[rank - 1]["best_point"] if 0 < rank <= n else 0
    return {"promotion_rank": up, "demotion_rank": keep + 1 if down else 0,
            "keep_rank": keep, "promotion_point": point(up),
            "demotion_point": point(keep + 1) if down else 0, "keep_point": point(keep)}


def _ensure_week(viewer_id, full_state, st):
    current = _term_id()
    if "term_id" not in st:
        # Existing unscoped best scores migrate into the first tracked term.
        st["term_id"] = current
        return []
    if st["term_id"] == current or (st.get("current_match") or {}).get("rounds"):
        return []
    old_class = st.get("team_class", 1)
    rank = _ranking_entry(viewer_id, st)["rank"]
    border = _border_line(viewer_id, st)
    st.setdefault("weekly_history", {})[str(st["term_id"])] = {
        "best_point": st.get("best_point", 0), "team_class": old_class}
    rewards = []
    if rank:
        new_class = old_class
        if border["promotion_rank"] and rank <= border["promotion_rank"]:
            new_class = min(6, old_class + 1)
        elif border["demotion_rank"] and rank >= border["demotion_rank"]:
            new_class = max(1, old_class - 1)
        reason = (1 if new_class > st.get("best_team_class", 1) else 2) if new_class > old_class else (4 if new_class < old_class else 3)
        rewards = [{"item_type": r["item_category"], "item_id": r["item_id"], "item_num": r["item_num"]}
                   for r in _class_change_rewards(full_state, new_class, reason)]
        st["team_class"] = new_class
        st["best_team_class"] = max(st.get("best_team_class", 1), new_class)
    st["term_id"], st["best_point"] = current, 0
    st["current_match"] = None
    st["team_class_change_state"] = 1 if st["team_class"] != old_class else 0
    st.setdefault("pending_weekly_rewards", []).extend(rewards)
    return []


def _consume_start_items(full_state, item_ids):
    from . import shop
    if not isinstance(item_ids or [], list):
        return None
    ids = item_ids or []
    if any(type(i) is not int for i in ids) or len(ids) != len(set(ids)):
        return None
    # Only measured race effect 116 and RP recovery are enabled. Unsupported
    # effects are rejected before any charge, rather than silently consumed.
    for item in ids:
        row = master_data.query_one("SELECT item_category FROM item_data WHERE id=?", (item,))
        if not row or (item != 116 and row["item_category"] != 21) or shop.item_count(full_state, item) < 1:
            return None
    used = stamina.consume_recovery_items(full_state, [i for i in ids if i != 116])
    if 116 in ids:
        shop.add_item(full_state, 116, -1)
        used.append(116)
    return used


def _fill_race_npcs(horses, team_ids, ris, rng):
    """Master NPC templates rescaled against this field (local approximation)."""
    pool = _race_npc_pool()
    if not pool:
        raise RuntimeError("No NPC templates for Team Trials")
    remaining = sorted(set(range(1, 13)) - {ri["frame_order"] for ri in ris})
    target = sum(sum(h.get(k, 0) for k in _STATS) for h in horses) / len(horses) if horses else 2250
    factor = float(config.get("team_trials_npc_strength", 0.85))
    for gate in remaining:
        row = dict(rng.choice(pool))
        raw = sum(row[k] for k in ("speed", "stamina", "pow", "guts", "wiz"))
        scale = target * factor / max(raw, 1)
        chara = dict(row)
        for key in _STATS:
            chara[key] = max(1, int(row["pow" if key == "power" else key] * scale))
        chara["pow"] = chara["power"]
        # A field NPC has its own id (official: small, unique per horse, the
        # same in race_horse_data and chara_result_array) -- never 0 for all.
        npc_id = 20 + gate
        chara.update({"trained_chara_id": npc_id, "viewer_id": 0, "team_id": 0, "team_member_id": 0,
                      "running_style": rng.randint(1, 4), "motivation": rng.randint(1, 5),
                      "skill_array": single_mode_team._npc_skills(row)})
        horses.append(chara)
        team_ids.append(0)
        ris.append({"viewer_id": 0, "member_id": 0, "trained_chara_id": npc_id,
                    "running_style": chara["running_style"], "motivation": chara["motivation"],
                    "frame_order": gate})


_PROPER_TYPE_DISTANCE = 1
_PROPER_TYPE_GROUND = 2
_PROPER_TYPE_STYLE = 3

_DISTANCE_TYPE_COLUMN = {
    1: "proper_distance_short", 2: "proper_distance_mile",
    3: "proper_distance_middle", 4: "proper_distance_long",
    # Dirt (5) has no distance-aptitude column of its own in chara_info --
    # Captured Dirt courses are mile-distance races.
    5: "proper_distance_mile",
}
_STYLE_COLUMN = {
    1: "proper_running_style_nige", 2: "proper_running_style_senko",
    3: "proper_running_style_sashi", 4: "proper_running_style_oikomi",
    5: "proper_running_style_oikomi",   # Oonige shares Oikomi's aptitude column
}
_GROUND_COLUMN = {
    1: "proper_ground_turf", 2: "proper_ground_turf", 3: "proper_ground_turf",
    4: "proper_ground_turf", 5: "proper_ground_dirt",
}


@functools.lru_cache(maxsize=None)
def _evaluation_rate(proper_type: int, proper_rank: int) -> Fraction:
    row = master_data.query_one(
        "SELECT rate FROM team_stadium_evaluation_rate WHERE proper_type=? AND proper_rank=?",
        (proper_type, max(1, min(8, proper_rank or 1))))
    return Fraction(row["rate"], 10000) if row else Fraction(1)


def _slot_evaluation_point(chara: dict, distance_type: int, running_style: int) -> int:
    """Stored career rating times aptitude rates, truncated once per slot.

    This reproduces all six captured opponent evaluations exactly. The stored
    rating is server-owned; a missing rating uses the existing rating formula.
    """
    stats = [chara.get(s, 0) or 0 for s in ("speed", "stamina", "power", "wiz", "guts")]
    base = chara.get("rank_score") or (rating_formula.get_rating(stats) + rating_formula.get_skill_score(chara.get("skill_array")))
    rate = _evaluation_rate(_PROPER_TYPE_DISTANCE,
                            chara.get(_DISTANCE_TYPE_COLUMN.get(distance_type, 3), 1))
    rate *= _evaluation_rate(_PROPER_TYPE_GROUND,
                             chara.get(_GROUND_COLUMN.get(distance_type, "proper_ground_turf"), 1))
    rate *= _evaluation_rate(_PROPER_TYPE_STYLE,
                             chara.get(_STYLE_COLUMN.get(running_style, 2), 1))
    return int(base * rate)


def _team_evaluation_point(team_data_array: list, roster_by_id: dict) -> int:
    """Roster evaluation, separate from weekly best match score."""
    total = 0
    for slot in team_data_array or ():
        tcid = slot.get("trained_chara_id")
        if not tcid:
            continue
        chara = roster_by_id.get(tcid)
        if not chara:
            continue
        total += _slot_evaluation_point(chara, slot.get("distance_type"), slot.get("running_style"))
    return total


def _index_roster(roster) -> dict:
    """dict | list -> {trained_chara_id: chara}. A roster snapshot stored in
    persisted match state MUST round-trip as a plain list, never a dict --
    JSON (this project's whole state-storage format, see app/state.py) only
    has string object keys, so a dict keyed by the real INTEGER
    trained_chara_id silently comes back with STRING keys after a
    save/reload, and every `.get(trained_chara_id)` lookup against it then
    misses. BUG FIXED 2026-08-24 (caught in this feature's own smoke test,
    before ship: an opponent's runners were silently vanishing from
    chara_result_array because handle_start's roster lookup, done after a
    save/reload cycle, could never find them). Call this immediately after
    reading a roster back out of persisted state, before doing any
    trained_chara_id lookups against it."""
    if isinstance(roster, dict):
        return roster
    return {c.get("trained_chara_id"): c for c in roster or ()}


def _roster_by_id(viewer_id) -> dict:
    return {c.get("trained_chara_id"): c for c in trained_chara._get_or_seed_roster(viewer_id)}


# ============================================================== opponents ===
_OPPONENT_OFFER_SIZE = 3   # All captured offer lists contain three entries.


_OPPONENT_EP_BAND = 2.5


def _real_opponent_candidates(viewer_id, my_evaluation_point: int, my_team_class: int = 1,
                              limit: int = _OPPONENT_OFFER_SIZE) -> list:
    """Sample eligible real accounts; bands and class policy remain configurable."""
    me = str(viewer_id)
    scored = []
    candidates = state_store.all_states_for_key(TEAM_STADIUM_STATE_KEY)
    eligible = []
    for other_id in sorted(candidates):
        st = candidates[other_id]
        if other_id == me:
            continue
        if not isinstance(st, dict) or not st.get("team_data_array"):
            continue
        if config.get("team_trials_same_class", True) and (st.get("team_class") or 1) != my_team_class:
            continue          # configurable local eligibility policy
        eligible.append((other_id, st))

    ids = [oid for oid, _ in eligible]
    _rosters = state_store.all_states_for_key(trained_chara.ROSTER_KEY, ids)
    _versions = state_store.all_states_for_key(trained_chara.ROSTER_VERSION_KEY, ids)

    for other_id, st in eligible:
        if _versions.get(other_id) == trained_chara.ROSTER_VERSION:
            roster = _index_roster(_rosters.get(other_id))
        else:
            roster = _roster_by_id(other_id)
        ep = _team_evaluation_point(st["team_data_array"], roster)
        band = float(config.get("team_trials_opponent_band", _OPPONENT_EP_BAND))
        lo, hi = my_evaluation_point / max(1, band), my_evaluation_point * max(1, band)
        if my_evaluation_point > 0 and not (lo <= ep <= hi):
            continue
        scored.append((abs(ep - my_evaluation_point), other_id, st, roster, ep))

    above = sorted((c for c in scored if c[4] > my_evaluation_point), key=lambda c: c[0])
    below = sorted((c for c in scored if c[4] <= my_evaluation_point), key=lambda c: c[0])
    picked, seen = [], set()

    def take(pool):
        for cand in random.sample(pool, len(pool)):
            if cand[1] not in seen:
                seen.add(cand[1])
                picked.append(cand)
                return True
        return False

    take(above)                                    # the strong pick
    take(sorted(scored, key=lambda c: c[0]))       # the even one
    take(below)                                    # the weak one
    # Short pool: backfill with whatever is nearest and still unused, so a
    # server with only one or two eligible accounts still offers them.
    for cand in sorted(scored, key=lambda c: c[0]):
        if len(picked) >= limit:
            break
        if cand[1] not in seen:
            seen.add(cand[1])
            picked.append(cand)
    picked.sort(key=lambda c: c[4], reverse=True)  # descending rating
    return picked[:limit]


def _trainer_name_for(viewer_id) -> str:
    return f"Trainer{str(viewer_id)[-4:]}"


def _user_info_at_friend(viewer_id):
    full_state = state_store.get_state(viewer_id) or {}
    info = copy.deepcopy((full_state.get("load_index", {}).get("data") or {}).get("user_info") or {})
    info.update(viewer_id=int(viewer_id), name=info.get("name") or _trainer_name_for(viewer_id))
    return info


def _wire_item_info(full_state: dict, used_item_ids: list) -> list:
    """UserItem[] for whatever the match just consumed -- the client uses this
    to correct its own cached stock rather than re-reading load/index."""
    from . import shop
    return [{"item_id": item_id, "number": shop.item_count(full_state, item_id)}
            for item_id in dict.fromkeys(used_item_ids or ())]


def _wire_team_data_array(team_data_array: list) -> list:
    return [{"distance_type": e.get("distance_type"), "member_id": e.get("member_id"),
             "trained_chara_id": e.get("trained_chara_id") or 0,
             "running_style": e.get("running_style") or 0}
            for e in team_data_array or ()]


def _wire_trained_chara_array(team_data_array: list, roster) -> list:
    """roster may be a dict OR a list (see _index_roster) -- accepts either
    so callers never need to remember which form a given roster is
    currently in."""
    roster = _index_roster(roster)
    seen = set()
    out = []
    for slot in team_data_array or ():
        tcid = slot.get("trained_chara_id")
        if not tcid or tcid in seen:
            continue
        seen.add(tcid)
        chara = roster.get(tcid)
        if chara:
            out.append(chara)
    return out


def _build_opponent(opponent_viewer_id, st: dict, roster: dict, evaluation_point: int,
                    strength: int = 2) -> dict:
    """strength is the offer's POSITION in the list (1 = the strong pick,
    2 = the even one, 3 = the weak one), NOT a rating bucket.

    BUG FIXED 2026-08-28: this used to be computed as
    `1 + evaluation_point // 200000` clamped to 1-5, a rating scale invented
    here. Four real opponent_list captures all show exactly `strength` 1, 2,
    3 -- one per offer, in descending evaluation_point order -- and never any
    other value:
      captures/20260825_192658/0010: 338672 / 333452 / 328455
      captures/20260825_192658/0015: 338383 / 332317 / 329631
      captures/20260825_094909/0049: 339037 / 334721 / 328490
      captures/20260816_202505/0045:   4171 /   2516 /   1152
    In all four the MIDDLE offer sits on the player's own team_evaluation_point
    (the same session's team_edit capture 0034 puts it at 333531 against that
    first list's 333452; the 0816 session's own roster was the 2516 the second
    offer matches exactly), which is what makes the list read as
    "+about 5k / yours / -about 5k"."""
    team_data_array = st["team_data_array"]
    user_info = _user_info_at_friend(opponent_viewer_id)
    # Generated accounts have no load_index/profile record. The opponent card
    # uses the trainer's leader character and dress for its large portrait;
    # zero defaults here render as the solid red missing-asset panel even when
    # every selectable trained character has a valid card_id.
    if _MOB_OPPONENT_VIEWER_BASE <= int(opponent_viewer_id) < _MOB_OPPONENT_VIEWER_BASE + 1000:
        roster_by_id = _index_roster(roster)
        leader_slot = next((slot for slot in team_data_array or ()
                            if slot.get("trained_chara_id") in roster_by_id), None)
        leader = roster_by_id.get(leader_slot["trained_chara_id"]) if leader_slot else None
        if leader:
            card = master_data.query_one("SELECT chara_id FROM card_data WHERE id=?",
                                         (leader.get("card_id"),))
            chara_id = card["chara_id"] if card else 0
            dress_id = (leader.get("race_cloth_id") or
                        trained_chara.dress_for_card(leader.get("card_id") or 0, chara_id))
            if chara_id and dress_id:
                user_info["leader_chara_id"] = chara_id
                user_info["leader_chara_dress_id"] = dress_id
                user_info["partner_chara_id"] = leader["trained_chara_id"]
    return {
        "strength": strength,
        "opponent_viewer_id": int(opponent_viewer_id),
        "evaluation_point": evaluation_point,
        "user_info": user_info,
        "team_data_array": _wire_team_data_array(team_data_array),
        "trained_chara_array": _wire_trained_chara_array(team_data_array, roster),
        "winning_reward_guarantee_status": int(random.SystemRandom().random() <
            float(config.get("team_trials_guarantee_chance", 0))),
    }


_MOB_CHARA_ID_BASE = 700_000
_MOB_CHARA_ID_STRIDE = 100
# Real opponents in the capture are fully limit-broken; rarity itself comes off
# the card (card_data.default_rarity) since that is real data.
_MOB_TALENT_LEVEL = 5


@functools.lru_cache(maxsize=512)
def _card_for_chara(chara_id: int) -> int:
    """A real card_id for this character, or 0 if she has none.

    0 is what made the opponent-select screen draw RED BLOCKS (live-reported
    2026-09-03): every mob chara went out with card_id 0, and the client builds
    a trained-chara card from card_id -- with nothing to resolve it drew the
    missing-asset placeholder. single_mode_npc is mostly the ANONYMOUS mob band
    (chara_id 1, the 8xxx mob_ids), which has no card_data row at all and so can
    never render as an uma; those rows drop out of the pool by way of this
    returning 0 for them.
    """
    if not chara_id:
        return 0
    row = master_data.query_one(
        "SELECT id FROM card_data WHERE chara_id=? ORDER BY default_rarity DESC, id",
        (int(chara_id),))
    return int(row["id"]) if row else 0


@functools.lru_cache(maxsize=1)
def _race_npc_pool() -> tuple:
    """Anonymous field runners, distinct from named fallback opponent rosters."""
    return tuple(dict(r) for r in master_data.query("SELECT * FROM single_mode_npc WHERE mob_id>0"))


@functools.lru_cache(maxsize=1)
def _npc_pool() -> tuple:
    """single_mode_npc rows that are a REAL character (one with a card), each
    already carrying the card_id and rarity the wire needs."""
    out = []
    for r in master_data.query(
            "SELECT id, chara_id, mob_id, speed, stamina, pow, guts, wiz, skill_set_id, "
            "proper_distance_short, proper_distance_mile, proper_distance_middle, "
            "proper_distance_long, proper_running_style_nige, proper_running_style_senko, "
            "proper_running_style_sashi, proper_running_style_oikomi, "
            "proper_ground_turf, proper_ground_dirt FROM single_mode_npc"):
        card_id = _card_for_chara(r["chara_id"])
        if not card_id:
            continue
        row = dict(r)
        row["card_id"] = card_id
        card = master_data.query_one(
            "SELECT default_rarity FROM card_data WHERE id=?", (card_id,))
        row["rarity"] = int((dict(card) if card else {}).get("default_rarity") or 3)
        out.append(row)
    return tuple(out)


def _mob_opponent_team(chara_info_like: dict, evaluation_point: int,
                       viewer_id: int = 0, offer_index: int = 0, team_class: int = 6) -> tuple:
    """Fallback when too few real accounts have an eligible roster: build a
    synthetic 15-slot roster from single_mode_npc, rescaled to land near the
    target evaluation_point ("comparable strength"). Returns (team_data_array,
    roster_by_id) in the SAME shape a real account's would be.

    Each member is a FULL trained-chara record, not the 23-field stub this used
    to emit. The opponent-select screen renders these exactly like a real
    player's team, so everything it draws -- card art, rarity stars, rank badge,
    fan count, racing silks -- has to be present and resolvable; see
    _card_for_chara for the red-block bug that came of leaving card_id at 0.
    The stat/aptitude/skill fields the race sim reads are unchanged."""
    rows = _npc_pool()
    if not rows:
        return [], {}
    rng = random.Random(secrets.randbits(64))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    team_data_array = []
    roster = {}
    used_charas = set()
    members = _unit_max_num(team_class)
    next_id = _MOB_CHARA_ID_BASE + offer_index * _MOB_CHARA_ID_STRIDE
    for distance_type in _VALID_DISTANCE_TYPES:
        for member_id in range(1, members + 1):
            # Fielded where she can run (B or better at the distance and on the
            # ground) and in her best style. A random pick put G-aptitude runners
            # in sprint/dirt slots: they lost by ~10 s every time, so every match
            # ended the same way whatever the seed (player-reported 2026-10-19).
            free = [r for r in rows if r["chara_id"] not in used_charas] or rows
            fit = [r for r in free if (r[_DISTANCE_TYPE_COLUMN[distance_type]] or 0) >= _FIT_APTITUDE
                   and (r[_GROUND_COLUMN[distance_type]] or 0) >= _FIT_APTITUDE]
            row = dict(rng.choice(fit or free))
            used_charas.add(row["chara_id"])
            total = row["speed"] + row["stamina"] + row["pow"] + row["guts"] + row["wiz"]
            # Target: this slot alone should roughly reproduce evaluation_point
            # when run back through _slot_evaluation_point -- close enough for a
            # fallback pool, not claimed to be exact.
            target = max(1, evaluation_point / (5 * members))
            scale = target / max(total, 1)
            stats = {"speed": int(row["speed"] * scale),
                     "stamina": int(row["stamina"] * scale),
                     "power": int(row["pow"] * scale),
                     "guts": int(row["guts"] * scale),
                     "wiz": int(row["wiz"] * scale)}
            rank_score = rating_formula.get_rating(
                [stats["speed"], stats["stamina"], stats["power"],
                 stats["guts"], stats["wiz"]])
            # Skills take at most half the slot's share of evaluation_point. A
            # mob's 4-7 skills alone can outscore a young team, and the fit below
            # then pressed every stat to 1: a rival that always came last
            # (player-reported 2026-10-19, a fresh save's ~90-stat umas).
            skills = single_mode_team._npc_skills(row)
            while skills and rating_formula.get_skill_score(skills) > target / 2:
                skills.pop()
            fans = rng.randint(10_000, 300_000)
            card_id = row["card_id"]
            chara = {
                "trained_chara_id": next_id,
                "viewer_id": int(viewer_id),
                "owner_viewer_id": 0, "owner_trained_chara_id": 0,
                "single_mode_chara_id": next_id,
                "card_id": card_id,
                "mob_id": row["mob_id"],
                "trainer_name": "Trainer",
                "running_style": max(_APTITUDE_BY_STYLE, key=lambda k: row[_APTITUDE_BY_STYLE[k]] or 0),
                "speed": stats["speed"], "stamina": stats["stamina"],
                "power": stats["power"], "guts": stats["guts"], "wiz": stats["wiz"],
                "proper_distance_short": row["proper_distance_short"],
                "proper_distance_mile": row["proper_distance_mile"],
                "proper_distance_middle": row["proper_distance_middle"],
                "proper_distance_long": row["proper_distance_long"],
                "proper_running_style_nige": row["proper_running_style_nige"],
                "proper_running_style_senko": row["proper_running_style_senko"],
                "proper_running_style_sashi": row["proper_running_style_sashi"],
                "proper_running_style_oikomi": row["proper_running_style_oikomi"],
                "proper_ground_turf": row["proper_ground_turf"],
                "proper_ground_dirt": row["proper_ground_dirt"],
                "skill_array": skills,
                # --- everything below is what the CARD itself is drawn from ---
                "rarity": row["rarity"],
                "talent_level": _MOB_TALENT_LEVEL,
                "rank_score": rank_score,
                "rank": trained_chara._rank_for_score(rank_score),
                "fans": fans,
                "chara_grade": trained_chara._chara_grade_for(fans),
                "race_cloth_id": trained_chara.dress_for_card(card_id, row["chara_id"]),
                "scenario_id": 1,
                "succession_num": 0,
                "succession_trained_chara_id_1": 0,
                "succession_trained_chara_id_2": 0,
                "is_saved": 1, "is_locked": 0,
                "nickname_id": 0, "wins": 0,
                "register_time": now, "create_time": now,
                # Present-and-empty, not absent: the capture carries all of
                # these on every opponent chara, and a missing array is a null
                # the client would have to defend against.
                "support_card_list": [], "race_result_list": [],
                "win_saddle_id_array": [], "nickname_id_array": [],
                "factor_info_array": [], "factor_extend_array": [],
                "succession_chara_array": [],
            }
            roster[next_id] = chara
            team_data_array.append({"distance_type": distance_type,
                                    "member_id": member_id,
                                    "trained_chara_id": next_id,
                                    "running_style": chara["running_style"]})
            next_id += 1
    # Fit the same nonlinear evaluation used for real accounts, rather than
    # equating raw stat totals to rating points.
    original = {cid: {k: c[k] for k in _STATS} for cid, c in roster.items()}
    lo, hi = 0.0, 2.0
    for _ in range(18):
        scale = (lo + hi) / 2
        for cid, c in roster.items():
            for key in _STATS:
                c[key] = max(1, int(original[cid][key] * scale))
            c["rank_score"] = rating_formula.get_rating([c[k] for k in ("speed", "stamina", "power", "wiz", "guts")]) + rating_formula.get_skill_score(c["skill_array"])
        if _team_evaluation_point(team_data_array, roster) < evaluation_point:
            lo = scale
        else:
            hi = scale
    for c in roster.values():
        c["rank_score"] = rating_formula.get_rating([c[k] for k in ("speed", "stamina", "power", "wiz", "guts")]) + rating_formula.get_skill_score(c["skill_array"])
        c["rank"] = trained_chara._rank_for_score(c["rank_score"])
    return team_data_array, roster


_FIT_APTITUDE = 6  # B: a generated opponent's floor at her slot's distance and ground

_MOB_OPPONENT_VIEWER_BASE = 900_000_600_000  # sentinel range, mirrors
                                              # single_mode_team's own
                                              # _FRIEND_SENTINEL_VIEWER_BASE
                                              # convention for fabricated ids


_MOB_OFFER_SPREAD = (0.015, 0.0, -0.015)
_MOB_OFFER_MIN_DELTA = 250


def _mob_offer_targets(my_evaluation_point: int, count: int, start_index: int) -> list:
    """Target evaluation_points for `count` mob offers filling positions
    start_index.. of the list, strongest first."""
    targets = []
    for i in range(start_index, start_index + count):
        frac = _MOB_OFFER_SPREAD[min(i, len(_MOB_OFFER_SPREAD) - 1)]
        delta = my_evaluation_point * frac
        if frac and abs(delta) < _MOB_OFFER_MIN_DELTA:
            delta = _MOB_OFFER_MIN_DELTA if frac > 0 else -_MOB_OFFER_MIN_DELTA
        targets.append(max(1, int(round(my_evaluation_point + delta + random.SystemRandom().uniform(-max(50, my_evaluation_point * .005), max(50, my_evaluation_point * .005))))))
    return targets


def _opponent_offers(viewer_id, my_evaluation_point: int, my_team_class: int = 1) -> list:
    """Three authoritative offer snapshots in descending rating order."""
    offers = []
    for _dist, other_id, st, roster, ep in _real_opponent_candidates(
            viewer_id, my_evaluation_point, my_team_class):
        offers.append((str(other_id), st["team_data_array"], list(roster.values()),
                       st.get("team_class", 1), ep, roster, st))
    missing = max(0, _OPPONENT_OFFER_SIZE - len(offers))
    real_only = config.get("team_trials_real_opponents_only", False) is True
    if not real_only:
        for i, target in enumerate(_mob_offer_targets(
                my_evaluation_point, missing, _OPPONENT_OFFER_SIZE - missing)):
            mob_viewer = _MOB_OPPONENT_VIEWER_BASE + i
            team_data_array, roster = _mob_opponent_team(
                {}, target, viewer_id=mob_viewer, offer_index=i, team_class=my_team_class)
            offers.append((str(mob_viewer), team_data_array, list(roster.values()),
                           my_team_class, _team_evaluation_point(team_data_array, roster),
                           roster, {"team_data_array": team_data_array,
                                    "team_class": my_team_class}))
    # Descending rating, strength = position (1 strong / 2 even / 3 weak).
    offers.sort(key=lambda o: o[4], reverse=True)
    return [(key, _build_opponent(int(key), st, roster, ep, strength=pos),
             tda, roster_list, team_class, ep)
            for pos, (key, tda, roster_list, team_class, ep, roster, st)
            in enumerate(offers, start=1)]


# ============================================================== courses ====
@functools.lru_cache(maxsize=1)
def _course_pools_by_distance_type() -> dict:
    """Dedicated group-9, grade-100, twelve-runner pool, split by surface."""
    course_data = race_simulator._course_data()
    pools = {i: [] for i in range(1, 6)}
    for row in master_data.query(
            "SELECT ri.id AS instance_id, r.course_set FROM race_instance ri "
            "JOIN race r ON r.id=ri.race_id "
            "WHERE r.[group]=9 AND r.grade=100 AND r.entry_num=12"):
        course = course_data.get(str(row["course_set"]))
        if course:
            category = 5 if course["surface"] == 2 else course["distanceType"]
            pools[category].append(row["instance_id"])
    return pools


def _pick_course(distance_type: int, seed_rng: random.Random) -> int | None:
    pool = _course_pools_by_distance_type().get(distance_type)
    return seed_rng.choice(pool) if pool else None




NO_SCORE = (0, 0)


@functools.lru_cache(maxsize=None)
def _raw_score_row(condition_type: int, value1: int, value2: int = 0) -> tuple:
    """(team_stadium_raw_score.id, score) for one condition, or NO_SCORE."""
    row = master_data.query_one(
        "SELECT id, score FROM team_stadium_raw_score WHERE condition_type=? "
        "AND condition_value_1=? AND condition_value_2=? ORDER BY priority LIMIT 1",
        (condition_type, value1, value2))
    return (row["id"], row["score"]) if row else NO_SCORE


@functools.lru_cache(maxsize=1)
def _placement_scores() -> dict:
    """{finish place (1-based) -> (row id, score)} -- condition_type=3."""
    return {r["condition_value_1"]: (r["id"], r["score"]) for r in master_data.query(
        "SELECT id, condition_value_1, score FROM team_stadium_raw_score WHERE condition_type=3")}


def _place_score(place: int) -> tuple:
    return _placement_scores().get(place, NO_SCORE)


def _raw_score(condition_type: int, value1: int, value2: int = 0) -> int:
    return _raw_score_row(condition_type, value1, value2)[1]


LENGTH_METERS = 2.5
_MARGIN_LADDER = [
    (0.5, 3), (0.75, 4), (1, 5), (1.25, 6), (1.5, 7), (1.75, 8), (2, 9),
    (2.5, 10), (3, 11), (3.5, 12), (4, 13), (5, 14), (6, 15), (7, 16),
    (8, 17), (9, 18), (10, 19),
]


def _margin_index(length: float) -> int:
    """length (in body lengths) -> team_stadium_raw_score condition_type=1's
    condition_value_1 (0=Nose..20=Distance). INFERRED bucketing -- the
    article names Nose/Head/Neck/1/2..10-length/Distance as categories but
    never gives the meter/length thresholds that separate them, and no
    other source here does either. Sub-1/2-length space is split into three
    equal thirds for Nose/Head/Neck; the numeric ladder above is matched to
    its nearest entry by midpoint; anything past the last defined length (10)
    reads as Distance. The SCORE for whichever bucket this lands in is exact
    (team_stadium_raw_score) even though the boundary itself is a guess."""
    if length < 0:
        length = 0.0
    if length < 0.5:
        third = 0.5 / 3
        return 0 if length < third else (1 if length < 2 * third else 2)
    if length > 10:
        return 20
    best_idx, best_diff = 19, abs(length - 10)
    for val, idx in _MARGIN_LADDER:
        diff = abs(length - val)
        if diff < best_diff:
            best_idx, best_diff = idx, diff
    return best_idx


def _margin_score(length: float) -> tuple:
    return _raw_score_row(1, _margin_index(length))


def _dark_horse_score(favorite_rank: int, place: int) -> tuple:
    return _raw_score_row(2, 3, 8) if place <= 3 and favorite_rank >= 8 else NO_SCORE


def _beat_target_time_score(beat_seconds: float) -> tuple:
    deciseconds = min(20, int(beat_seconds * 10))
    if deciseconds < 1:
        return NO_SCORE
    row = master_data.query_one(
        "SELECT id, score FROM team_stadium_raw_score WHERE condition_type=4 "
        "AND condition_value_1<=? AND condition_value_2>? ORDER BY priority LIMIT 1",
        (deciseconds, deciseconds))
    return (row["id"], row["score"]) if row else NO_SCORE


_STRONG_START_THRESHOLD = 0.02   # bottom 20% of the engine's [0, 0.1] start-


def _strong_start_score(start_delay: float) -> tuple:
    return _raw_score_row(7, 1) if start_delay < _STRONG_START_THRESHOLD else NO_SCORE


@functools.lru_cache(maxsize=None)
def _skill_rarity(skill_id: int) -> int | None:
    row = master_data.query_one("SELECT rarity FROM skill_data WHERE id=?", (skill_id,))
    return row["rarity"] if row else None


def _skill_activation_score(skill_id: int, level: int) -> tuple:
    rarity = _skill_rarity(skill_id)
    if rarity == 1:
        return _raw_score_row(8, 1)
    if rarity in (2, 6):
        return _raw_score_row(8, rarity)
    if rarity in (3, 4, 5):
        return _raw_score_row(8, rarity, max(1, min(10, level or 1)))
    return NO_SCORE


def _positioning_score(is_mid_phase: bool) -> tuple:
    return _raw_score_row(9, 1 if is_mid_phase else 2)


def _team_result_score(places: list, team_size: int) -> tuple:
    """places: this team's fielded members' finish positions in ONE race.
    Trio (5000, all 3 top-3) beats All-Placed (4000, all 3 top-5) beats
    nothing -- team_stadium_raw_score's own `priority` column encodes that
    exclusivity (checked highest-priority-first), matching the article's
    explicit "you can get Top 3 or Top 5, not both". Quinella (3000, both
    top-2) only exists for a 2-member team, itself gated by
    team_stadium_class.unit_max_num."""
    if not places:
        return NO_SCORE
    if team_size >= 3 and all(p <= 3 for p in places):
        return _raw_score_row(11, 3, 3)      # Trio
    if team_size >= 3 and all(p <= 5 for p in places):
        return _raw_score_row(11, 3, 5)      # All Members Placed
    if team_size == 2 and all(p <= 2 for p in places):
        return _raw_score_row(11, 2, 2)      # Quinella
    return NO_SCORE


# ==================================================== score modifiers ====
@functools.lru_cache(maxsize=None)
def _score_bonus_rate_raw(condition_type: int, value1: int) -> int:
    row = master_data.query_one(
        "SELECT score_rate FROM team_stadium_score_bonus WHERE condition_type=? AND condition_value_1=?",
        (condition_type, value1))
    return row["score_rate"] if row else 0


def _ace_bonus_rate() -> float:
    return Fraction(_score_bonus_rate_raw(1, 1), 10000)


def _opponent_bonus_rate(opponent_evaluation_point: int) -> float:
    """Configurable approximation; capture-derived exact formula is unresolved."""
    divisor = config.get_int("team_trials_opponent_bonus_divisor", _score_bonus_rate_raw(3, 0))
    return Fraction(opponent_evaluation_point, divisor) if divisor else 0


def _consecutive_bonus_rate(count: int) -> float:
    if count < 2:
        return 0.0
    return Fraction(_score_bonus_rate_raw(4, min(count, 5)), 10000)


def _support_bonus_raw(full_state: dict) -> int:
    """Global cumulative milestones; JP dated per-card rows (master-derived)."""
    cards = full_state.get("support_card_collection") or []
    rows = [dict(r) for r in master_data.query("SELECT * FROM support_card_team_score_bonus")]
    total = 0
    for card in cards:
        row = master_data.query_one("SELECT rarity FROM support_card_data WHERE id=?",
                                    (card.get("support_card_id"),))
        if not row:
            continue
        rarity = row["rarity"]
        if region.PROCESS_REGION == "jp":
            active = [r for r in rows if r["start_date"] <= patch._servertime() <= r["end_date"]
                      and r["rarity"] == rarity
                      and r["limit_break_count"] == card.get("limit_break_count", 0)]
            total += max((r["score_rate_per_card"] for r in active), default=0)
        else:
            level = master_data.query_one(
                "SELECT MAX(level) AS level FROM support_card_level WHERE rarity=? AND total_exp<=?",
                (rarity, card.get("exp", 0)))["level"] or 1
            total += sum(r["score_rate"] for r in rows if r["level"] <= level)
    return total


@functools.lru_cache(maxsize=None)
def _score_bonus_id(condition_type: int, value1: int) -> int:
    """team_stadium_score_bonus.id -- what TeamStadiumBonusData.score_bonus_id
    carries (ScoreBonusData.BonusName resolves the row's display name from
    it), same primary-key convention as raw_score_id above."""
    row = master_data.query_one(
        "SELECT id FROM team_stadium_score_bonus WHERE condition_type=? AND condition_value_1=?",
        (condition_type, value1))
    return row["id"] if row else 0


def _apply_line_bonuses(lines: list, specs: list) -> int:
    """Add itemized ceiling modifiers to raw lines; penalties remain unmodified."""
    total = 0
    for line in lines:
        raw = line["score"]
        if raw <= 0:            # the Rushed penalty is not scaled by bonuses
            line["bonus_array"] = []
            line["bonus_num"] = 0
            total += raw
            continue
        bonus_array = []
        added = 0
        for bonus_id, rate in specs:
            amount = math.ceil(raw * rate)
            if amount:
                descriptor = master_data.query_one("SELECT * FROM team_stadium_score_bonus WHERE id=?", (bonus_id,))
                bonus_array.append({"score_bonus_id": bonus_id, "bonus_score": int(amount),
                    "condition_type": descriptor["condition_type"],
                    "condition_value_1": descriptor["condition_value_1"],
                    "condition_value_2": descriptor["condition_value_2"],
                    "score_rate": descriptor["score_rate"]})
                added += int(amount)
        line["bonus_array"] = bonus_array
        line["bonus_num"] = len(bonus_array)
        line["score"] = raw + added
        total += line["score"]
    return total



def _position_at(frames: list, horse_idx: int, t: float) -> float:
    """Linear-interpolated position of horse_idx at time t, from run_simulation's
    raw {"t":..., "horses":[{"pos":...}]} frames."""
    prev = frames[0]
    for f in frames:
        if f["t"] >= t:
            if f is prev:
                return f["horses"][horse_idx]["pos"]
            t0, t1 = prev["t"], f["t"]
            p0, p1 = prev["horses"][horse_idx]["pos"], f["horses"][horse_idx]["pos"]
            frac = (t - t0) / (t1 - t0) if t1 > t0 else 0.0
            return p0 + (p1 - p0) * frac
        prev = f
    return frames[-1]["horses"][horse_idx]["pos"]


def _phase_leaders(frames: list, running_styles: list, boundary: float) -> set:
    """Horse indices that are ranked 1st among same-running_style horses at
    the moment THEY cross `boundary` distance -- the real "Good Positioning"
    condition (dump.cs/master.mdb give no more detail than the article's own
    plain-language description; phase_start()'s 1/6 and 2/3 course-distance
    boundaries are the SAME ones race_solver.py's own phase transitions use,
    so at least the boundary itself is not a guess)."""
    n = len(running_styles)
    crossing_t = [None] * n
    for i in range(n):
        for f in frames:
            if f["horses"][i]["pos"] >= boundary:
                crossing_t[i] = f["t"]
                break
    leaders = set()
    for i in range(n):
        t = crossing_t[i]
        if t is None:
            continue
        pos_i = _position_at(frames, i, t)
        style = running_styles[i]
        if all(_position_at(frames, j, t) <= pos_i
               for j in range(n) if j != i and running_styles[j] == style):
            leaders.add(i)
    return leaders


def _favorite_ranks(horses: list) -> list:
    """1 = strongest (most favored), matching Dark Horse's "Nth favorite"
    condition. No real popularity/odds system exists on this server -- ranks
    by raw stat total, the same proxy _mob_opponent_team/_slot_evaluation_point
    already use elsewhere in this module."""
    totals = [sum(h.get(s, 0) or 0 for s in _STATS) for h in horses]
    order = sorted(range(len(horses)), key=lambda i: -totals[i])
    ranks = [0] * len(horses)
    for rank, idx in enumerate(order, start=1):
        ranks[idx] = rank
    return ranks


def _standard_course_time(course: dict) -> float:
    """"Standard Course Time" / reference time the article describes --
    course_data.json gives finishTimeMin/finishTimeMax (in 1e-4s units,
    matching this codebase's own race_horse wire encoding elsewhere) for the
    course but no single named "standard" value; the midpoint is used as a
    working proxy. INFERRED -- no capture confirms the real reference time."""
    reference = config.get("team_trials_target_times", {}).get(str(course.get("id")))
    if reference is not None:
        return float(reference)
    lo, hi = course.get("finishTimeMin"), course.get("finishTimeMax")
    if not lo or not hi:
        return 0.0
    return (lo + hi) / 2 / 10000.0


def _skill_level_for(chara: dict, skill_id: int) -> int:
    for sk in chara.get("skill_array") or ():
        if sk.get("skill_id") == skill_id:
            return sk.get("level") or 1
    return 1


def _team_race_horse_array(horses: list, ris: list) -> list:
    """Wire horses sorted in the same gate order as replay horse/event indices."""
    def _rank_by(key):
        order = sorted(range(len(horses)), key=key)
        return {idx: rank + 1 for rank, idx in enumerate(order)}
    pop = {i: rank for i, rank in enumerate(_favorite_ranks(horses))}
    sta = _rank_by(lambda i: -(horses[i].get("stamina") or 0))
    pw = _rank_by(lambda i: -(horses[i].get("pow", horses[i].get("power", 0)) or 0))
    out = []
    for i, chara in enumerate(horses):
        chara = dict(chara)
        chara["viewer_id"] = ris[i]["viewer_id"]
        # Official: 11 for the player's team, 20 for the opposing one, 0 field.
        chara.setdefault("npc_type", {1: 11, 2: 20}.get(chara.get("team_id"), 0))
        entry = practice_race._build_race_horse_entry(
            chara, frame_order=ris[i]["frame_order"], final_grade=chara.get("rank", 1),
            popularity=pop[i], popularity_mark_rank_array=[pop[i], sta[i], pw[i]])
        # single_mode_chara_id mirrors trained_chara_id on every official row
        entry["trained_chara_id"] = entry["single_mode_chara_id"] = ris[i]["trained_chara_id"]
        entry["item_id_array"] = chara.get("item_id_array", [])
        entry["motivation_change_flag"] = int(116 in entry["item_id_array"])
        out.append(entry)
    return sorted(out, key=lambda h: h["frame_order"])


@functools.lru_cache(maxsize=None)
def _team_class_row(team_class: int) -> dict | None:
    return master_data.query_one("SELECT * FROM team_stadium_class WHERE team_class=?", (team_class,))


def _unit_max_num(team_class: int) -> int:
    row = _team_class_row(team_class)
    return row["unit_max_num"] if row else 3


# ============================================================= endpoints ====

@registry.endpoint("team_stadium/index")
def handle_index(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    _ensure_week(viewer_id, full_state, st)
    rewards = st.pop("pending_weekly_rewards", []) + _grant_rank_rewards(full_state, st)
    state_store.save_state(viewer_id, full_state)
    match = st.get("current_match")
    if match and match.get("user_team") and not _covers_every_distance(match["user_team"]):
        # A match raced with a gap in our team can never be shown (see
        # _covers_every_distance); resuming it hung the client on every load.
        st.pop("current_match")
        state_store.save_state(viewer_id, full_state)
        match = None
    # RaceStatusType (dump.cs TeamStadiumDefine): 0=None, 1=Decide, 2=Race.
    race_status = 0
    if match:
        race_status = 2 if match.get("rounds") else 1
    return _ok({
        "team_stadium_id": 1,
        "team_stadium_user": {
            "team_class": st["team_class"], "best_team_class": st["best_team_class"],
            "team_class_state": 0, "best_point": st["best_point"],
        },
        "ranking": _ranking_entry(viewer_id, st),
        "border_line": _border_line(viewer_id, st),
        "team_class_change_state": st.get("team_class_change_state", 0),
        "reward_info_array": rewards,
        "race_status": race_status,
        "term_state": _current_term_state(),
    })


@registry.endpoint("team_stadium/team_edit")
def handle_team_edit(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    team_data_array = payload.get("team_data_array")
    if not isinstance(team_data_array, list) or not team_data_array:
        return _refuse()

    full_state = state_store.get_state(viewer_id) or {}
    if (full_state.get(TEAM_STADIUM_STATE_KEY, {}).get("current_match") or {}).get("chosen"):
        return _refuse()
    owned = {c.get("trained_chara_id")
             for c in trained_chara._get_or_seed_roster(viewer_id)}

    cleaned = []
    seen_slots = set()
    for slot in team_data_array:
        if not isinstance(slot, dict):
            return _refuse()
        dtype, member = slot.get("distance_type"), slot.get("member_id")
        tcid, style = slot.get("trained_chara_id"), slot.get("running_style")
        if dtype not in _VALID_DISTANCE_TYPES or member not in _VALID_MEMBER_IDS:
            return _refuse()
        if (dtype, member) in seen_slots:
            return _refuse()             # duplicate slot in one request
        seen_slots.add((dtype, member))
        if tcid:
            if not isinstance(style, int) or style not in _VALID_RUNNING_STYLES:
                return _refuse()
            if tcid not in owned:
                return _refuse()         # can only field a horse you actually own
        elif style != 0:
            return _refuse()             # empty slot must pair tcid=0 with style=0
        cleaned.append({"distance_type": dtype, "member_id": member,
                        "trained_chara_id": tcid or 0, "running_style": style})

    st = _team_stadium_state(full_state)
    by_slot = {(e["distance_type"], e["member_id"]): e
              for e in st.get("team_data_array") or []}
    for e in cleaned:
        by_slot[(e["distance_type"], e["member_id"])] = e
    roster = _roster_by_id(viewer_id)
    seen_charas = set()
    for slot in by_slot.values():
        if not slot["trained_chara_id"]:
            continue
        record = roster.get(slot["trained_chara_id"], {})
        chara_id = bond.chara_id_for_card(record.get("card_id", 0))
        if not chara_id or chara_id in seen_charas:
            return _refuse()
        seen_charas.add(chara_id)
    st["team_data_array"] = sorted(by_slot.values(),
                                   key=lambda e: (e["distance_type"], e["member_id"]))

    old_ep = st.get("team_evaluation_point") or 0
    st["team_evaluation_point"] = _team_evaluation_point(
        st["team_data_array"], _roster_by_id(viewer_id))
    st["evaluation_peak"] = max(st.get("evaluation_peak") or 0, st["team_evaluation_point"])

    before_row, after_row = _rank_for(old_ep), _rank_for(st["team_evaluation_point"])
    before_rank = before_row["id"] if before_row else 0
    after_rank = after_row["id"] if after_row else 0
    rewards = _grant_rank_rewards(full_state, st)
    state_store.save_state(viewer_id, full_state)
    return _ok({"before_rank": before_rank, "after_rank": after_rank, "reward_info_array": rewards})


_APTITUDE_BY_DISTANCE = {1: "proper_distance_short", 2: "proper_distance_mile",
                         3: "proper_distance_middle", 4: "proper_distance_long", 5: "proper_ground_dirt"}
_APTITUDE_BY_STYLE = {1: "proper_running_style_nige", 2: "proper_running_style_senko",
                      3: "proper_running_style_sashi", 4: "proper_running_style_oikomi"}


def _covers_every_distance(team_data_array) -> bool:
    """The client keys the race list on the user team's distances: a distance
    with no runner of ours throws KeyNotFoundException in
    PartsTeamStadiumRaceListItem.ShowRaceResult and the race screen hangs."""
    return {e["distance_type"] for e in team_data_array or () if e.get("trained_chara_id")} \
        >= set(_VALID_DISTANCE_TYPES)


def _auto_team(roster: dict) -> list:
    """Each slot gets the owned uma with the best aptitude for it (rank score
    breaks ties), each character once as team_edit requires, in her best style.
    Leaders first, so five umas already cover every distance."""
    team, used = [], set()
    for member in _VALID_MEMBER_IDS:
        for dtype in _VALID_DISTANCE_TYPES:
            free = [c for c in roster.values()
                    if bond.chara_id_for_card(c.get("card_id", 0)) not in used | {0}]
            if not free:
                return sorted(team, key=lambda e: (e["distance_type"], e["member_id"]))
            # Distance AND ground: a turf-G dirt runner in the sprint slot lost every race.
            best = max(free, key=lambda c: (min(c.get(_DISTANCE_TYPE_COLUMN[dtype]) or 0, c.get(_GROUND_COLUMN[dtype]) or 0),
                                            c.get(_APTITUDE_BY_DISTANCE[dtype]) or 0, c.get("rank_score") or 0))
            used.add(bond.chara_id_for_card(best.get("card_id", 0)))
            style = max(_APTITUDE_BY_STYLE, key=lambda k: best.get(_APTITUDE_BY_STYLE[k]) or 0)
            team.append({"distance_type": dtype, "member_id": member,
                         "trained_chara_id": best["trained_chara_id"], "running_style": style})
    return sorted(team, key=lambda e: (e["distance_type"], e["member_id"]))


def login_team(viewer_id) -> list:
    """The team load/index sends. An account that never formed one that covers
    every distance (a new one, a fresh Archipelago save) gets the best umas it
    owns; team_edit changes it any time."""
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    if not _covers_every_distance(st["team_data_array"]):
        roster = _roster_by_id(viewer_id)
        team = _auto_team(roster)
        if _covers_every_distance(team):
            st["team_data_array"] = team
            st["team_evaluation_point"] = _team_evaluation_point(team, roster)
            state_store.save_state(viewer_id, full_state)
    return copy.deepcopy(st["team_data_array"])


@registry.endpoint("team_stadium/opponent_list")
def handle_opponent_list(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    if not _covers_every_distance(st.get("team_data_array")):
        # login_team() could not fill it (fewer than five umas at login). Forming
        # it here would hang the race screen: the client only learns its team at
        # login and from its own team_edit.
        return _refuse(ResultCode.TEAM_STADIUM_NOT_FOUND_TEAM)

    if (st.get("current_match") or {}).get("rounds"):
        return _ok({"opponent_info_array": st["current_match"].get("offers", [])})
    _ensure_week(viewer_id, full_state, st)
    my_ep = _team_evaluation_point(st["team_data_array"], _roster_by_id(viewer_id))
    offers = _opponent_offers(viewer_id, my_ep, st.get("team_class", 1))
    if not offers:
        log.warning("team_stadium/opponent_list: no real opponents eligible for viewer %s; "
                    "generated offers disabled by team_trials_real_opponents_only", viewer_id)
        return _refuse()
    st["current_match"] = {
        "candidates": {key: {"team_data_array": tda, "roster": roster, "team_class": team_class,
                             "evaluation_point": ep}
                       for key, _wire, tda, roster, team_class, ep in offers},
        "chosen": None, "frame_orders": None, "rounds": [], "last_checked_round": 0,
        "seed": secrets.randbits(63), "term_id": st["term_id"],
        "offers": [wire for _key, wire, _tda, _roster, _cls, _ep in offers],
    }
    st["consecutive_win_count"] = 0
    st.pop("last_end_response", None)
    st.pop("last_skip_response", None)
    st.pop("last_completed_start_response", None)
    state_store.save_state(viewer_id, full_state)
    return _ok({"opponent_info_array": [wire for _key, wire, _tda, _roster, _cls, _ep in offers]})


@registry.endpoint("team_stadium/decide_frame_order")
def handle_decide_frame_order(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    match = st.get("current_match")
    candidates = (match or {}).get("candidates") or {}
    if match and "offers" not in match:
        match["offers"] = [_build_opponent(int(k), c, c["roster"], c.get("evaluation_point", 0), strength=i)
                           for i, (k, c) in enumerate(candidates.items(), 1)]
    if (match or {}).get("selection_response"):
        return _ok(copy.deepcopy(match["selection_response"]))
    submitted = payload.get("opponent_info") or {}
    if "opponent_strength" in payload:
        submitted = next((o for o in (match or {}).get("offers", [])
                          if o["strength"] == payload["opponent_strength"]), {})
        if not submitted:
            return _refuse()
    key = str(submitted.get("opponent_viewer_id") or "")
    if key not in candidates:
        if submitted.get("opponent_viewer_id"):
            return _refuse()
        if candidates:
            key = next(iter(candidates))
        else:
            log.warning("team_stadium/decide_frame_order REFUSED (no candidates): "
                        "match_present=%s submitted=%s", bool(match), submitted)
            return _refuse()

    chosen = match["candidates"][key]
    opp_roster = _index_roster(chosen["roster"])   # see _index_roster's docstring
    opp_team_class = chosen.get("team_class", 1)
    opp_evaluation_point = chosen.get("evaluation_point") or 0
    opponent_info = copy.deepcopy(next(o for o in match["offers"] if str(o["opponent_viewer_id"]) == key))
    match["chosen"] = {"key": key, "opponent_info": opponent_info,
                       "team_data_array": chosen["team_data_array"],
                       "roster": chosen["roster"], "team_class": opp_team_class,
                       "evaluation_point": opp_evaluation_point}

    my_roster = _roster_by_id(viewer_id)
    # Same runner count on both sides -- see handle_start's own note. Sizing
    # the opponent from THEIR class let a higher-class player field more
    # horses than the opponent could and win every race on headcount.
    my_unit_max = opp_unit_max = _unit_max_num(st.get("team_class", 1))
    frame_orders = []
    per_distance_seed = random.Random(match.setdefault("seed", secrets.randbits(63)))
    distance_order = list(_VALID_DISTANCE_TYPES)
    per_distance_seed.shuffle(distance_order)
    match["user_team"] = copy.deepcopy(st["team_data_array"])
    match["user_roster"] = list(my_roster.values())
    for race_order, distance_type in enumerate(distance_order, 1):
        mine = [e for e in st["team_data_array"]
               if e["distance_type"] == distance_type and e["trained_chara_id"]][:my_unit_max]
        theirs = [e for e in chosen["team_data_array"]
                 if e["distance_type"] == distance_type and e["trained_chara_id"]][:opp_unit_max]
        field = [(e, True) for e in mine] + [(e, False) for e in theirs]
        gates = per_distance_seed.sample(range(12), len(field))
        random_info = []
        for i, (slot, is_mine) in enumerate(field):
            chara = (my_roster if is_mine else opp_roster).get(slot["trained_chara_id"]) or {}
            random_info.append({
                "viewer_id": int(viewer_id) if is_mine else int(opponent_info.get("opponent_viewer_id") or 0),
                "member_id": slot["member_id"], "trained_chara_id": slot["trained_chara_id"],
                "running_style": slot["running_style"], "frame_order": gates[i] + 1,
                "motivation": per_distance_seed.randint(1, 5),
            })
        frame_orders.append({"distance_type": distance_type, "race_order": race_order,
                             "random_info_array": random_info})
    match["frame_orders"] = frame_orders
    match["selection_response"] = {
        "frame_order_info_array": frame_orders,
        "user_team_data_array_copy": _wire_team_data_array(match["user_team"]),
        "user_trained_chara_array_copy": _wire_trained_chara_array(match["user_team"], my_roster),
        "opponent_info_copy": opponent_info,
        "opponent_chara_info_array_latest_copy": _wire_trained_chara_array(
                [{"trained_chara_id": k} for k in opp_roster], opp_roster),
        "winning_reward_guarantee_status": opponent_info.get("winning_reward_guarantee_status", 0),
    }
    state_store.save_state(viewer_id, full_state)
    return _ok(copy.deepcopy(match["selection_response"]))


def _score_horse(i, horse, ri, place, sim, course, mid_leaders, final_leaders,
                  favorite_ranks, standard_time, winner_idx, margin_len, n,
                  skill_events_by_horse, kakari_by_horse) -> tuple[list, int]:
    """Aggregate master award quantities from simulation events and placements."""
    result = sim["results"][i]
    lines = []

    def add(row, num=1):
        row_id, score = row
        if row_id and score:
            lines.append({"raw_score_id": row_id, "num": int(num),
                          "score": int(score * num), "bonus_array": []})

    add(_place_score(place))

    if i == winner_idx and n > 1:
        add(_margin_score(margin_len))

    add(_dark_horse_score(favorite_ranks[i], place))

    if standard_time:
        beat = standard_time - result["finishTimeRaw"]
        if beat > 0:
            add(_beat_target_time_score(beat))

    add(_strong_start_score(result.get("startDelayTime") or 0.0), 1)

    if i in mid_leaders:
        add(_positioning_score(True), 1)
    if i in final_leaders:
        add(_positioning_score(False))

    for ev in skill_events_by_horse.get(i, []):
        lvl = _skill_level_for(horse, ev["skillId"])
        add(_skill_activation_score(ev["skillId"], lvl))

    if kakari_by_horse.get(i, 0) > 0:
        add(_raw_score_row(5, 0))
        add(_raw_score_row(6, 0), int(kakari_by_horse[i]))
    grouped = {}
    for line in lines:
        key = line["raw_score_id"]
        if key in grouped:
            grouped[key]["num"] += line["num"]
            grouped[key]["score"] += line["score"]
        else:
            grouped[key] = line
    lines = list(grouped.values())
    return lines, sum(l["score"] for l in lines)


@registry.endpoint("team_stadium/start")
def handle_start(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    match = st.get("current_match") or {}
    chosen = match.get("chosen")
    frame_orders = match.get("frame_orders")
    if not chosen or not frame_orders:
        return _refuse()   # must decide_frame_order first

    if match.get("start_response"):
        response = copy.deepcopy(match["start_response"])
        response["last_checked_round"] = match.get("last_checked_round", 0)
        # A replayed start is the client RECOVERING the match after a restart
        # (index said race_status 2): it has no decide_frame_order reply in
        # memory, so it builds both teams from these copies. Left empty/null
        # as in a first start, TeamStadiumViewController.RecoveryRaceList
        # throws NullReferenceException in OpponentData..ctor and Team Trials
        # can never be opened again.
        selection = match.get("selection_response") or {}
        for key in ("user_team_data_array_copy", "user_trained_chara_array_copy",
                    "opponent_info_copy", "opponent_chara_info_array_latest_copy"):
            if selection.get(key):
                response[key] = copy.deepcopy(selection[key])
        return _ok(response)
    if match.get("rounds"):
        return _refuse()  # Legacy completed rounds must be settled, never charged again.
    if _current_term_state() != 1:
        return _refuse()
    # Work on an isolated state; charge and outcomes commit together only on success.
    full_state = copy.deepcopy(full_state)
    st = _team_stadium_state(full_state)
    match = st["current_match"]
    chosen, frame_orders = match["chosen"], match["frame_orders"]
    used_item_ids = _consume_start_items(full_state, payload.get("item_id_array"))
    if used_item_ids is None or stamina.RP.spend(full_state, stamina.team_trials_rp_cost()) is None:
        return _refuse()
    my_roster = _index_roster(match.get("user_roster") or list(_roster_by_id(viewer_id).values()))
    opp_roster = _index_roster(chosen["roster"])
    course_rng = random.Random(match.setdefault("seed", secrets.randbits(63)))

    ace_ids = {e["trained_chara_id"] for e in match.get("user_team", st["team_data_array"]) if e.get("member_id") == 1}
    opp_ace_ids = {e["trained_chara_id"] for e in chosen["team_data_array"] if e.get("member_id") == 1}
    my_ep = _team_evaluation_point(match.get("user_team", st["team_data_array"]), my_roster)
    opponent_ep = chosen.get("evaluation_point") or 0
    ace_rate = _ace_bonus_rate()
    support_raw = _support_bonus_raw(full_state)
    support_rate = Fraction(support_raw, 10000)
    opponent_bonus_for_me = _opponent_bonus_rate(opponent_ep)
    opponent_bonus_for_them = _opponent_bonus_rate(my_ep)
    my_unit_max = opp_unit_max = _unit_max_num(st.get("team_class", 1))

    race_start_params_array = []
    race_result_array = []
    consecutive = st.get("consecutive_win_count") or 0

    plans = []
    season = course_rng.choice([1, 2, 3, 4, 5])
    for fo in frame_orders:
        distance_type = fo["distance_type"]
        course_instance = _pick_course(distance_type, course_rng)
        if course_instance is None:
            return _refuse()
        course_info = race_simulator.get_course_for_race_instance(course_instance)
        if course_info is None:
            return _refuse()
        course_set_id, course, gate_count = course_info
        course = dict(course, id=course_set_id)

        horses, team_ids, ris = [], [], []
        for ri in fo["random_info_array"]:
            is_mine = ri["viewer_id"] == int(viewer_id)
            chara = (my_roster if is_mine else opp_roster).get(ri["trained_chara_id"])
            if not chara:
                continue
            chara = dict(chara)
            chara["running_style"] = ri["running_style"]
            chara["motivation"] = 5 if is_mine and 116 in used_item_ids else ri["motivation"]
            chara["team_id"] = 1 if is_mine else 2
            chara["is_viewer"] = is_mine
            chara["team_member_id"] = ri["member_id"]
            chara["item_id_array"] = [i for i in used_item_ids if i == 116] if is_mine else []
            horses.append(chara)
            team_ids.append(1 if is_mine else 2)
            ris.append(ri)
        _fill_race_npcs(horses, team_ids, ris, course_rng)
        ordered = sorted(zip(horses, team_ids, ris), key=lambda entry: entry[2]["frame_order"])
        horses, team_ids, ris = map(list, zip(*ordered))
        n, gate_count = 12, 12

        gate_assignment = [ri["frame_order"] - 1 for ri in ris]
        weather, ground = course_rng.randint(1, 3), course_rng.randint(1, 4)
        seed = course_rng.randint(0, 2**31 - 1)
        plans.append({
            "distance_type": distance_type, "round": fo["race_order"], "course_instance": course_instance,
            "course": course, "gate_count": gate_count, "n": n,
            "horses": horses, "team_ids": team_ids, "ris": ris,
            "weather": weather, "ground": ground, "season": season, "seed": seed,
            "job": {"horses": horses, "course_set_id": course_set_id,
                    "ground": ground, "weather": weather, "season": season,
                    "seed": seed, "gate_count": gate_count,
                    "gate_assignment": gate_assignment, "n": n,
                    "race_context": {**race_simulator.race_context_for_instance(course_instance), "race_type": 14}},
        })

    outcomes = race_simulator.run_races([pl["job"] for pl in plans])

    for plan, outcome in zip(plans, outcomes):
        distance_type = plan["distance_type"]
        course_instance = plan["course_instance"]
        course, gate_count, n = plan["course"], plan["gate_count"], plan["n"]
        horses, team_ids, ris = plan["horses"], plan["team_ids"], plan["ris"]
        weather, ground, season = plan["weather"], plan["ground"], plan["season"]
        seed = plan["seed"]
        sim, scenario_b64 = outcome["sim"], outcome["scenario"]

        finish_order = sorted(range(n), key=lambda i: sim["results"][i]["finishOrder"])
        if sorted(r["finishOrder"] for r in sim["results"]) != list(range(n)):
            raise RuntimeError("Team Trials simulation returned invalid finish order")
        place_of = {horse_i: rank + 1 for rank, horse_i in enumerate(finish_order)}
        running_styles = [h.get("running_style", 2) for h in horses]
        favorite_ranks = _favorite_ranks(horses)
        mid_leaders = _phase_leaders(sim["frames"], running_styles, course["distance"] * (1 / 6))
        final_leaders = _phase_leaders(sim["frames"], running_styles, course["distance"] * (2 / 3))
        standard_time = _standard_course_time(course)

        winner_idx = finish_order[0]
        margin_len = 0.0
        if n > 1:
            second_idx = finish_order[1]
            winner_finish_t = sim["results"][winner_idx]["finishTimeRaw"]
            second_pos = _position_at(sim["frames"], second_idx, winner_finish_t)
            margin_len = max(0.0, (course["distance"] - second_pos) / LENGTH_METERS)

        skill_events_by_horse: dict = {}
        kakari_by_horse: dict = {}
        for ev in sim.get("skillEvents", []):
            hi = ev["horseIndex"]
            if ev["skillId"] == "kakari":
                kakari_by_horse[hi] = kakari_by_horse.get(hi, 0.0) + (ev.get("duration") or 0.0)
            else:
                skill_events_by_horse.setdefault(hi, []).append(ev)

        # Pass 1: raw score + Ace/Opponent/Support modifiers (NOT Consecutive
        # -- that depends on THIS round's own win/loss, decided below).
        provisional = []   # per-horse: [lines, raw_subtotal, bonus_specs, rush_row]
        for i, (horse, team_id, ri) in enumerate(zip(horses, team_ids, ris)):
            place = place_of[i]
            lines, raw_subtotal = _score_horse(
                i, horse, ri, place, sim, course, mid_leaders, final_leaders,
                favorite_ranks, standard_time, winner_idx, margin_len, n,
                skill_events_by_horse, kakari_by_horse)
            is_mine = team_id == 1
            ace_set = ace_ids if is_mine else opp_ace_ids
            # (score_bonus_id, rate) pairs, so each modifier can be itemised
            # into every line's own bonus_array -- see _apply_line_bonuses.
            specs = []
            if support_rate:
                specs.append((_score_bonus_id(5, 0), support_rate))
            if ri["trained_chara_id"] in ace_set and ace_rate:
                specs.append((_score_bonus_id(1, 1), ace_rate))
            opp_rate = opponent_bonus_for_me if is_mine else opponent_bonus_for_them
            if opp_rate:
                specs.append((_score_bonus_id(3, 0), opp_rate))
            provisional.append([lines, raw_subtotal, specs])

        winning_team = team_ids[winner_idx]
        win_type = winning_team if winning_team in (1, 2) else 3

        # Pass 2: Consecutive Win Bonus -- only the winning side, only once
        # win/loss for THIS round is known.
        if win_type == 1:
            consecutive += 1
            bonus_rate = _consecutive_bonus_rate(consecutive)
            if bonus_rate:
                streak_id = _score_bonus_id(4, min(consecutive, 5))
                for i in range(n):
                    if team_ids[i] == 1:
                        provisional[i][2].append((streak_id, bonus_rate))
        else:
            consecutive = 0

        team_scores = {0: 0, 1: 0, 2: 0}
        chara_result_array = []
        places_by_team = {0: [], 1: [], 2: []}
        for i, (horse, team_id, ri) in enumerate(zip(horses, team_ids, ris)):
            lines, _raw_subtotal, specs = provisional[i]
            if team_id != 1:
                lines = []
            total = _apply_line_bonuses(lines, specs)
            team_scores[team_id] += total
            places_by_team[team_id].append(place_of[i])
            chara_result_array.append({
                "viewer_id": ri["viewer_id"], "frame_order": ri["frame_order"],
                "trained_chara_id": ri["trained_chara_id"], "team_id": team_id,
                "finish_order": place_of[i],
                "finish_time": int(round(sim["results"][i].get("finishTimeDisplay", sim["results"][i]["finishTimeRaw"]) * 10000)),
                "score_array": lines,
            })

        my_tr_id, my_team_result = _team_result_score(
            places_by_team[1], min(my_unit_max, len(places_by_team[1])))
        team_score_array = []
        if my_team_result:
            team_score_array.append({"raw_score_id": my_tr_id, "num": 1,
                                     "score": my_team_result, "bonus_array": []})
        team_specs = [(_score_bonus_id(3, 0), opponent_bonus_for_me),
                      (_score_bonus_id(5, 0), support_rate)]
        if consecutive >= 2:
            team_specs.append((_score_bonus_id(4, min(consecutive, 5)),
                               _consecutive_bonus_rate(consecutive)))
        my_score = team_scores[1] + _apply_line_bonuses(team_score_array, team_specs)

        race_start_params_array.append({
            "round": plan["round"], "race_instance_id": course_instance,
            "season": season, "weather": weather, "ground_condition": ground,
            "random_seed": seed,
            "race_horse_data_array": _team_race_horse_array(horses, ris),
            "self_evaluate": my_ep, "opponent_evaluate": opponent_ep,
        })
        race_result_array.append({
            "distance_type": distance_type, "race_scenario": scenario_b64,
            "round": plan["round"],
            "team_score_array": team_score_array,
            "team_total_score": my_score, "win_type": win_type,
            "current_consecutive_win_count": consecutive,
            "bonus_rate_by_next_win": (_score_bonus_rate_raw(4, min(consecutive + 1, 5))
                                       if consecutive >= 1 else 0),
            "chara_result_array": chara_result_array,
        })

    match["rounds"] = race_result_array
    match["win_boxes"] = _roll_win_boxes(
        race_result_array, random.Random(course_rng.randint(0, 2**31 - 1)),
        bool(chosen["opponent_info"].get("winning_reward_guarantee_status")))
    st["consecutive_win_count"] = consecutive
    match["start_response"] = {
        "use_item_id_array": used_item_ids, "rp_info": stamina.rp_info(full_state),
        "race_start_params_array": race_start_params_array, "race_result_array": race_result_array,
        "item_info_array": _wire_item_info(full_state, used_item_ids),
        "is_include_unsupported_race": False, "winning_reward_info_array": match["win_boxes"],
        "winning_reward_guarantee_status": chosen["opponent_info"].get("winning_reward_guarantee_status", 0),
        "last_checked_round": match.get("last_checked_round", 0), "support_card_bonus": support_raw,
        "user_team_data_array_copy": [], "user_trained_chara_array_copy": [],
        "opponent_info_copy": None, "opponent_chara_info_array_latest_copy": None,
    }
    state_store.save_state(viewer_id, full_state)
    return _ok(copy.deepcopy(match["start_response"]))


@registry.endpoint("team_stadium/replay_check")
def handle_replay_check(payload: dict) -> dict:
    """Mirrors daily_races.py's own replay_check pattern: a per-round
    "finished watching this animation" pacing echo, not a gate we enforce
    (nothing here blocks all_race_end on it -- no capture shows the real
    server ever refusing an early all_race_end call)."""
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    match = st.get("current_match") or {}
    round_num = payload.get("round")
    if type(round_num) is not int or round_num not in range(1, 6) or not match.get("rounds"):
        return _refuse()
    match["last_checked_round"] = max(match.get("last_checked_round", 0), round_num)
    state_store.save_state(viewer_id, full_state)
    return {"response_code": 1, "data_headers": {"result_code": 1, "notifications": {}}}


@registry.endpoint("team_stadium/all_race_end")
def handle_all_race_end(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    match = st.get("current_match") or {}
    rounds = match.get("rounds") or []
    if not rounds and st.get("last_end_response"):
        return _ok(copy.deepcopy(st["last_end_response"]))
    if not rounds:
        return _refuse()   # must start (and actually run the races) first

    wins = sum(1 for r in rounds if r["win_type"] == 1)
    losses = sum(r["win_type"] == 2 for r in rounds)
    match_won = wins > losses
    bonus = 0
    if wins >= 3:
        chosen = match.get("chosen") or {}
        opponent_bonus = _opponent_bonus_rate(chosen.get("evaluation_point") or 0)
        raw = _raw_score(10, 1, 1)
        bonus = raw + math.ceil(raw * opponent_bonus)
    final_total = sum(r["team_total_score"] for r in rounds) + bonus

    st["team_evaluation_point"] = _team_evaluation_point(
        st["team_data_array"], _roster_by_id(viewer_id))
    st["evaluation_peak"] = max(st.get("evaluation_peak") or 0, st["team_evaluation_point"])
    old_best_point = st.get("best_point") or 0
    st["best_point"] = max(old_best_point, final_total)
    is_update_high_score = final_total > old_best_point

    cur_class = st.get("team_class", 1)
    winning_reward_content_array = _open_win_boxes(
        full_state, match.get("win_boxes") or [], cur_class)

    st["best_team_class"] = max(st.get("best_team_class", 1), st["team_class"])

    rank = _ranking_entry(viewer_id, st)["rank"]
    _grant_rank_rewards(full_state, st)

    mvp_chara_id = 0
    best_score = -1
    for r in rounds:
        for cr in r["chara_result_array"]:
            if cr["team_id"] == 1:
                total_line = sum(s["score"] for s in cr["score_array"])
                if total_line > best_score:
                    best_score, mvp_chara_id = total_line, cr["trained_chara_id"]

    st["last_completed_start_response"] = copy.deepcopy(match.get("start_response"))
    st["current_match"] = None   # match closed -- opponent_list must run again
    archipelago.on_team_trials_races_won(full_state, wins)

    add_love_point = 2 if match_won else 1
    my_roster = _roster_by_id(viewer_id)
    love_charas = []
    selected_roster = _index_roster(match.get("user_roster") or list(my_roster.values()))
    # Official sends the top scorer's chara_id (not trained_chara_id), and 0 on a loss.
    mvp_chara_id = (bond.chara_id_for_card((selected_roster.get(mvp_chara_id) or {}).get("card_id") or 0)
                    if match_won else 0)
    for result in (h for r in rounds for h in r["chara_result_array"] if h["team_id"] == 1):
        record = selected_roster.get(result["trained_chara_id"])
        chara_id = bond.chara_id_for_card(record.get("card_id") or 0) if record else 0
        if chara_id and chara_id not in love_charas:
            love_charas.append(chara_id)
    new_chara_profile_array = []
    for chara_id in love_charas:
        bond.add_love_point(full_state, chara_id, add_love_point)
        new_chara_profile_array += bond.new_profile_entries(full_state, chara_id)
    update_user_chara_array = [dict(bond.chara_entry(full_state, c)) for c in love_charas]

    from . import campaign_walking
    walk_gauge_info = campaign_walking.gauge_info(full_state, "teamstadium")

    # Local progression policy, configurable until exact formulas are recovered.
    fan_info = []
    fielded = []
    selected_roster = _index_roster(match.get("user_roster") or list(my_roster.values()))
    for race in rounds:
        for result in race["chara_result_array"]:
            if result["team_id"] != 1:
                continue
            fielded.append(result)
            record = selected_roster.get(result["trained_chara_id"], {})
            cid = bond.chara_id_for_card(record.get("card_id", 0))
            if cid:
                fans = max(0, config.get_int("team_trials_fan_base", 100) +
                           config.get_int("team_trials_fan_place_pool", 400) // result["finish_order"])
                bond.chara_entry(full_state, cid)["fan"] += fans
                fan_info.append({"chara_id": cid, "add_fan": fans})
    friend_points = max(0, len(fielded) * config.get_int("team_trials_friend_per_runner", 5) +
                        wins * config.get_int("team_trials_friend_per_win", 2))
    _credit(full_state, 103, 98, friend_points)
    update_user_chara_array = [dict(bond.chara_entry(full_state, c)) for c in love_charas]
    st["last_end_response"] = {
        "add_friend_point": friend_points, "add_fan_info_array": fan_info,
        "add_love_point": add_love_point,
        "update_user_chara_array": update_user_chara_array,
        "reward_summary_info": None,
        "campaign_walking_gauge_info": walk_gauge_info,
        "winning_reward_content_array": winning_reward_content_array,
        "total_score_info": {"final_total_score": final_total, "all_race_result_score_bonus": bonus},
        "final_win_type": 1 if wins > losses else (2 if losses > wins else 3),
        "is_update_high_score": int(is_update_high_score),
        "ranking_rank": rank,
        "mvp_chara_id": mvp_chara_id,
        "circle_point": 0,
        "new_chara_profile_array": new_chara_profile_array,
        "ranking": {"term_id": st.get("term_id", _term_id()), "viewer_id": viewer_id, "team_class": st["team_class"],
                   "best_point": st["best_point"], "rank": rank},
        "border_line": _border_line(viewer_id, st),
        "campaign_id_array": [], "limited_shop_info": None,
        **({"add_trainer_medal": 0, "map_event_gauge_info": None, "factor_research_gauge_info": None}
           if region.PROCESS_REGION == "jp" else {}),
    }
    state_store.save_state(viewer_id, full_state)
    return _ok(copy.deepcopy(st["last_end_response"]))


@registry.endpoint("team_stadium/user_detail")
def handle_user_detail(payload: dict) -> dict:
    viewer_id = payload.get("target_viewer_id") or payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    return _ok({
        "team_stadium_user": {
            "team_class": st["team_class"], "best_team_class": st["best_team_class"],
            "best_point": st["best_point"],
        },
        "team_data_array": _wire_team_data_array(st.get("team_data_array") or []),
        "trained_chara_array": _wire_trained_chara_array(
            st.get("team_data_array") or [], _roster_by_id(viewer_id)),
    })


@registry.endpoint("team_stadium/ranking")
def handle_ranking(payload: dict) -> dict:
    viewer_id = payload["viewer_id"]
    full_state = state_store.get_state(viewer_id) or {}
    st = _team_stadium_state(full_state)
    _ensure_week(viewer_id, full_state, st)
    state_store.save_state(viewer_id, full_state)
    kind = payload.get("ranking_type", 1)
    if kind not in (1, 2, 3):
        return _refuse()
    entries = _leaderboard(viewer_id, st, all_classes=kind != 1)
    if kind == 3:
        from .. import social
        friends = {str(v) for v in social.following(viewer_id)} | {str(viewer_id)}
        entries = [e for e in entries if str(e["viewer_id"]) in friends]
    return _ok({"ranking_array": entries,
                "summary_user_info_array": [_user_info_at_friend(e["viewer_id"]) for e in entries],
                "user_friend_array": []})


@registry.endpoint("team_stadium/skip_race_skip")
def handle_skip_race_skip(payload: dict) -> dict:
    """JP client-declared combined skip flow; timing/cost remain unmeasured."""
    full_state = state_store.get_state(payload["viewer_id"]) or {}
    st = _team_stadium_state(full_state)
    if st.get("last_end_response") and st.get("last_completed_start_response"):
        return _ok({**copy.deepcopy(st["last_completed_start_response"]),
                    **copy.deepcopy(st["last_end_response"])})
    started = handle_start(payload)
    if started.get("data_headers", {}).get("result_code") != 1:
        return started
    ended = handle_all_race_end(payload)
    if ended.get("data_headers", {}).get("result_code") != 1:
        return ended
    return _ok({**started["data"], **ended["data"]})
