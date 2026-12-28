"""Unit tests for the pure game math in calculator.py.

Run from the repo root: ``pytest maki/cogs/legion/tests/``
"""

import random

import pytest

from maki.cogs.legion.calculator import (
    CombatantStats,
    apply_mastery_drain,
    apply_mastery_gain,
    buff_would_downgrade,
    carry_bonus,
    reinforce_stats,
    reinforce_tries,
    roll_win_shards,
    craft_double_chance,
    craft_mastery_pts,
    drainable_exp,
    eval_formula,
    gather_payout_chunks,
    get_mob_stats,
    mastery_erosion_pts,
    mastery_level_cost,
    put_stat_buff,
    quality_from_mutations,
    roll_drops,
    roll_mutations,
    tier_multiplier,
    zero_sum_pts,
)
from maki.cogs.legion.constants import (
    CRAFT_DOUBLE_CHANCE_PER_LEVEL,
    MASTERY_EROSION_GRACE_HOURS,
    MASTERY_EROSION_PER_DAY,
    MASTERY_EXP_BASE,
    MASTERY_HARD_CAP,
    MASTERY_SOFT_CAP,
    MUTATION_MAX,
    MUTATION_MIN,
    WeaponQuality,
)


# --- eval_formula -----------------------------------------------------------


def _stats():
    player = CombatantStats(
        attack=50, defense=20, speed=10, health=30, max_health=100, taunt=3
    )
    target = CombatantStats(
        attack=5, defense=5, speed=5, health=200, max_health=1000, taunt=0
    )
    return {
        "atk": 50,
        "attack": 50,
        "def": 20,
        "defense": 20,
        "speed": 10,
        "hp": 30,
        "max_hp": 100,
        "player": player,
        "target": target,
    }


def test_plain_numbers_pass_through():
    assert eval_formula(20) == 20
    assert eval_formula(19.6) == 20
    assert eval_formula("20") == 20


def test_legacy_flat_vars():
    assert eval_formula("{atk} + 6", _stats()) == 56
    assert eval_formula("{def}*15%", _stats()) == 3
    assert eval_formula("{atk}*10% + 20", _stats()) == 25


def test_player_namespace():
    assert eval_formula("{player.attack}*20% + 5", _stats()) == 15
    assert eval_formula("{player.defense}+20", _stats()) == 40


def test_shield_key():
    stats = _stats()
    stats["player"].shield = 40
    assert eval_formula("{player.shield}*50%", stats) == 20
    assert eval_formula("{target.shield}", stats) == 0


def test_target_namespace():
    assert eval_formula("{target.health}*3%", _stats()) == 6
    assert eval_formula("{target.max_health}*2%", _stats()) == 20
    # missing_health is derived: max_health - health = 800
    assert eval_formula("{target.missing_health}*5%", _stats()) == 40


def test_unknown_variable_raises():
    with pytest.raises(ValueError):
        eval_formula("{nonsense}", _stats())
    with pytest.raises(ValueError):
        eval_formula("{player.nonsense}", _stats())
    with pytest.raises(ValueError):
        eval_formula("{player.__class__}", _stats())


def test_missing_namespace_raises():
    # A passive validated without a target must reject {target.*}.
    stats = _stats()
    del stats["target"]
    with pytest.raises(ValueError):
        eval_formula("{target.health}*3%", stats)


def test_disallowed_syntax_raises():
    with pytest.raises(ValueError):
        eval_formula("__import__('os')", {})
    with pytest.raises(ValueError):
        eval_formula("(1).__class__", {})


# --- mob scaling --------------------------------------------------------------


class _FakeMob:
    base_hp = 100
    base_atk = 10
    base_def = 5
    base_speed = 6


def test_party_size_scales_hp_hard_but_atk_gently():
    solo = get_mob_stats(_FakeMob, 3, 1)
    five = get_mob_stats(_FakeMob, 3, 5)
    assert five["hp"] > solo["hp"] * 1.5  # HP scales hard
    # atk uses the LOW modifier: 5 players may only add ~20%, never double
    assert five["atk"] <= solo["atk"] * 1.25


