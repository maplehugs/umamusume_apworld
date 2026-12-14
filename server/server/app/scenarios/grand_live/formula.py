"""GRAND LIVE (scenario 3) -- the training numbers, fitted to 60 official
Global careers (55,445 distinct facility previews):

    home   = Ramen's formula (ramen.formula.home_raw) on this scenario's own
             per-level base values (SP 4, wit 5), songs NOT included
                                                   stats 121,968/121,987, SP all
    energy = speed -19..-25, the rest -20..-26 by level, wit +5; the cards'
             energy-down and Light Hello's friendship 30% in ONE product, floored
                                                                 55,445/55,445
    songs  = round((home + Extra Stat Gain) x (1 + Friendship Bonus%)) - home,
             the % only on a friendship training; served as live_data_set's own
             line and paid on top of home_info's      stats 58,332/58,334, SP all

The 19 home misses are one preview (speed lv2 with cards 20033 + 30010: the
product is 22.9997 and official shows 23); the 2 bonus misses follow from it.
"""

from __future__ import annotations

import math

from ... import training_formula as tf
from ..ramen import formula as RF
from . import impl as GL

SUMMER_TO_BASE = RF.SUMMER_TO_BASE
TARGET_SP = RF.TARGET_SP

# FACILITY BASE VALUES PER LEVEL {command: {level: {target_type: value}}}.
# Levels 1 and 5 (= summer 601-605) are master's single_mode_training_effect
# rows for scenario 3; levels 2-4 are fitted from the official previews.
BASE = {
    101: {1: {1: 8, 3: 4}, 2: {1: 9, 3: 4}, 3: {1: 10, 3: 4}, 4: {1: 11, 3: 5}, 5: {1: 12, 3: 6}},
    105: {1: {2: 8, 4: 6}, 2: {2: 9, 4: 6}, 3: {2: 10, 4: 6}, 4: {2: 11, 4: 7}, 5: {2: 12, 4: 8}},
    102: {1: {2: 4, 3: 9}, 2: {2: 4, 3: 10}, 3: {2: 4, 3: 11}, 4: {2: 5, 3: 12}, 5: {2: 6, 3: 13}},
    103: {1: {1: 2, 3: 2, 4: 7}, 2: {1: 2, 3: 2, 4: 8}, 3: {1: 2, 3: 2, 4: 9},
          4: {1: 3, 3: 2, 4: 10}, 5: {1: 3, 3: 3, 4: 11}},
    106: {1: {1: 2, 5: 6}, 2: {1: 2, 5: 7}, 3: {1: 2, 5: 8}, 4: {1: 3, 5: 9}, 5: {1: 4, 5: 10}},
}
SP = {106: 5}
SP_DEFAULT = 4
ENERGY = {101: {1: -19, 2: -20, 3: -21, 4: -23, 5: -25}}
ENERGY_DEFAULT = {1: -20, 2: -21, 3: -22, 4: -24, 5: -26}
WIT_ENERGY = 5


def _level(command_id: int, level: int) -> int:
    return 5 if command_id in SUMMER_TO_BASE else max(1, min(5, int(level or 1)))


def song_bonus(live_data_set: dict) -> dict:
    """{target_type: +N} from training_bonus_array (its SP is type 6)."""
    return {TARGET_SP if int(b["target_type"]) == 6 else int(b["target_type"]): int(b["effect_value"])
            for b in (live_data_set or {}).get("training_bonus_array") or ()}


def friendship_pct(live_data_set: dict) -> int:
    bonuses = GL._song_bonuses()
    return sum(v for k, v in (bonuses.get(int(s), (0, 0)) for s in
                              (live_data_set or {}).get("effected_live_id_array") or ())
               if k == GL.LIVE_BONUS_FRIENDSHIP)


