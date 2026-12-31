"""Embed builders for the legion cog. Pure presentation: take models /
dataclasses, return discord.Embed. No DB access, no state."""

import io
from datetime import datetime

import discord

from maki.cogs.legion import strings
from maki.cogs.legion.calculator import (
    mutation_average,
    reinforce_stats,
    CombatantStats,
    eval_formula,
    legion_level_cost,
    mastery_level_cost,
    mutated,
    tier_scaled,
)
from maki.cogs.legion.constants import (
    DUEL_RANKING_SHOWN,
    DUEL_TITLE_MIN_DUELS,
    FORGE_CARRY_MAX,
    BOSS_ATTEMPTS_PER_DAY,
    BOSS_CLAIM_ATTEMPTS,
    BOSS_TOP_SHOWN,
    REINFORCE_MAX,
    REINFORCE_STEPS,
    FULL_HEAL_VALUE,
    RESIST_KEYS,
    BAR_LENGTH,
    CRAFT_SURFACE_PAGE_SIZE,
    LOBBY_SECONDS,
    MASTERY_HARD_CAP,
    MASTERY_KIND_WEAPONS,
    MASTERY_SOFT_CAP,
    PLAYER_BASE_ATK,
    PLAYER_BASE_DEF,
    PLAYER_BASE_SPEED,
    SETTLEMENT_PLAYERS_PER_PAGE,
    WeaponSlot,
    LOBBY_PLAYERS_SHOWN,
)
from maki.cogs.legion.model.model import (
    DuelRating,
    DungeonInstance,
    GatherSite,
    HuntingGround,
    Legion,
    LegionBoss,
    LifeSkillMastery,
    Material,
    Mob,
    Player,
    PlayerActivity,
    PlayerMaterial,
    PlayerWeapon,
    WeaponMastery,
)
from maki.cogs.legion.settlement import SettlementReport
from maki.cogs.legion.simulation import (
    CombatEvent,
    DuelResult,
    PlayerState,
    SimulationResult,
    Snapshot,
    category_bonuses,
)

# Display stats for skill-value previews: effect_value / stat_bonus_value are
# FORMULA STRINGS ("{atk} + 12", "{target.max_health}*2%"); detail embeds
# resolve them against base player stats, with a same-sized dummy standing in
# for {target.*} (combat resolves against live stats at use time, so shown
# numbers are a baseline, not a promise).
_BASE_ACTOR = CombatantStats(
    attack=PLAYER_BASE_ATK,
    defense=PLAYER_BASE_DEF,
    speed=PLAYER_BASE_SPEED,
    health=100,
    max_health=100,
)
_BASE_STATS = {
    "atk": PLAYER_BASE_ATK,
    "attack": PLAYER_BASE_ATK,
    "def": PLAYER_BASE_DEF,
    "defense": PLAYER_BASE_DEF,
    "speed": PLAYER_BASE_SPEED,
    "hp": 100,
    "max_hp": 100,  # Player.max_health_points base default
    "player": _BASE_ACTOR,
    "target": _BASE_ACTOR,
}


def _formula_value(expr, tier: int, mutation: int | None = None) -> int:
    """Formula -> display number: eval vs base stats, then tier%/mutation%."""
    try:
        base = eval_formula(expr, _BASE_STATS)
    except ValueError:
        return 0  # bad formula should never pass the patch validator
    return mutated(tier_scaled(base, tier), mutation)


BOSS_COLOR = discord.Colour.red()


# --- expedition --------------------------------------------------------------


def ground_list_embed(
    grounds: list[HuntingGround], color: discord.Colour
) -> discord.Embed:
    """Layer 1: every ground open to the legion, one line each."""
    lines = []
    for g in grounds:
        lines.append(
            f"**{g.name}** — {strings.DANGER_TITLE}{strings.EXPONENT_TITLE} {g.danger}"
        )
        if g.description:
            lines.append(f"-# {g.description}")
    embed = discord.Embed(
        title=strings.HUNTING_GROUND_LIST_TITLE,
        description="\n".join(lines),
        color=color,
    )
    embed.set_footer(
        text=f"{strings.RANDOM_PREFIX}{strings.AREA_TITLE}：{strings.HUNTING_RANDOM_DESC}"
    )
    return embed


def _pack_display(mobs: list[Mob]) -> str:
    """A pack as display text: '史萊姆' / '史萊姆 ×2、灰狼' (dupes counted,
    first-appearance order kept)."""
    counts: dict[str, int] = {}
    for m in mobs:
        counts[m.name] = counts.get(m.name, 0) + 1
    return "、".join(
        f"{name} ×{n}" if n > 1 else name for name, n in counts.items()
    )


def ground_detail_embed(
    ground: HuntingGround,
    pool: list,  # list[(GroundEncounter, list[Mob])] -- packs resolved
    drops: list[Material],
    color: discord.Colour,
) -> discord.Embed:
    """Layer 2: one ground's intel -- danger, encounter pool, droppable mats."""
    desc = [f"{strings.DANGER_TITLE}{strings.EXPONENT_TITLE}：**{ground.danger}**"]
    if ground.description:
        desc.insert(0, ground.description)
    embed = discord.Embed(title=ground.name, description="\n".join(desc), color=color)
    total = sum(e.weight for e, _ in pool) or 1
    mob_lines = [
        strings.HUNTING_GROUND_MOB_LINE.format(
            name=_pack_display(pack),
            tier=max(m.tier for m in pack),
            pct=round(e.weight * 100 / total),
        )
        for e, pack in pool
    ]
    embed.add_field(
        name=strings.HUNTING_GROUND_MOBS_TITLE,
        value="\n".join(mob_lines) or strings.HUNTING_GROUND_NO_INTEL,
        inline=False,
    )
    embed.add_field(
        name=strings.HUNTING_GROUND_DROPS_TITLE,
        value="、".join(m.name for m in drops) or strings.HUNTING_GROUND_NO_INTEL,
        inline=False,
    )
    return embed


def _lobby_countdown(expires_at: datetime, started: bool) -> str:
    """At expiry the countdown line flips to the preparation-over notice."""
    if started:
        return strings.HUNTING_PREPARATION_OVER
    return strings.HUNTING_EXPEDITION_TIMELEFT.format(
        expires=int(expires_at.timestamp())
    )


def _add_party_field(embed: discord.Embed, participants: list[str]) -> None:
    names = "\n".join(f"- {n}" for n in participants[:LOBBY_PLAYERS_SHOWN])
    if len(participants) > LOBBY_PLAYERS_SHOWN:
        names += "\n..."
    embed.add_field(
        name=f"{strings.HUNTING_PARTY} ({len(participants)}{strings.PLAYER_UNIT})",
        value=names or strings.HUNTING_PARTY_EMPTY,
        inline=False,
    )


def _boss_hp_line(hp: int, max_hp: int) -> str:
    return strings.BOSS_HP_LINE.format(
        bar=progress_bar(hp / max(1, max_hp) * 100), hp=hp, max_hp=max_hp
    )


def boss_lobby_embed(
    ground: HuntingGround,
    mob: Mob,
    hp: int,
    max_hp: int,
    participants: list[tuple[str, int]],  # (name, tries left after this run)
    expires_at: datetime,
    started: bool = False,
) -> discord.Embed:
    """The boss's own join post: red, with its HP and what joining costs."""
    embed = discord.Embed(
        title=f"{strings.SKULL_EMOJI} {mob.name}",
        description="\n".join(
            filter(None, [ground.description, _lobby_countdown(expires_at, started)])
        ),
        color=BOSS_COLOR,
    )
    embed.set_author(name=strings.BOSS_LOBBY_AUTHOR)
    embed.add_field(
        name=strings.BOSS_HP_TITLE, value=_boss_hp_line(hp, max_hp), inline=False
    )
    embed.add_field(
        name=strings.BOSS_ROUNDS_TITLE,
        value=strings.BOSS_ROUNDS.format(rounds=mob.rounds_limit),
        inline=False,
    )
    embed.add_field(
        name=strings.BOSS_WARNING_TITLE,
        value=strings.BOSS_WARNING.format(
            per_day=BOSS_ATTEMPTS_PER_DAY, need=BOSS_CLAIM_ATTEMPTS
        ),
        inline=False,
    )
    _add_party_field(
        embed,
        [strings.BOSS_LOBBY_PLAYER.format(name=n, left=k) for n, k in participants],
    )
    embed.set_footer(text=strings.BOSS_FOOTER)
    return embed


