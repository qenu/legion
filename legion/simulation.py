"""ATB combat simulation for dungeon runs.

DB access happens ONLY in the async builders (`build_player_state`,
`build_mob_state`), which snapshot everything into dataclasses. The fight
itself (`run_simulation`) is pure and synchronous: deterministic given the
same states and RNG seed, unit-testable without a database, and never
persisted -- a bot restart voids the run.

Flow: builders -> run_simulation -> SimulationResult.to_results() ->
SettlementService.settle().
"""

import math
import random
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from maki.cogs.legion.calculator import (
    reinforce_stats,
    CombatantStats,
    eval_formula,
    get_def_bonus,
    get_hp_bonus,
    get_mob_stats,
    tier_multiplier,
)
from maki.cogs.legion.constants import (
    ATB_THRESHOLD,
    DUEL_BALANCE_PASSES,
    DUEL_FORM_RANGE,
    DUEL_GAP_KEPT,
    DUEL_HP_MULTIPLIER,
    DUEL_PIERCE,
    DUEL_REHEARSALS,
    DUEL_ROUNDS,
    DUEL_TICKS_PER_ROUND,
    BLEED_DURATION,
    ContentStatus,
    DAMAGE_RESIST_KEYS,
    DEATH_HP,
    DOT_RESIST_KEYS,
    RESIST_KEYS,
    POISON_DURATION,
    POISON_PCT_MAX_HP,
    BURN_DURATION,
    BURN_DOUBLE_CHANCE,
    FREEZE_DURATION,
    FREEZE_SKIP_CHANCE,
    HP_AGGRO_WEIGHT,
    PLAYER_BASE_ATK,
    PLAYER_BASE_DEF,
    PLAYER_BASE_SPEED,
    PLAYER_BASE_TAUNT,
    SIM_MAX_TICKS,
    SIM_STATE_CACHE_ATTR,
    TAUNT_AGGRO_WEIGHT,
    EffectType,
    RequirementType,
    StatBonusType,
    WeaponSlot,
)
from maki.cogs.legion.model.model import (
    ActiveSkill,
    Mob,
    MobPassive,
    MobSkill,
    Player,
    PlayerWeapon,
    WeaponActiveSkill,
    WeaponMastery,
    WeaponPassiveSkill,
)
from maki.cogs.legion.settlement import ParticipantResult
from maki.cogs.legion.strings import MYSELF_TITLE
from maki.cogs.legion.content import PATCH


def category_bonuses() -> dict[str, list[tuple[int, str, int]]]:
    """Weapon-category mastery stat bonuses from content, keyed by category
    key -> list of ``(unlock_level, stat_bonus_type, value)``. A player gets
    every entry whose level is at or below their mastery in that category.
    Public: render.py also reads it to show unlocked bonuses on the mastery
    page."""
    out: dict[str, list[tuple[int, str, int]]] = {}
    for c in PATCH.get("categories", []):
        rows = c.get("bonus_stat")
        if rows:
            out[c["key"]] = [
                (int(b["level"]), b["stat_bonus_type"], int(b["value"])) for b in rows
            ]
    return out


# --- runtime state ----------------------------------------------------------


@dataclass
class LoadedSkill:
    """An active skill snapshotted into the fight. The formula resolves at
    USE time against the actor's live stats; ``scale`` folds tier multiplier
    and craft mutation together."""

    skill: ActiveSkill
    cooldown: int  # the actor's own turns (0 = usable every turn)
    formula: str = "0"  # e.g. "{atk} + 12" -- see calculator.eval_formula
    scale: float = 1.0  # tier% * mutation% / 10000
    hp_threshold: float = 1.0  # mob-only gate: usable when hp ratio <= this


@dataclass
class DoT:
    dmg_per_round: int
    rounds_left: int
    source: "Combatant"  # gets damage_dealt credit for each round's tick
    label: str = "bleed"  # DoT flavor -> event kinds: "{label}_tick" / "{label}_effect"
    pct_max_hp: float = 0.0  # poison: bonus = pct * victim.max_hp per round
    double_chance: float = 0.0  # burn: chance the round's damage is doubled


@dataclass
class Combatant:
    name: str
    max_hp: int
    current_hp: int
    atk: int
    def_: int
    speed: int

    taunt: int = 0  # aggro pull; only read for mob target weighting (players)
    skills: list[LoadedSkill] = field(default_factory=list)
    cooldowns: dict[int, int] = field(
        default_factory=dict
    )  # skill id -> ready at own-turn N
    turns_taken: int = 0

    gauge: int = 0
    stun_rounds: int = 0  # missed turn-opportunities left (rounds, not ticks)
    stun_guard: bool = False  # duels: no new stun until the next own action
    freeze_rounds: int = 0  # turns still under freeze (each has a chance to skip)
    # Absorbs ALL damage (hits and DoTs) before HP. Combat-only: granted by
    # SHIELD skills, never persisted. Re-casting REFRESHES (max), no stacking.
    shield: int = 0
    # Flat elemental/DoT reduction, keyed by RESIST_KEYS values ("fire": 3 =
    # every burn proc AND fire_damage hit deals 3 less, floor 0). Negative =
    # weakness. From *_RES passives.
    resists: dict[str, int] = field(default_factory=dict)
    dots: list[DoT] = field(default_factory=list)

    damage_dealt: int = 0
    damage_taken: int = 0
    healing_done: int = 0

    # Legion bosses: max_hp/current_hp are the week's shared POOL. Percent
    # effects ({target.max_health}, poison) read this ordinary-sized HP
    # instead, or they would melt the pool. 0 = not a boss, use max_hp.
    percent_hp: int = 0
    # Duels only (see make_duelist): scales all damage this fighter deals, and
    # the share of a hit the target's DEF can't stop.
    damage_scale: float = 1.0
    pierce: float = 0.0

    @property
    def formula_max_hp(self) -> int:
        return self.percent_hp or self.max_hp

    @property
    def formula_hp(self) -> int:
        if not self.percent_hp:
            return self.current_hp
        return round(self.percent_hp * self.hp_ratio)

    @property
    def alive(self) -> bool:
        return self.current_hp > 0

    @property
    def hp_ratio(self) -> float:
        return self.current_hp / self.max_hp if self.max_hp else 0.0