def lines(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
          *, bonus: dict | None = None, friend_pct: int = 0) -> tuple:
    """({target_type: plain home}, {target_type: home with the songs}) --
    floored and capped at 100, before the 1200 halving."""
    base_cmd = SUMMER_TO_BASE.get(command_id, command_id)
    sp = SP.get(base_cmd, SP_DEFAULT)
    plain = RF.home_raw(chara_info, command_id, level, partners, card_levels, table=BASE, sp=sp)
    rainbow = RF.is_friendship_training(chara_info, command_id, partners)
    pct = friend_pct if rainbow else 0
    home = {tt: RF.capped(v) for tt, v in plain.items()}
    out = {tt: ((v + (bonus or {}).get(tt, 0)) * (100 + pct) + 50) // 100 for tt, v in home.items()}
    return home, out


def shown(chara_info: dict, target_type: int, gain: int) -> int:
    """A gain as paid: RF.displayed, except that the halved part of a gain
    CROSSING 1200 is at least 1 (official: 1199 + 2 shows 2, 1196 + 6 shows 5;
    18/18)."""
    if target_type > 5 or gain <= 0:
        return RF.displayed(chara_info, target_type, gain)
    stat = RF.STATS[target_type - 1]
    cur = int(chara_info.get(stat) or 0)
    room = tf.MAX_STAT_1200_HALVING - cur
    if not 0 < room < gain:
        return RF.displayed(chara_info, target_type, gain)
    cap = int(chara_info.get("max_wiz" if stat == "wiz" else f"max_{stat}") or 9999)
    return min(room + max(1, (gain - room) // 2), cap - cur)


def energy(chara_info: dict, command_id: int, level: int, partners, card_levels=None) -> int:
    base_cmd = SUMMER_TO_BASE.get(command_id, command_id)
    cards = RF.facility_cards(chara_info, partners)
    if base_cmd == 106:
        return tf.training_energy(WIT_ENERGY, base_cmd, [(s, b, None) for s, b in cards])
    base = ENERGY.get(base_cmd, ENERGY_DEFAULT)[_level(command_id, level)]
    mult = 1.0
    for sid, bond in cards:
        lv = int((card_levels or {}).get(sid) or RF.max_level(sid))
        for v in (RF.card_effect(sid, tf.EFFECT_ENERGY_COST_DOWN, lv),
                  tf.bond_gated_effect(sid, tf.EFFECT_ENERGY_COST_DOWN, bond, lv)):
            if v > 0:
                mult *= 1 - v / 100
    if RF.is_friendship_training(chara_info, command_id, partners):
        pct = sum(tf.friendship_energy_down(sid, int((card_levels or {}).get(sid) or RF.max_level(sid)))
                  for sid, _b in cards)
        mult *= max(0.0, 1 - pct / 100)
    return -int(math.floor(-base * mult + 1e-9))


def card_levels_of(chara_info: dict) -> dict:
    return {int(c["support_card_id"]): tf.card_level(c["support_card_id"], c.get("exp") or 0,
                                                     c.get("limit_break_count"))
            for c in chara_info.get("support_card_array") or ()}


def home_gains(chara_info: dict, command_id: int, level: int, partners,
               card_levels: dict | None = None) -> dict | None:
    """The home preview in calculate_training_gain's shape. The songs are NOT
    in it: official serves them as live_data_set's own line."""
    plain, _full = lines(chara_info, command_id, level, partners, card_levels)
    if not plain:
        return None
    out = {"skill_point" if tt == TARGET_SP else RF.STATS[tt - 1]: shown(chara_info, tt, v)
           for tt, v in plain.items()}
    out["energy_cost"] = energy(chara_info, command_id, level, partners, card_levels)
    return out


def bonus_params(chara_info: dict, command_id: int, level: int, partners,
                 card_levels: dict | None = None, *, bonus: dict | None = None,
                 friend_pct: int = 0) -> list:
    """live_data_set.command_info_array[].params_inc_dec_info_array: what the
    songs add on top of the home line, halved past 1200 like Ramen's bonus."""
    plain, full = lines(chara_info, command_id, level, partners, card_levels,
                        bonus=bonus, friend_pct=friend_pct)
    out = []
    for tt in sorted(full):
        if full[tt] > plain[tt]:
            d = RF._shown_bonus(chara_info, tt, plain[tt], full[tt] - plain[tt])
            if d > 0:
                out.append({"target_type": tt, "value": d})
    return out


def preview(chara_info: dict, live_data_set: dict, command: dict):
    """(home params {target_type: value}, failure_rate, bonus params) for one
    official home_info command -- what the checks compare."""
    cmd, level, partners = command["command_id"], command["level"], command["training_partner_array"]
    levels = card_levels_of(chara_info)
    plain, full = lines(chara_info, cmd, level, partners, levels,
                        bonus=song_bonus(live_data_set), friend_pct=friendship_pct(live_data_set))
    home = {tt: shown(chara_info, tt, v) for tt, v in plain.items()}
    home[RF.TARGET_ENERGY] = energy(chara_info, cmd, level, partners, levels)
    bonus = {p["target_type"]: p["value"] for p in bonus_params(
        chara_info, cmd, level, partners, levels, bonus=song_bonus(live_data_set),
        friend_pct=friendship_pct(live_data_set))}
    base_cmd = SUMMER_TO_BASE.get(cmd, cmd)
    by_pos = RF.deck(chara_info)
    fail = tf.failure_rate(chara_info.get("vital", 100), command_id=cmd, facility_level=level,
                           conditions=chara_info.get("chara_effect_id_array"),
                           facility_cards=[(by_pos[p], levels.get(by_pos[p])) for p in partners if p in by_pos])
    return home, fail, bonus