def lobby_embed(
    ground: HuntingGround,
    mobs: list[Mob],
    random_ground: bool,
    participants: list[str],
    expires_at: datetime,
    color: discord.Colour,
    started: bool = False,
) -> discord.Embed:
    where = (
        ground.name if not random_ground else f"{ground.name} ({strings.RANDOM_PREFIX})"
    )
    # Packs get the group flavor ("一隻 X 以及其他怪物…"), headlined by the
    # pack's FIRST member -- the content author picks the face, so a pack can
    # deliberately hide a golem behind a slime headline (or vice versa). The
    # lobby never enumerates the rest; the composition stays a surprise until
    # the fight fires. A lone mob keeps the classic line.
    templates = (
        strings.HUNTING_EXPEDITION_GROUP_DESC_LIST
        if len(mobs) > 1
        else strings.HUNTING_EXPEDITION_DESC_LIST
    )
    lead = mobs[0]
    desc = templates[hash(where) % len(templates)].format(
        ground=ground.name, mob=lead.name, tier=lead.tier
    )
    rounds_limit = strings.HUNTING_EXPEDITION_ROUNDSLIMIT.format(
        rounds=max(m.rounds_limit for m in mobs)
    )
    embed = discord.Embed(
        title=f"{where}",
        description="\n".join([desc, rounds_limit, _lobby_countdown(expires_at, started)]),
        color=color,
    )
    embed.set_author(name=strings.HUNTING_EXPEDITION_IN_PROGRESS)
    _add_party_field(embed, participants)
    embed.set_footer(
        text=strings.HUNTING_FOOTER_TOOLTIP.format(
            command=strings.EXPEDITION_COMMAND_NAME
        )
    )
    return embed


EMBED_FIELD_VALUE_LIMIT = 1024  # Discord's hard per-field cap
BLANK_FIELD_NAME = "\u200b"  # Discord rejects empty field names; this is invisible


# --- battle log (text file) --------------------------------------------------

_LOG_RULE = "─" * 24
_DOT_FLAVORS = ("bleed", "poison", "burn", "freeze")


def _dot_flavor(e: CombatEvent) -> str | None:
    """The flavor of a DoT damage event. A freeze's lost turn deals none."""
    flavor, _, suffix = e.kind.rpartition("_")
    if flavor in _DOT_FLAVORS and suffix in ("tick", "effect") and e.value:
        return flavor
    return None


def _absorbed(value: int) -> str:
    return strings.COMBAT_LOG_ABSORBED.format(value=value) if value else ""


def _move_text(e: CombatEvent) -> str | None:
    """One move inside an action line; None = the event gets its own line."""
    if e.kind in ("attack", "skill"):
        return strings.COMBAT_LOG_MOVES["hit"].format(
            name=e.detail or strings.COMBAT_LOG_ATTACK, value=e.value
        ) + _absorbed(e.absorbed)
    if e.kind in ("heal", "shield_applied"):
        return strings.COMBAT_LOG_MOVES[e.kind].format(name=e.detail, value=e.value)
    if e.kind in strings.COMBAT_LOG_STATUS:
        return strings.COMBAT_LOG_MOVES["status"].format(
            name=e.detail, status=strings.COMBAT_LOG_STATUS[e.kind]
        )
    return None


def _round_lines(events: list[CombatEvent]) -> list[str]:
    """A round's events in order. One actor's back-to-back moves on the same
    target share a line; each victim's DoT damage is summed per flavor and
    source, where the first tick landed."""
    lines: list[str] = []
    moves: list[str] = []
    turn: tuple | None = None
    dots: dict[tuple, list[int]] = {}  # key -> [line index, damage, absorbed]

    def flush() -> None:
        if turn is not None:
            template = (
                strings.COMBAT_LOG_ACTION if turn[2] else strings.COMBAT_LOG_SELF
            )
            lines.append(
                template.format(actor=turn[1], target=turn[2], moves="、".join(moves))
            )
        moves.clear()

    for e in events:
        move = _move_text(e)
        key = (e.tick, e.actor, e.target) if move else None
        if key is None or key != turn:
            flush()
            turn = key
        if move:
            moves.append(move)
        elif flavor := _dot_flavor(e):
            dot = dots.get((e.tick, e.actor, flavor, e.source))
            if dot is None:
                dot = dots[(e.tick, e.actor, flavor, e.source)] = [len(lines), 0, 0]
                lines.append("")
            dot[1] += e.value
            dot[2] += e.absorbed
            lines[dot[0]] = strings.COMBAT_LOG_DOT.format(
                actor=e.actor,
                value=dot[1],
                status=strings.COMBAT_LOG_STATUS[flavor],
                source=e.source,
            ) + _absorbed(dot[2])
        else:
            lines.append(
                strings.COMBAT_LOG_NOTES[e.kind].format(actor=e.actor, detail=e.detail)
            )
    flush()
    return lines


def _state_line(name: str, snap: Snapshot, percent: bool) -> str:
    """``小明 [████████░░] 83/100 護盾 10 中毒×2（剩 3 回合）``"""
    ratio = snap.hp / max(1, snap.max_hp)
    filled = max(1, round(ratio * 10)) if snap.hp else 0
    hp = (
        f"{max(1, round(ratio * 100)) if snap.hp else 0}%"
        if percent
        else f"{snap.hp:,}/{snap.max_hp:,}"
    )
    parts = [name, f"[{'█' * filled}{'░' * (10 - filled)}]", hp]
    if not snap.hp:
        return " ".join([*parts, strings.SETTLE_DIED])
    if snap.shield:
        parts.append(strings.COMBAT_LOG_SHIELD.format(value=snap.shield))
    statuses = dict(snap.dots)
    if snap.stun_rounds:
        statuses["stun"] = (1, snap.stun_rounds)
    for label, (stacks, left) in statuses.items():
        parts.append(
            strings.COMBAT_LOG_STATUS_LEFT.format(
                status=strings.COMBAT_LOG_STATUS[label],
                stacks=f"×{stacks}" if stacks > 1 else "",
                rounds=left,
            )
        )
    return " ".join(parts)


def _totals_lines(player: PlayerState, events: list[CombatEvent]) -> list[str]:
    """One player's fight in numbers, damage split by where it came from."""
    sources: dict[str, int] = {}
    absorbed = 0
    for e in events:
        flavor = _dot_flavor(e)
        if player.name == (e.actor if flavor else e.target):
            absorbed += e.absorbed
        if flavor and e.source == player.name:
            label = strings.COMBAT_LOG_STATUS[flavor]
        elif e.kind in ("attack", "skill") and e.actor == player.name:
            label = e.detail or strings.COMBAT_LOG_ATTACK
        else:
            continue
        sources[label] = sources.get(label, 0) + e.value
    lines = [
        player.name,
        f"  {strings.SETTLE_DAMAGE_DEALT}: {player.damage_dealt:,}",
        f"  {strings.SETTLE_DAMAGE_TAKEN}: {player.damage_taken:,}{_absorbed(absorbed)}",
        f"  {strings.SETTLE_HEAL_DONE}: {player.healing_done:,}",
    ]
    if sources:
        total = sum(sources.values())
        ordered = sorted(sources.items(), key=lambda kv: kv[1], reverse=True)
        lines.append(
            f"  {strings.COMBAT_LOG_SOURCES}: "
            + "、".join(f"{k} {v:,} ({v * 100 / total:.0f}%)" for k, v in ordered)
        )
    return lines


