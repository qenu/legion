"""Repositories for the legion cog.

Plain query-helper classes over the legion models -- never registered with
Tortoise (discovery skips ``repository.py``). The cog holds its own instances
in its ``__init__``.
"""

import random
from datetime import date, datetime, timedelta, timezone

from tortoise.expressions import Q
from tortoise.transactions import in_transaction

from maki.cogs.legion.calculator import (
    MasteryGrant,
    apply_mastery_drain,
    apply_mastery_gain,
    carried_rating,
    carry_bonus,
    drainable_exp,
    get_regen_rate,
    legion_upgrade_qty,
    legion_level_cost,
    quality_from_mutations,
    rating_change,
    reinforce_tries,
    roll_mutations,
    upgrade_ready,
    zero_sum_pts,
)
from maki.cogs.legion.utils import (
    add_months,
    month_start,
    months_between,
    week_start,
)
from maki.cogs.legion.constants import (
    REINFORCE_MAX,
    REINFORCE_SHARD_KEY,
    REINFORCE_STEPS,
    BASE_REGEN_PER_MINUTE,
    REVIVE_HP,
    REVIVE_MINUTES,
    SIM_STATE_CACHE_ATTR,
    ACTIVE_TOUCH_THROTTLE_MINUTES,
    ACTIVE_WINDOW_DAYS,
    CONTRI_PER_MAT_RARITY,
    ContentStatus,
    CRAFT_SKILLS,
    DISMANTLE_RETURN_PERC,
    MAX_ITEM_STACK,
    GATHER_SKILLS,
    MASTERY_SOFT_CAP,
    DungeonStatus,
    LifeSkillType,
    PatchStatus,
    WeaponQuality,
    WeaponSlot,
    BOSS_ATTEMPTS_PER_DAY,
    DUEL_COOLDOWN_HOURS,
    DUEL_REMATCH_DAYS,
    DUEL_TITLE_MIN_DUELS,
    RATING_DEFENDER_SHARE,
    RATING_START,
)
from maki.cogs.legion.model.model import (
    BossClaim,
    Duel,
    DuelRating,
    DungeonInstance,
    DungeonParticipant,
    GamePatch,
    GatherSite,
    GroundEncounter,
    HuntingGround,
    Legion,
    LegionBoss,
    LegionStockpile,
    LegionUpgradeCost,
    LifeSkillMastery,
    Material,
    Mob,
    MobDrop,
    Player,
    PlayerActivity,
    PlayerMaterial,
    PlayerWeapon,
    Recipe,
    RecipeMaterial,
    SystemFlag,
    Weapon,
    WeaponCategory,
    WeaponMastery,
)