# --- mastery math ---------------------------------------------------------


def test_gain_levels_up_and_hard_cap_discards():
    level, exp, gained = apply_mastery_gain(0, 0, mastery_level_cost(1))
    assert (level, exp, gained) == (1, 0, 1)
    # hard cap: overflow exp is discarded, exp pinned to 0
    level, exp, gained = apply_mastery_gain(MASTERY_HARD_CAP - 1, 0, 10**9)
    assert (level, exp) == (MASTERY_HARD_CAP, 0)
    level, exp, gained = apply_mastery_gain(MASTERY_HARD_CAP, 0, 50)
    assert (level, exp, gained) == (MASTERY_HARD_CAP, 0, 0)


def test_drain_never_breaches_soft_cap_floor():
    # at the floor: nothing to drain
    assert drainable_exp(MASTERY_SOFT_CAP, 0) == 0
    level, exp, drained, lost = apply_mastery_drain(MASTERY_SOFT_CAP, 0, 999)
    assert (level, exp, drained, lost) == (MASTERY_SOFT_CAP, 0, 0, 0)
    # one level above the floor: drain eats exp then the level, stops at floor
    above = mastery_level_cost(MASTERY_SOFT_CAP + 1)
    level, exp, drained, lost = apply_mastery_drain(MASTERY_SOFT_CAP + 1, 5, 10**6)
    assert (level, exp) == (MASTERY_SOFT_CAP, 0)
    assert drained == above + 5
    assert lost == 1


def test_erosion_grace_window():
    grace = MASTERY_EROSION_GRACE_HOURS * 3600
    assert mastery_erosion_pts(grace - 1) == 0
    assert mastery_erosion_pts(grace + 86400) == MASTERY_EROSION_PER_DAY


# --- craft ------------------------------------------------------------------


def test_craft_double_chance_linear_and_clamped():
    assert craft_double_chance(0) == 0
    assert craft_double_chance(-3) == 0
    assert craft_double_chance(4) == pytest.approx(4 * CRAFT_DOUBLE_CHANCE_PER_LEVEL)
    assert craft_double_chance(10**6) == 1.0


def test_quality_tiers():
    assert quality_from_mutations({}) == WeaponQuality.STANDARD
    assert quality_from_mutations({"1": 125, "2": 125}) == WeaponQuality.MASTERWORK
    assert quality_from_mutations({"1": 104}) == WeaponQuality.FINE
    assert quality_from_mutations({"1": 100}) == WeaponQuality.STANDARD
    assert quality_from_mutations({"1": 75}) == WeaponQuality.CRUDE
    assert quality_from_mutations({"1": 150}) == WeaponQuality.UNIQUE
    assert quality_from_mutations({"1": 180}) == WeaponQuality.LEGENDARY
    assert quality_from_mutations({"1": 210}) == WeaponQuality.MYTHIC


def test_roll_mutations_range_and_keys():
    rng = random.Random(42)
    muts = roll_mutations([7, 8], legion_level=0, rng=rng)
    assert set(muts) == {"7", "8"}  # stringified for JSON round-trips
    assert all(MUTATION_MIN <= v <= MUTATION_MAX for v in muts.values())


def test_tier_multiplier_clamps():
    assert tier_multiplier(0) == 100
    assert tier_multiplier(1) == 100
    assert tier_multiplier(5) == 150
    assert tier_multiplier(99) == 150


# --- gathering -----------------------------------------------------------------


def test_gather_payout_capped_by_bag():
    # level 0 bag = 4h: 12 chunks of 20min, 1 mastery pt each -- even for a week AFK
    chunks, pts = gather_payout_chunks(7 * 24 * 60, gather_level=0)
    assert (chunks, pts) == (12, 12)
    # short session: partial chunks floor away
    chunks, pts = gather_payout_chunks(59, gather_level=0)
    assert (chunks, pts) == (2, 2)