def combat_log_text(result: SimulationResult | DuelResult, title: str) -> str:
    """The whole fight: each round's moves, then how both sides stand after it,
    then per-player totals. Duels show HP as a share, like their result."""
    duel = isinstance(result, DuelResult)
    if duel:
        players = list(result.fighters)
        sides = [(strings.COMBAT_LOG_FIGHTERS, players)]
    else:
        players = result.party
        sides = [
            (strings.COMBAT_LOG_PARTY, players),
            (strings.COMBAT_LOG_ENEMIES, result.mobs),
        ]

    def standing(round_no: int) -> list[str]:
        snaps = result.snapshots.get(round_no, {})
        lines = []
        for header, side in sides:
            lines += ["", header]
            lines += [
                _state_line(c.name, snaps[c.name], duel)
                for c in side
                if c.name in snaps
            ]
        return lines

    rounds: dict[int, list[CombatEvent]] = {}
    for e in result.events:
        rounds.setdefault(e.round, []).append(e)
    out = [strings.COMBAT_LOG_TITLE, title.replace("**", ""), *standing(0)]
    for round_no in sorted(rounds):
        out += [
            "",
            _LOG_RULE,
            strings.COMBAT_LOG_ROUND.format(round_no=round_no),
            _LOG_RULE,
            *_round_lines(rounds[round_no]),
            *standing(round_no),
        ]
    out += ["", _LOG_RULE, strings.COMBAT_LOG_TOTALS, _LOG_RULE]
    for player in players:
        out += [*_totals_lines(player, result.events), ""]
    return "\n".join(out)


def combat_log_file(
    result: SimulationResult | DuelResult, title: str
) -> discord.File:
    """A File can be sent once: build a new one per message. The BOM tells
    clients it's UTF-8, or some show the Chinese as garbage."""
    data = combat_log_text(result, title).encode("utf-8-sig")
    return discord.File(io.BytesIO(data), filename=strings.COMBAT_LOG_FILENAME)


def _signed_delta(value: int) -> str:
    """Pre-signed mastery delta: ``+6`` for gains, ``−5`` (U+2212) for losses."""
    return f"+{value:,}" if value > 0 else f"−{abs(value):,}"


def _settlement_field(line, result: SimulationResult) -> tuple[str, str, int]:
    """One player's settlement block. Returns ``(header, text, sort_key)``
    where sort_key = damage dealt + taken (page ordering)."""
    # Combine main + off-hand gains and the zero-sum drains into ONE net
    # change per weapon category, then list them positives-first (high->low)
    # and negatives after (low->high).
    deltas: dict[str, int] = {}
    relocks: dict[str, int] = {}
    for g in (line.grant, line.grant_sub):
        if g is None:
            continue
        if g.category:
            deltas[g.category] = deltas.get(g.category, 0) + g.pts
        if g.drained_pts and g.drained_from:
            deltas[g.drained_from] = deltas.get(g.drained_from, 0) - g.drained_pts
            if g.levels_lost:
                relocks[g.drained_from] = relocks.get(g.drained_from, 0) + g.levels_lost
    ordered = sorted(
        ((c, v) for c, v in deltas.items() if v != 0),
        key=lambda cv: (cv[1] < 0, -cv[1] if cv[1] >= 0 else cv[1]),
    )
    mastery_lines = []
    for category, value in ordered:
        text = strings.SETTLE_MASTERY_NET.format(
            category=category, delta=_signed_delta(value)
        )
        if value < 0 and category in relocks:
            text += strings.SETTLE_RELOCK_LINE.format(
                category=category, levels=relocks[category]
            )
        mastery_lines.append(text)

    ps = next((p for p in result.party if p.player.id == line.player.id), None)
    # A top-damage or top-tank finish earns a crown -- on the field NAME (where
    # custom emojis render), since the value goes back inside a code block.
    header = line.player.username
    if line.top_damage or line.top_tank:
        header = f"{strings.CROWN_EMOJI} {header}"
    sort_key = 0
    # Value = blank-line-separated groups: combat stats, mastery changes, rewards.
    groups: list[str] = []
    if ps is not None:
        sort_key = ps.damage_dealt + ps.damage_taken
        header += (
            strings.SKULL_EMOJI
            if not ps.alive
            else f" ({ps.current_hp:,}/{ps.max_hp:,} {strings.HEALTHPOINT_TITLE_SHORT})"
        )
        groups.append(
            "\n".join(
                [
                    f"{strings.SETTLE_DAMAGE_DEALT}: {ps.damage_dealt:,}",
                    f"{strings.SETTLE_DAMAGE_TAKEN}: {ps.damage_taken:,}",
                    f"{strings.SETTLE_HEAL_DONE}: {ps.healing_done:,}",
                ]
            )
        )
    if mastery_lines:
        groups.append("\n".join(mastery_lines))
    rewards = []
    if line.drops:
        rewards.append(
            strings.SETTLE_DROP
            + ": "
            + ", ".join(
                f"{mat.name}{strings.TIMES_EMOJI}{qty}" for mat, qty in line.drops
            )
        )
    if line.daily_contri:
        rewards.append(strings.SETTLE_DAILY_CONTRI.format(pts=line.daily_contri))
    if line.outsider:
        rewards.append(strings.SETTLE_OUTSIDER_TAG)
    if rewards:
        groups.append("\n".join(rewards))
    return header, "```\n{}\n```".format("\n\n".join(groups)), sort_key


def settlement_embeds(
    report: SettlementReport,
    result: SimulationResult,
    color: discord.Colour,
    per_page: int = SETTLEMENT_PLAYERS_PER_PAGE,
) -> tuple[list[discord.Embed], dict[int, str]]:
    """Paged settlement (players sorted by dealt+taken desc, ``per_page`` per
    embed) plus ``{discord_id: personal_text}`` for the ephemeral my-result
    button."""
    if report.boss is not None:
        color = BOSS_COLOR  # matches its join post
    pack_name = "、".join(m.mob.name if m.mob else m.name for m in result.mobs)
    if report.boss is not None and not result.won:
        # Almost no run finishes the boss: report progress, not a defeat.
        title = strings.BOSS_RUN_TITLE.format(
            mob=pack_name, damage=report.boss_damage, rounds=result.rounds_fought
        )
    elif result.won:
        title = strings.SETTLE_WON.format(mob=pack_name, rounds=result.rounds_fought)
    elif result.rounded_out:
        title = strings.SETTLE_END.format(mob=pack_name, rounds=result.rounds_fought)
    else:
        title = strings.SETTLE_LOST.format(mob=pack_name, rounds=result.rounds_fought)
    blocks = []
    personal: dict[int, str] = {}
    for line in report.players:
        header, text, sort_key = _settlement_field(line, result)
        blocks.append((sort_key, header, text))
        personal[line.player.discord_id] = f"**{header}**\n{text}"
    blocks.sort(key=lambda b: b[0], reverse=True)

    note = ""
    if report.legion_exp:
        note = f"{strings.LEGION_REFER}{strings.EXPERIENCE_UNIT} +{report.legion_exp:,} {strings.EXPERIENCE_UNIT_SHORTER}"
        if report.upgrade_ready:
            note += "\n" + strings.LEGION_UPGRADE_READY_SHORT

    pages = [blocks[i : i + per_page] for i in range(0, len(blocks), per_page)] or [[]]
    embeds = []
    for page_no, page in enumerate(pages, start=1):
        embed = discord.Embed(title=title, color=color)
        embed.set_author(name=strings.SETTLE_RESULT_AUTHOR)
        embed.description = "\n".join(
            strings.SETTLE_MOB_HP.format(
                mob=m.name, hp=max(0, m.current_hp), max_hp=m.max_hp
            )
            for m in result.mobs
        )
        for _, header, text in page:
            embed.add_field(name=header, value=text, inline=False)
        footer = note
        if len(pages) > 1:
            page_tag = strings.SETTLE_PAGE.format(page=page_no, pages=len(pages))
            footer = f"{note} · {page_tag}" if note else page_tag
        if footer:
            embed.set_footer(text=footer)
        embeds.append(embed)
    return embeds, personal


def settlement_embed(
    report: SettlementReport,
    result: SimulationResult,
    color: discord.Colour,
) -> discord.Embed:
    """Back-compat single-embed view (first page)."""
    return settlement_embeds(report, result, color)[0][0]


