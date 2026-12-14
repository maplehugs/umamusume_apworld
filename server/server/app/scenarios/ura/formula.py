"""URA FINALE (1) and UNITY CUP (2) -- the home training line.

The shared line (ramen.formula.home_raw) on master's own per-level base values
(training_formula.facility_gains). Official Global Unity Cup career
(fixtures/capture_06d26c, 131 distinct home screens): 1273/1273 stat previews
and 580/580 SP, against 608/1276 and 299/580 for calculate_training_gain,
which read mood one step high (motivation 3 as +10%), every card at its max
level, and left the scouted teammates (partner id >= 1000) out of the +5% per
body.
"""

from __future__ import annotations

import math

from ... import training_formula as tf
from ..ramen import formula as RF

TARGET_SP = RF.TARGET_SP


def _base(chara_info: dict, command_id: int, level: int) -> tuple:
    """(base command, level, {target_type: value}, sp, energy) off master."""
    base_cmd = RF.SUMMER_TO_BASE.get(command_id, command_id)
    lv = 5 if command_id in RF.SUMMER_TO_BASE else max(1, min(5, int(level or 1)))
    stats, sp, energy = tf.facility_gains(int(chara_info.get("scenario_id") or 1), base_cmd, lv)
    if stats is None:
        return base_cmd, lv, {}, 0, 0
    return base_cmd, lv, {i + 1: v for i, v in enumerate(stats) if v}, sp, energy


def home_line(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
              pure_passion=(), stacks=None) -> dict:
    """{target_type: home_pre} -- floored and capped at 100, before the 1200
    halving. `pure_passion`: group cards doing friendship training anywhere;
    `stacks`: {card: past friendship trainings} for unique effect 106."""
    base_cmd, lv, row, sp, _energy = _base(chara_info, command_id, level)
    if not row:
        return {}

    def rainbow(sid, kind, cmd, bond):
        return sid in pure_passion or (kind == 1 and cmd == base_cmd and bond >= RF.FRIENDSHIP_BOND)

    raw = RF.home_raw(chara_info, base_cmd, lv, partners, card_levels,
                      table={base_cmd: {lv: row}}, sp=sp, friend_fn=rainbow)
    # Unique effects 106 / 107 add to their card's friendship bonus (as
    # calculate_training_gain had it; no capture carries either card).
    extra = 1.0
    for sid, bond in RF.facility_cards(chara_info, partners):
        kind, cmd, _r, _c = RF.card_meta(sid)
        if not rainbow(sid, kind, cmd, bond):
            continue
        clv = int((card_levels or {}).get(sid) or RF.max_level(sid))
        add = (tf._friendship_stack_bonus(sid, clv, int((stacks or {}).get(sid, 0)))
               + tf._low_energy_friendship_bonus(sid, clv, int(chara_info.get("vital") or 0)))
        if add:
            own = ((1 + RF.card_effect(sid, tf.EFFECT_FRIENDSHIP, clv) / 100)
                   * (1 + RF.unique_effect(sid, tf.EFFECT_FRIENDSHIP, bond, clv, chara_info) / 100))
            extra *= 1 + add / 100 / own
    return {tt: RF.capped(v * extra) for tt, v in raw.items()}


def displayed(chara_info: dict, target_type: int, gain: int) -> int:
    """RF.displayed, plus: the halved part of a gain that crosses 1200 is at
    least 1, so a total landing on 1201 shows in full. Official Global: 12/12
    Grand Live previews one over the line (1196 + 5 shows 5, 1199 + 2 shows
    2) and capture_06d26c's 1157 + 44 = 44; plain floor matches none."""
    shown = RF.displayed(chara_info, target_type, gain)
    if target_type <= 5:
        stat = RF.STATS[target_type - 1]
        current = int(chara_info.get(stat) or 0)
        cap = int(chara_info.get("max_wiz" if stat == "wiz" else f"max_{stat}") or 9999)
        if current + gain == tf.MAX_STAT_1200_HALVING + 1 and current + gain <= cap:
            return gain
    return shown


def home_gains(chara_info: dict, command_id: int, level: int, partners, card_levels=None,
               pure_passion=(), stacks=None) -> dict | None:
    """The home preview in calculate_training_gain's shape."""
    line = home_line(chara_info, command_id, level, partners, card_levels, pure_passion, stacks)
    if not line:
        return None
    out = {}
    for tt, pre in line.items():
        out["skill_point" if tt == TARGET_SP else RF.STATS[tt - 1]] = displayed(chara_info, tt, pre)
    base_cmd, _lv, _row, _sp, energy = _base(chara_info, command_id, level)
    cards = RF.facility_cards(chara_info, partners)
    cost = tf.training_energy(energy, base_cmd, cards, levels=card_levels)
    if cost < 0 and any(sid in pure_passion or (RF.card_meta(sid)[0] == 1 and RF.card_meta(sid)[1] == base_cmd
                                                and bond >= RF.FRIENDSHIP_BOND) for sid, bond in cards):
        # 113 (Light Hello): a further cut when a friendship training triggers here.
        pct = sum(tf.friendship_energy_down(sid, int((card_levels or {}).get(sid) or RF.max_level(sid)))
                  for sid, _b in cards)
        cost = -int(math.floor(-cost * max(0.0, 1 - pct / 100) + 1e-9))
    out["energy_cost"] = cost
    return out


def demo() -> None:
    ci = {"scenario_id": 2, "wiz": 1157, "max_wiz": 1800, "speed": 1199, "max_speed": 1200}
    assert displayed(ci, 5, 44) == 44 and displayed(ci, 5, 45) == 44 and displayed(ci, 5, 46) == 44
    assert displayed(ci, 5, 47) == 45 and displayed(ci, 5, 43) == 43
    assert displayed(ci, 1, 2) == 1      # the hard cap still wins
    assert displayed(ci, 30, 44) == 44


if __name__ == "__main__":
    demo()