class PlayerRepo:
    """Query helpers over Player. One row per Discord user."""

    async def get(self, discord_id: int) -> Player | None:
        return await Player.get_or_none(discord_id=discord_id)

    async def get_or_create(self, discord_id: int, username: str) -> Player:
        player, _ = await Player.get_or_create(
            discord_id=discord_id,
            defaults={
                "username": username,
                "last_active_at": datetime.now().astimezone(),
            },
        )
        return player

    async def join_legion(self, player: Player, legion: Legion) -> None:
        """Join (or switch to) a legion. Contribution is per-legion status,
        so switching resets it; manager status never transfers."""
        player.legion = legion
        player.contribution = 0
        player.is_legion_manager = False
        await player.save(
            update_fields=["legion_id", "contribution", "is_legion_manager"]
        )

    async def leave_legion(self, player: Player) -> None:
        player.legion = None
        player.left_legion_at = datetime.now().astimezone()
        player.contribution = 0
        player.is_legion_manager = False
        await player.save(
            update_fields=[
                "legion_id",
                "left_legion_at",
                "contribution",
                "is_legion_manager",
            ]
        )

    async def add_contribution(self, player: Player, pts: int) -> None:
        player.contribution += pts
        await player.save(update_fields=["contribution"])

    async def apply_regen(
        self,
        player: Player,
        legion_level: int,
        effective_max: int | None = None,
        bonus_regen: int = 0,
    ) -> int:
        """Lazy out-of-combat regen: heal elapsed-minutes * rate since the
        bookmark, advance the bookmark by whole minutes (keeping the
        remainder). Rate = base + legion perk + ``bonus_regen`` (equipped REGEN
        passives). Food buffs add +regen_buff_rate/min for the part of the
        window inside the buff. The DEAD (0 HP) do not regenerate -- potions
        are the revive path. Call whenever a player is fetched."""
        now = datetime.now().astimezone()
        if player.health_points <= 0:
            # While dead the bookmark is the DEATH TIMESTAMP (settlement and
            # potion-use both stamp it). After REVIVE_MINUTES the player
            # lazily revives at REVIVE_HP and regen resumes from that moment.
            died_at = player.hp_updated_at or now
            if now - died_at < timedelta(minutes=REVIVE_MINUTES):
                return 0
            player.health_points = REVIVE_HP
            player.hp_updated_at = died_at + timedelta(minutes=REVIVE_MINUTES)
            await player.save(update_fields=["health_points", "hp_updated_at"])
        # Effective max can SHRINK (unequip/dismantle/leave legion): clamp
        # stored HP down so the displayed pool stays honest.
        if effective_max and player.health_points > effective_max:
            player.health_points = effective_max
            await player.save(update_fields=["health_points"])
        last = player.hp_updated_at or player.created_at or now
        minutes = int((now - last).total_seconds() // 60)
        if minutes <= 0:
            return 0
        cap = effective_max or player.max_health_points
        rate = (
            BASE_REGEN_PER_MINUTE + get_regen_rate(legion_level) + max(0, bonus_regen)
        )
        healed = minutes * rate

        # Food buff overlap: buffed minutes inside [last, last+minutes].
        if player.regen_buff_rate and player.regen_buff_until:
            buff_end = min(now, player.regen_buff_until)
            buffed = int(max(0.0, (buff_end - last).total_seconds()) // 60)
            healed += min(buffed, minutes) * player.regen_buff_rate
        update = ["health_points", "hp_updated_at"]
        if player.regen_buff_until and player.regen_buff_until <= now:
            player.regen_buff_rate = 0
            player.regen_buff_until = None
            update += ["regen_buff_rate", "regen_buff_until"]

        healed = min(healed, cap - player.health_points)
        player.health_points += max(0, healed)
        player.hp_updated_at = last + timedelta(minutes=minutes)
        await player.save(update_fields=update)
        return max(0, healed)

    async def set_username(self, player: Player, username: str) -> None:
        player.username = username
        await player.save(update_fields=["username"])

    async def touch_active(self, player: Player) -> None:
        """Stamp last_active_at, throttled: skip the write when the existing
        stamp is fresher than ACTIVE_TOUCH_THROTTLE_MINUTES, so this can run on
        every command without a DB round-trip each time."""
        now = datetime.now().astimezone()
        last = player.last_active_at
        if last is not None and now - last < timedelta(
            minutes=ACTIVE_TOUCH_THROTTLE_MINUTES
        ):
            return
        player.last_active_at = now
        await player.save(update_fields=["last_active_at"])


class LegionRepo:
    """Query helpers over Legion. One row per Discord guild (world)."""

    async def get(self, guild_id: int) -> Legion | None:
        return await Legion.get_or_none(guild_id=guild_id)

    async def get_or_create(self, guild_id: int, name: str) -> Legion:
        legion, _ = await Legion.get_or_create(
            guild_id=guild_id, defaults={"name": name}
        )
        return legion

    async def ensure_daily_reset(self, legion: Legion) -> None:
        """Lazy daily rollover: zero ``daily_kills`` once the (UTC) date has
        moved past the last reset. Called before every read or bump of the
        counter -- no scheduler needed."""
        now = datetime.now(timezone.utc)
        last = legion.last_reset_at
        if last is not None and last.astimezone(timezone.utc).date() >= now.date():
            return
        legion.daily_kills = 0
        legion.last_reset_at = now
        await legion.save(update_fields=["daily_kills", "last_reset_at"])

    async def add_kills(self, legion: Legion, kills: int = 1) -> None:
        await self.ensure_daily_reset(legion)
        legion.daily_kills += kills
        await legion.save(update_fields=["daily_kills"])

    async def add_exp(self, legion: Legion, pts: int) -> bool:
        """Bank legion exp (NO auto-level -- upgrading is a manual, perm-gated
        act). Returns True if the banked exp now covers the next level, so the
        caller can post the upgrade reminder."""
        legion.exp += pts
        await legion.save(update_fields=["exp"])
        return upgrade_ready(legion.level, legion.exp)

    # -- stockpile & upgrades --

    async def donate(
        self,
        player: Player,
        legion: Legion,
        material: Material,
        qty: int,
        need: int = 0,
    ) -> tuple[int, int] | None:
        """Move up to ``qty`` mats from a player's inventory into the legion
        stockpile (capped at MAX_ITEM_STACK). Contribution is paid at full rate
        for the units that fill the requirement (up to ``need`` minus what's
        already stockpiled) and at HALF rate (rounded down) for over-donation
        past it. Returns ``(accepted_qty, contribution)`` -- accepted is below
        ``qty`` when the stockpile fills up (overflow stays in the bag), 0 when
        already full. Returns None if the player lacks the mats."""
        async with in_transaction():
            stack = (
                await PlayerMaterial.filter(player=player, material=material)
                .select_for_update()
                .first()
            )
            if stack is None or stack.quantity < qty:
                return None

            pile = (
                await LegionStockpile.filter(legion=legion, material=material)
                .select_for_update()
                .first()
            )
            current = pile.quantity if pile is not None else 0
            accepted = min(qty, max(0, MAX_ITEM_STACK - current))
            if accepted == 0:
                return (0, 0)

            stack.quantity -= accepted
            await stack.save(update_fields=["quantity"])
            if pile is None:
                await LegionStockpile.create(
                    legion=legion, material=material, quantity=accepted
                )
            else:
                pile.quantity += accepted
                await pile.save(update_fields=["quantity"])

            # Full value up to the remaining requirement, half for the overflow.
            remaining = max(0, need - current)
            full = min(accepted, remaining)
            over = accepted - full
            per_unit = material.rarity * CONTRI_PER_MAT_RARITY
            contri = full * per_unit + (over * per_unit) // 2
            player.contribution += contri
            await player.save(update_fields=["contribution"])
            return (accepted, contri)

    async def stockpiled(self, legion: Legion, material: Material) -> int:
        """Current legion stockpile total of a material (0 if none)."""
        pile = await LegionStockpile.get_or_none(legion=legion, material=material)
        return pile.quantity if pile is not None else 0

    async def stock_add(self, legion: Legion, material: Material, qty: int) -> int:
        """Admin: add to the stockpile, clamped at MAX_ITEM_STACK. New total."""
        async with in_transaction():
            pile, created = await LegionStockpile.get_or_create(
                legion=legion,
                material=material,
                defaults={"quantity": min(qty, MAX_ITEM_STACK)},
            )
            if not created:
                pile.quantity = min(pile.quantity + qty, MAX_ITEM_STACK)
                await pile.save(update_fields=["quantity"])
            return pile.quantity

    async def stock_remove(
        self, legion: Legion, material: Material, qty: int
    ) -> int | None:
        """Admin: remove from the stockpile. New total, or None if short."""
        async with in_transaction():
            pile = (
                await LegionStockpile.filter(legion=legion, material=material)
                .select_for_update()
                .first()
            )
            if pile is None or pile.quantity < qty:
                return None
            pile.quantity -= qty
            await pile.save(update_fields=["quantity"])
            return pile.quantity

    async def active_member_count(self, legion: Legion) -> int:
        """Members seen within ACTIVE_WINDOW_DAYS. Never-stamped legacy rows
        (last_active_at is null) are grandfathered in as active."""
        cutoff = datetime.now().astimezone() - timedelta(days=ACTIVE_WINDOW_DAYS)
        return await Player.filter(
            Q(legion=legion),
            Q(last_active_at__gte=cutoff) | Q(last_active_at__isnull=True),
        ).count()

    async def upgrade_sheet(self, legion: Legion) -> list[tuple[Material, int, int]]:
        """Requirements for the NEXT level: ``(material, needed, stockpiled)``
        with needed already scaled by the ACTIVE member count."""
        members = await self.active_member_count(legion)
        costs = await LegionUpgradeCost.filter(level=legion.level + 1).prefetch_related(
            "material"
        )
        piles = {
            p.material_id: p.quantity
            for p in await LegionStockpile.filter(legion=legion)
        }
        return [
            (
                c.material,
                legion_upgrade_qty(c.base_qty, members),
                piles.get(c.material_id, 0),
            )
            for c in costs
        ]

    async def upgrade(self, legion: Legion) -> bool:
        """Perform the upgrade: banked exp >= cost AND stockpile covers the
        sheet. Consumes both and levels up. False if anything is short."""
        async with in_transaction():
            locked = await Legion.filter(id=legion.id).select_for_update().first()
            if locked is None or not upgrade_ready(locked.level, locked.exp):
                return False
            sheet = await self.upgrade_sheet(locked)
            if not sheet:  # no cost defined for the next level: content ceiling
                return False
            if any(have < need for _, need, have in sheet):
                return False

            # Upgrading consumes the WHOLE stockpile -- requirement mats and any
            # over-donated surplus alike are wiped; you start the next level
            # from an empty warehouse.
            await LegionStockpile.filter(legion=locked).delete()
            # locked.exp -= legion_level_cost(locked.level + 1)
            locked.exp = 0  # reset exp to 0 on upgrade
            locked.level += 1
            await locked.save(update_fields=["level", "exp"])
            legion.level, legion.exp = locked.level, locked.exp
            return True


class InventoryRepo:
    """Query helpers over a player's materials and weapon instances."""

    # -- materials --

    async def add_material(self, player: Player, material: Material, qty: int) -> None:
        """Add to a player's stack, clamped at MAX_ITEM_STACK (excess lost)."""
        async with in_transaction():
            stack, created = await PlayerMaterial.get_or_create(
                player=player,
                material=material,
                defaults={"quantity": min(qty, MAX_ITEM_STACK)},
            )
            if not created:
                stack.quantity = min(stack.quantity + qty, MAX_ITEM_STACK)
                await stack.save(update_fields=["quantity"])

    async def quantity(self, player: Player, material: Material) -> int:
        stack = await PlayerMaterial.get_or_none(player=player, material=material)
        return stack.quantity if stack else 0

    async def consume(self, player: Player, costs: dict[int, int]) -> bool:
        """Atomically spend ``{material_id: qty}``. All-or-nothing: returns
        False (spending nothing) if any stack is short."""
        async with in_transaction():
            stacks = await PlayerMaterial.filter(
                player=player, material_id__in=list(costs)
            ).select_for_update()
            by_material = {s.material_id: s for s in stacks}
            for material_id, qty in costs.items():
                stack = by_material.get(material_id)
                if stack is None or stack.quantity < qty:
                    return False
            for material_id, qty in costs.items():
                stack = by_material[material_id]
                stack.quantity -= qty
                await stack.save(update_fields=["quantity"])
            return True

    # -- weapons --

    async def grant_weapon(
        self,
        player: Player,
        weapon: Weapon,
        mutations: dict[str, int] | None = None,
    ) -> PlayerWeapon:
        """Grant an instance. Crafted weapons pass their mutation rolls
        (quality tier is derived); starters pass None -> flat STANDARD."""
        return await PlayerWeapon.create(
            player=player,
            weapon=weapon,
            mutations=mutations or {},
            quality=quality_from_mutations(mutations or {}),
        )

    async def base_candidates(self, player: Player, recipe: Recipe) -> list[PlayerWeapon]:
        """The player's unequipped copies of the weapon ``recipe`` consumes."""
        return await PlayerWeapon.filter(
            player=player, weapon_id=recipe.base_weapon_id, equipped_slot__isnull=True, duel_slot__isnull=True
        ).prefetch_related("weapon")

    async def take_weapon(self, player: Player, pw_id: int) -> bool:
        """Destroy one UNEQUIPPED instance. False if it isn't there anymore
        (equipped, dismantled or consumed since) -- the delete itself is the
        check, so a weapon can never be spent twice."""
        return bool(
            await PlayerWeapon.filter(
                id=pw_id, player=player, equipped_slot__isnull=True, duel_slot__isnull=True
            ).delete()
        )

    async def forge(
        self,
        player: Player,
        recipe: Recipe,
        costs: dict[int, int],
        skill_ids: list[int],
        legion_level: int,
        base_id: int | None = None,
    ) -> tuple[PlayerWeapon | None, str]:
        """Consume the materials (and the base weapon, if the recipe has one)
        and grant the rolled result, all or nothing. ``(weapon, "")``, or
        ``(None, "base" | "materials")`` naming what was missing."""
        async with in_transaction():
            bonus = 0
            base = None
            if recipe.base_weapon_id is not None:
                base = await PlayerWeapon.filter(
                    id=base_id or 0,
                    player=player,
                    weapon_id=recipe.base_weapon_id,
                    equipped_slot__isnull=True, duel_slot__isnull=True,
                ).first()
                if base is None:
                    return None, "base"
                bonus = carry_bonus(base.mutations)
            if not await self.consume(player, costs):
                return None, "materials"
            if base is not None and not await self.take_weapon(player, base.id):
                raise RuntimeError("base weapon vanished mid-forge")  # rolls back
            mutations = roll_mutations(skill_ids, legion_level, bonus=bonus)
            return (
                await self.grant_weapon(player, recipe.result_weapon, mutations),
                "",
            )

    async def shard(self) -> Material | None:
        """The reinforcement material; None until a patch has shipped it."""
        return await Material.get_or_none(
            key=REINFORCE_SHARD_KEY, status=ContentStatus.ENABLED
        )

    async def reinforce(
        self, player: Player, pw_id: int, level: int, tries: int
    ) -> tuple[int, int, bool] | None:
        """Try to take a weapon from +``level`` to the next, up to ``tries``
        times, stopping at the first success and charging only the tries used.
        ``(tries used, shards spent, succeeded)``; None if the weapon is gone
        or no longer at ``level`` (double press), used 0 = can't afford one."""
        async with in_transaction():
            pw = (
                await PlayerWeapon.filter(id=pw_id, player=player, reinforce=level)
                .select_for_update()
                .first()
            )
            shard = await self.shard()
            if pw is None or shard is None or level >= REINFORCE_MAX:
                return None
            weapon = await pw.weapon
            if not weapon.main_weapon:
                return None
            rate, cost = REINFORCE_STEPS[level]
            tries = min(tries, await self.quantity(player, shard) // cost)
            used, success = reinforce_tries(rate, tries)
            if used == 0 or not await self.consume(player, {shard.id: used * cost}):
                return 0, 0, False
            if success:
                pw.reinforce = level + 1
                await pw.save(update_fields=["reinforce"])
            return used, used * cost, success

    async def equipped(self, player: Player, slot: WeaponSlot) -> PlayerWeapon | None:
        return await PlayerWeapon.get_or_none(
            player=player, equipped_slot=slot
        ).prefetch_related("weapon__category")

    async def equip(
        self, player: Player, player_weapon: PlayerWeapon, duel: bool = False
    ) -> WeaponSlot | None:
        """Equip an owned instance into ITS designated slot (main-hand
        weapons -> MAIN, others -> SUB) of the expedition or ``duel`` loadout,
        unequipping whatever held that slot. Returns the slot used, or None if
        not the owner."""
        if player_weapon.player_id != player.id:
            return None
        weapon = await player_weapon.weapon
        slot = WeaponSlot.MAIN if weapon.main_weapon else WeaponSlot.SUB
        column = "duel_slot" if duel else "equipped_slot"
        async with in_transaction():
            # One loadout change at a time per player.
            await Player.filter(id=player.id).select_for_update().first()
            await PlayerWeapon.filter(player=player, **{column: slot}).update(
                **{column: None}
            )
            setattr(player_weapon, column, slot)
            await player_weapon.save(update_fields=[column])
            # Loadout changed: drop the per-command player-state memo
            # (simulation.cached_player_state) so stale max HP/passives
            # can't be read later in the same command.
            player.__dict__.pop(SIM_STATE_CACHE_ATTR, None)
            return slot

    async def clear_duel_slot(self, player: Player, slot: WeaponSlot) -> None:
        """Back to dueling with the expedition weapon in this hand."""
        await PlayerWeapon.filter(player=player, duel_slot=slot).update(duel_slot=None)

    async def dismantle_salvage(
        self, player: Player, weapon: Weapon, rng: random.Random | None = None
    ) -> list[tuple[Material, int]]:
        """Roll salvage for dismantling a weapon and grant it. Flattens the
        forge recipe's cost into a mat pool (1a + 2b -> [a, b, b]); each success
        (DISMANTLE_RETURN_PERC%) returns one random mat and re-rolls, so the
        count is geometric and returns never exceed the original cost. Returns
        the granted ``(material, qty)`` list (empty if no recipe or no luck)."""
        rng = rng or random
        recipe = await Recipe.filter(
            result_weapon=weapon, skill__isnull=True, status=ContentStatus.ENABLED
        ).first()
        if recipe is None:  # starters and un-craftable weapons salvage nothing
            return []
        pool: list[Material] = []
        for rm in await RecipeMaterial.filter(recipe=recipe).prefetch_related(
            "material"
        ):
            pool += [rm.material] * rm.quantity
        rng.shuffle(pool)

        threshold = DISMANTLE_RETURN_PERC / 100
        counts: dict[int, int] = {}
        by_id: dict[int, Material] = {}
        while pool and rng.random() < threshold:
            mat = pool.pop()
            counts[mat.id] = counts.get(mat.id, 0) + 1
            by_id[mat.id] = mat
        if not counts:
            return []

        result: list[tuple[Material, int]] = []
        for mat_id, qty in counts.items():
            await self.add_material(player, by_id[mat_id], qty)
            result.append((by_id[mat_id], qty))
        return result


class ActivityRepo:
    """Query helpers over AFK gathering sessions. One open session per player;
    while one runs, ALL other game actions are blocked (`active_for` is the
    cog-level interceptor check). Payout math lives in calculator/cog."""

    async def active_for(self, player: Player) -> PlayerActivity | None:
        return await PlayerActivity.get_or_none(
            player=player, collected=False
        ).prefetch_related("site")

    async def start(self, player: Player, site: GatherSite) -> PlayerActivity | None:
        """Begin an open-ended session, or return None if one is running."""
        async with in_transaction():
            existing = (
                await PlayerActivity.filter(player=player, collected=False)
                .select_for_update()
                .first()
            )
            if existing is not None:
                return None
            return await PlayerActivity.create(
                player=player, site=site, skill=site.skill
            )

    async def stop(self, activity: PlayerActivity) -> int:
        """Close a session; returns elapsed minutes (uncapped -- the caller
        applies the bag cap via calculator.gather_payout_chunks)."""
        activity.collected = True
        await activity.save(update_fields=["collected"])
        elapsed = datetime.now().astimezone() - activity.started_at
        return max(0, int(elapsed.total_seconds() // 60))

    async def unlocked_sites(self, legion_level: int) -> list[GatherSite]:
        return await GatherSite.filter(
            min_legion_level__lte=legion_level, status=ContentStatus.ENABLED
        )


class MasteryRepo:
    """Mastery grants with the zero-sum drain rule.

    Below the soft cap, gains are free growth. Gaining points in a mastery
    already at/above the soft cap drains the same points from one RANDOM
    other mastery in the same pool. THREE independent pools: weapon
    masteries, gathers (mine/garden), crafts (cook/brew). Never drains below
    the soft-cap floor. The returned ``MasteryGrant`` carries everything the
    feedback log needs.
    """

    async def erode(self, player: Player, pts: int) -> None:
        """Inactivity decay: shave ``pts`` exp off EVERY above-soft-cap mastery
        (weapon + life), never below the soft-cap floor. Lazy -- called when the
        player is next seen. No-op below the floor."""
        if pts <= 0:
            return
        for model in (WeaponMastery, LifeSkillMastery):
            for m in await model.filter(player=player, level__gte=MASTERY_SOFT_CAP):
                if drainable_exp(m.level, m.exp) <= 0:
                    continue
                m.level, m.exp, drained, _ = apply_mastery_drain(m.level, m.exp, pts)
                if drained:
                    await m.save(update_fields=["level", "exp"])

    async def total_mastery(self, player: Player) -> int:
        """Sum of ALL mastery levels (weapon + life skills): the coarse
        progression proxy for the use-item-on-others abuse gate."""
        weapon = await WeaponMastery.filter(player=player).values_list(
            "level", flat=True
        )
        life = await LifeSkillMastery.filter(player=player).values_list(
            "level", flat=True
        )
        return sum(weapon) + sum(life)

    async def grant_weapon(
        self, player: Player, category: WeaponCategory, pts: int
    ) -> MasteryGrant:
        async with in_transaction():
            mastery, _ = await WeaponMastery.get_or_create(
                player=player, category=category
            )
            zero_sum = mastery.level >= MASTERY_SOFT_CAP
            mastery.level, mastery.exp, gained = apply_mastery_gain(
                mastery.level, mastery.exp, pts
            )
            await mastery.save(update_fields=["level", "exp"])

            grant = MasteryGrant(pts=pts, levels_gained=gained, category=category.name)
            if zero_sum:
                victims = [
                    m
                    for m in await WeaponMastery.filter(player=player)
                    .exclude(id=mastery.id)
                    .prefetch_related("category")
                    if drainable_exp(m.level, m.exp) > 0
                ]
                if victims:
                    victim = random.choice(victims)
                    victim.level, victim.exp, drained, lost = apply_mastery_drain(
                        victim.level, victim.exp, pts
                    )
                    await victim.save(update_fields=["level", "exp"])
                    grant.drained_from = victim.category.name
                    grant.drained_pts = drained
                    grant.levels_lost = lost
            return grant

    async def grant_life(
        self, player: Player, skill: LifeSkillType, pts: int
    ) -> MasteryGrant:
        async with in_transaction():
            mastery, _ = await LifeSkillMastery.get_or_create(
                player=player, skill=skill
            )
            # Only the part past the soft cap drains (batches can cross it).
            drain = zero_sum_pts(mastery.level, mastery.exp, pts)
            mastery.level, mastery.exp, gained = apply_mastery_gain(
                mastery.level, mastery.exp, pts
            )
            await mastery.save(update_fields=["level", "exp"])

            grant = MasteryGrant(pts=pts, levels_gained=gained, category=skill.value)
            if drain:
                pool = GATHER_SKILLS if skill in GATHER_SKILLS else CRAFT_SKILLS
                victims = [
                    m
                    for m in await LifeSkillMastery.filter(
                        player=player, skill__in=list(pool)
                    ).exclude(id=mastery.id)
                    if drainable_exp(m.level, m.exp) > 0
                ]
                if victims:
                    victim = random.choice(victims)
                    victim.level, victim.exp, drained, lost = apply_mastery_drain(
                        victim.level, victim.exp, drain
                    )
                    await victim.save(update_fields=["level", "exp"])
                    grant.drained_from = victim.skill.value
                    grant.drained_pts = drained
                    grant.levels_lost = lost
            return grant


class PatchRepo:
    """Query helpers over GamePatch: the applied baseline + the pending one."""

    async def current(self) -> "GamePatch | None":
        return (
            await GamePatch.filter(status=PatchStatus.APPLIED)
            .order_by("-applied_at")
            .first()
        )

    async def pending(self) -> "GamePatch | None":
        return await GamePatch.get_or_none(status=PatchStatus.PENDING)

    async def schedule(
        self,
        hash_: str,
        version: str,
        notes: str | None,
        summary: dict,
        lock_at: datetime,
        apply_at: datetime,
    ) -> "GamePatch | None":
        """Create the PENDING row, or None if one already exists."""
        async with in_transaction():
            existing = (
                await GamePatch.filter(status=PatchStatus.PENDING)
                .select_for_update()
                .first()
            )
            if existing is not None:
                return None
            return await GamePatch.create(
                hash=hash_,
                version=version,
                notes=notes,
                summary=summary,
                lock_at=lock_at,
                apply_at=apply_at,
            )

    async def cancel(self, patch: "GamePatch") -> None:
        patch.status = PatchStatus.CANCELLED
        await patch.save(update_fields=["status"])

    async def mark_applied(self, patch: "GamePatch") -> None:
        patch.status = PatchStatus.APPLIED
        patch.applied_at = datetime.now().astimezone()
        await patch.save(update_fields=["status", "applied_at"])

    async def record_applied(
        self, hash_: str, version: str, notes: str | None, summary: dict
    ) -> "GamePatch":
        """Direct apply (force update / first bootstrap): record as APPLIED."""
        return await GamePatch.create(
            hash=hash_,
            version=version,
            notes=notes,
            summary=summary,
            status=PatchStatus.APPLIED,
            applied_at=datetime.now().astimezone(),
        )


class DungeonRepo:
    """Query helpers over expeditions (DungeonInstance / DungeonParticipant)
    and hunting grounds.

    Enforces the one-ACTIVE-instance-per-legion rule that the schema cannot
    express (Tortoise has no partial unique indexes).
    """

    # -- grounds --

    async def unlocked_grounds(self, legion_level: int) -> list[HuntingGround]:
        return await HuntingGround.filter(
            min_legion_level__lte=legion_level,
            status=ContentStatus.ENABLED,
            boss_hp=0,  # boss grounds have their own button
        )

    async def ground_pool(
        self, ground: HuntingGround
    ) -> list[tuple[GroundEncounter, list[Mob]]]:
        """The ground's encounter pool with each entry's pack resolved to Mob
        rows (order and duplicates preserved). Disabled mobs are dropped from
        their packs; entries left empty are skipped entirely."""
        encounters = await GroundEncounter.filter(ground=ground)
        wanted = {mid for e in encounters for mid in (e.mob_ids or [])}
        mobs = {
            m.id: m
            for m in await Mob.filter(id__in=wanted, status=ContentStatus.ENABLED)
        }
        pool: list[tuple[GroundEncounter, list[Mob]]] = []
        for e in encounters:
            pack = [mobs[mid] for mid in (e.mob_ids or []) if mid in mobs]
            if pack:
                pool.append((e, pack))
        return pool

    async def drop_preview(self, mobs: list[Mob]) -> list[Material]:
        """Unique materials droppable by ANY of the given mobs (enabled only),
        sorted by rarity then name -- the ground detail 'possible drops' list."""
        drops = await MobDrop.filter(
            mob_id__in=[m.id for m in mobs], material__status=ContentStatus.ENABLED
        ).prefetch_related("material")
        unique = {d.material.id: d.material for d in drops}
        return sorted(unique.values(), key=lambda m: (m.rarity, m.name))

    async def roll_encounter(
        self, ground: HuntingGround, rng: random.Random | None = None
    ) -> list[Mob]:
        """Weighted encounter roll from the ground's pool: one pick returns
        the whole PACK (1..MAX_ENCOUNTER_MOBS mobs, duplicates possible).
        Empty list = nothing spawnable (empty/disabled pool)."""
        pool = await self.ground_pool(ground)
        if not pool:
            return []
        rng_ = rng or random
        _, pack = rng_.choices(pool, weights=[e.weight for e, _ in pool], k=1)[0]
        return pack

    async def instance_mobs(self, instance: DungeonInstance) -> list[Mob]:
        """The instance's full pack, order and duplicates preserved. Legacy
        rows (mob_ids null) fall back to the single mob FK."""
        ids = instance.mob_ids or [instance.mob_id]
        by_id = {m.id: m for m in await Mob.filter(id__in=set(ids))}
        return [by_id[mid] for mid in ids if mid in by_id]

    # -- lifecycle --

    async def active_for(self, legion: Legion) -> DungeonInstance | None:
        return await DungeonInstance.get_or_none(
            legion=legion, status=DungeonStatus.ACTIVE
        )

    async def active_for_player(self, player: Player) -> DungeonInstance | None:
        """The ACTIVE (pre-settlement) run this player has joined, or None.
        Ground prefetched for the block message."""
        dp = (
            await DungeonParticipant.filter(
                player=player, instance__status=DungeonStatus.ACTIVE
            )
            .prefetch_related("instance__ground")
            .first()
        )
        return dp.instance if dp is not None else None

    async def spawn(
        self,
        legion: Legion,
        ground: HuntingGround,
        mobs: list[Mob],
        expires_at: datetime,
        random_ground: bool = False,
        boss: LegionBoss | None = None,
    ) -> DungeonInstance | None:
        """Create an ACTIVE instance for the PACK, or return None if one
        already exists. The mob FK anchors the pack's first mob (legacy)."""
        async with in_transaction():
            existing = (
                await DungeonInstance.filter(legion=legion, status=DungeonStatus.ACTIVE)
                .select_for_update()
                .first()
            )
            if existing is not None:
                return None
            return await DungeonInstance.create(
                legion=legion,
                ground=ground,
                mob=mobs[0],
                mob_ids=[m.id for m in mobs],
                expires_at=expires_at,
                random_ground=random_ground,
                boss=boss,
            )

    async def expire(self, instance: DungeonInstance) -> None:
        """Close a lobby that hit its deadline with nobody joined."""
        instance.status = DungeonStatus.EXPIRED
        instance.ended_at = datetime.now().astimezone()
        await instance.save(update_fields=["status", "ended_at"])

    async def void(self, instance: DungeonInstance) -> None:
        """Close a run whose lobby could never be posted, freeing the legion."""
        instance.status = DungeonStatus.VOIDED
        instance.ended_at = datetime.now().astimezone()
        await instance.save(update_fields=["status", "ended_at"])

    async def join(self, instance: DungeonInstance, player: Player) -> bool:
        """Register a participant. Returns False if already joined."""
        _, created = await DungeonParticipant.get_or_create(
            instance=instance, player=player
        )
        return created

    async def settle(
        self,
        instance: DungeonInstance,
        status: DungeonStatus,
        participant_stats: dict[int, dict] | None = None,
    ) -> None:
        """Close a run: set final status and write per-run participant stats
        (``{player_id: {"damage_dealt": int, "died": bool}}``) in one batch.
        """
        async with in_transaction():
            instance.status = status
            instance.ended_at = datetime.now().astimezone()
            await instance.save(update_fields=["status", "ended_at"])

            for player_id, stats in (participant_stats or {}).items():
                await DungeonParticipant.filter(
                    instance=instance, player_id=player_id
                ).update(**stats)

    async def void_all_active(self) -> int:
        """Mark every ACTIVE instance VOIDED (bot boot after a restart lost
        their in-memory combat state). Returns the number voided."""
        return await DungeonInstance.filter(status=DungeonStatus.ACTIVE).update(
            status=DungeonStatus.VOIDED,
            ended_at=datetime.now().astimezone(),
        )


class BossRepo:
    """The weekly legion boss. Attempts and damage are not stored twice: they
    are read back from the settled runs (DungeonInstance.boss)."""

    # Fought to the end. Voided or expired lobbies cost nobody an attempt.
    _FOUGHT = (DungeonStatus.CLEARED, DungeonStatus.FAILED)

    async def ground_for(self, legion_level: int) -> HuntingGround | None:
        """The toughest boss ground this legion has unlocked, or None."""
        return (
            await HuntingGround.filter(
                boss_hp__gt=0,
                min_legion_level__lte=legion_level,
                status=ContentStatus.ENABLED,
            )
            .order_by("-min_legion_level", "-id")
            .first()
        )

    async def current(
        self, legion: Legion, ground: HuntingGround, mobs: list[Mob], members: int
    ) -> LegionBoss:
        """This week's boss, arriving now if nobody has looked yet. ``mobs``
        and ``members`` only matter for a new arrival."""
        pool = ground.boss_hp * max(1, members)
        boss, _ = await LegionBoss.get_or_create(
            legion=legion,
            week=week_start(datetime.now(timezone.utc)),
            defaults={"ground": ground, "mob": mobs[0], "max_hp": pool, "hp": pool},
        )
        return await LegionBoss.get(id=boss.id).prefetch_related("ground", "mob")

    async def attempts_left(self, player: Player) -> int:
        """Runs the player still has today (UTC), across every legion."""
        midnight = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        used = await DungeonParticipant.filter(
            player=player,
            instance__boss_id__isnull=False,
            instance__status__in=self._FOUGHT,
            instance__created_at__gte=midnight,
        ).count()
        return max(0, BOSS_ATTEMPTS_PER_DAY - used)

    async def runs_by(self, boss: LegionBoss, player: Player) -> int:
        return await DungeonParticipant.filter(
            player=player, instance__boss_id=boss.id, instance__status__in=self._FOUGHT
        ).count()

    async def ranking(self, boss: LegionBoss) -> list[tuple[str, int]]:
        """``(player name, total damage)``, highest first."""
        totals: dict[int, int] = {}
        names: dict[int, str] = {}
        for run in await DungeonParticipant.filter(
            instance__boss_id=boss.id, instance__status__in=self._FOUGHT
        ).prefetch_related("player"):
            totals[run.player_id] = totals.get(run.player_id, 0) + run.damage_dealt
            names[run.player_id] = run.player.username
        return [
            (names[pid], dmg)
            for pid, dmg in sorted(totals.items(), key=lambda x: x[1], reverse=True)
        ]

    async def hit(self, boss_id: int, damage: int) -> tuple[LegionBoss, bool]:
        """Take ``damage`` off the pool. ``(boss, did this blow kill it)``."""
        async with in_transaction():
            boss = await LegionBoss.select_for_update().get(id=boss_id)
            if boss.hp <= 0:
                return boss, False
            boss.hp = max(0, boss.hp - max(0, damage))
            killed = boss.hp == 0
            if killed:
                boss.killed_at = datetime.now(timezone.utc)
            await boss.save(update_fields=["hp", "killed_at"])
            return boss, killed

    async def claim(
        self,
        boss: LegionBoss,
        player: Player,
        material: Material,
        qty: int,
        inventory: InventoryRepo,
    ) -> bool:
        """Record the claim and pay it, together. False if already claimed."""
        async with in_transaction():
            _, created = await BossClaim.get_or_create(boss=boss, player=player)
            if created:
                await inventory.add_material(player, material, qty)
            return created


class DuelRepo:
    """Ranked duels: limits, seasonal scores, rankings and titles. Seasons roll
    over by themselves: nothing runs at month end, last month is just read."""

    @staticmethod
    def season() -> date:
        return month_start(datetime.now(timezone.utc))

    async def score(self, player: Player) -> int:
        row = await DuelRating.filter(player=player).order_by("-season").first()
        if row is None:
            return RATING_START
        return carried_rating(row.rating, months_between(row.season, self.season()))

    async def ranking(self, legion_id: int, season: date) -> list[DuelRating]:
        """Everyone in this legion's ranking that season, best first."""
        return (
            await DuelRating.filter(legion_id=legion_id, season=season, duels__gt=0)
            .order_by("-rating", "-duels", "id")
            .prefetch_related("player")
        )

    async def titles(self, legion_id: int) -> dict[int, int]:
        """``{player id: place}`` (0 = first) for last season's title holders."""
        rows = await self.ranking(legion_id, add_months(self.season(), -1))
        earned = [r for r in rows if r.duels >= DUEL_TITLE_MIN_DUELS]
        return {r.player_id: i for i, r in enumerate(earned[:3])}

    async def standing(self, player: Player) -> tuple[int, int | None, int | None]:
        """``(score, rank this season, title place)`` for the profile."""
        season = self.season()
        rank = title = None
        now = await DuelRating.get_or_none(player=player, season=season)
        if now is not None and now.legion_id is not None:
            ids = [r.player_id for r in await self.ranking(now.legion_id, season)]
            rank = ids.index(player.id) + 1 if player.id in ids else None
        last = await DuelRating.get_or_none(
            player=player, season=add_months(season, -1)
        )
        if last is not None and last.legion_id is not None:
            title = (await self.titles(last.legion_id)).get(player.id)
        return await self.score(player), rank, title

    async def ready_at(self, player: Player) -> datetime | None:
        """When the player may duel again; None = now."""
        last = await Duel.filter(challenger=player).order_by("-created_at").first()
        if last is None:
            return None
        ready = last.created_at + timedelta(hours=DUEL_COOLDOWN_HOURS)
        return ready if ready > datetime.now(timezone.utc) else None

    async def rematch_blocked(self, player: Player, target: Player) -> bool:
        since = datetime.now(timezone.utc) - timedelta(days=DUEL_REMATCH_DAYS)
        return await Duel.filter(
            challenger=player, defender=target, created_at__gt=since
        ).exists()

    async def settle(
        self, player: Player, target: Player, winner: int | None
    ) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """Record a finished duel and move both scores. ``((before, change),
        (before, change))``, challenger first; None if the challenger already
        used up their duel (double press), and then nothing counts."""
        async with in_transaction():
            # Lock both, always in the same order.
            await Player.filter(id__in=[player.id, target.id]).order_by(
                "id"
            ).select_for_update()
            if await self.ready_at(player) or await self.rematch_blocked(
                player, target
            ):
                return None
            before = await self.score(player), await self.score(target)
            points = 0.5 if winner is None else float(winner == 0)
            gain = rating_change(before[0], before[1], points)
            changes = gain, -round(gain * RATING_DEFENDER_SHARE)
            for who, old, change in zip((player, target), before, changes):
                row, _ = await DuelRating.get_or_create(
                    player=who, season=self.season(), defaults={"rating": old}
                )
                row.rating = old + change
                row.duels += 1
                row.legion_id = who.legion_id
                await row.save(update_fields=["rating", "duels", "legion_id"])
            await Duel.create(
                challenger=player,
                defender=target,
                won=None if winner is None else winner == 0,
                challenger_change=changes[0],
                defender_change=changes[1],
            )
            return (before[0], changes[0]), (before[1], changes[1])


class SystemRepo:
    """Persisted global on/off flags (SystemFlag rows), keyed by name. Used for
    the maintenance freeze, which must outlive the restart that applies a patch."""

    async def get_flag(self, key: str) -> bool:
        row = await SystemFlag.get_or_none(key=key)
        return bool(row and row.enabled)

    async def set_flag(self, key: str, enabled: bool) -> None:
        await SystemFlag.update_or_create(key=key, defaults={"enabled": enabled})