@dataclass
class PlayerState(Combatant):
    player: Player = None  # type: ignore[assignment]
    regen_bonus: int = 0  # HP/min from equipped REGEN passives (out-of-combat)


@dataclass
class PassiveRequirement:
    passive: MobPassive
    requirement_type: RequirementType
    requirement_value: float
    activated: bool = False


@dataclass
class MobState(Combatant):
    mob: Mob = None  # type: ignore[assignment]
    rounds_limit: int = 10  # the doom clock: fight ends at the mob's Nth action
    active_passives: list[MobPassive] = field(default_factory=list)
    pending_requirements: list[PassiveRequirement] = field(default_factory=list)


@dataclass
class BattleContext:
    tick: int = 0
    round: int = 0  # increments each mob action
    round_open: bool = True  # someone acted since the last round closed
    dead_player_count: int = 0
    # round -> every combatant's state at its end (0 = before the fight)
    snapshots: dict[int, dict[str, "Snapshot"]] = field(default_factory=dict)


@dataclass
class Snapshot:
    """One combatant at the end of a round, for the battle log."""

    hp: int
    max_hp: int
    shield: int
    stun_rounds: int
    dots: dict[str, tuple[int, int]]  # flavor -> (stacks, longest rounds left)


@dataclass
class CombatEvent:
    tick: int
    round: int  # 1-based; round r ends with the mob's rth action
    actor: str
    kind: str  # "skill" | "attack" | "heal" | "stun" | "stunned" | "bleed" | "death" | "passive" | "bleed_tick" | "shield_applied" | ...
    target: str | None = None
    value: int = 0
    detail: str = ""  # skill/passive name
    absorbed: int = 0  # the part of ``value`` a shield took
    source: str = ""  # DoT damage: who applied it


@dataclass
class SimulationResult:
    won: bool
    ticks: int
    rounds: int  # round-leader turns taken (replay chapters)
    rounded_out: bool  # the pack survived its rounds limit -> FAILED
    party: list[PlayerState]
    mobs: list[MobState]  # the whole pack (1..MAX_ENCOUNTER_MOBS)
    events: list[CombatEvent]
    # Rounds as players count them: a fight that ends mid-round includes it.
    rounds_fought: int = 1
    snapshots: dict[int, dict[str, Snapshot]] = field(default_factory=dict)

    def to_results(self) -> list[ParticipantResult]:
        return [
            ParticipantResult(
                player=ps.player,
                damage_dealt=ps.damage_dealt,
                damage_taken=ps.damage_taken,
                died=not ps.alive,
                final_hp=ps.current_hp if ps.alive else DEATH_HP,
                max_hp=ps.max_hp,
            )
            for ps in self.party
        ]


# --- builders (the only DB access) ------------------------------------------


async def loadout_weapon(
    player: Player, slot: WeaponSlot, duel: bool = False
) -> PlayerWeapon | None:
    """The weapon in one hand. An empty duel hand uses the expedition one."""
    weapons = PlayerWeapon.filter(player=player).prefetch_related("weapon__category")
    if duel and (pw := await weapons.filter(duel_slot=slot).first()):
        return pw
    return await weapons.filter(equipped_slot=slot).first()


