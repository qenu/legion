"""Pure game math for the legion cog -- no DB access, fully unit-testable."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from maki.cogs.legion.constants import (
    RATING_K,
    RATING_START,
    BUFF_SLOTS,
    CRAFT_DOUBLE_CHANCE_PER_LEVEL,
    CRAFT_MASTERY_PTS_BASE,
    CRAFT_MASTERY_PTS_PER_REQ,
    FORGE_CARRY_DIVISOR,
    FORGE_CARRY_MAX,
    REINFORCE_STATS,
    SHARD_DROPS_BY_DANGER,
    SHARD_GATHER_PER_CHUNK,
    GATHER_BAG_BASE_HOURS,
    SKILL_TIER_MAX,
    SKILL_TIER_MULTIPLIERS,
    SkillTier,
    GATHER_BAG_HOURS_PER_LEVEL,
    GATHER_CHUNK_MINUTES,
    GATHER_BAG_MAX_HOURS,
    GATHER_MASTERY_PER_CHUNK,
    LEGION_EXP_BASE,
    LEGION_UPGRADE_QTY_PER_MEMBER,
    MASTERY_EROSION_GRACE_HOURS,
    MASTERY_EROSION_PER_DAY,
    MASTERY_EXP_BASE,
    MASTERY_HARD_CAP,
    MASTERY_SOFT_CAP,
    MUTATION_LEGION_SHIFT,
    MUTATION_LEGION_SHIFT_CAP,
    MUTATION_MAX,
    MUTATION_MIN,
    QUALITY_TIER_THRESHOLDS,
    WeaponQuality,
)

if TYPE_CHECKING:
    # Type hints only -- a runtime import here would be circular
    # (model/__init__ -> repository -> calculator).
    from maki.cogs.legion.model.model import Mob, MobDrop


def get_hp_bonus(level: int) -> int:
    return level * 10


def get_shield_bonus(level: int) -> int:
    return level * 5


def get_def_bonus(level: int) -> int:
    return level * 3


def get_regen_rate(level: int) -> int:
    return int(level * 0.1)  # HP per minute


def get_mob_stats(mob: Mob, danger: int, player_count: int) -> dict:
    """Mob stats scale off the hunting ground's DANGER rating + party size.
    Legion level never scales mobs -- it only unlocks grounds (no treadmill).

    Party size scales HP hard (the kill takes teamwork) but atk/def/speed only
    gently -- grouping up must never make each member WORSE off than soloing.
    """
    danger_modifier = 1 + (danger * 0.1)
    player_modifier = 1 + (player_count * 0.2)
    player_modifier_low = 1 + (player_count * 0.05)

    return {
        "hp": int(mob.base_hp * danger_modifier * player_modifier),
        "atk": int(mob.base_atk * danger_modifier * player_modifier_low),
        "def": int(mob.base_def * danger_modifier * player_modifier_low),
        "speed": int(mob.base_speed * danger_modifier * player_modifier_low),
    }


# --- Mastery math ---------------------------------------------------------
# Storage convention: `exp` is progress *within* the current level.


def mastery_level_cost(level: int) -> int:
    """Exp required to advance from ``level - 1`` to ``level``."""
    return level * MASTERY_EXP_BASE


def drainable_exp(level: int, exp: int) -> int:
    """Exp sitting above the soft-cap floor (level MASTERY_SOFT_CAP, 0 exp).

    This is the maximum the zero-sum drain can ever take from a mastery.
    """
    if level < MASTERY_SOFT_CAP:
        return 0
    above = sum(mastery_level_cost(lv) for lv in range(MASTERY_SOFT_CAP + 1, level + 1))
    return above + exp


def apply_mastery_gain(level: int, exp: int, pts: int) -> tuple[int, int, int]:
    """Add ``pts`` exp. Returns ``(new_level, new_exp, levels_gained)``.

    Exp past the hard cap is discarded (a hard-capped mastery holds 0 exp).
    """
    if level >= MASTERY_HARD_CAP:
        return level, 0, 0
    gained = 0
    exp += pts
    while level < MASTERY_HARD_CAP and exp >= mastery_level_cost(level + 1):
        exp -= mastery_level_cost(level + 1)
        level += 1
        gained += 1
    if level >= MASTERY_HARD_CAP:
        exp = 0
    return level, exp, gained


def mastery_erosion_pts(inactive_seconds: float) -> int:
    """Exp to erode from each above-soft-cap mastery after a stretch of
    inactivity: nothing within the grace window, then MASTERY_EROSION_PER_DAY
    per day beyond it. Pure/lazy -- the caller passes elapsed seconds."""
    grace = MASTERY_EROSION_GRACE_HOURS * 3600
    if inactive_seconds <= grace:
        return 0
    days = (inactive_seconds - grace) / 86400
    return int(days * MASTERY_EROSION_PER_DAY)


def apply_mastery_drain(level: int, exp: int, pts: int) -> tuple[int, int, int, int]:
    """Remove up to ``pts`` exp, never dropping below the soft-cap floor.

    Returns ``(new_level, new_exp, drained, levels_lost)`` -- ``drained`` is
    the amount actually taken (may be less than ``pts``).
    """
    drained = min(pts, drainable_exp(level, exp))
    remaining = drained
    lost = 0
    while remaining > 0:
        if exp >= remaining:
            exp -= remaining
            remaining = 0
        else:
            remaining -= exp
            exp = mastery_level_cost(level)  # refund the full bracket below
            level -= 1
            lost += 1
    return level, exp, drained, lost


def zero_sum_pts(level: int, exp: int, pts: int) -> int:
    """How much of a ``pts`` grant lands at/above the soft cap and therefore
    drains the pool. Growth up to the cap is free; a big grant (batch craft,
    long AFK) that crosses it pays only for the part past the cap."""
    if level >= MASTERY_SOFT_CAP:
        return pts
    free = (
        sum(mastery_level_cost(lv) for lv in range(level + 1, MASTERY_SOFT_CAP + 1))
        - exp
    )
    return max(0, pts - free)


@dataclass
class MasteryGrant:
    """Outcome of a mastery grant, for the player-facing feedback log."""

    pts: int
    levels_gained: int
    category: str | None = None  # display name of the mastery that GAINED
    drained_from: str | None = None  # category/skill name the drain hit
    drained_pts: int = 0
    levels_lost: int = 0  # levels the victim lost (skills may re-lock)


# --- Legion progression ---------------------------------------------------


def legion_level_cost(level: int) -> int:
    """Exp required to advance a legion from ``level - 1`` to ``level``."""
    return level * LEGION_EXP_BASE


def upgrade_ready(level: int, exp: int) -> bool:
    """Banked exp covers the next level (mats checked separately)."""
    return exp >= legion_level_cost(level + 1)


def legion_upgrade_qty(base_qty: int, member_count: int) -> int:
    """Actual material cost for an upgrade sheet entry, scaled by members."""
    return max(1, int(base_qty * max(1, member_count) * LEGION_UPGRADE_QTY_PER_MEMBER))


# --- Loot ------------------------------------------------------------------


def roll_drops(
    drops: Sequence[MobDrop],
    rolls: int,
    rng: random.Random | None = None,
    empty_weight: int = 0,
) -> dict[int, int]:
    """Weighted loot-table picks. Returns ``{material_id: total_qty}``.

    Each roll picks one entry weighted by ``weight``, then rolls quantity
    uniformly in ``[min_qty, max_qty]``. ``empty_weight`` adds a "found
    nothing" entry to the table (risky gather sites).
    """
    if not drops or rolls <= 0:
        return {}
    rng = rng or random
    entries = [*drops, None] if empty_weight > 0 else list(drops)
    weights = [d.weight if d is not None else empty_weight for d in entries]
    result: dict[int, int] = {}
    for _ in range(rolls):
        drop = rng.choices(entries, weights=weights, k=1)[0]
        if drop is None:
            continue
        qty = rng.randint(drop.min_qty, drop.max_qty)
        result[drop.material_id] = result.get(drop.material_id, 0) + qty
    return result


# --- Craft mutation ----------------------------------------------------------


def roll_mutations(
    skill_ids: Sequence[int],
    legion_level: int,
    rng: random.Random | None = None,
    bonus: int = 0,
) -> dict[str, int]:
    """Roll an effectiveness % for every skill on a forged weapon.

    Uniform [MUTATION_MIN, MUTATION_MAX], mean shifted up by legion level
    (+MUTATION_LEGION_SHIFT per level, capped) plus ``bonus`` (quality carried
    over from a consumed weapon, see ``carry_bonus``). Keys are stringified skill ids
    (JSON round-trip safe).
    """
    rng = rng or random
    shift = min(MUTATION_LEGION_SHIFT_CAP, legion_level * MUTATION_LEGION_SHIFT)
    return {
        str(sid): rng.randint(MUTATION_MIN, MUTATION_MAX) + round(shift) + bonus
        for sid in skill_ids
    }


def mutation_average(mutations: dict[str, int] | None) -> int:
    """A weapon's potential %; flat weapons (starters) are 100."""
    if not mutations:
        return 100
    return round(sum(mutations.values()) / len(mutations))