def _boss_ranking(ranking: list[tuple[str, int]]) -> str:
    return (
        "\n".join(
            strings.BOSS_RANK_LINE.format(rank=i, name=name, damage=damage)
            for i, (name, damage) in enumerate(ranking[:BOSS_TOP_SHOWN], start=1)
        )
        or strings.BOSS_RANK_EMPTY
    )


def boss_embed(
    boss: LegionBoss,
    attempts_left: int,
    runs: int,
    ranking: list[tuple[str, int]],
    next_at: datetime,
    color: discord.Colour,
) -> discord.Embed:
    """The boss page: the shared pool, the viewer's attempts, the ranking."""
    ts = int(next_at.timestamp())
    lines = [boss.ground.description or ""]
    lines.append((strings.BOSS_DEAD if boss.hp <= 0 else strings.BOSS_LEAVES).format(ts=ts))
    embed = discord.Embed(
        title=boss.mob.name, description="\n".join(filter(None, lines)), color=color
    )
    embed.set_author(name=strings.BOSS_AUTHOR)
    embed.add_field(
        name=strings.BOSS_HP_TITLE,
        value=_boss_hp_line(boss.hp, boss.max_hp),
        inline=False,
    )
    embed.add_field(
        name=strings.BOSS_ATTEMPTS_TITLE,
        value=strings.BOSS_ATTEMPTS.format(
            left=attempts_left,
            per_day=BOSS_ATTEMPTS_PER_DAY,
            runs=runs,
            need=BOSS_CLAIM_ATTEMPTS,
        ),
        inline=False,
    )
    embed.add_field(
        name=strings.BOSS_RANK_TITLE, value=_boss_ranking(ranking), inline=False
    )
    embed.set_footer(text=strings.BOSS_FOOTER)
    return embed


def boss_kill_embed(
    mob_name: str,
    legion_name: str,
    ranking: list[tuple[str, int]],
    claim_until: datetime,
) -> discord.Embed:
    embed = discord.Embed(
        title=strings.BOSS_KILL_TITLE.format(mob=mob_name),
        description=strings.BOSS_KILL_DESC.format(
            legion=legion_name, ts=int(claim_until.timestamp())
        ),
        color=discord.Colour.gold(),
    )
    embed.add_field(name=strings.BOSS_RANK_TITLE, value=_boss_ranking(ranking))
    return embed


def expired_embed(color: discord.Colour) -> discord.Embed:
    return discord.Embed(
        title=strings.HUNTING_FAILED_INIT,
        description=strings.HUNTING_PARTY_MIA,
        color=color,
    )


def progress_bar(percent: float, length: int = BAR_LENGTH) -> str:
    """0-100 -> emoji bar. 70 -> head_full + 6 body_full + 2 body_empty +
    tail_empty. Each segment has empty/half/full, so odd percentages land on
    a half segment (75 -> 7 full + 1 half + 2 empty)."""
    percent = max(0.0, min(100.0, percent))
    halves = round(percent / 100 * length * 2)
    segments = []
    for i in range(length):
        state = max(0, min(2, halves - i * 2))
        if i == 0:
            pool = (strings.HEAD_EMPTY, strings.HEAD_HALF_FULL, strings.HEAD_FULL)
        elif i == length - 1:
            pool = (strings.TAIL_EMPTY, strings.TAIL_HALF_FULL, strings.TAIL_FULL)
        else:
            pool = (strings.BODY_EMPTY, strings.BODY_HALF_FULL, strings.BODY_FULL)
        segments.append(pool[state])
    if segments[-2] == strings.BODY_FULL and percent < 100:
        segments[-1] = (
            strings.TAIL_HALF_FULL
        )  # show a half tail for 99.9% to avoid confusion with full
    return "".join(segments)


# --- profile & friends --------------------------------------------------------


def profile_embed(
    player: Player,
    legion: Legion | None,
    equipped: dict[WeaponSlot, PlayerWeapon | None],
    color: discord.Colour,
    effective_max: int | None = None,
    standing: tuple[int, int | None, int | None] | None = None,
) -> discord.Embed:
    # Effective max (base + legion + equipped passives) is THE displayed max
    # everywhere -- players restore to a true full.
    max_hp = effective_max or player.max_health_points
    score, rank, title = standing or (None, None, None)
    embed = discord.Embed(title=titled_name(player.username, title), color=color)
    embed.set_author(name=strings.PROFILE_TITLE)
    embed.add_field(
        name=strings.HEALTHPOINT_TITLE,
        value=(
            f"{progress_bar(player.health_points / max(1, max_hp) * 100)}\n"
            f"-# {player.health_points:,}/{max_hp:,}"
        ),
        inline=False,
    )
    embed.add_field(
        name=strings.BELONGS_TO_TITLE + strings.LEGION_REFER,
        value=(
            (legion.name if legion else strings.LEGION_DNE)
            + f"\n-# {strings.LEGION_CONTRIBUTION}: {player.contribution:,}"
        ),
        inline=False,
    )
    for slot in (WeaponSlot.MAIN, WeaponSlot.SUB):
        pw = equipped.get(slot)
        label = (
            f"{strings.WEAPON_QUALITY_NAMES.get(pw.quality.value, '')} {pw.weapon.name}"
            if pw is not None
            else f"-# {strings.NOT_EQUIPPED_TITLE}"
        )
        if pw is not None and pw.reinforce:
            label += f"\n{reinforce_stars(pw.reinforce)}"
        embed.add_field(name=f"{strings.WEAPON_HAND_NAMES[slot.value]}", value=label)
    if score is not None:
        embed.add_field(
            name=strings.DUEL_SCORE_TITLE,
            value=(
                strings.DUEL_SCORE_RANKED.format(score=score, rank=rank)
                if rank
                else f"{score:,}"
            ),
            inline=False,
        )
    return embed


def _mastery_field(
    name: str,
    level: int,
    exp: int,
    bonuses: list[tuple[str, int]] | None = None,
) -> tuple[str, str]:
    """``(field_name, field_value)`` for one mastery: level + zone tag in the
    name, the emoji bar + exp progress in the value. One field per mastery --
    a 10-segment bar is ~380 chars, so stacking them in one field would blow
    the 1024 cap. ``bonuses`` = the UNLOCKED category stat bonuses as
    ``(stat_bonus_type, value)`` -- shown as one extra line, biggest first."""
    zone = (
        strings.LOCK_EMOJI
        if level >= MASTERY_HARD_CAP
        else (strings.ADDITION_EMOJI if level >= MASTERY_SOFT_CAP else "")
    )
    field_name = f"{name} {strings.LEVEL_EMOJI} {level} {zone}".strip()
    if level >= MASTERY_HARD_CAP:
        value = f"{progress_bar(100)}\n-# {strings.MAX_EMOJI}"
    else:
        need = mastery_level_cost(level + 1)
        value = f"{progress_bar(exp / max(1, need) * 100)}\n-# {exp:,}/{need:,}"
    if bonuses:
        # Aggregate per stat (a stat may unlock at several levels), then
        # biggest bonus first.
        totals: dict[str, int] = {}
        for stype, val in bonuses:
            totals[stype] = totals.get(stype, 0) + val
        parts = ", ".join(
            f"{strings.STAT_NAMES.get(stype, stype)}+{val}"
            for stype, val in sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
        )
        value += f"\n-# {parts}"
    return field_name, value


def mastery_embed(
    kind: str,
    masteries: list,  # WeaponMastery (category prefetched) or LifeSkillMastery
    color: discord.Colour,
) -> discord.Embed:
    """ONE mastery pool per page (weapon grip vs life skills), picked by the
    view's select menu -- the combined embed got too crowded with bar fields."""
    weapons = kind == MASTERY_KIND_WEAPONS
    section = strings.MASTERY_WEAPON if weapons else strings.MASTERY_LIFE
    embed = discord.Embed(title=f"\u00b7 {section}", color=color)
    if not masteries:
        embed.description = strings.MASTERY_NONE
    cat_bonuses = category_bonuses() if weapons else {}
    for m in masteries:
        if weapons:
            display = m.category.name
            unlocked = [
                (stype, val)
                for unlock, stype, val in cat_bonuses.get(m.category.key, [])
                if unlock <= m.level
            ]
        else:
            display = strings.LIFE_SKILL_NAMES.get(m.skill.value, m.skill.value)
            unlocked = []
        name, value = _mastery_field(display, m.level, m.exp, bonuses=unlocked)
        embed.add_field(name=name, value=value, inline=False)
    embed.set_footer(
        text=strings.MASTERY_FOOTER.format(
            softcap=MASTERY_SOFT_CAP, hardcap=MASTERY_HARD_CAP
        )
    )
    return embed


