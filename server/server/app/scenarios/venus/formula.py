"""GRAND MASTERS (scenario 5) -- the training numbers: the home preview, its
energy, and the scenario's bonus line on top of it.

Fitted to the real JP server (docs/JP_GRAND_MASTERS_SCENARIO.md §5):

    home   = Ramen's formula (ramen.formula.home_raw) on this scenario's own
             per-level base values (base SP 5); the group card 30137 rainbows
             only while its Pure Passion (condition 102) is up; under Byerley's
             wisdom every card is a friendship card; under Darley's every
             facility trains at "level 6"                   2,603/2,625 previews
    energy = speed -19..-25, the rest -20..-26 by level, wit +5; Darley's
             wisdom uses the level-5 cost                          2,100/2,100
    bonus  = floor((home + F_t) x (1 + G/100)) - home   (F_t the slots' +N of
             type t, G the goddesses' training effect), halved above 1200 like
             Ramen's bonus                                          801/805
    energy line = ceil(|shown cost| x Darley's energy-down% / 100)  1,412/1,412
"""

from __future__ import annotations

import math

from ... import region
from ... import training_formula as tf
from ..ramen import formula as RF
from . import master as M

TRAINING_COMMANDS = RF.TRAINING_COMMANDS
SUMMER_TO_BASE = RF.SUMMER_TO_BASE
BASE_TO_SUMMER = RF.BASE_TO_SUMMER
STATS = RF.STATS
TARGET_SP = RF.TARGET_SP
TARGET_ENERGY = RF.TARGET_ENERGY

# FACILITY BASE VALUES PER LEVEL {command: {level: {target_type: value}}}.
# Level 1 and level 5 (= summer 601-605) are master's single_mode_training_effect
# rows for scenario 5; levels 2-4 are fitted from 6 careers' previews. Level 6
# is what Darley's wisdom trains at (§4.2): 4 samples per facility, 18/20.
BASE = {
    101: {1: {1: 10, 3: 3}, 2: {1: 11, 3: 3}, 3: {1: 12, 3: 3}, 4: {1: 13, 3: 4},
          5: {1: 14, 3: 5}, 6: {1: 15, 3: 6}},
    105: {1: {2: 8, 4: 6}, 2: {2: 9, 4: 6}, 3: {2: 10, 4: 6}, 4: {2: 11, 4: 7},
          5: {2: 12, 4: 8}, 6: {2: 13, 4: 9}},
    102: {1: {2: 4, 3: 9}, 2: {2: 4, 3: 10}, 3: {2: 4, 3: 11}, 4: {2: 5, 3: 12},
          5: {2: 6, 3: 13}, 6: {2: 7, 3: 14}},
    103: {1: {1: 2, 3: 3, 4: 9}, 2: {1: 2, 3: 3, 4: 10}, 3: {1: 2, 3: 3, 4: 11},
          4: {1: 3, 3: 3, 4: 12}, 5: {1: 3, 3: 4, 4: 13}, 6: {1: 4, 3: 5, 4: 14}},
    106: {1: {1: 2, 5: 8}, 2: {1: 2, 5: 9}, 3: {1: 2, 5: 10}, 4: {1: 3, 5: 11},
          5: {1: 4, 5: 12}, 6: {1: 5, 5: 13}},
}
# The same rows with every level reading as level 6 -- what home_raw is handed
# on Darley's wisdom turn (summer included: the camp ids read level 5 there).
LV6 = {cmd: {lv: dict(rows[6]) for lv in range(1, 6)} for cmd, rows in BASE.items()}
BASE_SP = 5
ENERGY = {101: {1: -19, 2: -20, 3: -21, 4: -23, 5: -25}}
ENERGY_DEFAULT = {1: -20, 2: -21, 3: -22, 4: -24, 5: -26}
SUMMER_ENERGY = {601: -25, 602: -26, 603: -26, 604: -26}
WIT_ENERGY = 5
FRIENDSHIP_BOND = RF.FRIENDSHIP_BOND
GROUP_TYPE = 3


def level_of(command_id: int, level: int) -> int:
    return 5 if command_id in SUMMER_TO_BASE else max(1, min(5, int(level or 1)))


def friend_fn(chara_info: dict, command_id: int, all_friend: bool = False):
    """The friendship test for this facility: a normal card of its own type at
    bond 80; the group card anywhere at bond 80 while Pure Passion is up
    (10/10 rainbows while up, 0/45 otherwise); every card under Byerley."""
    base = SUMMER_TO_BASE.get(command_id, command_id)
    passion = M.PURE_PASSION in set(chara_info.get("chara_effect_id_array") or ())

    def fn(sid, kind, cmd, bond):
        if all_friend:
            return True
        if kind == 1:
            return cmd == base and bond >= FRIENDSHIP_BOND
        # Official Global: she rainbows on Pure Passion alone (x1.2 at bond 43).
        return kind == GROUP_TYPE and passion and (bond >= FRIENDSHIP_BOND or region.CURRENT_REGION.get() == "global")
    return fn


def is_friendship_training(chara_info: dict, command_id: int, partners,
                           all_friend: bool = False) -> bool:
    fn = friend_fn(chara_info, command_id, all_friend)
    for sid, bond in RF.facility_cards(chara_info, partners):
        kind, cmd, _r, _c = RF.card_meta(sid)
        if fn(sid, kind, cmd, bond):
            return True
    return False


def home_raw(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
             *, all_friend: bool = False, level6: bool = False) -> dict:
    return RF.home_raw(chara_info, command_id, level, partners, card_levels,
                       table=LV6 if level6 else BASE, sp=BASE_SP,
                       friend_fn=friend_fn(chara_info, command_id, all_friend))