async def build_player_state(
    player: Player,
    legion_level: int = 0,
    timed_buffs: bool = True,
    duel: bool = False,
) -> PlayerState:
    """Snapshot a player into combat state: base stats + legion defensive
    perks (the player's OWN legion's level -- perks travel with them) +
    passive bonuses from unlocked passives on equipped weapons; actives in
    priority order (main before sub, higher tier first).
    ``timed_buffs=False`` leaves food and potions out; ``duel`` reads the duel
    loadout and treats the player as being at full health."""
    mastery_levels = {
        m.category_id: m.level for m in await WeaponMastery.filter(player=player)
    }

    max_hp = player.max_health_points + get_hp_bonus(legion_level)
    health = max_hp if duel else player.health_points
    atk, def_, speed = (
        PLAYER_BASE_ATK,
        PLAYER_BASE_DEF + get_def_bonus(legion_level),
        PLAYER_BASE_SPEED,
    )
    taunt = PLAYER_BASE_TAUNT
    regen_bonus = 0  # summed from equipped REGEN passives; read out-of-combat
    resists: dict[str, int] = {}  # flavor -> flat per-proc reduction
    # Passive formulas evaluate against BASE stats (before any passive
    # applies) -- no ordering dependence, no self-compounding. Passives have
    # no target, so only the {player.*} namespace is exposed.
    base_stats = {
        "atk": atk,
        "attack": atk,
        "def": def_,
        "defense": def_,
        "speed": speed,
        "hp": health,
        "max_hp": max_hp,
        "taunt": taunt,
        "player": CombatantStats(
            attack=atk,
            defense=def_,
            speed=speed,
            health=health,
            max_health=max_hp,
            taunt=taunt,
        ),
    }
    skills: list[LoadedSkill] = []
    equipped_cats: dict[str, int] = {}  # category key -> mastery level (deduped)

    for slot in (WeaponSlot.MAIN, WeaponSlot.SUB):
        pw = await loadout_weapon(player, slot, duel)
        if pw is None:
            continue
        level = mastery_levels.get(pw.weapon.category_id, 0)
        equipped_cats[pw.weapon.category.key] = level
        muts: dict[str, int] = pw.mutations or {}

        actives = (
            await WeaponActiveSkill.filter(
                weapon=pw.weapon,
                mastery_level_required__lte=level,
                active_skill__status=ContentStatus.ENABLED,  # disabled = pulled from combat
            )
            .order_by("-tier")
            .prefetch_related("active_skill")
        )
        skills += [
            LoadedSkill(
                skill=a.active_skill,
                cooldown=a.active_skill.cooldown,
                formula=a.active_skill.effect_value,
                scale=(
                    tier_multiplier(a.tier)
                    * (muts.get(str(a.active_skill_id)) or 100)
                    / 10000
                ),
            )
            for a in actives
        ]

        passives = await WeaponPassiveSkill.filter(
            weapon=pw.weapon,
            mastery_level_required__lte=level,
            passive_skill__status=ContentStatus.ENABLED,
        ).prefetch_related("passive_skill")
        for p in passives:
            bonus = p.passive_skill
            value = round(
                eval_formula(bonus.stat_bonus_value, base_stats)
                * tier_multiplier(p.tier)
                * (muts.get(str(p.passive_skill_id)) or 100)
                / 10000
            )
            if bonus.stat_bonus_type == StatBonusType.HP:
                max_hp += value
            elif bonus.stat_bonus_type == StatBonusType.ATK:
                atk += value
            elif bonus.stat_bonus_type == StatBonusType.DEF:
                def_ += value
            elif bonus.stat_bonus_type == StatBonusType.SPEED:
                speed += value
            elif bonus.stat_bonus_type == StatBonusType.TAUNT:
                taunt += value
            elif bonus.stat_bonus_type == StatBonusType.REGEN:
                regen_bonus += value
            elif bonus.stat_bonus_type in RESIST_KEYS:
                label = RESIST_KEYS[bonus.stat_bonus_type]
                resists[label] = resists.get(label, 0) + value

        # Reinforcement: raw stats, outside the skills and their rolls.
        for stat, value in reinforce_stats(
            pw.weapon.category.key, pw.reinforce
        ).items():
            if stat == "hp":
                max_hp += value
            elif stat == "atk":
                atk += value
            elif stat == "def":
                def_ += value
            elif stat == "speed":
                speed += value

    # Weapon-category mastery bonuses: applied ONCE per equipped category (a
    # dual-wield of the same type doesn't double them), for every unlock at or
    # below that category's mastery level.
    cat_bonuses = category_bonuses()
    for cat_key, mlevel in equipped_cats.items():
        for unlock, stype, val in cat_bonuses.get(cat_key, []):
            if unlock > mlevel:
                continue
            if stype == StatBonusType.HP:
                max_hp += val
            elif stype == StatBonusType.ATK:
                atk += val
            elif stype == StatBonusType.DEF:
                def_ += val
            elif stype == StatBonusType.SPEED:
                speed += val
            elif stype == StatBonusType.TAUNT:
                taunt += val
            elif stype in RESIST_KEYS:  # StrEnum hashes as its value
                label = RESIST_KEYS[StatBonusType(stype)]
                resists[label] = resists.get(label, 0) + val

    # Timed buffs still within their window: combat food (atk/def/speed/taunt)
    # and resistance potions.
    now_epoch = time.time()
    for stype, buff in (player.stat_buffs or {} if timed_buffs else {}).items():
        if not isinstance(buff, dict) or buff.get("until", 0) <= now_epoch:
            continue
        val = int(buff.get("value", 0))
        if stype == StatBonusType.ATK:
            atk += val
        elif stype == StatBonusType.DEF:
            def_ += val
        elif stype == StatBonusType.SPEED:
            speed += val
        elif stype == StatBonusType.TAUNT:
            taunt += val
        elif stype in RESIST_KEYS:  # StrEnum hashes as its value
            label = RESIST_KEYS[StatBonusType(stype)]
            resists[label] = resists.get(label, 0) + val

    return PlayerState(
        name=player.username,
        max_hp=max_hp,
        current_hp=min(player.health_points, max_hp),  # persistent HP carries in
        atk=atk,
        def_=def_,
        speed=speed,
        taunt=taunt,
        skills=skills,
        player=player,
        regen_bonus=regen_bonus,
        resists=resists,
    )


# Shared with repository.py (which cannot import this module -- circular via
# settlement) so equip/dismantle can invalidate without the import.
_STATE_CACHE_ATTR = SIM_STATE_CACHE_ATTR


def gear_stats(state: PlayerState) -> dict[str, int]:
    """What the weapons add on top of a bare player, by stat key. Meant for a
    state built without legion level or timed buffs."""
    totals = {
        "atk": state.atk - PLAYER_BASE_ATK,
        "def": state.def_ - PLAYER_BASE_DEF,
        "hp": state.max_hp - state.player.max_health_points,
        "speed": state.speed - PLAYER_BASE_SPEED,
        "taunt": state.taunt - PLAYER_BASE_TAUNT,
        "regen": state.regen_bonus,
    }
    for stat, label in RESIST_KEYS.items():
        totals[stat.value] = state.resists.get(label, 0)
    return {k: v for k, v in totals.items() if v}


async def cached_player_state(player: Player, legion_level: int) -> PlayerState:
    """Memoized build_player_state, cached ON the Player instance -- a single
    command often needs the build 2-3 times (regen flush, battle gate, item
    use) and each build is a handful of queries. Only max_hp/regen_bonus may
    be read from a cached state (current_hp goes stale as HP moves); combat
    always builds fresh. Anything that changes the loadout must call
    invalidate_player_state()."""
    cached = getattr(player, _STATE_CACHE_ATTR, None)
    if cached is not None and cached[0] == legion_level:
        return cached[1]
    state = await build_player_state(player, legion_level)
    setattr(player, _STATE_CACHE_ATTR, (legion_level, state))
    return state