def reinforce_stars(level: int) -> str:
    """+6 -> one blue (5) and one yellow (1) star."""
    stars = ""
    for worth, emoji in strings.REINFORCE_STARS:
        count, level = divmod(level, worth)
        stars += emoji * count
    return stars


def weapon_name(pw: PlayerWeapon) -> str:
    """Quality and name only, no reinforcement mark."""
    quality = strings.WEAPON_QUALITY_NAMES.get(pw.quality.value, pw.quality.value)
    return strings.INVENTORY_WEAPON_NAME.format(
        quality=quality, weapon=pw.weapon.name
    ).strip()


def weapon_display(pw: PlayerWeapon, plain: bool = False) -> str:
    """Name with reinforcement stars. ``plain`` writes +N instead, for select
    labels and buttons, where Discord shows custom emojis as raw text."""
    name = weapon_name(pw)
    if not pw.reinforce:
        return name
    return f"{name} +{pw.reinforce}" if plain else f"{name} {reinforce_stars(pw.reinforce)}"


def reinforce_text(category_key: str, level: int) -> str:
    """The raw stats of a +level weapon as one line."""
    return (
        "、".join(
            strings.SKILL_PASSIVE_DESCRIPTION.get(stat, "{value:,}").format(value=v)
            for stat, v in reinforce_stats(category_key, level).items()
        )
        or strings.INVENTORY_EMPTY
    )


def reinforce_embed(
    pw: PlayerWeapon, shard: Material, have: int, color: discord.Colour
) -> discord.Embed:
    """The reinforcement screen: odds, price and what the next level gives."""
    level = pw.reinforce
    key = pw.weapon.category.key
    embed = discord.Embed(
        title=f"{strings.REINFORCE_TITLE} — {weapon_display(pw)}", color=color
    )
    embed.add_field(
        name=strings.REINFORCE_NOW, value=reinforce_text(key, level), inline=False
    )
    if level >= REINFORCE_MAX:
        embed.description = strings.REINFORCE_MAXED
        return embed
    rate, cost = REINFORCE_STEPS[level]
    embed.description = "\n".join(
        [
            f"**{strings.REINFORCE_NEXT.format(level=level, next=level + 1)}**",
            strings.REINFORCE_RATE.format(rate=rate),
            strings.REINFORCE_COST.format(name=shard.name, cost=cost, have=have),
        ]
    )
    embed.add_field(
        name=strings.REINFORCE_AFTER,
        value=reinforce_text(key, level + 1),
        inline=False,
    )
    embed.set_footer(text=strings.REINFORCE_HINT)
    return embed


def inventory_embed(
    stacks: list[PlayerMaterial], color: discord.Colour
) -> discord.Embed:
    """The bag: every stack, consumables included."""
    embed = discord.Embed(title=strings.INVENTORY_TITLE, color=color)
    mat_lines = [
        f"**{s.material.name}**{strings.TIMES_EMOJI}{s.quantity:,}"
        for s in stacks
        if s.quantity > 0
    ]
    # Split across fields on item boundaries: a full bag outgrows the 1024-char
    # field cap, and Discord rejects the whole embed when it does.
    chunks: list[str] = []
    for line in mat_lines:
        if chunks and len(chunks[-1]) + 2 + len(line) <= EMBED_FIELD_VALUE_LIMIT:
            chunks[-1] += f", {line}"
        else:
            chunks.append(line)
    for i, chunk in enumerate(chunks or [strings.INVENTORY_EMPTY]):
        embed.add_field(
            name=strings.INVENTORY_MATERIALS_TITLE if i == 0 else BLANK_FIELD_NAME,
            value=chunk,
            inline=False,
        )
    return embed


def inventory_weapons_embed(
    weapons: list[PlayerWeapon], color: discord.Colour
) -> discord.Embed:
    """Layer 2: every owned weapon with details (hand, category, equip state,
    mutation potential)."""
    embed = discord.Embed(
        title=strings.EQUIP_MANAGE,
        color=color,
    )
    for w in weapons[:25]:
        hand = strings.INVENTORY_MAIN if w.weapon.main_weapon else strings.INVENTORY_SUB
        details = [f"{w.weapon.category.name} · {hand}"]
        if w.equipped_slot:
            details.append(strings.INVENTORY_EQUIPPED)
        if w.duel_slot:
            details.append(strings.LOADOUT_DUEL)
        if w.mutations:
            details.append(
                strings.INVENTORY_POTENTIAL.format(pct=mutation_average(w.mutations))
            )
        embed.add_field(
            name=f"{weapon_display(w)}",
            value=" · ".join(details),
            inline=False,
        )
    if not weapons:
        embed.description = strings.INVENTORY_EMPTY
    return embed


def recipe_detail_embed(
    recipe,
    inputs: list,  # [(Material, need, have)]
    color: discord.Colour,
    *,
    weapon=None,
    actives: list = [],
    passives: list = [],
    weapon_mastery: int = 0,
    material=None,
    mutation_range: tuple[int, int] | None = None,
    base: tuple | None = None,  # (Weapon consumed, unequipped copies owned)
) -> discord.Embed:
    """Craft layer 3: what a recipe makes (base stats -- mutations roll at
    craft time), what it costs, and whether the player can afford it."""
    desc_parts = []
    if weapon is not None:
        hand = strings.INVENTORY_MAIN if weapon.main_weapon else strings.INVENTORY_SUB
        desc_parts.append(f"{weapon.category.name} · {hand}")
        if mutation_range is not None:
            desc_parts.append(
                strings.CRAFT_POTENTIAL_RANGE.format(
                    low=mutation_range[0], high=mutation_range[1]
                )
            )
        if base is not None:
            desc_parts.append(strings.CRAFT_BASE_CARRY.format(max=FORGE_CARRY_MAX))
        if weapon.description:
            desc_parts.append(weapon.description)
    elif material is not None:
        # Kind-aware effect text (a speed food must not read as a heal).
        desc_parts.extend(material_effect_lines(material))
        desc_parts.append(strings.CRAFT_RESULT_QTY.format(qty=recipe.result_qty))
        if material.description:
            desc_parts.append(material.description)

    embed = discord.Embed(
        title=recipe.name, description="\n".join(desc_parts), color=color
    )

    if weapon is not None:

        def lock_suffix(req: int) -> str:
            if weapon_mastery >= req:
                return ""
            return "\n" + strings.SKILL_LOCKED_TAG.format(
                category=weapon.category.name, req=req
            )

        active_lines = []
        for mount in actives:
            skill = mount.active_skill
            text = strings.SKILL_ACTIVE_DESCRIPTION.get(
                skill.effect_type.value, "{value:,}"
            ).format(value=_formula_value(skill.effect_value, mount.tier))
            text += strings.SKILL_COOLDOWN_DESCRIPTION.format(value=skill.cooldown)
            tier = strings.SKILL_TIER_TAG.format(tier=mount.tier)
            active_lines.append(
                f"**{skill.name}** ({tier})\n{text}"
                f"{lock_suffix(mount.mastery_level_required)}"
            )
        if active_lines:
            embed.add_field(
                name=strings.SKILL_ACTIVE_SKILL,
                value="\n\n".join(active_lines)[:1000],
                inline=False,
            )
        passive_lines = []
        for mount in passives:
            skill = mount.passive_skill
            text = strings.SKILL_PASSIVE_DESCRIPTION.get(
                skill.stat_bonus_type.value, "{value:,}"
            ).format(value=_formula_value(skill.stat_bonus_value, mount.tier))
            tier = strings.SKILL_TIER_TAG.format(tier=mount.tier)
            passive_lines.append(
                f"**{skill.name}** ({tier})\n{text}"
                f"{lock_suffix(mount.mastery_level_required)}"
            )
        if passive_lines:
            embed.add_field(
                name=strings.SKILL_PASSIVE_SKILL,
                value="\n\n".join(passive_lines)[:1000],
                inline=False,
            )

    mat_lines = [
        strings.CRAFT_MAT_LINE.format(
            mark=strings.CHECK_EMOJI if have >= need else strings.CROSS_EMOJI,
            name=mat.name,
            have=have,
            need=need,
        )
        for mat, need, have in inputs
    ]
    if base is not None:
        base_weapon, owned = base
        mat_lines.insert(
            0,
            strings.CRAFT_BASE_LINE.format(
                mark=strings.CHECK_EMOJI if owned else strings.CROSS_EMOJI,
                name=base_weapon.name,
                have=owned,
            ),
        )
    embed.add_field(
        name=strings.CRAFT_MATS_TITLE,
        value="\n".join(mat_lines) or strings.INVENTORY_EMPTY,
        inline=False,
    )
    return embed