def home_line(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
              **kw) -> dict:
    """{target_type: home_pre} -- floored and capped at 100, before the 1200
    halving (the value the bonus line is computed against)."""
    raw = home_raw(chara_info, command_id, level, partners, card_levels, **kw)
    return {tt: RF.capped(v) for tt, v in raw.items()}


def energy_down_factors(chara_info: dict, partners, card_levels=None) -> list:
    out = []
    for sid, bond in RF.facility_cards(chara_info, partners):
        lv = int((card_levels or {}).get(sid) or RF.max_level(sid))
        base = RF.card_effect(sid, tf.EFFECT_ENERGY_COST_DOWN, lv)
        if base > 0:
            out.append(1 - base / 100)
        gated = tf.bond_gated_effect(sid, tf.EFFECT_ENERGY_COST_DOWN, bond, lv)
        if gated > 0:
            out.append(1 - gated / 100)
    return out


def base_energy(command_id: int, level: int, level6: bool = False) -> int:
    base_cmd = SUMMER_TO_BASE.get(command_id, command_id)
    if base_cmd == 106:
        return WIT_ENERGY
    if command_id in SUMMER_ENERGY and not level6:
        return SUMMER_ENERGY[command_id]
    lv = 5 if level6 else level_of(command_id, level)
    return ENERGY.get(base_cmd, ENERGY_DEFAULT).get(lv, -20)


def energy(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
           level6: bool = False, all_friend: bool = False) -> int:
    base = base_energy(command_id, level, level6)
    if base < 0:
        mult = 1.0
        for f in energy_down_factors(chara_info, partners, card_levels):
            mult *= f
        # Light Hello's 113: 30% off when another card's friendship training
        # triggers in her facility, in the same product (official Global: level 3
        # speed 21 x 0.9 x 0.7 = 13, not floor(18.9) x 0.7 = 12; alone under
        # Byerley's wisdom she gets nothing).
        fn = friend_fn(chara_info, command_id, all_friend)
        cards = RF.facility_cards(chara_info, partners)
        if any(RF.card_meta(sid)[0] != 2 and fn(sid, *RF.card_meta(sid)[:2], bond) for sid, bond in cards):
            pct = sum(tf.friendship_energy_down(sid, int((card_levels or {}).get(sid) or RF.max_level(sid)))
                      for sid, _b in cards)
            mult *= max(0.0, 1 - pct / 100)
        return -int(math.floor(-base * mult + 1e-9))
    # Wit gives energy, plus each friendship card's wit recovery (type 31) --
    # with GM's friendship test, so the group card adds its own under Pure
    # Passion (11/11 previews that read 2 high otherwise).
    fn = friend_fn(chara_info, command_id, all_friend)
    total = 0.0
    for sid, bond in RF.facility_cards(chara_info, partners):
        kind, cmd, _r, _c = RF.card_meta(sid)
        if fn(sid, kind, cmd, bond):
            lv = int((card_levels or {}).get(sid) or RF.max_level(sid))
            total += (max(0.0, RF.card_effect(sid, tf.EFFECT_WIT_RECOVERY, lv))
                      + tf.bond_gated_effect(sid, tf.EFFECT_WIT_RECOVERY, bond, lv))
    return base + int(round(total))


def home_gains(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
               *, all_friend: bool = False, level6: bool = False) -> dict | None:
    """The home preview in calculate_training_gain's shape."""
    line = home_line(chara_info, command_id, level, partners, card_levels,
                     all_friend=all_friend, level6=level6)
    if not line:
        return None
    out = {}
    for tt, pre in line.items():
        shown = RF.displayed(chara_info, tt, pre)
        out["skill_point" if tt == TARGET_SP else STATS[tt - 1]] = shown
    out["energy_cost"] = energy(chara_info, command_id, level, partners, card_levels, level6, all_friend)
    return out


def bonus_params(chara_info: dict, command_id: int, level: int, partners, card_levels=None, *,
                 slot_bonus: dict, training_pct: int, energy_down: int,
                 all_friend: bool = False, level6: bool = False) -> list:
    """venus_data_set.command_info_array[].params_inc_dec_info_array for one
    facility (§5.2, §5.3). `slot_bonus` is {type 1-6: F_t}; F_t lands only on
    a target the facility trains (SP on all of them)."""
    line = home_line(chara_info, command_id, level, partners, card_levels,
                     all_friend=all_friend, level6=level6)
    out = []
    for tt in sorted(line):
        home = line[tt]
        f = int(slot_bonus.get(M.TYPE_SP if tt == TARGET_SP else tt, 0))
        if home <= 0 and not f:
            continue
        total = int(math.floor((home + f) * (1 + training_pct / 100) + 1e-9))
        lift = total - home
        if lift <= 0:
            continue
        shown = RF._shown_bonus(chara_info, tt, home, lift)
        if shown > 0:
            out.append({"target_type": tt, "value": shown})
    if energy_down:
        cost = energy(chara_info, command_id, level, partners, card_levels, level6, all_friend)
        if cost < 0:
            refund = int(math.ceil(-cost * energy_down / 100 - 1e-9))
            # A cost past the energy left eats the refund first (official Global:
            # energy 21, cost 23 shows 2 of its 4; cost 25 shows none).
            refund -= max(0, -cost - int(chara_info.get("vital") or 0))
            if refund > 0:
                out.append({"target_type": TARGET_ENERGY, "value": refund})
    return out