def invalidate_player_state(player: Player) -> None:
    """Drop the memoized build (equip/dismantle changed the loadout)."""
    player.__dict__.pop(_STATE_CACHE_ATTR, None)


async def effective_max_hp(player: Player, legion_level: int) -> int:
    """THE max HP: base + legion bonus + equipped HP passives (mutated).
    Implemented via build_player_state so combat and out-of-combat can never
    drift apart. Future combat-only HP-boost skills must inflate a separate
    field, NOT this -- settlement slices back to this anchor."""
    return (await cached_player_state(player, legion_level)).max_hp


async def effective_max_hp_and_regen(
    player: Player, legion_level: int
) -> tuple[int, int]:
    """One build -> (effective max HP, passive REGEN bonus HP/min). Lets the
    interceptor fetch both without building the player state twice."""
    state = await cached_player_state(player, legion_level)
    return state.max_hp, state.regen_bonus


async def build_mob_state(mob: Mob, danger: int, player_count: int) -> MobState:
    """Snapshot a mob: stats scaled by the hunting ground's danger + party
    size, loadout, and passives split into always-active (applied now) and
    pending (checked per tick)."""
    stats = get_mob_stats(mob, danger, player_count)

    skills = [
        LoadedSkill(
            skill=ms.skill,
            cooldown=ms.cooldown,
            formula=ms.skill.effect_value,  # mobs: no tier/mutation scaling
            hp_threshold=ms.hp_threshold,
        )
        for ms in await MobSkill.filter(
            mob=mob, skill__status=ContentStatus.ENABLED
        ).prefetch_related("skill")
    ]

    state = MobState(
        name=mob.name,
        max_hp=stats["hp"],
        current_hp=stats["hp"],
        atk=stats["atk"],
        def_=stats["def"],
        speed=stats["speed"],
        skills=skills,
        mob=mob,
        rounds_limit=mob.rounds_limit,
    )

    for passive in await MobPassive.filter(
        mob=mob, skill__status=ContentStatus.ENABLED
    ).prefetch_related("skill"):
        if passive.requirement_type is None:
            state.active_passives.append(passive)
            _apply_mob_passive(state, passive)
        else:
            state.pending_requirements.append(
                PassiveRequirement(
                    passive=passive,
                    requirement_type=passive.requirement_type,
                    requirement_value=passive.requirement_value or 0.0,
                )
            )
    return state


def make_boss(state: MobState, pool_hp: int, pool_max: int) -> MobState:
    """Turn a built mob into the legion boss: its body HP keeps serving
    percent effects while the shared weekly pool takes the damage."""
    state.percent_hp = state.max_hp
    state.max_hp, state.current_hp = pool_max, pool_hp
    return state


def _apply_mob_passive(state: MobState, passive: MobPassive) -> None:
    bonus = passive.skill
    value = eval_formula(bonus.stat_bonus_value, _stats_of(state))
    if bonus.stat_bonus_type == StatBonusType.HP:
        state.max_hp += value
        state.current_hp += value
    elif bonus.stat_bonus_type == StatBonusType.ATK:
        state.atk += value
    elif bonus.stat_bonus_type == StatBonusType.DEF:
        state.def_ += value
    elif bonus.stat_bonus_type == StatBonusType.SPEED:
        state.speed += value
    elif bonus.stat_bonus_type == StatBonusType.TAUNT:
        state.taunt += value
    elif bonus.stat_bonus_type in RESIST_KEYS:
        label = RESIST_KEYS[bonus.stat_bonus_type]
        state.resists[label] = state.resists.get(label, 0) + value


def _combatant_stats(c: Combatant) -> CombatantStats:
    """Snapshot a combatant's LIVE numbers into the formula namespace."""
    return CombatantStats(
        attack=c.atk,
        defense=c.def_,
        speed=c.speed,
        health=c.formula_hp,
        max_health=c.formula_max_hp,
        taunt=c.taunt,
        shield=c.shield,
    )


def _stats_of(c: Combatant, target: Combatant | None = None) -> dict:
    """Formula variables exposed to skill/passive expressions: the flat
    legacy vars (the actor's) plus the ``player`` namespace, and ``target``
    when the expression has someone on the receiving end."""
    stats: dict = {
        "atk": c.atk,
        "attack": c.atk,
        "def": c.def_,
        "defense": c.def_,
        "speed": c.speed,
        "hp": c.formula_hp,
        "max_hp": c.formula_max_hp,
        "taunt": c.taunt,
        "player": _combatant_stats(c),
    }
    if target is not None:
        stats["target"] = _combatant_stats(target)
    return stats


def _skill_value(loaded: LoadedSkill, actor: Combatant, target: Combatant) -> int:
    """Resolve a skill's formula against the actor's LIVE stats (with the
    target's exposed as {target.*}), then apply the tier+mutation scale."""
    return max(
        0, round(eval_formula(loaded.formula, _stats_of(actor, target)) * loaded.scale)
    )


# --- the fight ---------------------------------------------------------------


def _check_requirements(
    mob: MobState, ctx: BattleContext, events: list[CombatEvent]
) -> None:
    for req in mob.pending_requirements:
        if req.activated:
            continue
        met = (
            (
                req.requirement_type == RequirementType.HP_BELOW
                and mob.hp_ratio <= req.requirement_value
            )
            or (
                req.requirement_type == RequirementType.PLAYER_DEAD
                and ctx.dead_player_count >= req.requirement_value
            )
            or (
                req.requirement_type == RequirementType.ROUND
                and ctx.round >= req.requirement_value
            )
        )
        if met:
            req.activated = True
            mob.active_passives.append(req.passive)
            _apply_mob_passive(mob, req.passive)
            events.append(
                CombatEvent(
                    tick=ctx.tick,
                    # Set off by the action that closed a round: same round.
                    round=ctx.round + ctx.round_open,
                    actor=mob.name,
                    kind="passive",
                    detail=req.passive.skill.name,
                )
            )