def weapon_skill_lines(
    pw: PlayerWeapon, actives: list, passives: list, mastery_level: int
) -> tuple[list[str], list[str]]:
    """``(active, passive)`` skill texts of one instance: values after its
    mutations, plus what mastery still locks."""
    category = pw.weapon.category
    muts: dict[str, int] = pw.mutations or {}

    def lock_suffix(req: int) -> str:
        if mastery_level >= req:
            return ""
        return "\n" + strings.SKILL_LOCKED_TAG.format(category=category.name, req=req)

    active_lines = []
    for mount in actives:
        skill = mount.active_skill
        value = _formula_value(
            skill.effect_value, mount.tier, muts.get(str(mount.active_skill_id))
        )
        text = strings.SKILL_ACTIVE_DESCRIPTION.get(
            skill.effect_type.value, "{value:,}"
        ).format(value=value)
        text += strings.SKILL_COOLDOWN_DESCRIPTION.format(value=skill.cooldown)
        tier = strings.SKILL_TIER_TAG.format(tier=mount.tier)
        active_lines.append(
            f"**{skill.name}** ({tier})\n{text}{lock_suffix(mount.mastery_level_required)}"
        )

    passive_lines = []
    for mount in passives:
        skill = mount.passive_skill
        value = _formula_value(
            skill.stat_bonus_value, mount.tier, muts.get(str(mount.passive_skill_id))
        )
        text = strings.SKILL_PASSIVE_DESCRIPTION.get(
            skill.stat_bonus_type.value, "{value:,}"
        ).format(value=value)
        tier = strings.SKILL_TIER_TAG.format(tier=mount.tier)
        passive_lines.append(
            f"**{skill.name}** ({tier})\n{text}{lock_suffix(mount.mastery_level_required)}"
        )
    return active_lines, passive_lines


def weapon_detail_embed(
    pw: PlayerWeapon,
    actives: list,  # WeaponActiveSkill with .active_skill, ordered by tier
    passives: list,  # WeaponPassiveSkill with .passive_skill, ordered by tier
    mastery_level: int,
    color: discord.Colour,
) -> discord.Embed:
    """Layer 3: one weapon instance in full -- identity on top, skill fields
    below with mutation-adjusted values and lock states from the player's
    mastery of this weapon's category."""
    category = pw.weapon.category
    hand = strings.INVENTORY_MAIN if pw.weapon.main_weapon else strings.INVENTORY_SUB
    quality = strings.WEAPON_QUALITY_DISPLAY.get(pw.quality.value, pw.quality.value)
    desc_parts = [
        f"{category.name} · {hand}",
        f"{strings.WEAPON_QUALITY_TITLE}: {quality}",
    ]
    if pw.equipped_slot:
        desc_parts.append(strings.INVENTORY_EQUIPPED)
    if pw.duel_slot:
        desc_parts.append(strings.LOADOUT_DUEL)
    muts: dict[str, int] = pw.mutations or {}
    if muts:
        avg = round(sum(muts.values()) / len(muts))
        desc_parts.append(strings.INVENTORY_POTENTIAL.format(pct=avg))
    if pw.weapon.description:
        desc_parts.append(pw.weapon.description)

    embed = discord.Embed(
        title=weapon_display(pw),
        description="\n".join(desc_parts),
        color=color,
    )
    if pw.reinforce:
        embed.add_field(
            name=strings.REINFORCE_STATS_TITLE,
            value=reinforce_text(category.key, pw.reinforce),
            inline=False,
        )

    active_lines, passive_lines = weapon_skill_lines(
        pw, actives, passives, mastery_level
    )
    embed.add_field(
        name=strings.SKILL_ACTIVE_SKILL,
        value="\n\n".join(active_lines)[:1000] or strings.INVENTORY_EMPTY,
        inline=False,
    )
    embed.add_field(
        name=strings.SKILL_PASSIVE_SKILL,
        value="\n\n".join(passive_lines)[:1000] or strings.INVENTORY_EMPTY,
        inline=False,
    )
    return embed


def material_effect_lines(material: Material) -> list[str]:
    """Effect text for a consumable material, honoring its kind and stat:
    FOOD -> regen buff or timed combat-stat buff (with duration); *_res
    POTION -> timed resistance buff; other POTION / legacy consumable ->
    instant heal (+ the revive tag for potions). Empty
    for plain crafting mats. THE one place this logic lives -- inventory and
    recipe details must never drift apart again."""
    if not material.stat_bonus_value:
        return []
    kind = material.kind.value
    stype = material.stat_bonus_type.value if material.stat_bonus_type else "hp"
    if kind == "food" or stype in RESIST_KEYS:
        if stype in ("regen", "hp"):
            return [
                strings.INVENTORY_REGEN_EFFECT.format(
                    value=material.stat_bonus_value,
                    duration=material.duration or 0,
                )
            ]
        return [  # timed combat-stat buff
            strings.FOOD_BUFF_EFFECT.format(
                value=material.stat_bonus_value,
                category=strings.STAT_NAMES.get(stype, stype),
                duration=material.duration or 0,
            )
        ]
    if material.stat_bonus_value >= FULL_HEAL_VALUE:
        lines = [strings.INVENTORY_FULL_HEAL_EFFECT]
    else:
        lines = [strings.INVENTORY_HEAL_EFFECT.format(value=material.stat_bonus_value)]
    if kind == "potion":
        lines.append(strings.POTION_REVIVE_TAG)
    return lines


def item_embed(stack: PlayerMaterial, color: discord.Colour) -> discord.Embed:
    """What one consumable does, shown under the bag once it's picked."""
    lines = material_effect_lines(stack.material)
    if stack.material.description:
        lines.append(stack.material.description)
    return discord.Embed(
        title=strings.INVENTORY_CONSUMABLE_NAME.format(
            material=stack.material.name, qty=stack.quantity
        ),
        description="\n".join(lines) or strings.INVENTORY_CONSUMABLE_DESC,
        color=color,
    )


# --- equipment (components v2: plain text blocks, no embeds) -------------------

HAND_TEXT_LIMIT = 1700  # two hands + totals stay under Discord's 4000 a message


def hand_text(
    pw: PlayerWeapon | None, actives: list, passives: list, mastery_level: int
) -> str:
    """The skills of the weapon in one hand."""
    if pw is None:
        return strings.NOT_EQUIPPED_TITLE
    active_lines, passive_lines = weapon_skill_lines(
        pw, actives, passives, mastery_level
    )
    blocks = [f"**{weapon_display(pw)}**"]
    for title, lines in (
        (strings.SKILL_ACTIVE_SKILL, active_lines),
        (strings.SKILL_PASSIVE_SKILL, passive_lines),
    ):
        if lines:
            blocks.append(f"-# {title}\n" + "\n".join(lines))
    return "\n".join(blocks)[:HAND_TEXT_LIMIT]