class _Yield:
    def __init__(self, material_id, weight=1):
        self.material_id, self.weight = material_id, weight
        self.min_qty = self.max_qty = 1


def test_empty_weight_makes_rolls_miss():
    rng = random.Random(1)
    assert roll_drops([_Yield(1)], 1000, rng) == {1: 1000}
    hits = roll_drops([_Yield(1)], 1000, rng, empty_weight=1)[1]
    assert 400 < hits < 600


# --- batch grants & timed buffs ---------------------------------------------


def test_zero_sum_charges_only_past_the_soft_cap():
    top = mastery_level_cost(MASTERY_SOFT_CAP)
    assert zero_sum_pts(MASTERY_SOFT_CAP - 1, 0, top) == 0
    assert zero_sum_pts(MASTERY_SOFT_CAP - 1, top - 10, 25) == 15
    assert zero_sum_pts(MASTERY_SOFT_CAP, 0, 25) == 25


def test_harder_recipes_teach_more():
    assert [craft_mastery_pts(r) for r in (0, 1, 6)] == [2, 4, 14]


def test_one_buff_per_slot():
    old = {"atk": {"value": 4, "until": 200}, "poison_res": {"value": 4, "until": 200}}
    new, replaced = put_stat_buff(old, "speed", 3, 300, now=100)
    assert set(new) == {"speed", "poison_res"} and replaced == ["atk"]
    new, replaced = put_stat_buff(new, "fire_res", 10, 300, now=100)
    assert set(new) == {"speed", "fire_res"} and replaced == ["poison_res"]
    # expired buffs vanish without being reported as replaced
    assert put_stat_buff(old, "def", 5, 900, now=500) == (
        {"def": {"value": 5, "until": 900}},
        [],
    )


def test_feeding_others_never_downgrades():
    buffs = {"atk": {"value": 8, "until": 200}}
    assert buff_would_downgrade(buffs, "speed", 6, now=100)
    assert buff_would_downgrade(buffs, "atk", 4, now=100)
    assert not buff_would_downgrade(buffs, "atk", 8, now=100)
    assert not buff_would_downgrade(buffs, "fire_res", 10, now=100)
    assert not buff_would_downgrade(buffs, "speed", 1, now=300)
    assert not buff_would_downgrade(None, "speed", 1, now=100)


def test_carry_bonus_rewards_but_never_punishes():
    assert carry_bonus({}) == 0  # flat starters
    assert carry_bonus({"1": 70}) == 0
    assert carry_bonus({"1": 130, "2": 110}) == 5
    assert carry_bonus({"1": 150}) == 10
    assert carry_bonus({"1": 400}) == 10
    rolls = roll_mutations(range(200), 0, random.Random(1), bonus=10).values()
    assert min(rolls) >= MUTATION_MIN + 10 and max(rolls) <= MUTATION_MAX + 10


def test_reinforce_stats_repeat_every_five_levels():
    assert reinforce_stats("sword", 10) == {"atk": 10}
    assert reinforce_stats("bow", 10) == {"speed": 6, "atk": 4}
    assert reinforce_stats("staff", 10) == {"hp": 40, "atk": 6}
    assert reinforce_stats("shield", 10) == {"def": 10, "hp": 40}
    assert reinforce_stats("sword", 0) == {} == reinforce_stats("unknown", 3)


def test_reinforce_tries_stop_at_success_and_match_the_rate():
    rng = random.Random(4)
    assert reinforce_tries(100, 10, rng) == (1, True)
    assert reinforce_tries(1, 0, rng) == (0, False)
    wins = sum(reinforce_tries(25, 1, rng)[1] for _ in range(20000))
    assert 0.235 < wins / 20000 < 0.265


def test_win_shards_clamp_to_known_dangers():
    rng = random.Random(1)
    assert roll_win_shards(1, rng) == 10
    assert all(20 <= roll_win_shards(9, rng) <= 40 for _ in range(200))