def _label_twins(combatants: Sequence[Combatant]) -> None:
    """Same-name combatants become "骷髏 A", "骷髏 B": the log goes by name."""
    counts = Counter(c.name for c in combatants)
    taken = set(counts)
    for name, count in counts.items():
        if count < 2:
            continue
        letter = ord("A")
        for c in [c for c in combatants if c.name == name]:
            while f"{name} {chr(letter)}" in taken:
                letter += 1
            c.name = f"{name} {chr(letter)}"
            taken.add(c.name)


def _snapshot(combatants: Sequence[Combatant]) -> dict[str, Snapshot]:
    out = {}
    for c in combatants:
        dots: dict[str, tuple[int, int]] = {}
        for dot in c.dots:
            stacks, left = dots.get(dot.label, (0, 0))
            dots[dot.label] = (stacks + 1, max(left, dot.rounds_left))
        out[c.name] = Snapshot(
            max(0, c.current_hp), c.max_hp, c.shield, c.stun_rounds, dots
        )
    return out


def _absorb(target: Combatant, dmg: int) -> int:
    """Land ``dmg`` on the target: the shield soaks first, HP takes the rest.
    Damage stats elsewhere still count the FULL amount -- a shield tank
    absorbing hits earned their top-tank credit. Returns the soaked part."""
    absorbed = min(target.shield, dmg)
    target.shield -= absorbed
    target.current_hp = max(0, target.current_hp - (dmg - absorbed))
    return absorbed


def _deal_damage(
    attacker: Combatant,
    target: Combatant,
    raw: int,
    ctx: BattleContext,
    events: list[CombatEvent],
    kind: str,
    detail: str = "",
) -> None:
    dmg = max(1, raw - target.def_, round(raw * attacker.pierce))
    if attacker.damage_scale != 1.0:
        dmg = max(1, round(dmg * attacker.damage_scale))
    absorbed = _absorb(target, dmg)
    attacker.damage_dealt += dmg
    target.damage_taken += dmg
    events.append(
        CombatEvent(
            tick=ctx.tick,
            round=ctx.round + 1,
            actor=attacker.name,
            kind=kind,
            target=target.name,
            value=dmg,
            detail=detail,
            absorbed=absorbed,
        )
    )
    if not target.alive:
        events.append(
            CombatEvent(
                tick=ctx.tick, round=ctx.round + 1, actor=target.name, kind="death"
            )
        )
        if isinstance(target, PlayerState):
            ctx.dead_player_count += 1


def _use_skill(
    actor: Combatant,
    loaded: LoadedSkill,
    enemy: Combatant,
    allies: list[Combatant],
    ctx: BattleContext,
    events: list[CombatEvent],
) -> None:
    skill = loaded.skill
    # Cooldowns count the actor's own turns: ready again once the actor has
    # taken `cooldown` more turns (0 = every turn, 1 = next turn is fine).
    actor.cooldowns[skill.id] = actor.turns_taken + loaded.cooldown

    # Formula resolves against LIVE stats; it fully owns any ATK scaling
    # (write "{atk} + 12" for the old base-attack behavior). The ENEMY is
    # what "{target.*}" refers to -- even for heals, which land on an ally.
    value = _skill_value(loaded, actor, enemy)
    if skill.effect_type in (
        EffectType.DAMAGE,
        EffectType.FIRE_DAMAGE,
        EffectType.COLD_DAMAGE,
    ):
        # Elemental damage is plain damage that first checks the TARGET'S
        # matching resistance (flat, floor 0; negative res = weakness =
        # extra damage), then def applies as usual.
        element = DAMAGE_RESIST_KEYS.get(skill.effect_type)
        if element is not None:
            value = max(0, value - enemy.resists.get(element, 0))
        _deal_damage(
            actor,
            enemy,
            value,
            ctx,
            events,
            kind="skill",
            detail=skill.name,
        )
    elif skill.effect_type == EffectType.HEAL:
        target = min((a for a in allies if a.alive), key=lambda a: a.hp_ratio)
        healed = min(value, target.max_hp - target.current_hp)
        target.current_hp += healed
        actor.healing_done += healed  # the HEALER gets the credit
        # Relabel only THIS event's target (avoid "Alice heals Alice"); never
        # mutate the combatant's name -- that would stick for all later events.
        target_name = MYSELF_TITLE if actor is target else target.name
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="heal",
                target=target_name,
                value=healed,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.STUN:
        # Stun is measured in ROUNDS: the target misses that many of its own
        # turn-opportunities. When the MOB stuns a player, its current action
        # is about to close this round (which would instantly eat one stack),
        # so it grants +1 to deliver the full duration.
        if enemy.stun_guard:
            events.append(
                CombatEvent(
                    tick=ctx.tick,
                    round=ctx.round + 1,
                    actor=enemy.name,
                    kind="stun_resisted",
                    detail=skill.name,
                )
            )
            return
        rounds = value + (1 if isinstance(actor, MobState) else 0)
        enemy.stun_rounds = max(enemy.stun_rounds, rounds)
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="stun",
                target=enemy.name,
                value=value,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.BLEED:
        enemy.dots.append(DoT(value, BLEED_DURATION, actor))
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="bleed",
                target=enemy.name,
                value=value,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.POISON:
        # Poison: base DoT + an extra 1% of the victim's max HP each round.
        enemy.dots.append(
            DoT(
                value,
                POISON_DURATION,
                actor,
                label="poison",
                pct_max_hp=POISON_PCT_MAX_HP,
            )
        )
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="poison",
                target=enemy.name,
                value=value,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.BURN:
        # Burn: base DoT that has a 30% chance each round to deal double.
        enemy.dots.append(
            DoT(
                value,
                BURN_DURATION,
                actor,
                label="burn",
                double_chance=BURN_DOUBLE_CHANCE,
            )
        )
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="burn",
                target=enemy.name,
                value=value,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.SHIELD:
        # Self-shield: the ACTOR gains shield points that deplete before HP
        # (all damage types). Re-casting REFRESHES to the higher value -- no
        # stacking, so a cd-0 shield can't snowball.
        actor.shield = max(actor.shield, value)
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="shield_applied",
                value=value,
                detail=skill.name,
            )
        )
    elif skill.effect_type == EffectType.FREEZE:
        # Freeze: base DoT (like the others) that ALSO lingers as a status --
        # each of the victim's next turns has a chance to be skipped (resolved
        # in the turn loop as the freeze_effect).
        enemy.dots.append(DoT(value, FREEZE_DURATION, actor, label="freeze"))
        enemy.freeze_rounds = max(enemy.freeze_rounds, FREEZE_DURATION)
        events.append(
            CombatEvent(
                tick=ctx.tick,
                round=ctx.round + 1,
                actor=actor.name,
                kind="freeze",
                target=enemy.name,
                value=value,
                detail=skill.name,
            )
        )