def gear_stats_text(stats: dict[str, int]) -> str:
    """Everything both weapons add, summed."""
    line = " · ".join(
        strings.EQUIP_STAT.format(name=strings.STAT_NAMES[k], value=v)
        for k, v in stats.items()
    )
    return f"**{strings.EQUIP_STATS_TITLE}**\n{line or strings.INVENTORY_EMPTY}"


# --- duels ---------------------------------------------------------------------


def duel_result_embed(
    result: DuelResult,
    scores: tuple[tuple[int, int], tuple[int, int]] | None,  # (before, change)
    color: discord.Colour,
) -> discord.Embed:
    """``scores`` is None for a spar."""
    names = [f.name for f in result.fighters]
    if result.winner is None:
        title = strings.DUEL_DRAW_TITLE.format(a=names[0], b=names[1])
    else:
        title = strings.DUEL_WIN_TITLE.format(
            winner=names[result.winner], loser=names[1 - result.winner]
        )
    embed = discord.Embed(
        title=title,
        description=strings.DUEL_TIMED_OUT if result.timed_out else None,
        color=color,
    )
    embed.set_author(
        name=strings.DUEL_CONTEXT_NAME if scores else strings.SPAR_CONTEXT_NAME
    )
    for i, fighter in enumerate(result.fighters):
        hp = max(0.0, fighter.hp_ratio) * 100
        lines = [
            strings.DUEL_FIGHTER.format(
                form=result.forms[i],
                hp=max(1, round(hp)) if hp else 0,  # alive never reads 0%
                damage=fighter.damage_dealt,
            )
        ]
        if scores:
            before, change = scores[i]
            lines.append(
                strings.DUEL_SCORE_CHANGE.format(
                    before=before, after=before + change, change=change
                )
            )
        embed.add_field(name=fighter.name, value="\n".join(lines), inline=False)
    return embed


def duel_ranking_embed(
    rows: list[DuelRating],
    titles: dict[int, int],  # player id -> last season's place
    ends_at: datetime,
    color: discord.Colour,
) -> discord.Embed:
    lines = []
    for i, row in enumerate(rows[:DUEL_RANKING_SHOWN], start=1):
        name = titled_name(row.player.username, titles.get(row.player_id))
        lines.append(
            strings.DUEL_RANKING_LINE.format(rank=i, name=name, score=row.rating)
        )
    season = strings.DUEL_SEASON.format(
        date=f"<t:{int(ends_at.timestamp())}:D>", need=DUEL_TITLE_MIN_DUELS
    )
    return discord.Embed(
        title=strings.DUEL_RANKING_TITLE,
        description="\n".join(lines or [strings.DUEL_RANKING_EMPTY])
        + f"\n\n-# {season}",
        color=color,
    )


def titled_name(name: str, title: int | None) -> str:
    return name if title is None else f"{strings.DUEL_TITLES[title]} {name}"


# --- legion --------------------------------------------------------------------


def legion_embed(
    legion: Legion,
    member_count: int,
    active_count: int,
    sheet: list[tuple[Material, int, int]],
    color: discord.Colour,
) -> discord.Embed:
    next_cost = legion_level_cost(legion.level + 1)
    embed = discord.Embed(title=legion.name, color=color)
    embed.set_author(name=strings.LEGION_REFER + strings.INFO_TITLE)
    embed.add_field(name=strings.LEVEL_UNIT, value=str(legion.level))
    embed.add_field(
        name=strings.EXPERIENCE_UNIT,
        value=f"{progress_bar(legion.exp / max(1, next_cost) * 100)}\n-# {legion.exp:,}/{next_cost:,}",
        inline=False,
    )
    embed.add_field(
        name=strings.MEMBERS_TITLE,
        value=f"{member_count:,}",
    )
    embed.add_field(name=strings.LEGION_KILLS_COUNT, value=str(legion.daily_kills))
    if sheet:
        lines = [
            f"{strings.CHECK_EMOJI if have >= need else strings.CROSS_EMOJI} {mat.name}: {have:,}/{need:,}"
            for mat, need, have in sheet
        ]
        embed.add_field(
            name=(
                f"{strings.LEVEL_EMOJI}{legion.level + 1} "
                f"{strings.LEGION_UPDATE_SHEET}"
            ),
            value="\n".join(lines),
            inline=False,
        )
    if not legion.channel_id:
        embed.set_footer(text=strings.LEGION_NO_CHANNEL_SET)
    return embed


def members_embed(
    legion: Legion,
    entries: list[Player],
    page: int,
    pages: int,
    color: discord.Colour,
) -> discord.Embed:
    embed = discord.Embed(
        title=strings.LEGION_REFER + strings.MEMBERS_TITLE,
        color=color,
    )
    if entries:
        # Two inline fields render as aligned columns -- names and contribution
        # share the same row order, so line N of each matches the same player.
        names = "\n".join(
            f"{f'[{strings.MANAGER_TITLE}] ' if p.is_legion_manager else ''}{p.username}"
            for p in entries
        )
        values = "\n".join(f"{p.contribution:,}" for p in entries)
        embed.add_field(name=strings.MEMBERS_NAME_COL, value=names, inline=True)
        embed.add_field(name=strings.LEGION_CONTRIBUTION, value=values, inline=True)
    else:
        embed.description = (
            strings.LEGION_REFER + strings.MEMBERS_TITLE + strings.DNE_TITLE
        )
    embed.set_footer(
        text=strings.PAGE_NUM_TITLE.format(page=page + 1, pages=max(1, pages))
    )
    return embed


def donate_embed(
    legion: Legion,
    stacks: list[PlayerMaterial],
    sheet_map: dict[int, tuple[int, int]],  # material_id -> (need, have)
    color: discord.Colour,
) -> discord.Embed:
    """The donate panel: your stacks, tagged where the upgrade sheet needs
    them (need/have of the LEGION stockpile)."""
    embed = discord.Embed(
        title=f"{strings.DONATE_TITLE}{strings.LEGION_REFER}{strings.MATERIAL_TITLE}",
        description=strings.DONATE_DESC,
        color=color,
    )
    lines = []
    for s in stacks:
        line = f"**{s.material.name}** {strings.TIMES_EMOJI}{s.quantity:,}"
        if s.material_id in sheet_map:
            need, have = sheet_map[s.material_id]
            line += f" — {strings.DONATE_NEEDED_TAG.format(have=have, need=need)}"
        lines.append(line)
    if lines:
        embed.add_field(
            name=strings.INVENTORY_MATERIALS_TITLE,
            value="\n".join(lines)[:1000],
            inline=False,
        )
    else:
        embed.description = strings.DONATE_NOTHING
    return embed


def reinforce_announce_embed(player_name: str, pw: PlayerWeapon) -> discord.Embed:
    """Public shout for a successful reinforcement."""
    return discord.Embed(
        description=strings.REINFORCE_ANNOUNCE.format(
            player=player_name, weapon=weapon_name(pw), level=pw.reinforce
        ),
        color=discord.Colour.gold(),
    )


def donation_announce_embed(
    donor: str,
    qty: int,
    material: Material,
    stockpiled: int,
    need: int | None,
    color: discord.Colour,
) -> discord.Embed:
    """Public shout when a member donates: who gave what, plus the legion's
    current stockpile of that material -- shown as upgrade progress when the
    material is on the next-level sheet, else a plain total."""
    embed = discord.Embed(
        title=strings.DONATE_ANNOUNCE_TITLE,
        description=strings.DONATE_ANNOUNCE_DESC.format(
            donor=donor, material=material.name, qty=qty
        ),
        color=color,
    )
    if need is not None:
        value = strings.DONATE_ANNOUNCE_PROGRESS.format(have=stockpiled, need=need)
    else:
        value = strings.DONATE_ANNOUNCE_STOCK.format(have=stockpiled)
    embed.add_field(name=material.name, value=value, inline=False)
    return embed