def carry_bonus(mutations: dict[str, int] | None) -> int:
    """Roll bonus a consumed weapon passes on. A poor one never hurts."""
    over = max(0, mutation_average(mutations) - 100)
    return min(FORGE_CARRY_MAX, over // FORGE_CARRY_DIVISOR)


def reinforce_stats(category_key: str, level: int) -> dict[str, int]:
    """Raw stats a +``level`` weapon of this category grants in total."""
    pattern = REINFORCE_STATS.get(category_key, ())
    total: dict[str, int] = {}
    for i in range(level if pattern else 0):
        for stat, value in pattern[i % len(pattern)].items():
            total[stat] = total.get(stat, 0) + value
    return total


def reinforce_tries(rate: int, tries: int, rng: random.Random | None = None) -> tuple[int, bool]:
    """Roll up to ``tries`` attempts at ``rate`` %, stopping at the first
    success. ``(tries used, succeeded)``."""
    rng = rng or random
    for used in range(1, tries + 1):
        if rng.random() * 100 < rate:
            return used, True
    return max(0, tries), False


def roll_win_shards(danger: int, rng: random.Random | None = None) -> int:
    danger = max(1, min(danger, max(SHARD_DROPS_BY_DANGER)))
    return (rng or random).randint(*SHARD_DROPS_BY_DANGER[danger])


def roll_gather_shards(chunks: int, rng: random.Random | None = None) -> int:
    rng = rng or random
    return sum(rng.randint(*SHARD_GATHER_PER_CHUNK) for _ in range(chunks))


def quality_from_mutations(mutations: dict[str, int]) -> WeaponQuality:
    """Derive the display tier from the mutation average. Flat = STANDARD."""
    if not mutations:
        return WeaponQuality.STANDARD
    avg = sum(mutations.values()) / len(mutations)
    for threshold, tier in QUALITY_TIER_THRESHOLDS:
        if avg >= threshold:
            return WeaponQuality(tier)
    return WeaponQuality.CRUDE


# --- skill value formulas -----------------------------------------------------
# effect_value / stat_bonus_value are STRINGS, evaluated safely (AST
# whitelist, no raw eval) with N% -> N/100. Two variable styles:
#   * legacy flat vars against the ACTOR: "{atk} + 12", "{def}*15%"
#   * namespaced dotted vars: "{player.attack}*20% + 5", "{target.max_health}*2%",
#     "{target.missing_health}*5%" -- `player` is the ACTOR, `target` the
#     combatant the skill lands on. Passives have no target (validated).

import ast as _ast

FORMULA_VARS = ("atk", "attack", "def", "defense", "speed", "hp", "max_hp")


@dataclass
class CombatantStats:
    """A combatant's live numbers exposed to formulas via the ``player`` /
    ``target`` namespaces ("{player.attack}", "{target.missing_health}", ...).
    Pure data: builders snapshot a Combatant (or base stats) into this."""

    attack: int = 0
    defense: int = 0
    speed: int = 0
    health: int = 0
    max_health: int = 0
    taunt: int = 0
    shield: int = 0  # current shield points (combat-only, absorbs before HP)

    @property
    def missing_health(self) -> int:
        return max(0, self.max_health - self.health)


# The only attributes a formula may reach on a CombatantStats namespace.
COMBATANT_FORMULA_ATTRS = frozenset(
    {
        "attack",
        "defense",
        "speed",
        "health",
        "max_health",
        "missing_health",
        "taunt",
        "shield",
    }
)

_FORMULA_NAME_RE = re.compile(
    r"\{([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)\}"
)

_ALLOWED_NODES = (
    _ast.Expression,
    _ast.BinOp,
    _ast.UnaryOp,
    _ast.Constant,
    _ast.Add,
    _ast.Sub,
    _ast.Mult,
    _ast.Div,
    _ast.USub,
    _ast.UAdd,
)


def eval_formula(expr: str | int | float, stats: dict | None = None) -> int:
    """Resolve a value formula against ``stats``. Plain numbers pass
    through. ``stats`` holds the flat legacy vars plus optional ``player`` /
    ``target`` CombatantStats namespaces for the dotted style. Unknown
    variables or disallowed syntax raise ValueError (the patch validator
    catches these at review time)."""
    if isinstance(expr, (int, float)):
        return round(expr)
    s = str(expr)
    resolved = stats or {}

    def _substitute(match: re.Match) -> str:
        name = match.group(1)
        if "." in name:
            ns, _, attr = name.partition(".")
            obj = resolved.get(ns)
            if isinstance(obj, CombatantStats) and attr in COMBATANT_FORMULA_ATTRS:
                return str(getattr(obj, attr))
            raise ValueError(f"unknown variable in formula: {expr!r} ({{{name}}})")
        if name in FORMULA_VARS:
            return str(resolved.get(name, 0))
        raise ValueError(f"unknown variable in formula: {expr!r} ({{{name}}})")

    s = _FORMULA_NAME_RE.sub(_substitute, s)
    if "{" in s or "}" in s:
        raise ValueError(f"unknown variable in formula: {expr!r}")
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", s)
    try:
        tree = _ast.parse(s, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"bad formula {expr!r}: {e}") from None
    for node in _ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise ValueError(f"disallowed syntax in formula {expr!r}")
        if isinstance(node, _ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValueError(f"non-numeric constant in formula {expr!r}")
    return round(eval(compile(tree, "<formula>", "eval")))  # noqa: S307 -- whitelisted


def tier_multiplier(tier: int) -> int:
    """Percent multiplier for a skill tier; out-of-range clamps to T1..T5."""
    clamped = SkillTier(max(1, min(SKILL_TIER_MAX, tier or 1)))
    return SKILL_TIER_MULTIPLIERS[clamped]


def tier_scaled(value: int, tier: int) -> int:
    """Apply the tier multiplier to a base effect/stat value."""
    return round(value * tier_multiplier(tier) / 100)


def mutated(value: int, pct: int | None) -> int:
    """Apply a mutation percentage to a skill value (min 0, flat if None)."""
    if pct is None:
        return value
    return max(0, round(value * pct / 100))


# --- Crafting -------------------------------------------------------------


def craft_double_chance(level: int) -> float:
    """Chance a cook/brew craft produces DOUBLE output -- the craft mastery
    perk (per-level, linear)."""
    return min(1.0, max(0, level) * CRAFT_DOUBLE_CHANCE_PER_LEVEL)


def craft_mastery_pts(recipe_req: int) -> int:
    """Cook/brew mastery for ONE craft; harder recipes teach more."""
    return CRAFT_MASTERY_PTS_BASE + max(0, recipe_req) * CRAFT_MASTERY_PTS_PER_REQ


# --- Timed buffs ----------------------------------------------------------


def _slot_buffs(buffs: dict | None, stat: str, now: float) -> dict[str, dict]:
    """The still-active buffs sharing ``stat``'s slot (itself included)."""
    slot = next((s for s in BUFF_SLOTS if stat in s), frozenset({stat}))
    return {
        k: b
        for k, b in (buffs or {}).items()
        if k in slot and isinstance(b, dict) and b.get("until", 0) > now
    }


def buff_would_downgrade(
    buffs: dict | None, stat: str, value: int, now: float
) -> bool:
    """True if the new buff would push out a DIFFERENT stat or a stronger
    value. Players may do that to themselves, never to someone else."""
    return any(
        k != stat or b.get("value", 0) > value
        for k, b in _slot_buffs(buffs, stat, now).items()
    )


def put_stat_buff(
    buffs: dict | None, stat: str, value: int, until: int, now: float
) -> tuple[dict, list[str]]:
    """``(new_buffs, replaced_stats)``: one buff per slot. Expired entries and
    everything else in the slot are dropped; the other slot is untouched."""
    replaced = [k for k in _slot_buffs(buffs, stat, now) if k != stat]
    slot = next((s for s in BUFF_SLOTS if stat in s), frozenset({stat}))
    kept = {
        k: b
        for k, b in (buffs or {}).items()
        if k not in slot and isinstance(b, dict) and b.get("until", 0) > now
    }
    kept[stat] = {"value": value, "until": until}
    return kept, replaced


# --- Gathering ----------------------------------------------------------------


def bag_hours(gather_level: int) -> int:
    """Max counted AFK hours, grown by gather mastery."""
    return min(
        GATHER_BAG_MAX_HOURS,
        GATHER_BAG_BASE_HOURS + gather_level * GATHER_BAG_HOURS_PER_LEVEL,
    )


def gather_payout_chunks(elapsed_minutes: int, gather_level: int) -> tuple[int, int]:
    """``(material_chunks, mastery_pts)`` for a stopped session.

    Both pay per full GATHER_CHUNK_MINUTES chunk, capped by the bag (counted
    hours).
    """
    counted = min(elapsed_minutes, bag_hours(gather_level) * 60)
    chunks = counted // GATHER_CHUNK_MINUTES
    return chunks, chunks * GATHER_MASTERY_PER_CHUNK


# --- duel rating -------------------------------------------------------------


def rating_change(mine: int, theirs: int, score: float) -> int:
    """Elo points the challenger gains (``score``: 1 win, 0.5 draw, 0 loss)."""
    expected = 1 / (1 + 10 ** ((theirs - mine) / 400))
    return round(RATING_K * (score - expected))


def carried_rating(rating: int, seasons: int) -> int:
    """A score brought into a season ``seasons`` later: each season boundary
    moves it halfway back to the start."""
    return RATING_START + round((rating - RATING_START) / 2**seasons)