def _player_act(
    ps: PlayerState,
    mobs: list[MobState],
    party: list[PlayerState],
    ctx: BattleContext,
    events: list[CombatEvent],
    rng: random.Random,
) -> None:
    """EVERY off-cooldown skill fires this turn (cooldowns are the only
    pacing; tier no longer orders a priority rotation -- it scales values).
    Basic attack only when nothing else fired. Against a PACK each skill (and
    the basic attack) picks its own RANDOM living target -- it's an
    autobattler, spray and pray."""
    fired = False
    for loaded in ps.skills:
        living = [m for m in mobs if m.alive]
        if not living:
            break
        if ps.cooldowns.get(loaded.skill.id, 0) <= ps.turns_taken:
            _use_skill(ps, loaded, rng.choice(living), list(party), ctx, events)
            fired = True
    living = [m for m in mobs if m.alive]
    if not fired and living:
        _deal_damage(ps, rng.choice(living), ps.atk, ctx, events, kind="attack")
    ps.turns_taken += 1


def _pick_target(targets: list[PlayerState], rng: random.Random) -> PlayerState:
    """Aggro-weighted target roll: pull = HP_AGGRO_WEIGHT * max_hp +
    TAUNT_AGGRO_WEIGHT * taunt. Higher-HP and higher-taunt players are hit more
    often; re-rolled every mob turn (no sticky focus-fire)."""
    weights = [
        max(
            1.0,
            HP_AGGRO_WEIGHT * t.max_hp + TAUNT_AGGRO_WEIGHT * t.taunt,
        )
        for t in targets
    ]
    return rng.choices(targets, weights=weights, k=1)[0]


def _mob_act(
    mob: MobState,
    mobs: list[MobState],
    party: list[PlayerState],
    ctx: BattleContext,
    events: list[CombatEvent],
    rng: random.Random,
    closes_round: bool,
) -> None:
    # The pack is a TEAM: offensive effects (damage/stun/DoTs) only ever
    # target living PLAYERS -- mobs never attack each other. The pack list is
    # passed solely as ALLIES, so heals find the pack's lowest member and
    # shields stay on the caster.
    targets = [p for p in party if p.alive]
    if not targets:
        return
    usable = [
        ls
        for ls in mob.skills
        if mob.hp_ratio <= ls.hp_threshold
        and mob.cooldowns.get(ls.skill.id, 0) <= mob.turns_taken
    ]
    allies = [m for m in mobs if m.alive]
    if usable:
        loaded = rng.choice(usable)
        _use_skill(mob, loaded, _pick_target(targets, rng), allies, ctx, events)
    else:
        _deal_damage(
            mob, _pick_target(targets, rng), mob.atk, ctx, events, kind="attack"
        )
    mob.turns_taken += 1
    if not closes_round:
        return
    # The ROUND LEADER's action closes the round (its events above are stamped
    # with the round in progress); the doom clock advances here. Player stuns
    # are denominated in completed rounds, so they wear down at the close too.
    # Non-leader pack members just act -- they never touch the clock.
    ctx.round += 1
    ctx.round_open = False
    for p in party:
        if p.stun_rounds > 0:
            p.stun_rounds -= 1


def _dot_hurt(
    combatant: Combatant,
    source: Combatant,
    dmg: int,
    kind: str,
    ctx: BattleContext,
    events: list[CombatEvent],
) -> None:
    """Apply one chunk of DoT damage, credit the source, and log it. The
    shield soaks DoTs too -- it absorbs ALL damage types before HP."""
    if source.damage_scale != 1.0:
        dmg = round(dmg * source.damage_scale)
    if dmg <= 0:
        return
    absorbed = _absorb(combatant, dmg)
    combatant.damage_taken += dmg
    source.damage_dealt += dmg
    events.append(
        CombatEvent(
            tick=ctx.tick,
            round=ctx.round + 1,
            actor=combatant.name,
            kind=kind,
            value=dmg,
            absorbed=absorbed,
            source=source.name,
        )
    )