def legion_settings_embed(
    legion: Legion,
    managers: list[Player],
    color: discord.Colour,
) -> discord.Embed:
    """The legion settings layer: current values on top, selects below."""
    embed = discord.Embed(
        title=f"{legion.name} — {strings.LEGION_SETTINGS_TITLE}",
        color=color,
    )
    embed.add_field(name=strings.LEGION_SETTINGS_NAME, value=legion.name)
    embed.add_field(
        name=strings.LEGION_SETTINGS_CHANNEL,
        value=(
            f"<#{legion.channel_id}>"
            if legion.channel_id
            else strings.LEGION_SETTINGS_NOT_SET
        ),
    )
    embed.add_field(
        name=strings.MANAGER_TITLE,
        value="\n".join(f"- {m.username}" for m in managers)
        or strings.LEGION_SETTINGS_NOT_SET,
        inline=False,
    )
    return embed


# --- gathering -------------------------------------------------------------------


def yield_names(yields: list, gather_level: int) -> list[str]:
    """SiteYield rows (material prefetched) as display names, tagging the ones
    this player's gather mastery hasn't unlocked yet."""
    return [
        (
            y.material.name
            if y.mastery_level_required <= gather_level
            else strings.GATHER_YIELD_LOCKED.format(
                material=y.material.name, req=y.mastery_level_required
            )
        )
        for y in sorted(yields, key=lambda y: y.mastery_level_required)
    ]


def gather_idle_embed(
    sites: list[GatherSite],
    yields_by_site: dict[int, list[str]],
    color: discord.Colour,
) -> discord.Embed:
    embed = discord.Embed(
        title=strings.GATHER_TITLE,
        description=strings.GATHER_DESCRIPTION,
        color=color,
    )
    for site in sites:
        mats = ", ".join(yields_by_site.get(site.id, [])) or strings.DNE_TITLE
        embed.add_field(
            name=f"{'⛏️' if site.skill.value == 'mine' else '🌿'} {site.name}",
            value=(
                f"{site.description or ''}"
                + (f" {strings.GATHER_MAY_BE_EMPTY}" if site.empty_weight else "")
                + f"\n{strings.GATHER_YIELDS}: {mats}"
            ).strip(),
            inline=False,
        )
    return embed


def patch_status_embed(
    current: object | None,  # GamePatch | None
    live_counts: dict[str, int],
    disk_version: str,
    disk_hash: str,
    legion: Legion | None,
    color: discord.Colour,
) -> discord.Embed:
    embed = discord.Embed(title=strings.PATCH_TITLE, color=color)
    if current is not None:
        embed.add_field(
            name=strings.PATCH_CURRENT, value=f"**{current.version}** `{current.hash}`"
        )
        if current.notes:
            embed.add_field(
                name=strings.PATCH_NOTES, value=current.notes[:1000], inline=False
            )
    else:
        embed.add_field(name=strings.PATCH_CURRENT, value=strings.DNE_TITLE)
    embed.add_field(
        name=strings.PATCH_ON_DISK, value=f"**{disk_version}** `{disk_hash}`"
    )
    stats = " · ".join(f"{k} {v}" for k, v in live_counts.items())
    embed.add_field(
        name=strings.PATCH_LIVE_CONTENT, value=stats or strings.DNE_TITLE, inline=False
    )
    if legion is not None:
        embed.add_field(
            name=strings.PATCH_THIS_LEGION, value=f"{strings.LEVEL_EMOJI}{legion.level}"
        )
    return embed


def patch_compare_embed(
    current_version: str,
    current_summary: dict[str, int],
    next_version: str,
    next_notes: str | None,
    next_summary: dict[str, int],
    next_hash: str,
    color: discord.Colour,
    weapon_groups: dict[str, list[str]] | None = None,
) -> discord.Embed:
    """The patch diff. ``weapon_groups`` = the on-disk patch's weapons as
    {category display name: [pre-formatted weapon lines]} -- one field per
    category so the reviewer sees the arsenal at a glance."""
    embed = discord.Embed(
        title=f"🆕 {current_version} → {next_version} (`{next_hash}`)",
        description=next_notes or "*no notes*",
        color=color,
    )
    lines = []
    for key in sorted(set(current_summary) | set(next_summary)):
        old, new = current_summary.get(key, 0), next_summary.get(key, 0)
        delta = new - old
        mark = f" ({'+' if delta > 0 else ''}{delta})" if delta else ""
        lines.append(f"**{key}**: {old} → {new}{mark}")
    embed.add_field(
        name="Content", value="\n".join(lines) or "*no changes*", inline=False
    )
    for category, weapons in (weapon_groups or {}).items():
        embed.add_field(
            name=f"⚔️ {category} ({len(weapons)})",
            value="\n".join(weapons)[:1024] or "*empty*",
            inline=True,
        )
    return embed


def gather_busy_embed(
    activity: PlayerActivity,
    possible: list[str],
    color: discord.Colour,
) -> discord.Embed:
    embed = discord.Embed(
        title=strings.GATHER_BUSY_TITLE.format(site=activity.site.name),
        color=color,
    )
    embed.add_field(
        name=strings.GATHER_AFK_SINCE,
        value=f"<t:{int(activity.started_at.timestamp())}:R>",
    )
    embed.add_field(
        name=strings.GATHER_YIELDS, value="\n".join(possible) or strings.QUESTION_TITLE
    )
    return embed


# --- crafting -------------------------------------------------------------------

_CRAFT_SURFACES = (
    ("forge", strings.FORGE_EMOJI, strings.FORGE_TITLE, None),
    ("cook", strings.COOK_EMOJI, strings.COOK_TITLE, "cook"),
    ("brew", strings.BREW_EMOJI, strings.BREW_TITLE, "brew"),
)


def craft_home_embed(
    groups: dict[str, list],  # surface -> [(Recipe, unlocked: bool)]
    life_levels: dict,  # LifeSkillType/str -> level
    color: discord.Colour,
) -> discord.Embed:
    embed = discord.Embed(
        title=strings.CRAFT_TITLE,
        description=strings.CRAFT_HOME_DESC,
        color=color,
    )
    levels = {str(getattr(k, "value", k)): v for k, v in life_levels.items()}
    for skill, desc in strings.CRAFT_DESC.items():
        embed.add_field(
            name=(
                (f"{strings.LIFE_SKILL_NAMES.get(skill, skill)}")
                + (
                    ""
                    if skill == "forge"
                    else f" {strings.CRAFT_MASTERY_TAG.format(level=levels.get(skill, 0))}"
                )
            ),
            value=desc,
            inline=False,
        )
    return embed


def craft_surface_embed(
    surface: str,
    entries: list,  # [(Recipe, unlocked: bool, inputs_text: str)]
    color: discord.Colour,
) -> list[discord.Embed]:
    """One PAGE LIST per workstation: recipes chunk into pages of
    CRAFT_SURFACE_PAGE_SIZE fields; a single page gets no footer and the
    view shows no pager buttons."""
    _, emoji, title, _ = next(s for s in _CRAFT_SURFACES if s[0] == surface)
    chunks = [
        entries[i : i + CRAFT_SURFACE_PAGE_SIZE]
        for i in range(0, len(entries), CRAFT_SURFACE_PAGE_SIZE)
    ] or [[]]
    embeds = []
    for page_no, chunk in enumerate(chunks, start=1):
        embed = discord.Embed(
            title=f"{emoji} {title}{strings.SKILL_REFER}", color=color
        )
        for recipe, unlocked, inputs_text in chunk:
            marker = "" if unlocked else strings.LOCK_EMOJI
            req = ""
            if not unlocked and recipe.skill is not None:
                req = "\n" + strings.CRAFT_NEED_MASTERY.format(
                    skill=strings.LIFE_SKILL_NAMES.get(
                        recipe.skill.value, recipe.skill.value
                    ),
                    req=recipe.mastery_level_required,
                )
            embed.add_field(
                name=f"{marker} {recipe.name}",
                value=(inputs_text or "—") + req,
                inline=False,
            )
        if not entries:
            embed.description = strings.DNE_TITLE
        if len(chunks) > 1:
            embed.set_footer(
                text=strings.PAGE_NUM_TITLE.format(page=page_no, pages=len(chunks))
            )
        embeds.append(embed)
    return embeds
