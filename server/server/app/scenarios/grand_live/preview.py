"""GRAND LIVE (scenario 3) -- the per-facility TOKEN preview, and banking it.

The scenario's command_info() and award_training_gains() hooks. Lifted out of
handlers/single_mode_team.py, where they sat among the shared career code they
borrow from; that code is reached through _smt(), a deferred import, because
single_mode_team imports the scenario registry.
"""

from __future__ import annotations

import copy
import logging
import random

from ... import training_formula
from . import impl as grand_live

log = logging.getLogger("uma-server")

# full_state key for the cached per-turn preview. The client is shown this roll
# and then trains against it, so exec_command banks THIS, never a fresh roll.
PREVIEW_KEY = "grand_live_token_preview"


def _smt():
    from ...handlers import single_mode_team
    return single_mode_team


def command_info(full_state: dict, chara_info: dict, home_commands):
    """live_data_set.command_info_array -- the per-facility TOKEN preview, the
    exact parallel of home_info's per-facility STAT preview.

    The roll is CACHED per turn: the client shows this preview and then trains
    against it, so re-rolling the colour on the next response would mean the
    player banks a different token than the one they were promised.

    Returns (commands, rolled) -- `rolled` tells the caller a NEW roll was made
    and therefore needs persisting."""
    smt = _smt()
    turn = chara_info.get("turn")
    cache = full_state.get(PREVIEW_KEY)
    if isinstance(cache, dict) and cache.get("turn") == turn:
        commands = copy.deepcopy(cache.get("commands") or [])
        changed = _song_params(full_state, chara_info, home_commands, commands)
        if changed:
            cache["commands"] = copy.deepcopy(commands)
        return commands, changed

    rng = random.Random(f"{chara_info.get('single_mode_chara_id')}:{turn}")
    by_id = {c.get("command_id"): c for c in (home_commands or [])
             if isinstance(c, dict)}
    # Before the lessons unlock the facilities show NO token icons at all --
    # 0 of 5 through turn 4 in the capture, 5 of 5 from turn 5, i.e. the turn
    # after "Bring Back the Grand Concert!". Showing them early advertised a
    # currency the player can't spend yet (live-reported).
    if not grand_live.tokens_visible(full_state, turn):
        commands = [{"command_type": 1, "command_id": cmd,
                     "performance_inc_dec_info_array": [],
                     "params_inc_dec_info_array": []}
                    for cmd in grand_live.TRAINING_COMMAND_IDS]
        return commands, False
    commands = []
    for cmd in grand_live.TRAINING_COMMAND_IDS:
        entry = by_id.get(cmd)
        served = cmd
        if entry is None:                       # summer camp serves 601-605
            camp_id = smt._CAMP_ID_BY_BASE.get(cmd)
            entry = by_id.get(camp_id)
            if entry is not None:
                served = camp_id
        partners = list((entry or {}).get("training_partner_array") or [])
        rainbow = _is_rainbow_training(chara_info, partners, cmd)
        # Facility level feeds the token formula's base (S + F), so read the
        # level the screen is actually showing rather than assuming 1.
        level = (entry or {}).get("level") or 1
        commands.append({
            "command_type": 1, "command_id": served,
            "performance_inc_dec_info_array": grand_live.token_preview(
                cmd, _support_chara_ids(chara_info, partners), rainbow, rng,
                facility_level=level,
                supporter_count=_supporter_count(partners),
                link_supporters=sum(1 for p in partners
                                    if int(p or 0) in grand_live.link_chara_ids())),
            "params_inc_dec_info_array": [],
        })
    _song_params(full_state, chara_info, home_commands, commands)
    full_state[PREVIEW_KEY] = {"turn": turn,
                                     "commands": copy.deepcopy(commands)}
    return commands, True