def _apply_dots(
    combatant: Combatant,
    ctx: BattleContext,
    events: list[CombatEvent],
    rng: random.Random,
) -> None:
    for dot in combatant.dots:
        if not combatant.alive:
            break
        # Every proc is reduced by the victim's matching resistance (flat,
        # floor 0 -- a fully-resisted proc doesn't even log). Burn DoTs are
        # reduced by FIRE res, freeze DoTs by COLD res.
        res = combatant.resists.get(DOT_RESIST_KEYS.get(dot.label, dot.label), 0)
        # Base tick (from effect_value), then the status's special bonus.
        _dot_hurt(
            combatant,
            dot.source,
            max(0, dot.dmg_per_round - res),
            f"{dot.label}_tick",
            ctx,
            events,
        )
        if combatant.alive:
            bonus = 0
            if dot.pct_max_hp:  # poison: +% max HP
                bonus = max(1, int(combatant.formula_max_hp * dot.pct_max_hp))
            elif dot.double_chance and rng.random() < dot.double_chance:
                bonus = dot.dmg_per_round  # burn: doubled -> +base
            _dot_hurt(
                combatant,
                dot.source,
                max(0, bonus - res) if bonus else 0,
                f"{dot.label}_effect",
                ctx,
                events,
            )
        dot.rounds_left -= 1
        if not combatant.alive:
            events.append(
                CombatEvent(
                    tick=ctx.tick,
                    round=ctx.round + 1,
                    actor=combatant.name,
                    kind="death",
                )
            )
            if isinstance(combatant, PlayerState):
                ctx.dead_player_count += 1
    combatant.dots = [b for b in combatant.dots if b.rounds_left > 0]


def run_simulation(
    party: list[PlayerState],
    mobs: list[MobState],
    rng: random.Random | None = None,
    max_ticks: int = SIM_MAX_TICKS,
) -> SimulationResult:
    """Run the fight to completion. Pure: no DB, no awaits, no wall clock.

    ``mobs`` is the PACK (1..MAX_ENCOUNTER_MOBS). The first LIVING mob is the
    ROUND LEADER: its actions close rounds (doom clock, DoT ticks, player-stun
    decay), exactly like the old single-mob rhythm; the rest of the pack just
    acts on its own gauge. The doom clock is the pack's max rounds_limit, and
    the fight is only won when EVERY mob is down.
    """
    rng = rng or random.Random()
    ctx = BattleContext()
    events: list[CombatEvent] = []
    rounds_limit = max(m.rounds_limit for m in mobs)
    everyone = (*party, *mobs)
    _label_twins(everyone)
    ctx.snapshots[0] = _snapshot(everyone)

    # Everyone enters combat with their cooldowns RUNNING: a cd-N skill first
    # fires after the owner's Nth turn (cd 0 = every turn from the start). No
    # opening alpha-strike where the whole kit dumps on turn one; skills come
    # online in cooldown order. Applies to mobs too.
    for combatant in (*party, *mobs):
        for loaded in combatant.skills:
            combatant.cooldowns.setdefault(loaded.skill.id, loaded.cooldown)

    def leader() -> MobState | None:
        return next((m for m in mobs if m.alive), None)

    def rounded_out() -> bool:
        # The leader's Nth action ends the fight -- the doom clock is exact.
        return leader() is not None and ctx.round >= rounds_limit

    def over() -> bool:
        return leader() is None or not any(p.alive for p in party) or rounded_out()

    while ctx.tick < max_ticks and not over():
        ctx.tick += 1

        ready: list[Combatant] = []
        for combatant in (*party, *mobs):
            if not combatant.alive:
                continue
            if isinstance(combatant, PlayerState) and combatant.stun_rounds > 0:
                # Stunned players freeze: no gauge until the stun wears off
                # (it ticks down as rounds close). MOBS always keep filling --
                # their stun is spent by skipping the turns themselves, so
                # freezing them would deadlock the fight.
                continue
            combatant.gauge += combatant.speed
            if combatant.gauge >= ATB_THRESHOLD:
                ready.append(combatant)

        for actor in sorted(ready, key=lambda c: c.gauge, reverse=True):
            if over() or not actor.alive:
                continue
            if isinstance(actor, PlayerState) and actor.stun_rounds > 0:
                continue  # stunned mid-tick by a mob; gauge kept for later
            actor.gauge -= ATB_THRESHOLD
            ctx.round_open = True
            if isinstance(actor, MobState):
                closes_round = actor is leader()
                if closes_round:
                    # Round boundary: dots tick ONCE per full LEADER gauge,
                    # BEFORE stun/freeze resolve -- a stunned mob still bleeds
                    # (stunning must never pause the party's DoTs), and a
                    # bleeding combatant can die of wounds here, including
                    # any of the mobs themselves.
                    for combatant in (*party, *mobs):
                        if combatant.alive and combatant.dots:
                            _apply_dots(combatant, ctx, events, rng)
                    if over() or not actor.alive:
                        continue
                if actor.stun_rounds > 0:
                    # A stunned mob LOSES this turn: no action, and the round
                    # stays open -- the doom clock only counts real actions,
                    # so stunning never shrinks the party's kill window.
                    actor.stun_rounds -= 1
                    events.append(
                        CombatEvent(
                            tick=ctx.tick,
                            round=ctx.round + 1,
                            actor=actor.name,
                            kind="stunned",
                        )
                    )
                    continue
                # Freeze: like stun but probabilistic -- a lingering status
                # where each turn has a chance to be lost (round stays open).
                if actor.freeze_rounds > 0:
                    actor.freeze_rounds -= 1
                    if rng.random() < FREEZE_SKIP_CHANCE:
                        events.append(
                            CombatEvent(
                                tick=ctx.tick,
                                round=ctx.round + 1,
                                actor=actor.name,
                                kind="freeze_effect",
                            )
                        )
                        continue
                _mob_act(actor, mobs, party, ctx, events, rng, closes_round)
            else:
                if actor.freeze_rounds > 0:
                    actor.freeze_rounds -= 1
                    if rng.random() < FREEZE_SKIP_CHANCE:
                        events.append(
                            CombatEvent(
                                tick=ctx.tick,
                                round=ctx.round + 1,
                                actor=actor.name,
                                kind="freeze_effect",
                            )
                        )
                        continue
                _player_act(actor, mobs, party, ctx, events, rng)  # type: ignore[arg-type]
            for m in mobs:
                _check_requirements(m, ctx, events)
            if not ctx.round_open:
                ctx.snapshots[ctx.round] = _snapshot(everyone)

    rounds_fought = max(1, ctx.round + ctx.round_open)
    ctx.snapshots[rounds_fought] = _snapshot(everyone)
    return SimulationResult(
        won=leader() is None,
        ticks=ctx.tick,
        rounds=ctx.round,
        rounded_out=rounded_out(),
        party=party,
        mobs=mobs,
        events=events,
        rounds_fought=rounds_fought,
        snapshots=ctx.snapshots,
    )


# --- duels -------------------------------------------------------------------


@dataclass
class DuelResult:
    winner: int | None  # 0 = first fighter, 1 = second, None = draw
    rounds: int
    timed_out: bool  # decided on remaining HP%
    fighters: tuple[PlayerState, PlayerState]
    events: list[CombatEvent]
    forms: tuple[int, int] = (100, 100)  # each one's damage roll, percent
    snapshots: dict[int, dict[str, Snapshot]] = field(default_factory=dict)


def make_duelist(state: PlayerState) -> PlayerState:
    """Arena shape: full HP, multiplied. Percent effects keep reading normal HP,
    and part of every hit gets past DEF."""
    state.pierce = DUEL_PIERCE
    state.percent_hp = state.max_hp
    state.max_hp = state.current_hp = state.max_hp * DUEL_HP_MULTIPLIER
    return state


def _duel_edge(first: PlayerState, second: PlayerState, shrink: float) -> float:
    """HP share ``second`` loses for each share ``first`` loses, averaged over
    rehearsals on copies. Above 1 = ``first`` is ahead."""
    lost = [0.02, 0.02]  # a flawless win is a big edge, not an infinite one
    for seed in range(DUEL_REHEARSALS):
        a = replace(first, damage_scale=1 / shrink, cooldowns={}, dots=[])
        b = replace(second, damage_scale=shrink, cooldowns={}, dots=[])
        # Swap sides every other time, so going first is never an edge.
        run_duel(*((a, b) if seed % 2 else (b, a)), random.Random(seed // 2))
        lost[0] += 1 - max(0.0, a.hp_ratio)
        lost[1] += 1 - max(0.0, b.hp_ratio)
    return lost[1] / lost[0]


def fight_duel(
    first: PlayerState, second: PlayerState, rng: random.Random | None = None
) -> DuelResult:
    """The real thing: shrink the gap between two duelists, roll each one's
    form, fight. Consumes the states."""
    rng = rng or random.Random()
    shrink = 1.0
    edge = _duel_edge(first, second, shrink)
    goal = edge**DUEL_GAP_KEPT
    for _ in range(DUEL_BALANCE_PASSES):
        shrink *= math.sqrt(edge / goal)
        edge = _duel_edge(first, second, shrink)
    forms = (rng.randint(*DUEL_FORM_RANGE), rng.randint(*DUEL_FORM_RANGE))
    first.damage_scale = forms[0] / 100 / shrink
    second.damage_scale = forms[1] / 100 * shrink
    result = run_duel(first, second, rng)
    result.forms = forms
    return result


def run_duel(
    first: PlayerState, second: PlayerState, rng: random.Random | None = None
) -> DuelResult:
    """1v1 between two built duelists. Pure, like run_simulation, but on a fixed
    clock: every DUEL_TICKS_PER_ROUND ticks close a round and tick the DoTs.
    Stuns cost the victim's own turns, and can't be renewed until they act."""
    rng = rng or random.Random()
    ctx = BattleContext()
    events: list[CombatEvent] = []
    pair = (first, second)
    _label_twins(pair)
    ctx.snapshots[0] = _snapshot(pair)
    for fighter in pair:
        for loaded in fighter.skills:
            fighter.cooldowns.setdefault(loaded.skill.id, loaded.cooldown)

    def loses_turn(actor: PlayerState) -> bool:
        kind = None
        if actor.stun_rounds > 0:
            actor.stun_rounds -= 1
            kind = "stunned"
        elif actor.freeze_rounds > 0:
            actor.freeze_rounds -= 1
            if rng.random() < FREEZE_SKIP_CHANCE:
                kind = "freeze_effect"
        if kind is None:
            return False
        events.append(
            CombatEvent(
                tick=ctx.tick, round=ctx.round + 1, actor=actor.name, kind=kind
            )
        )
        return True

    while ctx.round < DUEL_ROUNDS and first.alive and second.alive:
        ctx.tick += 1
        for fighter in pair:
            fighter.gauge += fighter.speed
        order = sorted(pair, key=lambda f: (f.gauge, rng.random()), reverse=True)
        for actor in order:
            if actor.gauge < ATB_THRESHOLD or not (first.alive and second.alive):
                continue
            actor.gauge -= ATB_THRESHOLD
            if loses_turn(actor):
                continue
            enemy = second if actor is first else first
            actor.stun_guard = False
            _player_act(actor, [enemy], [actor], ctx, events, rng)
            if enemy.stun_rounds > 0:
                enemy.stun_guard = True
        if ctx.tick % DUEL_TICKS_PER_ROUND == 0 and first.alive and second.alive:
            for fighter in pair:  # both tick, so a double knockout is a draw
                if fighter.dots:
                    _apply_dots(fighter, ctx, events, rng)
            ctx.round += 1
            ctx.snapshots[ctx.round] = _snapshot(pair)

    if not (first.alive and second.alive):  # a knockout ends its round early
        ctx.snapshots[events[-1].round] = _snapshot(pair)
    timed_out = first.alive and second.alive
    a, b = first.hp_ratio, second.hp_ratio
    winner = None if a == b or not (first.alive or second.alive) else int(b > a)
    return DuelResult(
        winner,
        max(1, ctx.round),
        timed_out,
        pair,
        events,
        snapshots=ctx.snapshots,
    )