def _song_params(full_state: dict, chara_info: dict, home_commands, commands) -> bool:
    """Fill each facility's params_inc_dec_info_array: what the songs add on
    top of home_info's line (formula.bonus_params). The colour roll is cached
    per turn; this is recomputed on every response, as official does (a song
    bought mid-turn shows at once). Returns whether anything changed."""
    from . import formula
    by_id = {c.get("command_id"): c for c in (home_commands or []) if isinstance(c, dict)}
    st = grand_live.state(full_state)
    bonus = {formula.TARGET_SP if int(k) == 6 else int(k): int(v)
             for k, v in (st.get("training_bonus") or {}).items() if v}
    pct = grand_live.friendship_bonus_pct(full_state)
    levels = _smt()._deck_support_card_levels(chara_info)
    changed = False
    for entry in commands:
        home = by_id.get(entry.get("command_id"))
        if not home or not home.get("is_enable", 1):
            continue                 # no screen to compute from: keep the last
        params = formula.bonus_params(
            chara_info, home["command_id"], home.get("level") or 1,
            home.get("training_partner_array") or [], levels,
            bonus=bonus, friend_pct=pct) if (bonus or pct) else []
        if params != entry.get("params_inc_dec_info_array"):
            entry["params_inc_dec_info_array"] = params
            changed = True
    return changed


def _support_chara_ids(chara_info: dict, positions) -> list:
    """The character ids of the SUPPORT CARDS standing in these deck positions.

    Scenario NPCs (Tazuna 101, the Director 102, the Reporter 103, ...) share the
    partner list but are NOT support cards, so they are dropped; recruited
    supporters are counted separately by _supporter_count, because they add to
    C but never earn the link bonus."""
    by_pos = {c.get("position"): c.get("support_card_id")
              for c in (chara_info.get("support_card_array") or [])}
    out = []
    for pos in positions:
        card_id = by_pos.get(pos)
        if card_id:
            # The card's CHARACTER, from master -- not id // 100 (20009 is
            # Bourbon 1026). `WIRE` 19,498/19,498 official token previews with
            # the link +2 on Bourbon's and Light Hello's cards.
            out.append(int(grand_live.support_card_chara(card_id) or 0))
    return out


def _supporter_count(positions) -> int:
    """Recruited scenario supporters standing in the facility. They ride the
    partner array under their own chara_id (>= 1000), and they DO count toward
    C -- the capture's lone Smart Falcon pays 11 on a lvl-1 facility, not 10.
    The fixed NPCs (101-106: Director, Reporter, ...) do not."""
    return sum(1 for pos in positions if int(pos or 0) >= 1000)


def _is_rainbow_training(chara_info: dict, positions, command_id: int) -> bool:
    """Friendship (rainbow) training: a support at bond >= 80 standing in its
    OWN specialty facility. That is what doubles token throughput, so it decides
    whether this facility pays one colour or two.

    The specialty match is NOT optional -- bond >= 80 alone would call a Speed
    card parked in the Guts facility a rainbow and hand out double tokens for a
    training that isn't one. Same rule training_formula applies for the stat
    gains (`card_type_num == fac and bond >= 80`), read from the same tables so
    the two can't drift."""
    smt = _smt()
    facility = training_formula._facility_index_for(command_id)
    if facility is None:
        return False
    by_pos = {c.get("position"): c.get("support_card_id")
              for c in (chara_info.get("support_card_array") or [])}
    for pos in positions:
        if smt._bond_of(chara_info, pos) < _RAINBOW_BOND:
            continue
        card = training_formula.CARD_BY_ID.get(str(by_pos.get(pos)))
        if card is None:
            continue
        card_type = card.get("type")
        if card_type in training_formula.CARD_TYPE_NAMES and \
                training_formula.CARD_TYPE_NAMES.index(card_type) == facility:
            return True
    return False


_RAINBOW_BOND = 80


def award_tokens(full_state: dict, chara_info: dict, payload: dict) -> None:
    """Credit this turn's performance tokens after a real facility training.

    Only command_type 1 on a training facility pays: Rest, outings, the
    infirmary and races produce no tokens, which is exactly why pressing Rest is
    the scenario's actual loss condition.

    Reached as the scenario's award_training_gains hook, so it runs only for a
    Grand Live career -- the is_active guard it used to open with is now the
    registry lookup that found this scenario."""
    if payload.get("command_type") != 1:
        return
    command_id = payload.get("command_id")
    if grand_live.CAMP_BASE.get(command_id, command_id) not in grand_live.TRAINING_COMMAND_IDS:
        return
    cache = full_state.get(PREVIEW_KEY) or {}
    if cache.get("turn") != payload.get("current_turn"):
        return          # no preview was shown for this turn; promise nothing
    for entry in cache.get("commands") or ():
        if entry.get("command_id") == command_id:
            grand_live.award_tokens(full_state, entry.get("performance_inc_dec_info_array"))
            return
